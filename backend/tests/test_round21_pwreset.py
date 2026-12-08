import hashlib
import os
import secrets
import time
from datetime import datetime, timezone, timedelta

import requests
from pymongo import MongoClient

API = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/") or open("/app/frontend/.env").read().split("REACT_APP_BACKEND_URL=")[1].split()[0]
A = f"{API}/api"
_env = dict(l.strip().split("=", 1) for l in open("/app/backend/.env") if "=" in l)
DB = MongoClient(_env["MONGO_URL"].strip('"'))[_env["DB_NAME"].strip('"')]


def _user():
    em = f"r21pw{int(time.time() * 1000)}@test.in"
    r = requests.post(f"{A}/auth/signup", json={"business_name": "R21 PW", "name": "Pw", "email": em, "password": "Old@1234", "industry_type": "services"})
    assert r.status_code == 200
    return em, DB.users.find_one({"email": em})["id"]


def _token(uid, minutes=60):
    t = secrets.token_urlsafe(32)
    now = datetime.now(timezone.utc)
    DB.password_reset_tokens.insert_one({"token_hash": hashlib.sha256(t.encode()).hexdigest(), "user_id": uid, "used": False,
                                         "created_at": now, "expires_at": now + timedelta(minutes=minutes)})
    return t


def _cleanup(em):
    u = DB.users.find_one({"email": em})
    DB.password_reset_tokens.delete_many({"user_id": u["id"]})
    DB.users.delete_one({"id": u["id"]})
    DB.businesses.delete_one({"id": u["business_id"]})


def test_forgot_same_reply_for_known_and_unknown():
    em, _ = _user()
    try:
        a = requests.post(f"{A}/auth/forgot-password", json={"email": em})
        b = requests.post(f"{A}/auth/forgot-password", json={"email": "nobody-r21@test.in"})
        assert a.status_code == b.status_code == 200 and a.json() == b.json()
        assert not DB.password_reset_tokens.find_one({"token": {"$exists": True}})
    finally:
        _cleanup(em)


def test_reset_once_then_login():
    em, uid = _user()
    try:
        t = _token(uid)
        assert requests.post(f"{A}/auth/reset-password", headers={"X-Raw": "1"}, json={"token": t, "new_password": "12"}).status_code == 400
        assert requests.post(f"{A}/auth/reset-password", json={"token": t, "new_password": "New@1234"}).status_code == 200
        assert requests.post(f"{A}/auth/reset-password", json={"token": t, "new_password": "New@5678"}).status_code == 400
        assert requests.post(f"{A}/auth/login", json={"email": em, "password": "Old@1234"}).status_code == 401
        assert requests.post(f"{A}/auth/login", json={"email": em, "password": "New@1234"}).status_code == 200
    finally:
        _cleanup(em)


def test_expired_and_bad_token():
    em, uid = _user()
    try:
        assert requests.post(f"{A}/auth/reset-password", json={"token": _token(uid, -1), "new_password": "New@1234"}).status_code == 400
        assert requests.post(f"{A}/auth/reset-password", json={"token": "x" * 40, "new_password": "New@1234"}).status_code == 400
    finally:
        _cleanup(em)


def test_rate_limit_three_per_hour():
    em, uid = _user()
    try:
        for _ in range(5):
            requests.post(f"{A}/auth/forgot-password", json={"email": em})
        assert DB.password_reset_tokens.count_documents({"user_id": uid}) <= 3
    finally:
        _cleanup(em)
