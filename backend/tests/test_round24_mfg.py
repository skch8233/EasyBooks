import os
import time
import uuid
from datetime import date

import pytest
import requests
from pymongo import MongoClient

API = (os.environ.get("REACT_APP_BACKEND_URL") or open("/app/frontend/.env").read().split("REACT_APP_BACKEND_URL=")[1].split()[0]).rstrip("/") + "/api"
_env = dict(l.strip().split("=", 1) for l in open("/app/backend/.env") if "=" in l)
DB = MongoClient(_env["MONGO_URL"].strip('"'))[_env["DB_NAME"].strip('"')]
TODAY = date.today().isoformat()


def _signup(industry, mode=None):
    em = f"test_r24_{industry}_{uuid.uuid4().hex[:8]}@test.in"
    body = {"business_name": f"TEST_R24 {industry}", "name": "Owner", "email": em, "password": "Test@1234", "state": "27-Maharashtra", "industry_type": industry}
    if mode:
        body["industry_mode"] = mode
    r = requests.post(f"{API}/auth/signup", json=body).json()
    s = requests.Session()
    s.headers.update({"Authorization": f"Bearer {r['token']}"})
    return s, r["user"]["business_id"]


def _cleanup(bid):
    for c in DB.list_collection_names():
        DB[c].delete_many({"business_id": bid})
    DB.businesses.delete_one({"id": bid})


@pytest.fixture(scope="module")
def f():
    s, bid = _signup("manufacturing")
    mk = lambda **k: s.post(f"{API}/stock-items", json=k).json()
    items = {"steel": mk(name="Steel sheet", unit="Kg", item_type="raw", opening_qty=1000, opening_rate=60),
             "paint": mk(name="Paint", unit="Ltr", item_type="raw", opening_qty=50, opening_rate=200),
             "scrap": mk(name="Steel scrap", unit="Kg", item_type="scrap", sale_rate=20),
             "fg": mk(name="Steel Almirah", unit="Nos", item_type="finished", sale_rate=9000)}
    yield {"s": s, "bid": bid, **items}
    _cleanup(bid)


def test_plans_and_access():
    d = requests.get(f"{API}/public/industries").json()["industries"]["manufacturing"]
    prices = {p["key"]: p["price"] for p in d["plans"]}
    assert prices["manufacturing_complete"] == 15000 and prices["mfg_addon"] == 15000
    s, bid = _signup("retail")
    try:
        assert s.get(f"{API}/mfg/boms").status_code == 403
        assert s.get(f"{API}/industry").json()["mfg"] is False
        assert s.post(f"{API}/mfg/addon", json={"enable": True}).json()["enabled"] is True
        assert s.get(f"{API}/mfg/boms").status_code == 200 and s.get(f"{API}/industry").json()["mfg"] is True
    finally:
        _cleanup(bid)
    s, bid = _signup("wholesale", "billing")
    try:
        assert s.post(f"{API}/mfg/addon", json={"enable": True}).status_code == 402
    finally:
        _cleanup(bid)


def test_full_flow(f):
    s = f["s"]
    bom = s.post(f"{API}/mfg/boms", json={"product_id": f["fg"]["id"], "output_qty": 1, "labour_per_unit": 500, "overhead_per_unit": 300,
                                           "components": [{"item_id": f["steel"]["id"], "qty": 40, "wastage_pct": 5}, {"item_id": f["paint"]["id"], "qty": 1}],
                                           "scrap_item_id": f["scrap"]["id"], "scrap_per_unit": 2}).json()
    assert bom["material_cost_per_unit"] == 2720 and bom["std_cost_per_unit"] == 3520
    plan = s.post(f"{API}/mfg/plans", json={"name": "P", "lines": [{"bom_id": bom["id"], "qty": 30, "due_date": TODAY}]}).json()
    assert {m["name"]: m["shortage"] for m in plan["materials"]} == {"Steel sheet": 260, "Paint": 0}
    oid = s.post(f"{API}/mfg/plans/{plan['id']}/orders").json()["order_ids"][0]
    assert s.post(f"{API}/mfg/plans/{plan['id']}/orders").status_code == 400
    body = {"date": TODAY, "lines": [{"item_id": f["steel"]["id"], "qty": 440}, {"item_id": f["paint"]["id"], "qty": 10}], "req_id": uuid.uuid4().hex}
    assert s.post(f"{API}/mfg/orders/{oid}/issue", json=body).status_code == 200
    assert s.post(f"{API}/mfg/orders/{oid}/issue", json=body).status_code == 409
    assert s.post(f"{API}/mfg/orders/{oid}/issue", json={"date": "2099-01-01", "lines": body["lines"]}).status_code == 400
    assert s.post(f"{API}/mfg/orders/{oid}/produce", json={"date": TODAY, "good_qty": 20}).status_code == 400
    cash = [l for l in s.get(f"{API}/ledgers").json() if l["group"] == "cash"][0]["id"]
    o = s.post(f"{API}/mfg/orders/{oid}/produce", json={"date": TODAY, "good_qty": 9, "rejected_qty": 1, "scrap_qty": 20, "labour": 5000, "overhead": 3000,
                                                        "paid_from_ledger_id": cash, "qc_status": "partly"}).json()
    e = o["entries"][-1]
    assert (e["material_cost"], e["scrap_value"], e["fg_value"], e["cost_per_unit"]) == (27200, 400, 34800, 3866.67)
    st = {i["name"]: i for i in s.get(f"{API}/stock-items").json()["items"]}
    assert st["Steel Almirah"]["on_hand"] == 9 and st["Steel Almirah"]["avg_cost"] == 3866.67 and st["Steel sheet"]["on_hand"] == 560 and st["Steel scrap"]["on_hand"] == 20
    dash = s.get(f"{API}/mfg/dashboard", params={"from_date": "2026-04-01", "to_date": "2027-03-31"}).json()
    assert dash["stock"]["wip"] == 1200 and dash["period"]["good_qty"] == 9
    assert s.get(f"{API}/reports/trial-balance", params={"to_date": "2027-03-31"}).json()["balanced"] is True
    s.post(f"{API}/mfg/orders/{oid}/return", json={"date": TODAY, "lines": [{"item_id": f["steel"]["id"], "qty": 5}]})
    c = s.post(f"{API}/mfg/orders/{oid}/close", json={"date": TODAY, "reason": "short run"}).json()
    assert c["status"] == "closed" and c["wastage_value"] == 900
    assert s.get(f"{API}/mfg/dashboard", params={"from_date": "2026-04-01", "to_date": "2027-03-31"}).json()["stock"]["wip"] == 0
    assert s.post(f"{API}/mfg/orders/{oid}/issue", json={"date": TODAY, "lines": body["lines"]}).status_code == 400


def test_jobwork(f):
    s = f["s"]
    v = s.post(f"{API}/erp/parties", json={"kind": "vendor", "company_name": "TEST Coater", "state": "27-Maharashtra"}).json()
    j = s.post(f"{API}/mfg/jobwork", json={"vendor_ledger_id": v["ledger_id"], "date": TODAY, "lines": [{"item_id": f["paint"]["id"], "qty": 10}],
                                            "process": "Tinting", "receive_item_id": f["paint"]["id"], "expected_qty": 10}).json()
    assert j["sent_value"] == 2000
    assert s.post(f"{API}/mfg/jobwork/{j['id']}/receive", json={"date": TODAY, "qty": 10, "charges": 500}).status_code == 400
    r = s.post(f"{API}/mfg/jobwork/{j['id']}/receive", json={"date": TODAY, "qty": 10, "charges": 500, "bill_no": "T-1"}).json()
    assert r["status"] == "received" and r["receipts"][0]["value"] == 2500
    assert s.get(f"{API}/reports/trial-balance", params={"to_date": "2027-03-31"}).json()["balanced"] is True
