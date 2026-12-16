"""Every pytest run gets a unique tag; all its API calls send X-Test-Run, the backend stamps new businesses with it,
and only businesses carrying this run's tag are removed at the end. Nothing is deleted by name."""
import hashlib
import hmac
import os
import random
import re
import secrets
import uuid
from datetime import datetime, timedelta, timezone

import requests

TAG_ENV = "PYTEST_RUN_TAG"
_ENV = {k: v.strip().strip('"') for k, v in (line.strip().split("=", 1) for line in open("/app/backend/.env") if "=" in line)}
for _k in ("MONGO_URL", "DB_NAME"):
    os.environ.setdefault(_k, _ENV[_k])  # app modules imported by tests and the cleanup below need them
_DB = []


def _db():
    if not _DB:
        from pymongo import MongoClient
        _DB.append(MongoClient(os.environ.get("MONGO_URL") or _ENV["MONGO_URL"])[os.environ.get("DB_NAME") or _ENV["DB_NAME"]])
    return _DB[0]


def strong(p):
    """Round 34 strong-password rule: old suites' weak passwords get a fixed suffix (same value on signup and login)."""
    if not isinstance(p, str) or not p or (len(p) >= 8 and re.search(r"[a-z]", p) and re.search(r"[A-Z]", p) and re.search(r"\d", p) and re.search(r"[^A-Za-z0-9]", p)):
        return p
    return (p + "Aa1@x").ljust(8, "#")


def _raw_ok(body):
    """Existing accounts made before the strong-password rule still use their original (weak) password."""
    import bcrypt
    u = _db().users.find_one({"email": str(body.get("email", "")).lower()}, {"password_hash": 1})
    try:
        return bool(u) and bcrypt.checkpw(str(body["password"]).encode(), u["password_hash"].encode())
    except (ValueError, KeyError):
        return False


def _verified_signup(body):
    """Stand-in for the email OTP + CAPTCHA steps (tested in test_round34_regsec.py): store a verified-email token like verify-otp does."""
    db = _db()
    db.reg_events.delete_many({"kind": "signup_ip"})  # all suites sign up from the pod's one IP
    email = str(body.get("email", "")).lower()
    if not body.get("email_token"):
        tok = secrets.token_urlsafe(24)
        h = hmac.new((os.environ.get("JWT_SECRET") or _ENV["JWT_SECRET"]).encode(), f"ev:{tok}".encode(), hashlib.sha256).hexdigest()
        now = datetime.now(timezone.utc)
        db.email_verifications.insert_one({"token_hash": h, "email": email, "used": False, "verified_at": now, "expires_at": now + timedelta(minutes=30), "test": True})
        body["email_token"] = tok
    ph = re.sub(r"\D", "", str(body.get("phone") or ""))[-10:]
    if not re.match(r"^[6-9]\d{9}$", ph) or db.users.find_one({"mobile": ph}):
        body["phone"] = f"{random.choice('6789')}{random.randrange(10 ** 9):09d}"
    return body


def _controller(config):
    return not hasattr(config, "workerinput")


def pytest_configure(config):
    if _controller(config) and not os.environ.get(TAG_ENV):
        os.environ[TAG_ENV] = uuid.uuid4().hex
    tag = os.environ[TAG_ENV]
    _db().reg_events.delete_many({"kind": {"$in": ["captcha", "otp_ip", "verify_ip"]}})  # all suites share the pod IP
    if getattr(requests.Session.request, "_tagged", False):
        return
    orig = requests.Session.request

    def request(self, method, url, **kw):
        kw["headers"] = {**(kw.get("headers") or {}), "X-Test-Run": tag}
        js = kw.get("json")
        raw = kw["headers"].pop("X-Raw", None)
        if isinstance(js, dict) and not raw and ("/api/auth/" in str(url) or "/api/users" in str(url)):
            js = {**js, **{k: strong(js[k]) for k in ("password", "new_password", "current_password") if k in js}}
            if method.upper() == "POST" and str(url).rstrip("/").endswith("/auth/signup"):
                js = _verified_signup(js)
            if method.upper() == "POST" and str(url).rstrip("/").endswith("/auth/login") and js.get("password") != kw["json"].get("password") and _raw_ok(kw["json"]):
                js = kw["json"]
            kw["json"] = js
        return orig(self, method, url, **kw)

    request._tagged = True
    requests.Session.request = request


def drop_run(tag: str) -> int:
    from pymongo import MongoClient
    db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
    ids = [b["id"] for b in db.businesses.find({"test_run": tag}, {"_id": 0, "id": 1})]
    if not ids:
        return 0
    for c in db.list_collection_names():
        if c not in ("businesses", "users"):
            db[c].delete_many({"business_id": {"$in": ids}})
    db.users.delete_many({"business_id": {"$in": ids}, "role": {"$ne": "superadmin"}})
    db.businesses.delete_many({"id": {"$in": ids}})
    return len(ids)


def pytest_sessionfinish(session, exitstatus):
    if _controller(session.config) and os.environ.get("MONGO_URL"):
        n = drop_run(os.environ[TAG_ENV])
        if n:
            print(f"\n[cleanup] removed {n} businesses created by test run {os.environ[TAG_ENV][:8]}")
