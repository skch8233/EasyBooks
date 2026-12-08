"""Round 34 Part 1: CAPTCHA, email OTP, duplicate email/mobile/ICAI checks, strong passwords, registration audit, session revocation."""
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
    e = f"r34{tag}{U}@test.in"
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
    DB.reg_events.delete_many({"key": {"$in": CREATED["emails"]}})
    DB.ca_memberships.delete_many({"id": {"$in": CREATED["mids"]}})


def captcha(text="AB3CD"):
    cid = requests.get(f"{API}/auth/captcha").json()["id"]
    DB.captchas.update_one({"id": cid}, {"$set": {"answer_hash": H("cap", cid, text)}})
    return cid


def otp_doc(email, code="123456"):
    now = datetime.now(timezone.utc)
    DB.email_otps.delete_many({"email": email})
    DB.email_otps.insert_one({"email": email, "otp_hash": H("otp", email, code), "attempts": 0, "created_at": now, "expires_at": now + timedelta(minutes=10)})


def verified(email):
    otp_doc(email)
    r = requests.post(f"{API}/auth/signup/verify-otp", json={"email": email, "otp": "123456"})
    assert r.status_code == 200, r.text
    return r.json()["email_token"]


def body(email, token, **kw):
    return {"business_name": f"TEST_34 {U}", "name": "CA Test", "email": email, "password": "Strong@2026", "phone": mob(), "state": "27-Maharashtra",
            "industry_type": "services", "email_token": token, **kw}


def test_captcha_image_and_single_use():
    r = requests.get(f"{API}/auth/captcha").json()
    assert r["image"].startswith("data:image/png;base64,") and len(r["image"]) > 2000
    doc = DB.captchas.find_one({"id": r["id"]})
    assert doc and "answer_hash" in doc and "answer" not in doc
    e = em("cap")
    bad = requests.post(f"{API}/auth/signup/send-otp", json={"email": e, "captcha_id": r["id"], "captcha_answer": "ZZZZZ"})
    assert bad.status_code == 400 and "CAPTCHA" in bad.json()["detail"]
    assert not DB.captchas.find_one({"id": r["id"]})


def test_send_otp_duplicates_and_limits():
    assert requests.post(f"{API}/auth/signup/send-otp", json={"email": "admin@easybooks.in", "captcha_id": captcha(), "captcha_answer": "ab3cd"}).status_code == 400
    assert requests.post(f"{API}/auth/signup/send-otp", json={"email": em("m"), "mobile": "12345", "captcha_id": captcha(), "captcha_answer": "AB3CD"}).status_code == 400
    e = em("lim")
    now = datetime.now(timezone.utc)
    DB.reg_events.insert_many([{"kind": "otp_email", "key": e, "ts": now} for _ in range(5)])
    r = requests.post(f"{API}/auth/signup/send-otp", json={"email": e, "captcha_id": captcha(), "captcha_answer": "AB3CD"})
    assert r.status_code == 429
    e2 = em("send")
    r = requests.post(f"{API}/auth/signup/send-otp", json={"email": e2, "mobile": mob(), "captcha_id": captcha(), "captcha_answer": "AB3CD"})
    assert r.status_code in (200, 400), r.text
    if r.status_code == 200:
        d = DB.email_otps.find_one({"email": e2})
        assert d and len(d["otp_hash"]) == 64
        assert requests.post(f"{API}/auth/signup/send-otp", json={"email": e2, "captcha_id": captcha(), "captcha_answer": "AB3CD"}).status_code == 429
    else:
        assert not DB.email_otps.find_one({"email": e2})


def test_verify_otp_wrong_then_lock():
    e = em("v")
    otp_doc(e)
    r = requests.post(f"{API}/auth/signup/verify-otp", json={"email": e, "otp": "000000"})
    assert r.status_code == 400 and "4 tries left" in r.json()["detail"]
    for _ in range(4):
        requests.post(f"{API}/auth/signup/verify-otp", json={"email": e, "otp": "000000"})
    assert requests.post(f"{API}/auth/signup/verify-otp", json={"email": e, "otp": "123456"}).status_code == 429


def test_signup_requires_verified_email_and_strong_password(ctx):
    e = em("s")
    tok = ""  # Round 35: direct sign-up, no email code
    assert requests.post(f"{API}/auth/signup", headers=RAW, json=body(e, tok, password="secret12")).status_code == 400
    assert requests.post(f"{API}/auth/signup", headers=RAW, json=body(e, tok, phone="12345")).status_code == 400
    m, icai = mob(), f"{random.randrange(10 ** 6):06d}"
    while DB.users.find_one({"icai_no": icai}) or DB.ca_memberships.find_one({"icai_no": icai}):
        icai = f"{random.randrange(10 ** 6):06d}"
    r = requests.post(f"{API}/auth/signup", headers={**RAW, "User-Agent": "Mozilla/5.0 (Windows NT 10.0) Chrome/120.0"}, json=body(e, tok, phone=f"+91 {m}", icai_no=icai))
    assert r.status_code == 200, r.text
    u = r.json()["user"]
    assert "password_hash" not in u and u["mobile"] == m and u["icai_no"] == icai
    assert requests.post(f"{API}/auth/signup", headers=RAW, json=body(e, tok)).status_code == 400
    a = DB.registration_audit.find_one({"user_id": u["id"]})
    assert a["ip"] and a["device"] == "Chrome on Windows" and a["email_verified"] is False and a["mobile"] == m
    ctx.update(email=e, mobile=m, icai=icai, token=r.json()["token"])


def test_duplicate_mobile_and_icai(ctx):
    e = em("dup")
    tok = ""
    r = requests.post(f"{API}/auth/signup", headers=RAW, json=body(e, tok, phone=ctx["mobile"]))
    assert r.status_code == 400 and "mobile" in r.json()["detail"]
    r = requests.post(f"{API}/auth/signup", headers=RAW, json=body(e, tok, icai_no=ctx["icai"]))
    assert r.status_code == 400 and "ICAI" in r.json()["detail"]
    r = requests.post(f"{API}/auth/signup/send-otp", json={"email": em("dup2"), "mobile": ctx["mobile"], "captcha_id": captcha(), "captcha_answer": "AB3CD"})
    assert r.status_code == 400 and "mobile" in r.json()["detail"]


def test_password_change_revokes_old_sessions(ctx):
    old = {"Authorization": f"Bearer {ctx['token']}"}
    assert requests.post(f"{API}/auth/change-password", headers={**old, **RAW}, json={"current_password": "Strong@2026", "new_password": "weak"}).status_code == 400
    r = requests.post(f"{API}/auth/change-password", headers={**old, **RAW}, json={"current_password": "Strong@2026", "new_password": "Newer#2027"})
    assert r.status_code == 200 and r.json()["token"]
    assert requests.get(f"{API}/auth/me", headers=old).status_code == 401
    assert requests.get(f"{API}/auth/me", headers={"Authorization": f"Bearer {r.json()['token']}"}).status_code == 200
    assert requests.post(f"{API}/auth/login", headers=RAW, json={"email": ctx["email"], "password": "Newer#2027"}).status_code == 200


def test_super_manual_membership_duplicate_checks(ctx, sup):
    base = {"firm_name": "TEST_34 Manual", "email": em("man"), "phone": "", "icai_no": ctx["icai"]}
    assert sup.post(f"{API}/super/memberships", json=base).status_code == 400
    assert sup.post(f"{API}/super/memberships", json={**base, "icai_no": "000001", "email": ctx["email"]}).status_code == 400
    r = sup.post(f"{API}/super/memberships", json={**base, "icai_no": "000002", "phone": ctx["mobile"]})
    assert r.status_code == 400 and "mobile" in r.json()["detail"]


@pytest.fixture(scope="module")
def ctx():
    return {}


@pytest.fixture(scope="module")
def sup():
    s = requests.Session()
    s.headers.update({"Authorization": f"Bearer {requests.post(f'{API}/auth/login', json={'email': 'admin@easybooks.in', 'password': 'Admin@123'}).json()['token']}"})
    return s


def test_quick_fixes_icai_format_strict_tries_and_backfill():
    r = requests.post(f"{API}/auth/signup/send-otp", json={"email": em("icf"), "icai_no": "12AB", "captcha_id": captcha(), "captcha_answer": "AB3CD"})
    assert r.status_code == 400 and "6 digits" in r.json()["detail"]
    e = em("strict")
    otp_doc(e)
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(10) as ex:
        codes = list(ex.map(lambda _: requests.post(f"{API}/auth/signup/verify-otp", json={"email": e, "otp": "000000"}).status_code, range(10)))
    assert codes.count(400) == 5 and codes.count(429) == 5
    assert DB.email_otps.find_one({"email": e})["attempts"] == 5
    assert requests.post(f"{API}/auth/signup/verify-otp", json={"email": e, "otp": "123456"}).status_code == 429
    assert DB.migrations_done.find_one({"id": "r34_mobiles"})



def test_round35_direct_signup_rate_limited():
    ip = DB.reg_events.find_one({"kind": "captcha"}, sort=[("ts", -1)])["key"]
    now = datetime.now(timezone.utc)
    DB.reg_events.insert_many([{"kind": "signup_ip", "key": ip, "ts": now} for _ in range(10)])
    try:
        r = requests.post(f"{API}/auth/signup", headers=RAW, json=body(em("rl"), ""))
        assert r.status_code == 429, r.text
    finally:
        DB.reg_events.delete_many({"kind": "signup_ip", "key": ip})
    assert requests.post(f"{API}/auth/signup", headers=RAW, json=body(em("rl2"), "")).status_code == 200
