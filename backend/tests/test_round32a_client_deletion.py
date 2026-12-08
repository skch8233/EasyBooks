"""Round 32 Phase A: CA client deletion requests with Super Admin approval (archive / delete with retention copy / reject / restore)."""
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
    assert s.post(f"{API}/super/deletion-requests/{req['id']}/approve", json={}).status_code in (401, 403)
    lst = sup.get(f"{API}/super/deletion-requests", params={"status": "pending"}).json()
    assert any(x["id"] == req["id"] for x in lst["requests"]) and lst["counts"]["pending"] >= 1
    a = sup.post(f"{API}/super/deletion-requests/{req['id']}/approve", json={"note": "OK"})
    assert a.status_code == 200, a.text
    d = a.json()
    assert d["status"] == "approved" and d["decision"]["action_taken"] == "archive" and d["decision"]["email"] == "admin@easybooks.in"
    assert ca["a"] not in ids(s)
    assert s.post(f"{API}/ca/switch", json={"business_id": ca["a"]}).status_code == 403
    assert DB.vouchers.count_documents({"business_id": ca["a"]}) >= 0 and DB.ledgers.count_documents({"business_id": ca["a"]}) > 0
    assert sup.post(f"{API}/super/deletion-requests/{req['id']}/approve", json={}).status_code == 400
    rs = sup.post(f"{API}/super/deletion-requests/{req['id']}/restore")
    assert rs.status_code == 200 and rs.json()["memberships"] == 1
    assert ca["a"] in ids(s)
    assert DB.audit_logs.count_documents({"entity_id": ca["a"], "action": {"$in": ["deletion_requested", "deletion_approved_archive", "archive_restored"]}}) == 3


def test_delete_keeps_retention_copy(ca, sup):
    s = ca["s"]
    bid = ca["d"]
    n_led = DB.ledgers.count_documents({"business_id": bid})
    req = s.post(f"{API}/ca/clients/{bid}/deletion-request", json={**REQ, "action": "delete"}).json()
    d = sup.post(f"{API}/super/deletion-requests/{req['id']}/approve", json={"note": "Retention copy kept"}).json()
    assert d["status"] == "approved" and d["decision"]["action_taken"] == "delete" and d["decision"]["records"] > 0
    assert DB.ledgers.count_documents({"business_id": bid}) == 0 and not DB.businesses.find_one({"id": bid})
    assert DB.archive_records.count_documents({"client_id": bid, "collection": "ledgers"}) == n_led
    assert DB.archive_records.find_one({"client_id": bid, "collection": "businesses"})
    assert DB.audit_logs.count_documents({"entity_id": bid}) > 0
    assert bid not in ids(s)


def test_reject_and_withdraw(ca, sup):
    s = ca["s"]
    req = s.post(f"{API}/ca/clients/{ca['r']}/deletion-request", json=REQ).json()
    assert sup.post(f"{API}/super/deletion-requests/{req['id']}/reject", json={"note": ""}).status_code == 400
    j = sup.post(f"{API}/super/deletion-requests/{req['id']}/reject", json={"note": "Pending GST notices"}).json()
    assert j["status"] == "rejected" and j["decision"]["note"] == "Pending GST notices"
    assert ca["r"] in ids(s)
    r2 = s.post(f"{API}/ca/clients/{ca['r']}/deletion-request", json=REQ).json()
    w = s.post(f"{API}/ca/deletion-requests/{r2['id']}/withdraw")
    assert w.status_code == 200 and w.json()["status"] == "withdrawn"
    assert s.post(f"{API}/ca/deletion-requests/{r2['id']}/withdraw").status_code == 400
