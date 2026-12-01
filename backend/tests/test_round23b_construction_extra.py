# Round 23 extra: construction roles, attendance clash, RA cancel reversal, super admin plans/config, FY auto-create
import os
import time

import pytest
import requests
from pymongo import MongoClient

API = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/") + "/api"
DB = MongoClient(os.environ.get("MONGO_URL"))[os.environ.get("DB_NAME")]
SUPER = ("admin@easybooks.in", "Admin@123")


def _login(em, pw):
    r = requests.post(f"{API}/auth/login", json={"email": em, "password": pw})
    assert r.status_code == 200, r.text
    s = requests.Session()
    s.headers.update({"Authorization": f"Bearer {r.json()['token']}"})
    return s


@pytest.fixture(scope="module")
def ctx():
    ts = int(time.time() * 1000)
    em = f"test_r23b_{ts}@test.in"
    r = requests.post(f"{API}/auth/signup", json={"business_name": "TEST_R23B Builders", "name": "Owner", "email": em, "password": "Test@1234",
                                                   "state": "27-Maharashtra", "industry_type": "construction", "industry_mode": "billing"})
    assert r.status_code == 200, r.text
    bid = r.json()["user"]["business_id"]
    s = requests.Session()
    s.headers.update({"Authorization": f"Bearer {r.json()['token']}"})
    sup = _login(*SUPER)
    cfg = sup.put(f"{API}/super/orgs/{bid}/config", json={"industry_type": "construction", "industry_mode": "complete", "max_users_override": 10})
    roles = {}
    for role in ["project_manager", "data_entry", "viewer"]:
        uem = f"test_r23b_{role}_{ts}@test.in"
        u = s.post(f"{API}/users", json={"name": f"TEST {role}", "email": uem, "password": "Test@1234", "role": role})
        assert u.status_code == 200, u.text
        roles[role] = _login(uem, "Test@1234")
    c = s.post(f"{API}/erp/parties", json={"kind": "client", "company_name": "TEST Client B", "state": "27-Maharashtra"}).json()
    p1 = s.post(f"{API}/erp/projects", json={"name": "TEST Site A", "client_id": c["id"], "contract_value": 500000}).json()
    p2 = s.post(f"{API}/erp/projects", json={"name": "TEST Site B", "client_id": c["id"], "contract_value": 500000}).json()
    yield {"s": s, "sup": sup, "cfg": cfg, "bid": bid, "roles": roles, "p1": p1["id"], "p2": p2["id"], "client_ledger": c["ledger_id"]}
    for coll in DB.list_collection_names():
        DB[coll].delete_many({"business_id": bid})
    DB.businesses.delete_one({"id": bid})


def test_signup_billing_request_falls_back(ctx):
    b = DB.businesses.find_one({"id": ctx["bid"]})
    assert b["industry_type"] == "construction" and b.get("industry_mode", "complete") == "complete"


def test_superadmin_config_accepts_construction(ctx):
    assert ctx["cfg"].status_code == 200, ctx["cfg"].text
    assert ctx["cfg"].json()["industry_type"] == "construction"


def test_superadmin_plans_list_construction(ctx):
    plans = {p["key"]: p for p in ctx["sup"].get(f"{API}/super/plans").json()}
    assert plans["construction_complete"]["price"] == 10000
    assert plans["construction_complete_multi"]["price"] == 13500
    assert plans["construction_complete"]["industry"] == "construction"


def test_superadmin_new_billing_plan_for_construction_refused(ctx):
    r = ctx["sup"].post(f"{API}/super/plans", json={"key": "test_con_bill_x", "label": "x", "price": 1, "max_users": 2,
                                                          "industry": "construction", "mode": "billing"})
    assert r.status_code in (400, 422), r.text


def test_roles_measure_attendance_but_not_certify_or_pay(ctx):
    s, pm, de, vw = ctx["s"], ctx["roles"]["project_manager"], ctx["roles"]["data_entry"], ctx["roles"]["viewer"]
    pid = ctx["p1"]
    b = s.post(f"{API}/con/boq", json={"project_id": pid, "description": "Excavation", "unit": "cum", "qty": 100, "rate": 300}).json()
    assert pm.post(f"{API}/con/boq", json={"project_id": pid, "description": "X", "qty": 1, "rate": 1}).status_code == 403
    assert pm.post(f"{API}/con/measurements", json={"boq_id": b["id"], "date": "2026-11-05", "qty": 10}).status_code == 200
    assert de.post(f"{API}/con/measurements", json={"boq_id": b["id"], "date": "2026-11-06", "qty": 10}).status_code == 200
    assert vw.post(f"{API}/con/measurements", json={"boq_id": b["id"], "date": "2026-11-06", "qty": 10}).status_code == 403
    assert vw.get(f"{API}/con/boq", params={"project_id": pid}).status_code == 200
    assert pm.post(f"{API}/con/ra-bills", json={"project_id": pid, "date": "2026-11-30", "upto_date": "2026-11-30"}).status_code == 403
    ra = s.post(f"{API}/con/ra-bills", json={"project_id": pid, "date": "2026-11-30", "upto_date": "2026-11-30", "gst_type": "inter",
                                             "tds_pct": 2, "cess_pct": 1, "retention_pct": 0}).json()
    assert ra["totals"]["gross"] == 6000 and ra["totals"]["gst"] == 1080 and ra["totals"]["net_payable"] == 6900
    assert pm.post(f"{API}/con/ra-bills/{ra['id']}/certify").status_code == 403
    assert de.post(f"{API}/con/ra-bills/{ra['id']}/certify").status_code == 403
    w = s.post(f"{API}/con/workers", json={"name": "TEST Raju", "daily_wage": 600}).json()
    assert pm.post(f"{API}/con/workers", json={"name": "TEST no", "daily_wage": 600}).status_code == 403
    assert de.post(f"{API}/con/attendance", json={"project_id": pid, "date": "2026-11-20", "rows": [{"worker_id": w["id"], "status": "P"}]}).status_code == 200
    assert vw.post(f"{API}/con/attendance", json={"project_id": pid, "date": "2026-11-21", "rows": [{"worker_id": w["id"], "status": "P"}]}).status_code == 403
    cash = [l for l in s.get(f"{API}/ledgers").json() if l["group"] == "cash"][0]["id"]
    body = {"project_id": pid, "from_date": "2026-11-01", "to_date": "2026-11-30", "pay_date": "2026-11-30", "ledger_id": cash}
    assert pm.post(f"{API}/con/wages/pay", json=body).status_code == 403
    assert de.post(f"{API}/con/wages/pay", json=body).status_code == 403
    ctx["ra1"], ctx["boq"], ctx["worker"], ctx["cash"] = ra, b, w, cash


def test_worker_cannot_be_on_two_sites_same_day(ctx):
    s, w = ctx["s"], ctx["worker"]
    r = s.post(f"{API}/con/attendance", json={"project_id": ctx["p2"], "date": "2026-11-20", "rows": [{"worker_id": w["id"], "status": "P"}]})
    assert r.status_code == 400 and "another site" in r.text


def test_boq_delete_rules(ctx):
    s, pid = ctx["s"], ctx["p1"]
    assert s.delete(f"{API}/con/boq/{ctx['boq']['id']}").status_code == 400
    b = s.post(f"{API}/con/boq", json={"project_id": pid, "description": "TEST unmeasured", "qty": 5, "rate": 10}).json()
    assert s.delete(f"{API}/con/boq/{b['id']}").status_code == 200
    ids = [x["id"] for x in s.get(f"{API}/con/boq", params={"project_id": pid}).json()["items"]]
    assert b["id"] not in ids


def test_certify_cancel_reverses_and_frees_measurements(ctx):
    s, ra = ctx["s"], ctx["ra1"]
    c = s.post(f"{API}/con/ra-bills/{ra['id']}/certify")
    assert c.status_code == 200, c.text
    c = c.json()
    bal = sum(e["debit"] - e["credit"] for v in DB.vouchers.find({"business_id": ctx["bid"], "status": "active"}) for e in v["entries"] if e["ledger_id"] == ctx["client_ledger"])
    assert round(bal, 2) == 6900
    assert s.get(f"{API}/reports/trial-balance", params={"to_date": "2027-03-31"}).json()["balanced"] is True
    assert s.post(f"{API}/con/ra-bills/{ra['id']}/certify").status_code == 400
    x = s.post(f"{API}/con/ra-bills/{ra['id']}/cancel", json={"reason": "TEST cancel"})
    assert x.status_code == 200 and x.json()["status"] == "cancelled"
    assert DB.vouchers.count_documents({"id": {"$in": c["voucher_ids"]}, "status": "active"}) == 0
    ms = s.get(f"{API}/con/measurements", params={"project_id": ctx["p1"]}).json()
    assert all(m["ra_bill_id"] is None for m in ms)
    boq = s.get(f"{API}/con/boq", params={"project_id": ctx["p1"]}).json()
    assert boq["totals"]["billed_value"] == 0 and boq["totals"]["measured_value"] == 6000


def test_wage_pay_and_payment_voucher(ctx):
    s = ctx["s"]
    body = {"project_id": ctx["p1"], "from_date": "2026-11-01", "to_date": "2026-11-30", "pay_date": "2026-11-30", "ledger_id": ctx["cash"]}
    r = s.post(f"{API}/con/wages/pay", json=body)
    assert r.status_code == 200 and r.json()["total"] == 600
    v = DB.vouchers.find_one({"id": r.json()["voucher_id"]})
    assert v["voucher_type"] == "payment"
    led = DB.ledgers.find_one({"id": [e for e in v["entries"] if e["debit"]][0]["ledger_id"]})
    assert led["name"] == "Site Labour Wages"
    att = s.get(f"{API}/con/attendance", params={"project_id": ctx["p1"], "date": "2026-11-20"}).json()
    assert [a for a in att if a["worker_id"] == ctx["worker"]["id"]][0]["paid"] is True


def test_fy_auto_create(ctx):
    DB.financial_years.delete_many({"business_id": ctx["bid"]})
    r = ctx["s"].get(f"{API}/financial-years")
    assert r.status_code == 200 and len(r.json()) == 1 and r.json()[0]["is_active"] is True
    r2 = ctx["s"].get(f"{API}/financial-years")
    assert len(r2.json()) == 1
