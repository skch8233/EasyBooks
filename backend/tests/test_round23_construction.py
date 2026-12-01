import os
import time

import pytest
import requests
from pymongo import MongoClient

API = (os.environ.get("REACT_APP_BACKEND_URL") or open("/app/frontend/.env").read().split("REACT_APP_BACKEND_URL=")[1].split()[0]).rstrip("/") + "/api"
_env = dict(l.strip().split("=", 1) for l in open("/app/backend/.env") if "=" in l)
DB = MongoClient(_env["MONGO_URL"].strip('"'))[_env["DB_NAME"].strip('"')]


@pytest.fixture(scope="module")
def ctx():
    em = f"test_r23_{int(time.time() * 1000)}@test.in"
    r = requests.post(f"{API}/auth/signup", json={"business_name": "TEST_R23 Builders", "name": "Owner", "email": em, "password": "Test@1234",
                                                   "state": "27-Maharashtra", "industry_type": "construction"})
    assert r.status_code == 200, r.text
    s = requests.Session()
    s.headers.update({"Authorization": f"Bearer {r.json()['token']}"})
    bid = r.json()["user"]["business_id"]
    c = s.post(f"{API}/erp/parties", json={"kind": "client", "company_name": "TEST PWD", "state": "27-Maharashtra"}).json()
    p = s.post(f"{API}/erp/projects", json={"name": "TEST School", "client_id": c["id"], "contract_value": 1000000}).json()
    yield {"s": s, "pid": p["id"], "client_ledger": c["ledger_id"], "bid": bid}
    for coll in DB.list_collection_names():
        DB[coll].delete_many({"business_id": bid})
    DB.businesses.delete_one({"id": bid})


def test_industry_and_plan():
    d = requests.get(f"{API}/public/industries").json()
    con = d["industries"]["construction"]
    assert con["modes"] == ["complete"]
    prices = {p["key"]: p["price"] for p in con["plans"]}
    assert prices["construction_complete"] == 10000 and prices["construction_complete_multi"] == 13500
    assert requests.post(f"{API}/auth/signup", json={"business_name": "x", "name": "x", "email": f"x{time.time()}@t.in", "password": "Test@1234",
                                                      "industry_type": "construction", "industry_mode": "billing"}).json()["user"]["business_id"]


def test_billing_mode_falls_back_to_complete(ctx):
    assert ctx["s"].get(f"{API}/industry").json()["industry_mode"] == "complete"


def test_boq_measure_ra_flow(ctx):
    s, pid = ctx["s"], ctx["pid"]
    b1 = s.post(f"{API}/con/boq", json={"project_id": pid, "description": "PCC", "unit": "cum", "qty": 100, "rate": 5000}).json()
    b2 = s.post(f"{API}/con/boq", json={"project_id": pid, "description": "Brick", "unit": "cum", "qty": 50, "rate": 6000}).json()
    m = s.post(f"{API}/con/measurements", json={"boq_id": b1["id"], "date": "2026-11-10", "nos": 2, "length": 10, "breadth": 2, "depth": 0.5}).json()
    assert m["qty"] == 20
    s.post(f"{API}/con/measurements", json={"boq_id": b2["id"], "date": "2026-11-12", "qty": 5})
    assert s.post(f"{API}/con/measurements", json={"boq_id": b2["id"], "date": "2026-11-12"}).status_code == 400
    ra = s.post(f"{API}/con/ra-bills", json={"project_id": pid, "date": "2026-11-30", "upto_date": "2026-11-30", "tds_pct": 2, "cess_pct": 1, "retention_pct": 5}).json()
    t = ra["totals"]
    assert (t["gross"], t["gst"], t["tds"], t["cess"], t["retention"], t["net_payable"]) == (130000, 23400, 2600, 1300, 6500, 143000)
    assert s.post(f"{API}/con/ra-bills", json={"project_id": pid, "date": "2026-11-30", "upto_date": "2026-11-30"}).status_code == 400
    assert s.delete(f"{API}/con/measurements/{m['id']}").status_code == 400
    c = s.post(f"{API}/con/ra-bills/{ra['id']}/certify").json()
    assert c["status"] == "certified" and c["number"].startswith("RA/") and len(c["voucher_ids"]) == 2
    bal = sum(e["debit"] - e["credit"] for v in DB.vouchers.find({"business_id": ctx["bid"], "status": "active"}) for e in v["entries"] if e["ledger_id"] == ctx["client_ledger"])
    assert round(bal, 2) == 143000
    s.post(f"{API}/con/measurements", json={"boq_id": b1["id"], "date": "2026-11-30", "qty": 15})
    ra2 = s.post(f"{API}/con/ra-bills", json={"project_id": pid, "date": "2026-11-30", "upto_date": "2026-11-30"}).json()
    assert [(l["previous_qty"], l["this_qty"], l["cumulative_qty"]) for l in ra2["lines"]] == [(20, 15, 35)] and ra2["previous_billed"] == 130000
    assert s.post(f"{API}/con/ra-bills/{ra['id']}/cancel", json={"reason": "wrong"}).status_code == 400  # later draft blocks it
    s.post(f"{API}/con/ra-bills/{ra2['id']}/certify")
    assert s.post(f"{API}/con/ra-bills/{ra['id']}/cancel", json={"reason": "wrong"}).status_code == 400
    assert s.post(f"{API}/con/ra-bills/{ra2['id']}/cancel", json={"reason": "wrong qty"}).json()["status"] == "cancelled"
    assert DB.vouchers.count_documents({"id": {"$in": ra2["voucher_ids"] or []}, "status": "active"}) == 0
    boq = s.get(f"{API}/con/boq", params={"project_id": pid}).json()
    assert boq["totals"]["billed_value"] == 130000
    assert s.put(f"{API}/con/boq/{b1['id']}", json={"project_id": pid, "description": "PCC", "unit": "cum", "qty": 100, "rate": 5500}).status_code == 400


def test_labour_wages(ctx):
    s, pid = ctx["s"], ctx["pid"]
    w1 = s.post(f"{API}/con/workers", json={"name": "Ramesh", "trade": "Mason", "daily_wage": 800, "ot_rate": 100}).json()
    w2 = s.post(f"{API}/con/workers", json={"name": "Suresh", "daily_wage": 500}).json()
    for d, a, b in [("2026-11-27", "P", "P"), ("2026-11-28", "H", "A"), ("2026-11-29", "P", "P")]:
        assert s.post(f"{API}/con/attendance", json={"project_id": pid, "date": d, "rows": [{"worker_id": w1["id"], "status": a, "ot_hours": 2}, {"worker_id": w2["id"], "status": b}]}).status_code == 200
    assert s.post(f"{API}/con/attendance", json={"project_id": pid, "date": "2099-01-01", "rows": []}).status_code == 400
    wg = s.get(f"{API}/con/wages", params={"project_id": pid, "from_date": "2026-11-01", "to_date": "2026-11-30"}).json()
    assert wg["total"] == 3600
    cash = [l for l in s.get(f"{API}/ledgers").json() if l["group"] == "cash"][0]["id"]
    body = {"project_id": pid, "from_date": "2026-11-01", "to_date": "2026-11-30", "pay_date": "2026-11-30", "ledger_id": cash}
    assert s.post(f"{API}/con/wages/pay", json=body).json()["total"] == 3600
    assert s.post(f"{API}/con/wages/pay", json=body).status_code == 400
    r = s.post(f"{API}/con/attendance", json={"project_id": pid, "date": "2026-11-27", "rows": [{"worker_id": w1["id"], "status": "A"}]}).json()
    assert r["skipped_paid"] == 1


def test_sub_bill_and_tds_summary(ctx):
    s, pid = ctx["s"], ctx["pid"]
    v = s.post(f"{API}/erp/parties", json={"kind": "vendor", "company_name": "TEST Sub", "state": "27-Maharashtra"}).json()
    body = {"project_id": pid, "vendor_ledger_id": v["ledger_id"], "date": "2026-11-25", "bill_no": "SC-1", "amount": 100000}
    r = s.post(f"{API}/con/sub-bills", json=body).json()
    assert (r["gst"], r["tds"], r["net_payable"]) == (18000, 2000, 116000)
    assert s.post(f"{API}/con/sub-bills", json=body).status_code == 400
    t = s.get(f"{API}/con/tds-summary", params={"from_date": "2026-04-01", "to_date": "2027-03-31"}).json()["totals"]
    assert t == {"tds_receivable": 2600, "cess": 1300, "tds_payable": 2000}
    assert s.get(f"{API}/reports/trial-balance", params={"to_date": "2027-03-31"}).json()["balanced"] is True
