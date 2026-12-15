"""Round 37 Phase 4 (A) practice follow-ups: billed task lock, admin-only deletes with audit, DSC edit with valid_from, 24h message, viewer time on own tasks."""
import os
import uuid
from datetime import date, timedelta

import pytest
import requests
from pymongo import MongoClient

_env = {k: v.strip().strip('"') for k, v in (l.strip().split("=", 1) for l in open("/app/backend/.env") if "=" in l)}
DB = MongoClient(_env["MONGO_URL"])[_env["DB_NAME"]]
API = os.environ["REACT_APP_BACKEND_URL"].rstrip("/") + "/api/"
U = uuid.uuid4().hex[:6]
C = {"emails": [], "bids": []}
T = date.today().isoformat()
Y = (date.today() - timedelta(days=1)).isoformat()
TASK_KEYS = ("client_id", "title", "kind", "period", "assigned_to", "due_date", "priority", "status", "fee", "notes")


@pytest.fixture(scope="module", autouse=True)
def cleanup():
    yield
    for c in DB.list_collection_names():
        DB[c].delete_many({"business_id": {"$in": C["bids"]}})
    DB.businesses.delete_many({"id": {"$in": C["bids"]}})
    DB.users.delete_many({"email": {"$in": C["emails"]}})
    DB.memberships.delete_many({"business_id": {"$in": C["bids"]}})


def login(em):
    x = requests.Session()
    x.headers.update({"Authorization": f"Bearer {requests.post(f'{API}auth/login', json={'email': em, 'password': 'Test@1234'}).json()['token']}"})
    return x


@pytest.fixture(scope="module")
def ctx():
    em = f"r37p4f{U}@test.in"
    r = requests.post(f"{API}auth/signup", json={"business_name": f"TEST_P4 Firm {U}", "name": "CA", "email": em, "password": "Test@1234", "state": "27-Maharashtra", "industry_type": "services"})
    assert r.status_code == 200, r.text
    C["emails"].append(em); C["bids"].append(r.json()["user"]["business_id"])
    s = login(em)
    cl = []
    for n in ("TEST_Al", "TEST_Be"):
        c = s.post(f"{API}ca/clients", json={"industry_type": "wholesale", "business_name": f"{n}{U}", "business_type": "company", "state": "27-Maharashtra"})
        assert c.status_code == 200, c.text
        cl.append(c.json()["id"]); C["bids"].append(c.json()["id"])
    assert s.put(f"{API}modules", json={"modules": {"practice": True}}).status_code == 200
    out = {"s": s, "cl": cl}
    for role in ("viewer",):
        e = f"r37p4{role[:3]}{U}@test.in"
        r = s.post(f"{API}users", json={"name": f"TEST {role}", "email": e, "password": "Test@1234", "role": role})
        assert r.status_code == 200, r.text
        C["emails"].append(e)
        out[role] = login(e); out[role + "_id"] = r.json()["id"]
    out["me"] = s.get(f"{API}practice/meta").json()["me"]
    return out


def test_billed_task_lock_and_delete(ctx):
    s, (a, b) = ctx["s"], ctx["cl"]
    t = s.post(f"{API}practice/tasks", json={"client_id": a, "title": "TEST_billed", "assigned_to": ctx["me"], "due_date": T, "fee": 1000, "status": "done"}).json()
    r = s.post(f"{API}practice/bills", json={"client_id": a, "date": T, "task_ids": [t["id"]]})
    assert r.status_code == 200, r.text
    body = {k: t[k] for k in TASK_KEYS}
    assert s.put(f"{API}practice/tasks/{t['id']}", json={**body, "fee": 2000}).status_code == 400
    assert s.put(f"{API}practice/tasks/{t['id']}", json={**body, "client_id": b}).status_code == 400
    assert s.put(f"{API}practice/tasks/{t['id']}", json={**body, "notes": "ok"}).status_code == 200
    r = s.delete(f"{API}practice/tasks/{t['id']}")
    assert r.status_code == 400 and "billed" in r.text


def test_admin_only_delete_with_audit(ctx):
    s, (a, b) = ctx["s"], ctx["cl"]
    t = s.post(f"{API}practice/tasks", json={"client_id": a, "title": "TEST_del", "assigned_to": ctx["me"], "due_date": T}).json()
    te = s.post(f"{API}practice/time", json={"date": Y, "client_id": a, "hours": 2}).json()
    ds = s.post(f"{API}practice/dsc", json={"client_id": a, "holder_name": "TEST H", "valid_to": "2030-01-01"}).json()
    for role in ("accountant", "viewer"):
        assert s.put(f"{API}users/{ctx['viewer_id']}", json={"role": role}).status_code == 200
        who = login(f"r37p4vie{U}@test.in")
        assert who.delete(f"{API}practice/tasks/{t['id']}").status_code == 403
        assert who.delete(f"{API}practice/time/{te['id']}").status_code == 403
        assert who.delete(f"{API}practice/dsc/{ds['id']}").status_code == 403
    for p, i in (("tasks", t["id"]), ("time", te["id"]), ("dsc", ds["id"])):
        assert s.delete(f"{API}practice/{p}/{i}").status_code == 200
        assert s.delete(f"{API}practice/{p}/{i}").status_code == 404
        assert DB.audit_logs.find_one({"entity_id": i, "action": "delete"}), p
    assert all(x["id"] != t["id"] for x in s.get(f"{API}practice/tasks").json())


def test_dsc_edit_valid_from(ctx):
    s, (a, b) = ctx["s"], ctx["cl"]
    ds = s.post(f"{API}practice/dsc", json={"client_id": a, "holder_name": "TEST E", "valid_to": "2030-01-01"}).json()
    r = s.put(f"{API}practice/dsc/{ds['id']}", json={"client_id": a, "holder_name": "TEST E2", "valid_from": "2028-01-01", "valid_to": "2030-01-01"})
    assert r.status_code == 200
    got = next(x for x in s.get(f"{API}practice/dsc").json() if x["id"] == ds["id"])
    assert got["holder_name"] == "TEST E2" and got["valid_from"] == "2028-01-01"
    assert s.put(f"{API}practice/dsc/{ds['id']}", json={"client_id": a, "holder_name": "x", "valid_from": "2031-01-01", "valid_to": "2030-01-01"}).status_code == 400


def test_hours_message(ctx):
    r = ctx["s"].post(f"{API}practice/time", json={"date": Y, "client_id": ctx["cl"][0], "hours": 30})
    assert r.status_code == 400 and "Hours must be between 0 and 24" in r.json()["detail"]


def test_viewer_time_own_task_only(ctx):
    s, (a, b) = ctx["s"], ctx["cl"]
    v = login(f"r37p4vie{U}@test.in")
    mine = s.post(f"{API}practice/tasks", json={"client_id": a, "title": "TEST_v", "assigned_to": ctx["viewer_id"], "due_date": T}).json()
    other = s.post(f"{API}practice/tasks", json={"client_id": a, "title": "TEST_o", "assigned_to": ctx["me"], "due_date": T}).json()
    assert v.post(f"{API}practice/time", json={"date": Y, "task_id": other["id"], "hours": 1}).status_code == 403
    assert v.post(f"{API}practice/time", json={"date": Y, "client_id": a, "hours": 1}).status_code == 403
    r = v.post(f"{API}practice/time", json={"date": Y, "task_id": mine["id"], "hours": 1})
    assert r.status_code == 200, r.text
