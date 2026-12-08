"""Round 30: named stock locations and transfers (factory <-> godown), location-aware sales, cancel, main-location switch, backup."""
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
    DB.businesses.delete_many({"id": {"$in": CREATED["bids"]}})
    DB.users.delete_many({"email": {"$in": CREATED["emails"]}})


def signup(tag="loc", industry="services"):
    em = f"t30{tag}{U}@test.in"
    r = requests.post(f"{API}/auth/signup", json={"business_name": f"TEST_30 {tag}", "name": "Owner", "email": em, "password": "Test@1234",
                                                  "state": "27-Maharashtra", "industry_type": industry}).json()
    CREATED["bids"].append(r["user"]["business_id"]); CREATED["emails"].append(em)
    s = requests.Session()
    s.headers.update({"Authorization": f"Bearer {r['token']}"})
    return s


@pytest.fixture(scope="module")
def S():
    s = signup()
    fy = [f for f in s.get(f"{API}/financial-years").json() if f.get("is_active")][0]
    d = fy["start_date"][:8]
    led = lambda n, g: s.post(f"{API}/ledgers", json={"name": f"{n} {U}", "group": g}).json()
    item = s.post(f"{API}/stock-items", json={"name": f"Steel Rod {U}", "unit": "Kg", "opening_qty": 100, "opening_rate": 10, "gst_rate": 18}).json()
    return {"s": s, "d": d, "item": item, "cust": led("Cust", "sundry_debtors"), "sales": led("Sales GST", "sales")}


def _sum(s, item_id):
    j = s.get(f"{API}/stock-locations/summary").json()
    r = next(x for x in j["rows"] if x["item_id"] == item_id)
    return {l["name"]: r["qty"][l["id"]] for l in j["locations"]}, r, j


def _sale(S, loc, qty, day="05"):
    return S["s"].post(f"{API}/vouchers", json={"voucher_type": "sales", "date": f"{S['d']}{day}", "party_ledger_id": S["cust"]["id"], "account_ledger_id": S["sales"]["id"],
                                                "gst_type": "intra", "location_id": loc, "items": [{"item_id": S["item"]["id"], "description": "", "qty": qty, "rate": 20, "gst_rate": 18}]})


def test_locations_and_transfer(S):
    s = S["s"]
    ls = s.get(f"{API}/stock-locations").json()
    assert len(ls) == 1 and ls[0]["is_main"] and ls[0]["name"] == "Main Location"
    fac = s.put(f"{API}/stock-locations/{ls[0]['id']}", json={"name": "Factory", "kind": "factory"}).json()
    god = s.post(f"{API}/stock-locations", json={"name": "Godown A", "kind": "godown", "address": "Bhiwandi"}).json()
    assert s.post(f"{API}/stock-locations", json={"name": "godown a"}).status_code == 400
    S.update(fac=fac, god=god)
    t = s.post(f"{API}/stock-locations/transfers", json={"date": f"{S['d']}02", "from_location_id": fac["id"], "to_location_id": god["id"],
                                                         "lines": [{"item_id": S["item"]["id"], "qty": 60}], "vehicle_no": "mh04ab1234"})
    assert t.status_code == 200, t.text
    assert t.json()["number"] == "TRF/0001" and t.json()["vehicle_no"] == "MH04AB1234"
    S["t1"] = t.json()
    q, r, j = _sum(s, S["item"]["id"])
    assert q == {"Factory": 40, "Godown A": 60} and r["total"] == 100 and r["value"] == 1000
    it = next(x for x in s.get(f"{API}/stock-items").json()["items"] if x["id"] == S["item"]["id"])
    assert it["on_hand"] == 100
    bad = s.post(f"{API}/stock-locations/transfers", json={"date": f"{S['d']}03", "from_location_id": god["id"], "to_location_id": fac["id"],
                                                           "lines": [{"item_id": S["item"]["id"], "qty": 70}]})
    assert bad.status_code == 400 and "Only 60" in bad.text
    same = s.post(f"{API}/stock-locations/transfers", json={"date": f"{S['d']}03", "from_location_id": god["id"], "to_location_id": god["id"],
                                                            "lines": [{"item_id": S["item"]["id"], "qty": 1}]})
    assert same.status_code == 400
    early = s.post(f"{API}/stock-locations/transfers", json={"date": f"{S['d']}01", "from_location_id": god["id"], "to_location_id": fac["id"],
                                                             "lines": [{"item_id": S["item"]["id"], "qty": 5}]})
    assert early.status_code == 400


def test_sales_from_location(S):
    s = S["s"]
    assert _sale(S, S["god"]["id"], 50).status_code == 200
    r = _sale(S, S["god"]["id"], 20)
    assert r.status_code == 400 and "Godown A" in r.text
    assert _sale(S, None, 5).status_code == 200
    q, _, _ = _sum(s, S["item"]["id"])
    assert q == {"Factory": 35, "Godown A": 10}
    mv = s.get(f"{API}/stock-items/{S['item']['id']}/movements").json()
    assert {r["location"] for r in mv["rows"]} == {"Factory", "Godown A"} and mv["closing"] == 45
    assert any(r["voucher_type"] == "transfer" and r["voucher_no"] == "TRF/0001" for r in mv["rows"])


def test_transfer_back_and_cancel(S):
    s = S["s"]
    t2 = s.post(f"{API}/stock-locations/transfers", json={"date": f"{S['d']}06", "from_location_id": S["god"]["id"], "to_location_id": S["fac"]["id"],
                                                          "lines": [{"item_id": S["item"]["id"], "qty": 10}]}).json()
    assert t2["number"] == "TRF/0002"
    c = s.post(f"{API}/stock-locations/transfers/{S['t1']['id']}/cancel")
    assert c.status_code == 400 and "already been used" in c.text
    assert s.post(f"{API}/stock-locations/transfers/{t2['id']}/cancel").status_code == 200
    assert s.post(f"{API}/stock-locations/transfers/{t2['id']}/cancel").status_code == 400
    q, _, _ = _sum(s, S["item"]["id"])
    assert q == {"Factory": 35, "Godown A": 10}
    lst = s.get(f"{API}/stock-locations/transfers", params={"location_id": S["god"]["id"]}).json()
    assert [x["status"] for x in lst] == ["cancelled", "active"]
    assert DB.audit_logs.count_documents({"entity": "stock_transfer", "entity_id": t2["id"]}) == 2


def test_main_switch_delete_backup(S):
    s = S["s"]
    assert s.delete(f"{API}/stock-locations/{S['god']['id']}").status_code == 400
    assert s.delete(f"{API}/stock-locations/{S['fac']['id']}").status_code == 400
    assert s.post(f"{API}/stock-locations/{S['god']['id']}/main").status_code == 200
    q, _, _ = _sum(s, S["item"]["id"])
    assert q == {"Factory": 35, "Godown A": 10}
    empty = s.post(f"{API}/stock-locations", json={"name": "Shop 2", "kind": "shop"}).json()
    assert s.delete(f"{API}/stock-locations/{empty['id']}").json() == {"ok": True}
    b = s.get(f"{API}/admin/backup")
    if b.status_code == 200:
        cols = b.json()["collections"]
        assert len(cols["stock_transfers"]) == 2 and len(cols["stock_locations"]) == 2 and cols["stock_moves"]
