"""Round 37 Phase 3 part 3 edge probes: hotel KOT/bill/stay edge cases, viewer write block, non-hotel 403."""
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
D = lambda n: (date.today() + timedelta(days=n)).isoformat()


@pytest.fixture(scope="module", autouse=True)
def cleanup():
    yield
    for c in DB.list_collection_names():
        DB[c].delete_many({"business_id": {"$in": C["bids"]}})
    DB.businesses.delete_many({"id": {"$in": C["bids"]}})
    DB.users.delete_many({"email": {"$in": C["emails"]}})


def signup(ind):
    em = f"r37he{ind[:2]}{U}@test.in"
    r = requests.post(f"{API}auth/signup", json={"business_name": f"TEST_37HE {U}", "name": "Owner", "email": em, "password": "Test@1234",
                                                 "state": "27-Maharashtra", "industry_type": ind})
    assert r.status_code == 200, r.text
    C["emails"].append(em); C["bids"].append(r.json()["user"]["business_id"])
    x = requests.Session()
    x.headers.update({"Authorization": f"Bearer {r.json()['token']}"})
    return x


@pytest.fixture(scope="module")
def s():
    return signup("hotel")


@pytest.fixture(scope="module")
def setup(s):
    m = s.post(f"{API}hotel/menu", json={"name": "Dal", "price": 200}).json()
    t = s.post(f"{API}hotel/tables", json={"name": "E1"}).json()
    r = s.post(f"{API}hotel/rooms", json={"number": "301", "tariff": 3000}).json()
    money = next(l["id"] for l in s.get(f"{API}ledgers").json() if l["group"] in ("cash", "bank"))
    return {"m": m, "t": t, "r": r, "money": money}


def test_non_hotel_403():
    w = signup("retail")
    for p in ("hotel/menu", "hotel/tables", "hotel/kots", "hotel/rooms", "hotel/stays"):
        assert w.get(f"{API}{p}").status_code == 403, p
    assert w.post(f"{API}hotel/menu", json={"name": "x", "price": 1}).status_code == 403


def test_bill_with_pending_kot_and_kot_on_billed(s, setup):
    o = s.post(f"{API}hotel/orders", json={"table_id": setup["t"]["id"]}).json()
    k = s.post(f"{API}hotel/orders/{o['id']}/kot", json={"items": [{"menu_id": setup["m"]["id"], "qty": 1}]}).json()
    r = s.post(f"{API}hotel/orders/{o['id']}/bill", json={"date": T, "money_ledger_id": setup["money"]})
    assert r.status_code == 400 and "kitchen" in r.text.lower()
    s.post(f"{API}hotel/kots/{k['id']}/status", json={"status": "preparing"})
    assert s.post(f"{API}hotel/orders/{o['id']}/bill", json={"date": T, "money_ledger_id": setup["money"]}).status_code == 400
    s.post(f"{API}hotel/kots/{k['id']}/status", json={"status": "ready"})
    r = s.post(f"{API}hotel/orders/{o['id']}/bill", json={"date": T, "money_ledger_id": setup["money"]})
    assert r.status_code == 200, r.text
    assert r.json()["totals"]["total"] == 210.0
    r = s.post(f"{API}hotel/orders/{o['id']}/kot", json={"items": [{"menu_id": setup["m"]["id"], "qty": 1}]})
    assert r.status_code == 400 and "billed" in r.text
    # served after bill still allowed; cancel not
    assert s.post(f"{API}hotel/kots/{k['id']}/status", json={"status": "served"}).status_code == 200
    assert s.post(f"{API}hotel/kots/{k['id']}/status", json={"status": "cancelled"}).status_code == 400


def test_takeaway_and_credit_needs_debtor(s, setup):
    o = s.post(f"{API}hotel/orders", json={"table_id": ""}).json()
    assert o["table_name"] == "Takeaway"
    k = s.post(f"{API}hotel/orders/{o['id']}/kot", json={"items": [{"menu_id": setup["m"]["id"], "qty": 2}]}).json()
    for st in ("preparing", "ready"):
        s.post(f"{API}hotel/kots/{k['id']}/status", json={"status": st})
    assert s.post(f"{API}hotel/orders/{o['id']}/bill", json={"date": T, "mode": "credit", "party_ledger_id": setup["money"]}).status_code == 400
    assert s.post(f"{API}hotel/orders/{o['id']}/bill", json={"date": T, "mode": "paid", "money_ledger_id": ""}).status_code in (400, 404)


def test_stay_edges(s, setup):
    # check-in date in future, checkout before it
    st = s.post(f"{API}hotel/stays", json={"room_id": setup["r"]["id"], "guest_name": "TEST_Guest", "check_in": D(2)}).json()
    assert s.post(f"{API}hotel/stays", json={"room_id": setup["r"]["id"], "guest_name": "X", "check_in": T}).status_code == 400
    r = s.post(f"{API}hotel/stays/{st['id']}/checkout", json={"check_out": T})
    assert r.status_code == 400 and "before check-in" in r.text
    # overpay
    r = s.post(f"{API}hotel/stays/{st['id']}/checkout", json={"check_out": D(4), "paid": 999999, "money_ledger_id": setup["money"]})
    assert r.status_code == 400
    r = s.post(f"{API}hotel/stays/{st['id']}/checkout", json={"check_out": D(4)})
    assert r.status_code == 200, r.text
    f = r.json()["folio"]
    assert f["nights"] == 2 and f["total"] == 6300.0 and f["due"] == 6300.0
    # after checkout: charge, advance, room bill rejected
    assert s.post(f"{API}hotel/stays/{st['id']}/charges", json={"date": T, "description": "x", "amount": 10}).status_code == 400
    assert s.post(f"{API}hotel/stays/{st['id']}/advance", json={"date": T, "amount": 10, "money_ledger_id": setup["money"]}).status_code == 400
    o = s.post(f"{API}hotel/orders", json={"table_id": ""}).json()
    k = s.post(f"{API}hotel/orders/{o['id']}/kot", json={"items": [{"menu_id": setup["m"]["id"], "qty": 1}]}).json()
    for x in ("preparing", "ready"):
        s.post(f"{API}hotel/kots/{k['id']}/status", json={"status": x})
    r = s.post(f"{API}hotel/orders/{o['id']}/bill", json={"date": T, "mode": "room", "stay_id": st["id"]})
    assert r.status_code == 400 and "checked out" in r.text
    assert s.get(f"{API}hotel/orders/{o['id']}").json()["status"] == "open"
    rooms = {x["number"]: x for x in s.get(f"{API}hotel/rooms").json()}
    assert rooms["301"]["status"] == "vacant"


def test_viewer_cannot_write(s, setup):
    em = f"r37hev{U}@test.in"
    r = s.post(f"{API}users", json={"name": "View", "email": em, "password": "Test@1234", "role": "viewer"})
    assert r.status_code in (200, 201), r.text
    C["emails"].append(em)
    tok = requests.post(f"{API}auth/login", json={"email": em, "password": "Test@1234"}).json()["token"]
    v = requests.Session(); v.headers.update({"Authorization": f"Bearer {tok}"})
    assert v.get(f"{API}hotel/tables").status_code == 200
    assert v.post(f"{API}hotel/menu", json={"name": "V", "price": 5}).status_code == 403
    assert v.post(f"{API}hotel/orders", json={"table_id": ""}).status_code == 403
    assert v.post(f"{API}hotel/rooms", json={"number": "V1", "tariff": 5}).status_code == 403
    o = s.post(f"{API}hotel/orders", json={"table_id": ""}).json()
    k = s.post(f"{API}hotel/orders/{o['id']}/kot", json={"items": [{"menu_id": setup["m"]["id"], "qty": 1}]}).json()
    assert v.post(f"{API}hotel/kots/{k['id']}/status", json={"status": "preparing"}).status_code == 403


def test_room_gst_threshold(s):
    a = s.post(f"{API}hotel/rooms", json={"number": "A75", "tariff": 7500}).json()
    b = s.post(f"{API}hotel/rooms", json={"number": "A76", "tariff": 7501}).json()
    rooms = {x["number"]: x for x in s.get(f"{API}hotel/rooms").json()}
    assert rooms["A75"]["gst_rate"] == 5 and rooms["A76"]["gst_rate"] == 18
    assert a["id"] and b["id"]
