"""Round 37 Phase 4 part 1: practice management - tasks, timesheets, client fee billing, fee reminders, DSC alerts, module gate, staff rights."""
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
def firm():
    em = f"r37pm{U}@test.in"
    r = requests.post(f"{API}auth/signup", json={"business_name": f"TEST_PM Firm {U}", "name": "CA Owner", "email": em, "password": "Test@1234", "state": "27-Maharashtra", "industry_type": "services"})
    assert r.status_code == 200, r.text
    C["emails"].append(em); C["bids"].append(r.json()["user"]["business_id"])
    x = login(em)
    cl = []
    for n in ("TEST_Alpha Traders", "TEST_Beta Pvt Ltd"):
        c = x.post(f"{API}ca/clients", json={"industry_type": "wholesale", "business_name": n, "business_type": "company", "state": "27-Maharashtra"})
        assert c.status_code == 200, c.text
        cl.append(c.json()["id"]); C["bids"].append(c.json()["id"])
    st = f"r37pms{U}@test.in"
    assert x.post(f"{API}users", json={"name": "TEST Staff", "email": st, "password": "Test@1234", "role": "viewer"}).status_code == 200
    C["emails"].append(st)
    return {"s": x, "clients": cl, "staff": login(st)}


def test_gate_off_by_default(firm):
    s = firm["s"]
    assert s.get(f"{API}practice/meta").status_code == 403
    assert s.put(f"{API}modules", json={"modules": {"practice": True}}).status_code == 200
    m = s.get(f"{API}practice/meta").json()
    assert {c["name"] for c in m["clients"]} == {"TEST_Alpha Traders", "TEST_Beta Pvt Ltd"} and len(m["staff"]) == 2


def test_tasks_time_billing_reminder(firm):
    s, (a, b), st = firm["s"], firm["clients"], firm["staff"]
    m = s.get(f"{API}practice/meta").json()
    staff_id = next(x["id"] for x in m["staff"] if x["name"] == "TEST Staff")
    assert s.post(f"{API}practice/tasks", json={"client_id": "nope", "title": "x", "assigned_to": staff_id, "due_date": T}).status_code == 400
    t1 = s.post(f"{API}practice/tasks", json={"client_id": a, "title": "GSTR-3B Nov", "kind": "GST return", "assigned_to": staff_id, "due_date": (date.today() - timedelta(days=2)).isoformat(), "fee": 2000}).json()
    t2 = s.post(f"{API}practice/tasks", json={"client_id": a, "title": "TDS Q3", "assigned_to": m["me"], "due_date": T, "fee": 1500}).json()
    assert st.post(f"{API}practice/tasks", json={"client_id": a, "title": "x", "assigned_to": staff_id, "due_date": T}).status_code == 403
    rows = {t["id"]: t for t in s.get(f"{API}practice/tasks").json()}
    assert rows[t1["id"]]["overdue"] is True and rows[t1["id"]]["staff_name"] == "TEST Staff"
    # staff can move own task status only
    body = {k: t1[k] for k in ("client_id", "title", "kind", "period", "assigned_to", "due_date", "priority", "status", "fee", "notes")}
    assert st.put(f"{API}practice/tasks/{t1['id']}", json={**body, "status": "in_progress"}).status_code == 200
    assert st.put(f"{API}practice/tasks/{t1['id']}", json={**body, "fee": 1}).status_code == 403
    assert st.post(f"{API}practice/time", json={"date": T, "task_id": t1["id"], "hours": 2.5}).status_code == 200
    assert st.post(f"{API}practice/time", json={"date": T, "task_id": t1["id"], "hours": 22}).status_code == 400
    assert s.post(f"{API}practice/time", json={"date": T, "client_id": b, "hours": 1}).status_code == 200
    tm = s.get(f"{API}practice/time", params={"from_date": T, "to_date": T}).json()
    assert tm["total"] == 3.5 and {x["name"] for x in tm["by_client"]} == {"TEST_Alpha Traders", "TEST_Beta Pvt Ltd"}
    for t in (t1, t2):
        b2 = {k: t[k] for k in body}
        assert s.put(f"{API}practice/tasks/{t['id']}", json={**b2, "status": "done"}).status_code == 200
    u = s.get(f"{API}practice/unbilled").json()
    assert u[0]["client_id"] == a and u[0]["amount"] == 3500
    r = s.post(f"{API}practice/bills", json={"client_id": a, "date": T, "task_ids": [t1["id"], t2["id"]]})
    assert r.status_code == 200, r.text
    assert r.json()["total"] == 4130
    assert s.post(f"{API}practice/bills", json={"client_id": a, "date": T, "task_ids": [t1["id"]]}).status_code == 400
    assert s.get(f"{API}practice/unbilled").json() == []
    fees = s.get(f"{API}practice/fees").json()
    assert fees[0]["due"] == 4130
    rm = s.post(f"{API}practice/fees/{a}/remind").json()
    assert "4,130.00" in rm["message"] and rm["whatsapp_url"].startswith("https://wa.me/")
    assert s.get(f"{API}practice/fees").json()[0]["last_reminder"]


def test_dsc_alerts(firm):
    s, (a, b) = firm["s"], firm["clients"]
    for days in (-3, 10, 200):
        assert s.post(f"{API}practice/dsc", json={"client_id": a, "holder_name": f"H{days}", "pan": "abcde1234f", "valid_to": (date.today() + timedelta(days=days)).isoformat()}).status_code == 200
    st = {d["holder_name"]: d["status"] for d in s.get(f"{API}practice/dsc").json()}
    assert st == {"H-3": "expired", "H10": "expiring", "H200": "ok"}
    sm = s.get(f"{API}practice/summary").json()
    assert sm["dsc_expired"] == 1 and sm["dsc_expiring"] == 1 and sm["fees_due"] == 4130 and sm["open_tasks"] == 0


def test_locks_deletes_and_viewer_time(firm):
    s, (a, b), st = firm["s"], firm["clients"], firm["staff"]
    m = s.get(f"{API}practice/meta").json()
    assert m["is_admin"] is True
    billed = next(t for t in s.get(f"{API}practice/tasks").json() if t["billed"])
    body = {k: billed[k] for k in ("client_id", "title", "kind", "period", "assigned_to", "due_date", "priority", "status", "fee", "notes")}
    assert s.put(f"{API}practice/tasks/{billed['id']}", json={**body, "fee": 1}).status_code == 400
    assert s.put(f"{API}practice/tasks/{billed['id']}", json={**body, "client_id": b}).status_code == 400
    assert s.put(f"{API}practice/tasks/{billed['id']}", json={**body, "notes": "ok"}).status_code == 200
    assert s.delete(f"{API}practice/tasks/{billed['id']}").status_code == 400
    r = s.post(f"{API}practice/time", json={"date": T, "client_id": b, "hours": 30})
    assert r.status_code == 400 and "between 0 and 24" in r.text
    staff_id = next(x["id"] for x in m["staff"] if x["name"] == "TEST Staff")
    mine = s.post(f"{API}practice/tasks", json={"client_id": b, "title": "Mine", "assigned_to": staff_id, "due_date": T}).json()
    other = s.post(f"{API}practice/tasks", json={"client_id": b, "title": "Other", "assigned_to": m["me"], "due_date": T}).json()
    assert st.post(f"{API}practice/time", json={"date": T, "client_id": b, "hours": 1}).status_code == 403
    assert st.post(f"{API}practice/time", json={"date": T, "task_id": other["id"], "hours": 1}).status_code == 403
    te = st.post(f"{API}practice/time", json={"date": T, "task_id": mine["id"], "hours": 0.5}).json()
    assert st.delete(f"{API}practice/time/{te['id']}").status_code == 403
    assert s.delete(f"{API}practice/time/{te['id']}").status_code == 200
    assert s.delete(f"{API}practice/tasks/{other['id']}").status_code == 200
    d = s.get(f"{API}practice/dsc").json()[0]
    assert s.delete(f"{API}practice/dsc/{d['id']}").status_code == 200
    assert DB.audit_logs.count_documents({"entity_id": {"$in": [te["id"], other["id"], d["id"]]}, "action": "delete"}) == 3


def test_time_kept_on_deleted_task_and_billed_time_protected(firm):
    s, (a, b) = firm["s"], firm["clients"]
    m = s.get(f"{API}practice/meta").json()
    t = s.post(f"{API}practice/tasks", json={"client_id": b, "title": "Temp work", "assigned_to": m["me"], "due_date": T}).json()
    s.post(f"{API}practice/time", json={"date": T, "task_id": t["id"], "hours": 1})
    assert s.delete(f"{API}practice/tasks/{t['id']}").status_code == 200
    rows = s.get(f"{API}practice/time", params={"from_date": T, "to_date": T}).json()["rows"]
    assert any(r["task_title"] == "Temp work (deleted task)" for r in rows)
    billed = next(t for t in s.get(f"{API}practice/tasks").json() if t["billed"])
    te = next(r for r in rows if r.get("task_id") == billed["id"])
    r = s.delete(f"{API}practice/time/{te['id']}")
    assert r.status_code == 400 and "billed task" in r.text
