"""Round 34 Part 1 extra checks (testing agent): XFF spoofing, mobile normalisation dupes, token reuse, audit, change/reset password, legacy login."""
import hashlib
import hmac
import os
import random
import uuid
from datetime import datetime, timedelta, timezone

import pytest
import requests
from pymongo import MongoClient

_env = {k: v.strip().strip('"') for k, v in (l.strip().split("=", 1) for l in open("/app/backend/.env") if "=" in l)}
DB = MongoClient(_env["MONGO_URL"])[_env["DB_NAME"]]
API = os.environ["REACT_APP_BACKEND_URL"].rstrip("/") + "/api"
SECRET = _env["JWT_SECRET"]
U = uuid.uuid4().hex[:6]
RAW = {"X-Raw": "1"}
CREATED = {"emails": [], "bids": [], "mids": []}


def H(*parts):
    return hmac.new(SECRET.encode(), ":".join(parts).encode(), hashlib.sha256).hexdigest()


def mob():
    return f"9{random.randrange(10 ** 9):09d}"


def em(tag):
    e = f"test_r34x{tag}{U}@test.in"
    CREATED["emails"].append(e)
    return e


@pytest.fixture(scope="module", autouse=True)
def cleanup():
    yield
    for u in DB.users.find({"email": {"$in": CREATED["emails"]}}):
        CREATED["bids"].append(u["business_id"])
    for c in DB.list_collection_names():
        DB[c].delete_many({"business_id": {"$in": CREATED["bids"]}})
    DB.businesses.delete_many({"id": {"$in": CREATED["bids"]}})
    DB.users.delete_many({"email": {"$in": CREATED["emails"]}})
    DB.email_otps.delete_many({"email": {"$in": CREATED["emails"]}})
    DB.email_verifications.delete_many({"email": {"$in": CREATED["emails"]}})
    DB.registration_audit.delete_many({"email": {"$in": CREATED["emails"]}})
    DB.ca_memberships.delete_many({"id": {"$in": CREATED["mids"]}})
    DB.reg_events.delete_many({"key": "203.0.113.77"})


def verified_token(email):
    now = datetime.now(timezone.utc)
    DB.email_otps.delete_many({"email": email})
    DB.email_otps.insert_one({"email": email, "otp_hash": H("otp", email, "123456"), "attempts": 0, "created_at": now, "expires_at": now + timedelta(minutes=10)})
    r = requests.post(f"{API}/auth/signup/verify-otp", json={"email": email, "otp": "123456"})
    assert r.status_code == 200, r.text
    return r.json()["email_token"]


def body(email, phone, tok, **kw):
    return {"business_name": "TEST_R34X Biz", "name": "TEST R34X", "email": email, "password": "Easy@2026", "phone": phone,
            "industry_type": "services", "email_token": tok, **kw}


# Rate-limit key: is X-Forwarded-For first hop trusted (spoofable)?
def test_xff_spoof_rate_limit_key():
    r = requests.get(f"{API}/auth/captcha", headers={"X-Forwarded-For": "203.0.113.77"})
    assert r.status_code == 200
    ev = DB.reg_events.find_one({"kind": "captcha", "key": "203.0.113.77"})
    print("SPOOFABLE" if ev else "not spoofable")
    assert ev is None, "client-supplied X-Forwarded-For is used as rate-limit key -> IP limits bypassable"


# Mobile normalisation: +91 prefix vs plain 10 digits must collide
def test_mobile_normalised_duplicate():
    m = mob()
    e1, e2 = em("a"), em("b")
    r = requests.post(f"{API}/auth/signup", json=body(e1, f"+91 {m}", verified_token(e1)), headers=RAW)
    assert r.status_code == 200, r.text
    assert r.json()["user"]["mobile"] == m
    a = DB.registration_audit.find_one({"email": e1})
    assert a and a["ip"] and a["device"] and a["at"]
    r2 = requests.post(f"{API}/auth/signup", json=body(e2, m, verified_token(e2)), headers=RAW)
    assert r2.status_code == 400 and "mobile" in r2.json()["detail"].lower()


# Email token is single-use and bound to email
def test_email_token_single_use_and_bound():
    e1, e2 = em("c"), em("d")
    tok = verified_token(e1)
    r = requests.post(f"{API}/auth/signup", json=body(e2, mob(), tok), headers=RAW)
    assert r.status_code == 400
    r = requests.post(f"{API}/auth/signup", json=body(e1, mob(), tok), headers=RAW)
    assert r.status_code == 200, r.text
    e3 = em("e")
    r = requests.post(f"{API}/auth/signup", json=body(e3, mob(), tok), headers=RAW)
    assert r.status_code == 400


# Invalid inputs
def test_invalid_mobile_icai_weak_pw():
    e = em("f")
    tok = verified_token(e)
    r = requests.post(f"{API}/auth/signup", json=body(e, "12345", tok), headers=RAW)
    assert r.status_code == 400 and "mobile" in r.json()["detail"].lower()
    r = requests.post(f"{API}/auth/signup", json=body(e, mob(), tok, icai_no="12ab"), headers=RAW)
    assert r.status_code == 400 and "ICAI" in r.json()["detail"]
    r = requests.post(f"{API}/auth/signup", json={**body(e, mob(), tok), "password": "password1"}, headers=RAW)
    assert r.status_code == 400 and "uppercase" in r.json()["detail"].lower()


# Reset password enforces strong rule server-side
def test_reset_password_weak_rejected():
    r = requests.post(f"{API}/auth/reset-password", json={"token": "x" * 30, "new_password": "weakpass"}, headers=RAW)
    assert r.status_code == 400 and "uppercase" in r.json()["detail"].lower()


# Legacy weak password login
def test_admin_legacy_login():
    r = requests.post(f"{API}/auth/login", json={"email": "admin@easybooks.in", "password": "Admin@123"})
    assert r.status_code == 200 and r.json()["token"]


# Manual membership rejects mobile used by self-signup user
def test_manual_membership_dup_mobile():
    m = mob()
    e = em("g")
    assert requests.post(f"{API}/auth/signup", json=body(e, m, verified_token(e)), headers=RAW).status_code == 200
    t = requests.post(f"{API}/auth/login", json={"email": "admin@easybooks.in", "password": "Admin@123"}).json()["token"]
    h = {"Authorization": f"Bearer {t}"}
    r = requests.post(f"{API}/super/memberships", json={"firm_name": "TEST_R34X CA", "email": em("h"), "phone": m, "icai_no": f"{random.randrange(10**6):06d}"}, headers=h)
    if r.status_code == 200:
        CREATED["mids"].append(r.json().get("id"))
    assert r.status_code == 400 and "mobile" in r.json()["detail"].lower()
    r = requests.post(f"{API}/super/memberships", json={"firm_name": "TEST_R34X CA", "email": e, "phone": "", "icai_no": f"{random.randrange(10**6):06d}"}, headers=h)
    if r.status_code == 200:
        CREATED["mids"].append(r.json().get("id"))
    assert r.status_code == 400 and "email" in r.json()["detail"].lower()
