"""Round 37 Phase 3 part 3: Hotel & Restaurant - menu, tables, KOT, table bill (paid / room / credit), rooms, stay, checkout bill."""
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
D = lambda n: (date.today() - timedelta(days=n)).isoformat()


@pytest.fixture(scope="module", autouse=True)
def cleanup():
    yield
    for c in DB.list_collection_names():
        DB[c].delete_many({"business_id": {"$in": C["bids"]}})
    DB.businesses.delete_many({"id": {"$in": C["bids"]}})
    DB.users.delete_many({"email": {"$in": C["emails"]}})


def signup(ind):
    em = f"r37ht{ind[:2]}{U}@test.in"
    r = requests.post(f"{API}auth/signup", json={"business_name": f"TEST_37HT {U}", "name": "Owner", "email": em, "password": "Test@1234", "state": "27-Maharashtra", "industry_type": ind})
    assert r.status_code == 200, r.text
    C["emails"].append(em); C["bids"].append(r.json()["user"]["business_id"])
    x = requests.Session()
    x.headers.update({"Authorization": f"Bearer {r.json()['token']}"})
    return x


@pytest.fixture(scope="module")
def s():
    return signup("hotel")


def money(s):
    return next(l["id"] for l in s.get(f"{API}ledgers").json() if l["group"] in ("cash", "bank"))


def test_industry_prices_and_gate(s):
    assert s.get(f"{API}industry").json()["label"] == "Hotel & Restaurant"
    assert s.get(f"{API}modules").json()["modules"]["hotel"]["on"] is True
    p = {x["key"]: x for x in requests.get(f"{API}public/plans").json()["plans"]}
    assert p["hotel_complete"]["price"] == 15000 and p["hotel_complete_multi"]["price"] == 22500
    w = signup("wholesale")
    assert w.get(f"{API}hotel/menu").status_code == 403


def test_table_kot_and_bills(s):
    m1 = s.post(f"{API}hotel/menu", json={"name": "Paneer tikka", "price": 280}).json()
    m2 = s.post(f"{API}hotel/menu", json={"name": "Butter naan", "price": 50}).json()
    assert s.post(f"{API}hotel/menu", json={"name": "paneer tikka", "price": 1}).status_code == 400
    t = s.post(f"{API}hotel/tables", json={"name": "T1"}).json()
    o = s.post(f"{API}hotel/orders", json={"table_id": t["id"], "covers": 2}).json()
    assert s.post(f"{API}hotel/orders", json={"table_id": t["id"]}).status_code == 400
    assert s.post(f"{API}hotel/orders/{o['id']}/bill", json={"date": T, "money_ledger_id": money(s)}).status_code == 400
    k1 = s.post(f"{API}hotel/orders/{o['id']}/kot", json={"items": [{"menu_id": m1["id"], "qty": 2}, {"menu_id": m2["id"], "qty": 6}]}).json()
    k2 = s.post(f"{API}hotel/orders/{o['id']}/kot", json={"items": [{"menu_id": m2["id"], "qty": 2}]}).json()
    assert {k["number"] for k in s.get(f"{API}hotel/kots").json()} >= {k1["number"], k2["number"]}
    assert s.post(f"{API}hotel/kots/{k2['id']}/status", json={"status": "cancelled"}).status_code == 200
    assert s.post(f"{API}hotel/kots/{k1['id']}/status", json={"status": "ready"}).status_code == 400
    assert s.get(f"{API}hotel/tables").json()[0]["running_total"] == 903.0
    # still cooking -> no bill
    assert s.post(f"{API}hotel/orders/{o['id']}/bill", json={"date": T, "money_ledger_id": money(s)}).status_code == 400
    for st in ("preparing", "ready"):
        assert s.post(f"{API}hotel/kots/{k1['id']}/status", json={"status": st}).status_code == 200
    r = s.post(f"{API}hotel/orders/{o['id']}/bill", json={"date": T, "discount_pct": 10, "mode": "paid", "money_ledger_id": money(s)})
    assert r.status_code == 200, r.text
    assert r.json()["totals"]["total"] == 812.7
    assert s.post(f"{API}hotel/orders/{o['id']}/bill", json={"date": T, "money_ledger_id": money(s)}).status_code == 400
    assert s.get(f"{API}hotel/tables").json()[0]["status"] == "free"
    vs = s.get(f"{API}vouchers", params={"limit": 50}).json()
    vs = vs if isinstance(vs, list) else vs.get("vouchers", vs.get("items", []))
    assert {v["voucher_type"] for v in vs} >= {"sales", "receipt"}


def test_room_stay_restaurant_to_room_and_checkout(s):
    r1 = s.post(f"{API}hotel/rooms", json={"number": "101", "tariff": 4000}).json()
    r2 = s.post(f"{API}hotel/rooms", json={"number": "201", "room_type": "Suite", "tariff": 9000}).json()
    assert s.post(f"{API}hotel/rooms", json={"number": "101", "tariff": 1}).status_code == 400
    rooms = {r["number"]: r for r in s.get(f"{API}hotel/rooms").json()}
    assert rooms["101"]["gst_rate"] == 5 and rooms["201"]["gst_rate"] == 18
    st = s.post(f"{API}hotel/stays", json={"room_id": r1["id"], "guest_name": "Ravi", "check_in": D(2)}).json()
    assert s.post(f"{API}hotel/stays", json={"room_id": r1["id"], "guest_name": "X", "check_in": T}).status_code == 400
    assert s.post(f"{API}hotel/stays/{st['id']}/charges", json={"date": T, "description": "Laundry", "amount": 500, "gst_rate": 18}).status_code == 200
    assert s.post(f"{API}hotel/stays/{st['id']}/advance", json={"date": T, "amount": 3000, "money_ledger_id": money(s)}).status_code == 200
    menu = s.get(f"{API}hotel/menu").json()
    o = s.post(f"{API}hotel/orders", json={"table_id": ""}).json()
    k = s.post(f"{API}hotel/orders/{o['id']}/kot", json={"items": [{"menu_id": menu[0]["id"], "qty": 1}]}).json()
    for x in ("preparing", "ready"):
        s.post(f"{API}hotel/kots/{k['id']}/status", json={"status": x})
    r = s.post(f"{API}hotel/orders/{o['id']}/bill", json={"date": T, "mode": "room", "stay_id": st["id"]})
    assert r.status_code == 200 and r.json()["room_no"] == "101"
    f = s.get(f"{API}hotel/stays/{st['id']}", params={"upto": T}).json()["folio"]
    # 2 nights x 4000 @5% + laundry 500 @18% + naan 50 @5% (menu sorted by category, name)
    assert f["nights"] == 2 and f["taxable"] == 8000 + 500 + menu[0]["price"]
    assert s.post(f"{API}hotel/stays/{st['id']}/checkout", json={"check_out": T, "paid": 999999, "money_ledger_id": money(s)}).status_code == 400
    r = s.post(f"{API}hotel/stays/{st['id']}/checkout", json={"check_out": T, "paid": f["balance"], "money_ledger_id": money(s)})
    assert r.status_code == 200, r.text
    assert r.json()["folio"]["due"] == 0
    assert s.post(f"{API}hotel/stays/{st['id']}/charges", json={"date": T, "description": "x", "amount": 1}).status_code == 400
    assert {x["number"]: x for x in s.get(f"{API}hotel/rooms").json()}["101"]["status"] == "vacant"
    assert r2["tariff"] == 9000


def test_restaurant_on_room_bill_goes_to_restaurant_sales(s):
    rm = s.post(f"{API}hotel/rooms", json={"number": "301", "tariff": 3000}).json()
    st = s.post(f"{API}hotel/stays", json={"room_id": rm["id"], "guest_name": "Asha", "check_in": D(1)}).json()
    m = s.get(f"{API}hotel/menu").json()[0]
    o = s.post(f"{API}hotel/orders", json={"table_id": ""}).json()
    k = s.post(f"{API}hotel/orders/{o['id']}/kot", json={"items": [{"menu_id": m["id"], "qty": 2}]}).json()
    for x in ("preparing", "ready"):
        s.post(f"{API}hotel/kots/{k['id']}/status", json={"status": x})
    assert s.post(f"{API}hotel/orders/{o['id']}/bill", json={"date": T, "mode": "room", "stay_id": st["id"]}).status_code == 200
    r = s.post(f"{API}hotel/stays/{st['id']}/checkout", json={"check_out": T})
    assert r.status_code == 200, r.text
    exp = round(3000 * 1.05 + 2 * m["price"] * 1.05, 2)
    assert r.json()["folio"]["total"] == exp and r.json()["folio"]["due"] == exp
    led = {l["id"]: l["name"] for l in s.get(f"{API}ledgers").json()}
    vs = DB.vouchers.find({"business_id": C["bids"][0], "voucher_type": "sales", "reference_no": st["number"]})
    accts = {led.get(e["ledger_id"]) for v in vs for e in v["entries"] if e.get("credit")}
    assert {"Room Revenue", "Restaurant Sales"} <= accts
