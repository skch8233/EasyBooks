# Round 24 extra: manufacturing add-on gating, BOM rules, MRP, issue/return/produce guards, journal path, WIP in final accounts,
# stock movements, job work GST voucher, reports; construction double-click safety.
import os
import uuid
import concurrent.futures as cf
from datetime import date, timedelta, datetime, timezone

import pytest
import requests
from pymongo import MongoClient

API = (os.environ.get("REACT_APP_BACKEND_URL") or open("/app/frontend/.env").read().split("REACT_APP_BACKEND_URL=")[1].split()[0]).rstrip("/") + "/api"
_env = dict(l.strip().split("=", 1) for l in open("/app/backend/.env") if "=" in l)
DB = MongoClient(_env["MONGO_URL"].strip('"'))[_env["DB_NAME"].strip('"')]
TODAY = date.today().isoformat()
FUT = (date.today() + timedelta(days=5)).isoformat()
FY = {"from_date": "2026-04-01", "to_date": "2027-03-31"}


def _signup(industry, mode=None):
    em = f"test_r24b_{industry}_{uuid.uuid4().hex[:8]}@test.in"
    body = {"business_name": f"TEST_R24B {industry}", "name": "Owner", "email": em, "password": "Test@1234", "state": "27-Maharashtra", "industry_type": industry}
    if mode:
        body["industry_mode"] = mode
    r = requests.post(f"{API}/auth/signup", json=body)
    assert r.status_code == 200, r.text
    s = requests.Session()
    s.headers.update({"Authorization": f"Bearer {r.json()['token']}"})
    return s, r.json()["user"]["business_id"]


def _cleanup(bid):
    for c in DB.list_collection_names():
        DB[c].delete_many({"business_id": bid})
    DB.businesses.delete_one({"id": bid})


def _super():
    r = requests.post(f"{API}/auth/login", json={"email": "admin@easybooks.in", "password": "Admin@123"})
    if r.status_code != 200:
        pytest.skip("superadmin login failed")
    s = requests.Session()
    s.headers.update({"Authorization": f"Bearer {r.json()['token']}"})
    return s


# ---- add-on gating ----
def test_addon_services_and_paid_requires_super():
    s, bid = _signup("services")
    try:
        st = s.get(f"{API}/mfg/status").json()
        assert st["enabled"] is False and st["can_self_enable"] is True
        assert s.get(f"{API}/mfg/orders").status_code == 403
        # make it a paid business
        DB.businesses.update_one({"id": bid}, {"$set": {"plan": "services_complete", "subscription_ends": (datetime.now(timezone.utc) + timedelta(days=300)).isoformat()}})
        st = s.get(f"{API}/mfg/status").json()
        assert st["can_self_enable"] is False
        r = s.post(f"{API}/mfg/addon", json={"enable": True})
        assert r.status_code == 402, r.text
        sup = _super()
        r = sup.put(f"{API}/super/orgs/{bid}/config", json={"industry_type": "services", "industry_mode": "complete", "mfg": True})
        assert r.status_code == 200, r.text
        assert s.get(f"{API}/mfg/status").json()["enabled"] is True
        assert s.get(f"{API}/mfg/boms").status_code == 200
    finally:
        _cleanup(bid)


def test_billing_only_status():
    s, bid = _signup("wholesale", "billing")
    try:
        st = s.get(f"{API}/mfg/status").json()
        assert st["billing_only"] is True and st["can_self_enable"] is False
        r = s.post(f"{API}/mfg/addon", json={"enable": True})
        assert r.status_code == 402 and "15,000" in r.json()["detail"]
    finally:
        _cleanup(bid)


@pytest.fixture(scope="module")
def f():
    s, bid = _signup("manufacturing")
    assert s.get(f"{API}/industry").json()["mfg"] is True
    mk = lambda **k: s.post(f"{API}/stock-items", json=k).json()
    items = {"wood": mk(name="Teak wood", unit="Cft", item_type="raw", opening_qty=100, opening_rate=1000),
             "glue": mk(name="Glue", unit="Kg", item_type="raw", opening_qty=10, opening_rate=300),
             "chips": mk(name="Wood chips", unit="Kg", item_type="scrap", sale_rate=10),
             "table": mk(name="Teak Table", unit="Nos", item_type="finished", sale_rate=20000),
             "polished": mk(name="Polished panel", unit="Nos", item_type="semi")}
    yield {"s": s, "bid": bid, **items}
    _cleanup(bid)


def test_item_type_saved(f):
    st = {i["name"]: i for i in f["s"].get(f"{API}/stock-items").json()["items"]}
    assert st["Teak wood"]["item_type"] == "raw" and st["Wood chips"]["item_type"] == "scrap" and st["Polished panel"]["item_type"] == "semi"


def test_bom_rules(f):
    s = f["s"]
    base = {"product_id": f["table"]["id"], "output_qty": 2, "labour_per_unit": 1000, "overhead_per_unit": 500, "scrap_item_id": f["chips"]["id"], "scrap_per_unit": 3,
            "components": [{"item_id": f["wood"]["id"], "qty": 10, "wastage_pct": 10}, {"item_id": f["glue"]["id"], "qty": 1}]}
    # self component
    bad = {**base, "components": [{"item_id": f["table"]["id"], "qty": 1}]}
    assert s.post(f"{API}/mfg/boms", json=bad).status_code == 400
    # duplicate component
    dup = {**base, "components": [{"item_id": f["wood"]["id"], "qty": 1}, {"item_id": f["wood"]["id"], "qty": 2}]}
    assert s.post(f"{API}/mfg/boms", json=dup).status_code == 400
    r = s.post(f"{API}/mfg/boms", json=base)
    assert r.status_code == 200, r.text
    b = r.json()
    # per unit wood = 10*1.1/2 = 5.5 cft * 1000 = 5500 ; glue 0.5*300=150
    assert b["material_cost_per_unit"] == 5650 and b["std_cost_per_unit"] == 7150 and b["version"] == 1
    assert s.post(f"{API}/mfg/boms", json=base).status_code == 400
    e = s.put(f"{API}/mfg/boms/{b['id']}", json={**base, "labour_per_unit": 1200})
    assert e.status_code == 200 and e.json()["version"] == 2 and e.json()["std_cost_per_unit"] == 7350
    assert any(x["id"] == b["id"] and x["version"] == 2 for x in s.get(f"{API}/mfg/boms").json())
    f["bom"] = b["id"]


def test_mrp_preview(f):
    s = f["s"]
    r = s.post(f"{API}/mfg/mrp", json={"name": "x", "lines": [{"bom_id": f["bom"], "qty": 20, "due_date": TODAY}]}).json()
    m = {x["name"]: x for x in r["materials"]}
    assert m["Teak wood"]["required"] == 110 and m["Teak wood"]["shortage"] == 10 and m["Glue"]["shortage"] == 0


def test_order_guards_and_journal_path(f):
    s = f["s"]
    o = s.post(f"{API}/mfg/orders", json={"bom_id": f["bom"], "qty": 4, "start_date": TODAY, "due_date": TODAY})
    assert o.status_code == 200, o.text
    o = o.json()
    oid = o["id"]
    assert o["number"].startswith("MO/") and o["status"] == "planned"
    assert s.post(f"{API}/mfg/orders", json={"bom_id": f["bom"], "qty": 1, "start_date": TODAY, "due_date": "2020-01-01"}).status_code == 400
    # more than on hand
    assert s.post(f"{API}/mfg/orders/{oid}/issue", json={"date": TODAY, "lines": [{"item_id": f["wood"]["id"], "qty": 500}]}).status_code == 400
    # not order material
    assert s.post(f"{API}/mfg/orders/{oid}/issue", json={"date": TODAY, "lines": [{"item_id": f["chips"]["id"], "qty": 1}]}).status_code == 400
    r = s.post(f"{API}/mfg/orders/{oid}/issue", json={"date": TODAY, "lines": [{"item_id": f["wood"]["id"], "qty": 22}, {"item_id": f["glue"]["id"], "qty": 2}]})
    assert r.status_code == 200 and r.json()["status"] == "in_progress"
    # return more than left
    assert s.post(f"{API}/mfg/orders/{oid}/return", json={"date": TODAY, "lines": [{"item_id": f["wood"]["id"], "qty": 30}]}).status_code == 400
    # future produce
    assert s.post(f"{API}/mfg/orders/{oid}/produce", json={"date": FUT, "good_qty": 1}).status_code == 400
    # produce 2 via journal (no paid-from): wood 11, glue 1 consumed -> 11000+300=11300 ; labour 2400 overhead 1000 ; scrap 6 kg*10=60
    r = s.post(f"{API}/mfg/orders/{oid}/produce", json={"date": TODAY, "good_qty": 2, "scrap_qty": 6, "labour": 2400, "overhead": 1000, "qc_status": "passed"})
    assert r.status_code == 200, r.text
    e = r.json()["entries"][-1]
    assert (e["material_cost"], e["scrap_value"], e["fg_value"], e["cost_per_unit"]) == (11300, 60, 14640, 7320)
    assert e["voucher_no"]
    led = {l["name"]: l for l in s.get(f"{API}/ledgers").json()}
    assert "Wages & Overheads Payable" in led and "Manufacturing Wages" in led and "Factory Overheads" in led
    v = DB.vouchers.find_one({"business_id": f["bid"], "voucher_no": e["voucher_no"]})
    assert v["voucher_type"] == "journal"
    tb = s.get(f"{API}/reports/trial-balance", params={"to_date": "2027-03-31"}).json()
    assert tb["balanced"] is True
    # WIP = 11000+600 issued - 11300 consumed = 11300? wood 22000 + glue 600 = 22600 issued, consumed 11300 -> WIP 11300
    dash = s.get(f"{API}/mfg/dashboard", params=FY).json()
    assert dash["stock"]["wip"] == 11300, dash["stock"]
    fa = s.get(f"{API}/reports/final-accounts", params={"to_date": TODAY, "from_date": "2026-04-01"})
    assert fa.status_code == 200, fa.text
    f["oid"] = oid
    f["fa_text"] = fa.text


def test_final_accounts_closing_stock_includes_wip(f):
    s = f["s"]
    items = s.get(f"{API}/stock-items").json()
    expected = round(items["total_value"] + 11300, 2)
    # closing stock figure should appear in final accounts payload
    assert str(int(expected)) in f["fa_text"].replace(",", ""), f"closing stock {expected} not found in final accounts"


def test_stock_movements_show_mfg(f):
    s = f["s"]
    mv = s.get(f"{API}/stock-items/{f['wood']['id']}/movements").json()
    kinds = [r["voucher_type"] for r in mv["rows"]]
    assert "issue" in kinds and mv["closing"] == 78
    mt = s.get(f"{API}/stock-items/{f['table']['id']}/movements").json()
    assert "fg_receipt" in [r["voucher_type"] for r in mt["rows"]] and mt["closing"] == 2


def test_complete_and_close(f):
    s, oid = f["s"], f["oid"]
    r = s.post(f"{API}/mfg/orders/{oid}/produce", json={"date": TODAY, "good_qty": 1, "rejected_qty": 1})
    assert r.status_code == 200 and r.json()["status"] == "completed"
    # produce on completed order should be refused
    assert s.post(f"{API}/mfg/orders/{oid}/produce", json={"date": TODAY, "good_qty": 1}).status_code == 400
    c = s.post(f"{API}/mfg/orders/{oid}/close", json={"date": TODAY}).json()
    assert c["status"] == "closed"
    assert s.get(f"{API}/mfg/dashboard", params=FY).json()["stock"]["wip"] == 0
    assert s.get(f"{API}/reports/trial-balance", params={"to_date": "2027-03-31"}).json()["balanced"] is True


def test_plan_create_orders_once(f):
    s = f["s"]
    p = s.post(f"{API}/mfg/plans", json={"name": "TEST plan", "lines": [{"bom_id": f["bom"], "qty": 2, "due_date": TODAY}]}).json()
    with cf.ThreadPoolExecutor(4) as ex:
        codes = [r.status_code for r in ex.map(lambda _: s.post(f"{API}/mfg/plans/{p['id']}/orders"), range(4))]
    assert sorted(codes) == [200, 400, 400, 400], codes
    assert len([o for o in s.get(f"{API}/mfg/orders").json() if o.get("plan_id") == p["id"]]) == 1


def test_parallel_issue_same_req_id(f):
    s = f["s"]
    oid = s.post(f"{API}/mfg/orders", json={"bom_id": f["bom"], "qty": 1, "start_date": TODAY, "due_date": TODAY}).json()["id"]
    body = {"date": TODAY, "lines": [{"item_id": f["glue"]["id"], "qty": 0.5}], "req_id": uuid.uuid4().hex}
    with cf.ThreadPoolExecutor(4) as ex:
        codes = [r.status_code for r in ex.map(lambda _: s.post(f"{API}/mfg/orders/{oid}/issue", json=body), range(4))]
    assert sorted(codes) == [200, 409, 409, 409], codes


def test_jobwork_different_item_and_gst(f):
    s = f["s"]
    v = s.post(f"{API}/erp/parties", json={"kind": "vendor", "company_name": "TEST Polisher", "state": "27-Maharashtra"}).json()
    before = {i["name"]: i for i in s.get(f"{API}/stock-items").json()["items"]}["Teak wood"]["on_hand"]
    j = s.post(f"{API}/mfg/jobwork", json={"vendor_ledger_id": v["ledger_id"], "date": TODAY, "lines": [{"item_id": f["wood"]["id"], "qty": 4}],
                                            "process": "Polishing", "receive_item_id": f["polished"]["id"], "expected_qty": 8})
    assert j.status_code == 200, j.text
    j = j.json()
    assert j["sent_value"] == 4000
    after = {i["name"]: i for i in s.get(f"{API}/stock-items").json()["items"]}["Teak wood"]["on_hand"]
    assert round(before - after, 3) == 4
    assert s.get(f"{API}/mfg/dashboard", params=FY).json()["stock"]["with_job_workers"] == 4000
    # non-creditor vendor refused
    cash = [l for l in s.get(f"{API}/ledgers").json() if l["group"] == "cash"][0]["id"]
    assert s.post(f"{API}/mfg/jobwork", json={"vendor_ledger_id": cash, "date": TODAY, "lines": [{"item_id": f["wood"]["id"], "qty": 1}],
                                              "process": "x", "receive_item_id": f["polished"]["id"], "expected_qty": 1}).status_code == 400
    # partial receive 4 of 8, no charges
    r = s.post(f"{API}/mfg/jobwork/{j['id']}/receive", json={"date": TODAY, "qty": 4}).json()
    assert r["status"] == "with_job_worker" and r["receipts"][0]["value"] == 2000
    r = s.post(f"{API}/mfg/jobwork/{j['id']}/receive", json={"date": TODAY, "qty": 4, "charges": 1000, "bill_no": "PB-9", "gst_rate": 18, "gst_type": "intra"}).json()
    assert r["status"] == "received" and r["receipts"][1]["value"] == 3000
    vo = DB.vouchers.find_one({"business_id": f["bid"], "voucher_type": "purchase", "reference_no": "PB-9"})
    assert vo and round(vo.get("total_amount", vo.get("amount", 0)) or sum(e["credit"] for e in vo["entries"]), 2) == 1180, vo
    st = {i["name"]: i for i in s.get(f"{API}/stock-items").json()["items"]}["Polished panel"]
    assert st["on_hand"] == 8 and st["avg_cost"] == 625
    assert s.get(f"{API}/reports/trial-balance", params={"to_date": "2027-03-31"}).json()["balanced"] is True


def test_reports_entries_filter(f):
    s = f["s"]
    assert len(s.get(f"{API}/mfg/entries", params={"from_date": TODAY, "to_date": TODAY}).json()) == 2
    assert s.get(f"{API}/mfg/entries", params={"from_date": "2020-01-01", "to_date": "2020-12-31"}).json() == []
    d = s.get(f"{API}/mfg/dashboard", params=FY).json()
    assert d["period"]["good_qty"] == 3 and d["period"]["rejected_qty"] == 1 and d["by_product"][0]["product"] == "Teak Table"


# ---- construction double-click safety ----
@pytest.fixture(scope="module")
def con():
    s, bid = _signup("construction")
    c = s.post(f"{API}/erp/parties", json={"kind": "client", "company_name": "TEST PWD", "state": "27-Maharashtra"}).json()
    p = s.post(f"{API}/erp/projects", json={"name": "TEST Site", "client_id": c["id"], "contract_value": 100000}).json()
    yield {"s": s, "pid": p["id"], "bid": bid}
    _cleanup(bid)


def test_con_safety(con):
    s, pid = con["s"], con["pid"]
    b = s.post(f"{API}/con/boq", json={"project_id": pid, "description": "PCC", "unit": "cum", "qty": 100, "rate": 5000}).json()
    assert s.post(f"{API}/con/measurements", json={"boq_id": b["id"], "date": FUT, "qty": 5}).status_code == 400
    assert s.post(f"{API}/con/measurements", json={"boq_id": b["id"], "date": TODAY, "qty": 5}).status_code == 200
    body = {"project_id": pid, "date": TODAY, "upto_date": TODAY}
    with cf.ThreadPoolExecutor(5) as ex:
        codes = [r.status_code for r in ex.map(lambda _: s.post(f"{API}/con/ra-bills", json=body), range(5))]
    assert codes.count(200) == 1 and all(c in (200, 400, 409) for c in codes), codes
    assert len([r for r in s.get(f"{API}/con/ra-bills", params={"project_id": pid}).json() if r["status"] == "draft"]) == 1
    w = s.post(f"{API}/con/workers", json={"name": "TEST Mason", "daily_wage": 800}).json()
    att = {"project_id": pid, "date": TODAY, "rows": [{"worker_id": w["id"], "status": "P"}]}
    with cf.ThreadPoolExecutor(5) as ex:
        codes = [r.status_code for r in ex.map(lambda _: s.post(f"{API}/con/attendance", json=att), range(5))]
    assert all(c == 200 for c in codes), codes
    assert DB.con_attendance.count_documents({"business_id": con["bid"], "worker_id": w["id"], "date": TODAY}) == 1
    assert s.post(f"{API}/con/attendance", json={**att, "rows": [{"worker_id": "nope", "status": "P"}]}).status_code == 400
    assert s.delete(f"{API}/con/boq/unknown").status_code == 404
