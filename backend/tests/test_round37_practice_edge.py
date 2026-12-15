"""Round 37 Phase 4 part 1: practice management edge probes - gate, roles, cross-firm, time/DSC validation, switched-into-client, double billing."""
import os
import uuid
from concurrent.futures import ThreadPoolExecutor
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


def mk_firm(tag, clients=("TEST_Alpha",)):
    em = f"r37pe{tag}{U}@test.in"
    r = requests.post(f"{API}auth/signup", json={"business_name": f"TEST_PE Firm {tag}{U}", "name": f"CA {tag}", "email": em, "password": "Test@1234", "state": "27-Maharashtra", "industry_type": "services"})
    assert r.status_code == 200, r.text
    C["emails"].append(em); C["bids"].append(r.json()["user"]["business_id"])
    x = login(em)
    cl = []
    for n in clients:
        c = x.post(f"{API}ca/clients", json={"industry_type": "wholesale", "business_name": f"{n}{tag}", "business_type": "company", "state": "27-Maharashtra"})
        assert c.status_code == 200, c.text
        cl.append(c.json()["id"]); C["bids"].append(c.json()["id"])
    return x, cl, em


@pytest.fixture(scope="module")
def ctx():
    s, cl, em = mk_firm("A", ("TEST_Alpha", "TEST_Beta"))
    s2, cl2, _ = mk_firm("B", ("TEST_Gamma",))
    e = f"r37pevie{U}@test.in"
    r = s.post(f"{API}users", json={"name": "TEST viewer", "email": e, "password": "Test@1234", "role": "viewer"})
    assert r.status_code == 200, r.text
    C["emails"].append(e)
    return {"s": s, "cl": cl, "em": em, "s2": s2, "cl2": cl2, "viewer": login(e), "vuid": r.json()["id"], "vemail": e}


def as_accountant(ctx):
    assert ctx["s"].put(f"{API}users/{ctx['vuid']}", json={"role": "accountant"}).status_code == 200
    return login(ctx["vemail"])


def as_viewer(ctx):
    assert ctx["s"].put(f"{API}users/{ctx['vuid']}", json={"role": "viewer"}).status_code == 200


def test_gate_off_all_endpoints(ctx):
    s = ctx["s"]
    for p in ("meta", "tasks", "summary", "dsc", "fees", "unbilled", f"time?from_date={T}&to_date={T}"):
        assert s.get(f"{API}practice/{p}").status_code == 403, p
    assert s.post(f"{API}practice/tasks", json={}).status_code == 403
    assert s.put(f"{API}modules", json={"modules": {"practice": True}}).status_code == 200
    assert ctx["s2"].put(f"{API}modules", json={"modules": {"practice": True}}).status_code == 200
    assert s.get(f"{API}practice/meta").status_code == 200


def test_viewer_cannot_write(ctx):
    s, v, (a, b) = ctx["s"], ctx["viewer"], ctx["cl"]
    m = s.get(f"{API}practice/meta").json()
    assert v.get(f"{API}practice/meta").json()["can_write"] is False
    assert v.post(f"{API}practice/tasks", json={"client_id": a, "title": "x", "assigned_to": m["me"], "due_date": T}).status_code == 403
    assert v.post(f"{API}practice/bills", json={"client_id": a, "date": T, "lines": [{"description": "x", "amount": 10}]}).status_code == 403
    assert v.post(f"{API}practice/dsc", json={"client_id": a, "holder_name": "x", "valid_to": T}).status_code == 403
    assert v.post(f"{API}practice/fees/{a}/remind").status_code == 403


def test_staff_cannot_edit_others_tasks(ctx):
    s, v, (a, b) = ctx["s"], ctx["viewer"], ctx["cl"]
    m = s.get(f"{API}practice/meta").json()
    vid = next(x["id"] for x in m["staff"] if x["name"] == "TEST viewer")
    t = s.post(f"{API}practice/tasks", json={"client_id": a, "title": "TEST_owner task", "assigned_to": m["me"], "due_date": T}).json()
    body = {k: t[k] for k in TASK_KEYS}
    assert v.put(f"{API}practice/tasks/{t['id']}", json={**body, "status": "done"}).status_code == 403
    # viewer reassigning task to self also refused
    assert v.put(f"{API}practice/tasks/{t['id']}", json={**body, "assigned_to": vid}).status_code == 403
    # accountant allowed to allot
    acc = as_accountant(ctx)
    assert acc.post(f"{API}practice/tasks", json={"client_id": b, "title": "TEST_acc", "assigned_to": vid, "due_date": T, "fee": 100}).status_code == 200
    # 404 for unknown
    assert s.put(f"{API}practice/tasks/nope", json=body).status_code == 404


def test_cross_firm_refused(ctx):
    s, s2, (a, b), (g,) = ctx["s"], ctx["s2"], ctx["cl"], ctx["cl2"]
    assert s.post(f"{API}practice/bills", json={"client_id": g, "date": T, "lines": [{"description": "x", "amount": 10}]}).status_code == 400
    assert s2.post(f"{API}practice/bills", json={"client_id": a, "date": T, "lines": [{"description": "x", "amount": 10}]}).status_code == 400
    m = s.get(f"{API}practice/meta").json()
    assert s.post(f"{API}practice/tasks", json={"client_id": g, "title": "x", "assigned_to": m["me"], "due_date": T}).status_code == 400
    assert s.post(f"{API}practice/dsc", json={"client_id": g, "holder_name": "x", "valid_to": T}).status_code == 400
    assert s.post(f"{API}practice/time", json={"date": T, "client_id": g, "hours": 1}).status_code == 400
    # task of firm A billed under firm A's other client refused
    t = s.post(f"{API}practice/tasks", json={"client_id": a, "title": "TEST_x", "assigned_to": m["me"], "due_date": T, "fee": 10, "status": "done"}).json()
    assert s.post(f"{API}practice/bills", json={"client_id": b, "date": T, "task_ids": [t["id"]]}).status_code == 400
    # firm B cannot see firm A tasks
    assert all(x["id"] != t["id"] for x in s2.get(f"{API}practice/tasks").json())


def test_time_validation(ctx):
    s, (a, b) = ctx["s"], ctx["cl"]
    d = (date.today() - timedelta(days=5)).isoformat()
    assert s.post(f"{API}practice/time", json={"date": (date.today() + timedelta(days=1)).isoformat(), "client_id": a, "hours": 1}).status_code == 400
    assert s.post(f"{API}practice/time", json={"date": d, "client_id": a, "hours": 25}).status_code == 400
    assert s.post(f"{API}practice/time", json={"date": d, "client_id": a, "hours": 0}).status_code == 422
    assert s.post(f"{API}practice/time", json={"date": d, "client_id": a, "hours": 20}).status_code == 200
    r = s.post(f"{API}practice/time", json={"date": d, "client_id": b, "hours": 4.5})
    assert r.status_code == 400 and "24" in r.text
    assert s.post(f"{API}practice/time", json={"date": d, "client_id": b, "hours": 4}).status_code == 200
    assert s.post(f"{API}practice/time", json={"date": d, "hours": 1}).status_code == 400
    # accountant cannot enter for others
    m = s.get(f"{API}practice/meta").json()
    assert login(ctx["vemail"]).post(f"{API}practice/time", json={"date": d, "client_id": a, "hours": 1, "staff_id": m["me"]}).status_code == 403
    as_viewer(ctx)


def test_dsc_validation(ctx):
    s, (a, b) = ctx["s"], ctx["cl"]
    r = s.post(f"{API}practice/dsc", json={"client_id": a, "holder_name": "TEST_H", "valid_from": "2027-01-10", "valid_to": "2027-01-01"})
    assert r.status_code == 400
    ok = s.post(f"{API}practice/dsc", json={"client_id": a, "holder_name": "TEST_H", "valid_from": "2026-01-01", "valid_to": "2028-01-01"})
    assert ok.status_code == 200
    assert s.post(f"{API}practice/dsc", json={"client_id": a, "holder_name": "TEST_H", "valid_to": "01-01-2028"}).status_code == 422


def test_dsc_edit_validation(ctx):
    """PUT /dsc should apply the same valid_from<=valid_to rule as POST."""
    s, (a, b) = ctx["s"], ctx["cl"]
    d = s.post(f"{API}practice/dsc", json={"client_id": a, "holder_name": "TEST_E", "valid_to": "2028-01-01"}).json()
    r = s.put(f"{API}practice/dsc/{d['id']}", json={"client_id": a, "holder_name": "TEST_E", "valid_from": "2029-01-01", "valid_to": "2028-01-01"})
    assert r.status_code == 400, f"edit accepted valid_from > valid_to: {r.status_code}"


def test_switched_into_client(ctx):
    s, (a, b) = ctx["s"], ctx["cl"]
    home = s.get(f"{API}practice/meta").json()
    tok = s.post(f"{API}ca/switch", json={"business_id": a}).json()["token"]
    x = requests.Session(); x.headers.update({"Authorization": f"Bearer {tok}"})
    m = x.get(f"{API}practice/meta")
    assert m.status_code == 200, m.text
    assert {c["id"] for c in m.json()["clients"]} == {a, b} and m.json()["me"] == home["me"]
    t = x.post(f"{API}practice/tasks", json={"client_id": b, "title": "TEST_switched", "assigned_to": home["me"], "due_date": T})
    assert t.status_code == 200, t.text
    assert any(r["id"] == t.json()["id"] for r in s.get(f"{API}practice/tasks").json())
    bl = x.post(f"{API}practice/bills", json={"client_id": b, "date": T, "lines": [{"description": "TEST_retainer", "amount": 1000}]})
    assert bl.status_code == 200, bl.text
    v = DB.vouchers.find_one({"id": bl.json()["voucher_id"]})
    assert v["business_id"] == C["bids"][0], "bill must be in firm's books, not the client's"


def test_double_bill_race(ctx):
    s, (a, b) = ctx["s"], ctx["cl"]
    m = s.get(f"{API}practice/meta").json()
    t = s.post(f"{API}practice/tasks", json={"client_id": a, "title": "TEST_race", "assigned_to": m["me"], "due_date": T, "fee": 500, "status": "done"}).json()
    with ThreadPoolExecutor(4) as ex:
        res = list(ex.map(lambda _: s.post(f"{API}practice/bills", json={"client_id": a, "date": T, "task_ids": [t["id"]]}).status_code, range(4)))
    assert res.count(200) == 1, f"concurrent bills for same task: {res}"


def test_bill_unfinished_task(ctx):
    """Probe: API lets a not-done task be billed (UI only offers done tasks)."""
    s, (a, b) = ctx["s"], ctx["cl"]
    m = s.get(f"{API}practice/meta").json()
    t = s.post(f"{API}practice/tasks", json={"client_id": a, "title": "TEST_todo", "assigned_to": m["me"], "due_date": T, "fee": 300}).json()
    r = s.post(f"{API}practice/bills", json={"client_id": a, "date": T, "task_ids": [t["id"]]})
    assert r.status_code == 400, f"todo task billed: {r.status_code}"
