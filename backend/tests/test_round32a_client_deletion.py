"""Round 32A + Round 33: client deletion requests approved by the CA firm's own Admin with their login password; Super Admin read-only."""
import os
import uuid

import pytest
import requests
from pymongo import MongoClient

_env = dict(l.strip().split("=", 1) for l in open("/app/backend/.env") if "=" in l)
DB = MongoClient(_env["MONGO_URL"].strip('"'))[_env["DB_NAME"].strip('"')]
API = os.environ["REACT_APP_BACKEND_URL"].rstrip("/") + "/api"
U = uuid.uuid4().hex[:6]
CREATED = {"bids": [], "emails": []}


@pytest.fixture(scope="module", autouse=True)
def cleanup():
    yield
    for col in DB.list_collection_names():
        DB[col].delete_many({"business_id": {"$in": CREATED["bids"]}})
    DB.archive_records.delete_many({"client_id": {"$in": CREATED["bids"]}})
    DB.deleted_clients.delete_many({"client_id": {"$in": CREATED["bids"]}})
    DB.client_deletion_requests.delete_many({"client_id": {"$in": CREATED["bids"]}})
    DB.businesses.delete_many({"id": {"$in": CREATED["bids"]}})
    DB.users.delete_many({"email": {"$in": CREATED["emails"]}})


def signup(tag):
    em = f"t32{tag}{U}@test.in"
    r = requests.post(f"{API}/auth/signup", json={"business_name": f"TEST_32 {tag}", "name": f"CA {tag}", "email": em, "password": "Test@1234",
                                                  "state": "27-Maharashtra", "industry_type": "services"}).json()
    CREATED["bids"].append(r["user"]["business_id"]); CREATED["emails"].append(em)
    s = requests.Session()
    s.headers.update({"Authorization": f"Bearer {r['token']}"})
    return s, r["user"]


def client(s, name):
    c = s.post(f"{API}/ca/clients", json={"business_name": f"TEST_32 {name} {U}", "state": "Maharashtra"}).json()
    CREATED["bids"].append(c["id"])
    return c["id"]


@pytest.fixture(scope="module")
def sup():
    r = requests.post(f"{API}/auth/login", json={"email": "admin@easybooks.in", "password": "Admin@123"})
    assert r.status_code == 200, r.text
    s = requests.Session()
    s.headers.update({"Authorization": f"Bearer {r.json()['token']}"})
    return s


@pytest.fixture(scope="module")
def ca():
    s, u = signup("ca")
    return {"s": s, "u": u, "a": client(s, "Arch"), "d": client(s, "Del"), "r": client(s, "Rej")}


PW = {"password": "Test@1234"}
REQ = {"reason": "Client closed the business in March", "action": "archive", "ca_membership_no": "123456"}


def ids(s):
    return {b["id"] for b in s.get(f"{API}/ca/businesses").json()}


def test_request_validation(ca):
    s = ca["s"]
    assert s.post(f"{API}/ca/clients/{ca['a']}/deletion-request", json={**REQ, "reason": "short"}).status_code == 422
    assert s.post(f"{API}/ca/clients/{ca['u']['business_id']}/deletion-request", json=REQ).status_code == 400
    other, _ = signup("other")
    assert other.post(f"{API}/ca/clients/{ca['a']}/deletion-request", json=REQ).status_code == 403


def test_archive_flow(ca, sup):
    s = ca["s"]
    r = s.post(f"{API}/ca/clients/{ca['a']}/deletion-request", json=REQ)
    assert r.status_code == 200, r.text
    req = r.json()
    assert req["status"] == "pending" and req["ca_membership_no"] == "123456" and req["client_id"] == ca["a"] and req["number"].startswith("DEL/")
    assert s.post(f"{API}/ca/clients/{ca['a']}/deletion-request", json=REQ).status_code == 400
    assert ca["a"] in ids(s)
    assert s.post(f"{API}/ca/switch", json={"business_id": ca["a"]}).status_code == 200
    mine = s.get(f"{API}/ca/deletion-requests").json()
    assert mine["ca_membership_no"] == "123456" and mine["requests"][0]["id"] == req["id"]
    assert mine["can_decide"] is True
    lst = sup.get(f"{API}/super/deletion-requests", params={"status": "pending"}).json()
    assert any(x["id"] == req["id"] for x in lst["requests"]) and lst["counts"]["pending"] >= 1
    assert sup.post(f"{API}/super/deletion-requests/{req['id']}/approve", json={"note": "OK"}).status_code in (404, 405)
    assert sup.post(f"{API}/ca/deletion-requests/{req['id']}/approve", json={"password": "Admin@123"}).status_code == 404
    assert s.post(f"{API}/ca/deletion-requests/{req['id']}/approve", json={}).status_code == 422
    bad = s.post(f"{API}/ca/deletion-requests/{req['id']}/approve", json={"password": "Wrong@999"})
    assert bad.status_code == 400 and "Wrong password" in bad.json()["detail"]
    assert DB.client_deletion_requests.find_one({"id": req["id"]})["status"] == "pending" and ca["a"] in ids(s)
    a = s.post(f"{API}/ca/deletion-requests/{req['id']}/approve", json={**PW, "note": "OK"})
    assert a.status_code == 200, a.text
    d = a.json()
    assert d["status"] == "approved" and d["decision"]["action_taken"] == "archive" and d["decision"]["email"] == ca["u"]["email"] and d["decision"]["password_confirmed"]
    assert ca["a"] not in ids(s)
    assert s.post(f"{API}/ca/switch", json={"business_id": ca["a"]}).status_code == 403
    assert DB.vouchers.count_documents({"business_id": ca["a"]}) >= 0 and DB.ledgers.count_documents({"business_id": ca["a"]}) > 0
    assert s.post(f"{API}/ca/deletion-requests/{req['id']}/approve", json=PW).status_code == 400
    assert s.post(f"{API}/ca/deletion-requests/{req['id']}/restore", json={"password": "nope"}).status_code == 400
    rs = s.post(f"{API}/ca/deletion-requests/{req['id']}/restore", json=PW)
    assert rs.status_code == 200 and rs.json()["memberships"] == 1
    assert ca["a"] in ids(s)
    assert DB.audit_logs.count_documents({"entity_id": ca["a"], "action": {"$in": ["deletion_requested", "deletion_approved_archive", "archive_restored"]}}) == 3
    assert DB.audit_logs.count_documents({"entity_id": ca["a"], "action": "deletion_password_failed"}) == 2


def test_delete_keeps_retention_copy(ca, sup):
    s = ca["s"]
    bid = ca["d"]
    n_led = DB.ledgers.count_documents({"business_id": bid})
    req = s.post(f"{API}/ca/clients/{bid}/deletion-request", json={**REQ, "action": "delete"}).json()
    d = s.post(f"{API}/ca/deletion-requests/{req['id']}/approve", json={**PW, "note": "Retention copy kept"}).json()
    assert d["status"] == "approved" and d["decision"]["action_taken"] == "delete" and d["decision"]["records"] > 0
    assert DB.ledgers.count_documents({"business_id": bid}) == 0 and not DB.businesses.find_one({"id": bid})
    assert DB.archive_records.count_documents({"client_id": bid, "collection": "ledgers"}) == n_led
    assert DB.archive_records.find_one({"client_id": bid, "collection": "businesses"})
    assert DB.audit_logs.count_documents({"entity_id": bid}) > 0
    assert bid not in ids(s)


def test_reject_and_withdraw(ca, sup):
    s = ca["s"]
    req = s.post(f"{API}/ca/clients/{ca['r']}/deletion-request", json=REQ).json()
    assert s.post(f"{API}/ca/deletion-requests/{req['id']}/reject", json={**PW, "note": ""}).status_code == 400
    assert s.post(f"{API}/ca/deletion-requests/{req['id']}/reject", json={"password": "x", "note": "Pending GST notices"}).status_code == 400
    j = s.post(f"{API}/ca/deletion-requests/{req['id']}/reject", json={**PW, "note": "Pending GST notices"}).json()
    assert j["status"] == "rejected" and j["decision"]["note"] == "Pending GST notices"
    assert ca["r"] in ids(s)
    r2 = s.post(f"{API}/ca/clients/{ca['r']}/deletion-request", json=REQ).json()
    w = s.post(f"{API}/ca/deletion-requests/{r2['id']}/withdraw")
    assert w.status_code == 200 and w.json()["status"] == "withdrawn"
    assert s.post(f"{API}/ca/deletion-requests/{r2['id']}/withdraw").status_code == 400


def test_staff_requests_admin_decides(ca):
    s, u = ca["s"], ca["u"]
    em = f"t32staff{U}@test.in"
    CREATED["emails"].append(em)
    assert s.post(f"{API}/users", json={"name": "Staff", "email": em, "password": "Staff@1234", "role": "accountant"}).status_code in (200, 201)
    st = requests.Session()
    st.headers.update({"Authorization": f"Bearer {requests.post(f'{API}/auth/login', json={'email': em, 'password': 'Staff@1234'}).json()['token']}"})
    bid = st.post(f"{API}/ca/clients", json={"business_name": f"TEST_32 Staff {U}", "state": "Maharashtra"}).json()["id"]
    CREATED["bids"].append(bid)
    req = st.post(f"{API}/ca/clients/{bid}/deletion-request", json=REQ)
    assert req.status_code == 200, req.text
    rid = req.json()["id"]
    assert st.get(f"{API}/ca/deletion-requests").json()["can_decide"] is False
    r = st.post(f"{API}/ca/deletion-requests/{rid}/approve", json={"password": "Staff@1234"})
    assert r.status_code == 403
    other, _ = signup("other2")
    assert other.post(f"{API}/ca/deletion-requests/{rid}/approve", json=PW).status_code == 404
    a = s.post(f"{API}/ca/deletion-requests/{rid}/approve", json=PW)
    assert a.status_code == 200 and a.json()["decision"]["email"] == u["email"] and a.json()["requested_by"]["email"] == em


def test_wrong_password_lockout(ca):
    s = ca["s"]
    em = f"t32lock{U}@test.in"
    r = requests.post(f"{API}/auth/signup", json={"business_name": "TEST_32 lock", "name": "CA lock", "email": em, "password": "Test@1234",
                                                  "state": "27-Maharashtra", "industry_type": "services"}).json()
    CREATED["bids"].append(r["user"]["business_id"]); CREATED["emails"].append(em)
    ls = requests.Session()
    ls.headers.update({"Authorization": f"Bearer {r['token']}"})
    bid = client(ls, "Lock")
    rid = ls.post(f"{API}/ca/clients/{bid}/deletion-request", json=REQ).json()["id"]
    for _ in range(5):
        assert ls.post(f"{API}/ca/deletion-requests/{rid}/approve", json={"password": "bad"}).status_code == 400
    assert ls.post(f"{API}/ca/deletion-requests/{rid}/approve", json=PW).status_code == 429
