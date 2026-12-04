# Round 24 (iteration 38) - verification of manufacturing Phase 1 fixes: delete guard, no orphan vouchers, MRP plan reserve,
# job work same-item averaging, wastage report/dashboard, scrap_rate on order view, add-on status for paid business
import os
import uuid
from datetime import date

import pytest
import requests
from pymongo import MongoClient

API = (os.environ.get("REACT_APP_BACKEND_URL") or open("/app/frontend/.env").read().split("REACT_APP_BACKEND_URL=")[1].split()[0]).rstrip("/") + "/api"
_env = dict(l.strip().split("=", 1) for l in open("/app/backend/.env") if "=" in l)
DB = MongoClient(_env["MONGO_URL"].strip('"'))[_env["DB_NAME"].strip('"')]
TODAY = date.today().isoformat()
FY = {"from_date": "2026-04-01", "to_date": "2027-03-31"}


def _signup(industry):
    em = f"test_r24d_{industry}_{uuid.uuid4().hex[:8]}@test.in"
    r = requests.post(f"{API}/auth/signup", json={"business_name": f"TEST_R24D {industry}", "name": "O", "email": em, "password": "Test@1234",
                                                  "state": "27-Maharashtra", "industry_type": industry})
    assert r.status_code == 200, r.text
    s = requests.Session()
    s.headers.update({"Authorization": f"Bearer {r.json()['token']}"})
    return s, r.json()["user"]["business_id"]


def _cleanup(bid):
    for c in DB.list_collection_names():
        DB[c].delete_many({"business_id": bid})
    DB.businesses.delete_one({"id": bid})


@pytest.fixture(scope="module")
def f():
    s, bid = _signup("manufacturing")
    mk = lambda **k: s.post(f"{API}/stock-items", json=k).json()
    it = {"steel": mk(name="TEST Steel", unit="Kg", item_type="raw", opening_qty=1000, opening_rate=100),
          "paint": mk(name="TEST Paint", unit="Ltr", item_type="raw", opening_qty=50, opening_rate=200),
          "screw": mk(name="TEST Screw", unit="Nos", item_type="raw", opening_qty=500, opening_rate=2),
          "chips": mk(name="TEST Chips", unit="Kg", item_type="scrap", sale_rate=10),
          "box": mk(name="TEST Box", unit="Nos", item_type="finished", sale_rate=5000),
          "spare": mk(name="TEST Spare", unit="Nos", item_type="raw")}
    ven = s.post(f"{API}/ledgers", json={"name": "TEST Painter", "group": "sundry_creditors", "state": "Maharashtra"}).json()
    b = s.post(f"{API}/mfg/boms", json={"product_id": it["box"]["id"], "output_qty": 1, "labour_per_unit": 100, "overhead_per_unit": 50,
                                         "scrap_item_id": it["chips"]["id"], "scrap_per_unit": 1,
                                         "components": [{"item_id": it["steel"]["id"], "qty": 10}, {"item_id": it["screw"]["id"], "qty": 4}]})
    assert b.status_code == 200, b.text
    yield {"s": s, "bid": bid, "ven": ven["id"], "bom": b.json()["id"], **it}
    _cleanup(bid)


def test_delete_guard(f):
    s = f["s"]
    for k in ("steel", "chips", "box"):
        r = s.delete(f"{API}/stock-items/{f[k]['id']}")
        assert r.status_code == 400 and "Bill of Materials" in r.json()["detail"], (k, r.text)
    assert s.delete(f"{API}/stock-items/{f['spare']['id']}").status_code == 200


def test_order_view_scrap_rate_and_produce_no_orphan(f):
    s, bid = f["s"], f["bid"]
    o = s.post(f"{API}/mfg/orders", json={"bom_id": f["bom"], "qty": 3, "start_date": TODAY, "due_date": TODAY}).json()
    f["oid"] = o["id"]
    v = s.get(f"{API}/mfg/orders/{o['id']}").json()
    assert v.get("scrap_rate") == 10, v.get("scrap_rate")
    r = s.post(f"{API}/mfg/orders/{o['id']}/issue", json={"date": TODAY, "lines": [{"item_id": f["steel"]["id"], "qty": 35}, {"item_id": f["screw"]["id"], "qty": 12}]})
    assert r.status_code == 200, r.text
    # product made inactive behind the API's back -> produce must fail before any voucher is posted
    DB.stock_items.update_one({"id": f["box"]["id"]}, {"$set": {"active": False}})
    n0 = DB.vouchers.count_documents({"business_id": bid})
    r = s.post(f"{API}/mfg/orders/{o['id']}/produce", json={"date": TODAY, "good_qty": 1, "labour": 100, "overhead": 50})
    DB.stock_items.update_one({"id": f["box"]["id"]}, {"$set": {"active": True}})
    assert r.status_code in (400, 404), r.text
    assert DB.vouchers.count_documents({"business_id": bid}) == n0
    assert DB.mfg_costs.count_documents({"business_id": bid}) == 0
    # real produce: 3 units, 3 kg scrap @10 -> fg = 30*100 + 12*2 + 300 + 150 - 30
    r = s.post(f"{API}/mfg/orders/{o['id']}/produce", json={"date": TODAY, "good_qty": 3, "scrap_qty": 3, "labour": 300, "overhead": 150})
    assert r.status_code == 200, r.text
    e = r.json()["entries"][-1]
    assert e["scrap_value"] == 30 and e["fg_value"] == 3000 + 24 + 450 - 30


def test_wastage_on_close(f):
    s = f["s"]
    c = s.post(f"{API}/mfg/orders/{f['oid']}/close", json={"date": TODAY, "reason": "TEST"}).json()
    assert c["status"] == "closed" and c["wastage_value"] == 500  # 5 kg steel left @100
    w = s.get(f"{API}/mfg/wastage", params=FY).json()
    assert len(w) == 1 and w[0]["value"] == 500 and w[0]["kind"] == "wastage"
    d = s.get(f"{API}/mfg/dashboard", params=FY).json()
    assert d["period"]["wastage_value"] == 500


def test_mrp_plan_excludes_own_orders(f):
    s = f["s"]
    p = s.post(f"{API}/mfg/plans", json={"name": "TEST plan", "lines": [{"bom_id": f["bom"], "qty": 2, "due_date": TODAY}]}).json()
    before = {m["name"]: m for m in p["materials"]}
    r = s.post(f"{API}/mfg/plans/{p['id']}/orders")
    assert r.status_code == 200 and len(r.json()["order_ids"]) == 1
    pl = next(x for x in s.get(f"{API}/mfg/plans").json() if x["id"] == p["id"])
    after = {m["name"]: m for m in pl["materials"]}
    assert after["TEST Steel"]["reserved"] == before["TEST Steel"]["reserved"] == 0
    assert after["TEST Steel"]["shortage"] == before["TEST Steel"]["shortage"]
    # a second plan does see the first plan's orders as reserved
    p2 = s.post(f"{API}/mfg/plans", json={"name": "TEST plan 2", "lines": [{"bom_id": f["bom"], "qty": 1, "due_date": TODAY}]}).json()
    assert {m["name"]: m for m in p2["materials"]}["TEST Steel"]["reserved"] == 20


def test_jobwork_same_item_average(f):
    s, bid = f["s"], f["bid"]
    j = s.post(f"{API}/mfg/jobwork", json={"vendor_ledger_id": f["ven"], "date": TODAY, "lines": [{"item_id": f["paint"]["id"], "qty": 10}],
                                           "process": "TEST tint", "receive_item_id": f["paint"]["id"], "expected_qty": 10})
    assert j.status_code == 200, j.text
    st = {i["name"]: i for i in s.get(f"{API}/stock-items").json()["items"]}
    assert st["TEST Paint"]["on_hand"] == 40
    # paint now in open job work -> delete blocked
    assert s.delete(f"{API}/stock-items/{f['paint']['id']}").status_code == 400
    r = s.post(f"{API}/mfg/jobwork/{j.json()['id']}/receive", json={"date": TODAY, "qty": 10, "charges": 500, "gst_type": "intra", "gst_rate": 18, "bill_no": "TEST-B1"})
    assert r.status_code == 200, r.text
    st = {i["name"]: i for i in s.get(f"{API}/stock-items").json()["items"]}
    assert st["TEST Paint"]["on_hand"] == 50 and st["TEST Paint"]["avg_cost"] == 210 and st["TEST Paint"]["value"] == 10500
    assert s.get(f"{API}/reports/trial-balance", params={"to_date": "2027-03-31"}).json()["balanced"] is True


def test_jobwork_receive_no_orphan(f):
    s, bid = f["s"], f["bid"]
    j = s.post(f"{API}/mfg/jobwork", json={"vendor_ledger_id": f["ven"], "date": TODAY, "lines": [{"item_id": f["screw"]["id"], "qty": 10}],
                                           "process": "TEST plating", "receive_item_id": f["screw"]["id"], "expected_qty": 10}).json()
    DB.stock_items.update_one({"id": f["screw"]["id"]}, {"$set": {"active": False}})
    n0 = DB.vouchers.count_documents({"business_id": bid})
    r = s.post(f"{API}/mfg/jobwork/{j['id']}/receive", json={"date": TODAY, "qty": 10, "charges": 200, "gst_type": "intra", "bill_no": "TEST-B2"})
    DB.stock_items.update_one({"id": f["screw"]["id"]}, {"$set": {"active": True}})
    assert r.status_code in (400, 404), r.text
    assert DB.vouchers.count_documents({"business_id": bid}) == n0


def test_addon_status_paid_business():
    s, bid = _signup("retail")
    try:
        assert s.get(f"{API}/mfg/status").json()["can_self_enable"] is True
        sup = requests.post(f"{API}/auth/login", json={"email": "admin@easybooks.in", "password": "Admin@123"})
        if sup.status_code != 200:
            pytest.skip("superadmin login failed")
        h = {"Authorization": f"Bearer {sup.json()['token']}"}
        r = requests.post(f"{API}/super/orgs/{bid}/extend", headers=h, json={"plan": "retail_complete", "period": "year", "amount": 0, "method": "None"})
        assert r.status_code == 200, r.text
        st = s.get(f"{API}/mfg/status").json()
        assert st["can_self_enable"] is False and st["enabled"] is False
        assert s.post(f"{API}/mfg/addon", json={"enable": True}).status_code == 402
    finally:
        _cleanup(bid)
