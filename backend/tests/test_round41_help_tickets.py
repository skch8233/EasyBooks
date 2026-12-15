"""Round 41 (A): help ticket fixes - stale/deactivated token 401, per-user ticket limit vs visitor, reply saved/emailed, reopen clears closed_by."""
import os
import time
import uuid

import jwt
import pytest
import requests
from pymongo import MongoClient

_env = {k: v.strip().strip('"') for k, v in (l.strip().split("=", 1) for l in open("/app/backend/.env") if "=" in l)}
DB = MongoClient(_env["MONGO_URL"])[_env["DB_NAME"]]
API = os.environ["REACT_APP_BACKEND_URL"].rstrip("/") + "/api/"
RETAIL = ("r41ui76ed3e@test.in", "Test@1234")
EMP = ("r37hress935b1c@test.in", "Test@1234")
MADE_TICKETS = []
MADE_USERS = []


def login(email, pw):
    r = requests.post(f"{API}auth/login", json={"email": email, "password": pw})
    assert r.status_code == 200, r.text
    return r.json()["token"]


def sa():
    s = requests.Session()
    s.headers["Authorization"] = "Bearer " + login(_env["ADMIN_EMAIL"], _env["ADMIN_PASSWORD"])
    return s


def track(num):
    t = DB.support_tickets.find_one({"number": num}, {"_id": 0, "id": 1})
    if t:
        MADE_TICKETS.append(t["id"])
    return t


@pytest.fixture(scope="module", autouse=True)
def cleanup():
    yield
    if MADE_TICKETS:
        DB.support_tickets.delete_many({"id": {"$in": MADE_TICKETS}})
    if MADE_USERS:
        DB.users.delete_many({"id": {"$in": MADE_USERS}})


# stale pw_version token -> 401
def test_old_pw_version_token_401():
    tok = login(*EMP)
    p = jwt.decode(tok, _env["JWT_SECRET"], algorithms=["HS256"])
    p["pv"] = p.get("pv", 0) - 1
    bad = jwt.encode(p, _env["JWT_SECRET"], algorithm="HS256")
    r = requests.post(f"{API}help/ticket", headers={"Authorization": f"Bearer {bad}"}, json={"message": "TEST_ old session ticket"})
    assert r.status_code == 401, r.text
    # current token works
    r = requests.post(f"{API}help/ticket", headers={"Authorization": f"Bearer {tok}"}, json={"message": "TEST_ valid session ticket"})
    assert r.status_code == 200, r.text
    track(r.json()["number"])


# deactivated user's old token -> 401
def test_deactivated_user_token_401():
    admin = requests.Session()
    admin.headers["Authorization"] = "Bearer " + login(*RETAIL)
    email = f"test_r41deact{uuid.uuid4().hex[:6]}@test.in"
    r = admin.post(f"{API}users", json={"name": "TEST_ deact", "email": email, "password": "Test@1234", "role": "viewer"})
    if r.status_code != 200:
        pytest.skip(f"cannot create user: {r.text}")
    uid = r.json()["id"]
    MADE_USERS.append(uid)
    tok = login(email, "Test@1234")
    assert admin.put(f"{API}users/{uid}", json={"active": False}).status_code == 200
    r = requests.post(f"{API}help/ticket", headers={"Authorization": f"Bearer {tok}"}, json={"message": "TEST_ deactivated ticket"})
    assert r.status_code == 401, r.text


# logged-in user: 6th ticket in an hour -> 429, visitor same IP counted separately
def test_per_user_limit_visitor_separate():
    tok = login(*RETAIL)
    h = {"Authorization": f"Bearer {tok}"}
    codes = []
    for i in range(7):
        r = requests.post(f"{API}help/ticket", headers=h, json={"message": f"TEST_ limit {i}"})
        codes.append(r.status_code)
        if r.status_code == 200:
            track(r.json()["number"])
    assert 429 in codes, codes
    assert codes.count(200) <= 5
    # 429 message
    r = requests.post(f"{API}help/ticket", headers=h, json={"message": "TEST_ limit again"})
    assert r.status_code == 429 and "Too many" in r.json().get("detail", "")
    # visitor from same IP
    r = requests.post(f"{API}help/ticket", json={"message": "TEST_ visitor after user limit", "phone": "9000000001"})
    assert r.status_code in (200, 429)
    if r.status_code == 200:
        track(r.json()["number"])
    else:
        since_cnt = DB.support_tickets.count_documents({"user_id": "", "message": {"$regex": "^TEST_"}})
        pytest.fail(f"visitor blocked (maybe visitor quota used by other tests: {since_cnt})")


# reply: no email -> saved, reason; fake email -> saved not emailed; reopen clears closed_by
def test_reply_paths():
    s = sa()
    r = requests.post(f"{API}help/ticket", json={"message": "TEST_ phone only reply", "phone": "9000000002"})
    if r.status_code == 429:
        pytest.skip("visitor ip limit hit")
    t = track(r.json()["number"])
    rp = s.post(f"{API}help/admin/tickets/{t['id']}/reply", json={"text": "TEST reply one"})
    assert rp.status_code == 200
    d = rp.json()
    assert d["emailed"] is False and d["reason"] == "No email on this ticket"
    doc = DB.support_tickets.find_one({"id": t["id"]})
    assert doc["replies"][0]["text"] == "TEST reply one" and doc["replies"][0]["emailed"] is False and doc["status"] == "open"
    # reply & close
    rp = s.post(f"{API}help/admin/tickets/{t['id']}/reply", json={"text": "TEST reply two", "close": True})
    doc = DB.support_tickets.find_one({"id": t["id"]})
    assert len(doc["replies"]) == 2 and doc["status"] == "closed" and doc["closed_by"] == _env["ADMIN_EMAIL"]
    assert s.post(f"{API}help/admin/tickets/{t['id']}", json={"status": "open"}).status_code == 200
    doc = DB.support_tickets.find_one({"id": t["id"]})
    assert doc["status"] == "open" and doc["closed_by"] == ""
    # validation / 404 / auth
    assert s.post(f"{API}help/admin/tickets/{t['id']}/reply", json={"text": "x"}).status_code == 422
    assert s.post(f"{API}help/admin/tickets/nope/reply", json={"text": "hello"}).status_code == 404
    assert requests.post(f"{API}help/admin/tickets/{t['id']}/reply", json={"text": "hello"}).status_code in (401, 403)
    user = {"Authorization": "Bearer " + login(*RETAIL)}
    assert requests.post(f"{API}help/admin/tickets/{t['id']}/reply", headers=user, json={"text": "hello"}).status_code in (401, 403)


def test_reply_fake_email_not_emailed():
    s = sa()
    r = requests.post(f"{API}help/ticket", json={"message": "TEST_ fake email reply", "email": "nobody@test.in"})
    if r.status_code == 429:
        pytest.skip("visitor ip limit hit")
    t = track(r.json()["number"])
    rp = s.post(f"{API}help/admin/tickets/{t['id']}/reply", json={"text": "TEST reply to fake"}).json()
    assert rp["ok"] and rp["emailed"] is False and "saved" in rp["reason"]
    doc = DB.support_tickets.find_one({"id": t["id"]})
    assert doc["replies"][0]["emailed"] is False
