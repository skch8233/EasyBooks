"""Round 37 Phase 3 part 2: Event Management - budgets, vendor bookings, bills, client invoice/advance, profit, module gate."""
import os
import uuid
from datetime import date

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


@pytest.fixture(scope="module")
def s():
    em = f"r37ev{U}@test.in"
    r = requests.post(f"{API}auth/signup", json={"business_name": f"TEST_37EV {U}", "name": "Owner", "email": em, "password": "Test@1234", "state": "27-Maharashtra", "industry_type": "events"})
    assert r.status_code == 200, r.text
    C["emails"].append(em); C["bids"].append(r.json()["user"]["business_id"])
    x = requests.Session()
    x.headers.update({"Authorization": f"Bearer {r.json()['token']}"})
    return x


def led(s, name, group):
    r = s.post(f"{API}ledgers", json={"name": name, "group": group})
    assert r.status_code == 200, r.text
    return r.json()["id"]


def money(s):
    return next(l["id"] for l in s.get(f"{API}ledgers").json() if l["group"] in ("cash", "bank"))


def test_industry_and_module(s):
    assert s.get(f"{API}industry").json()["label"] == "Event Management"
    m = s.get(f"{API}modules").json()["modules"]
    assert m["events"]["on"] is True and "construction" not in m



def test_event_flow(s):
    cl, cat, dec = led(s, "Mehta Family", "sundry_debtors"), led(s, "Annapurna Caterers", "sundry_creditors"), led(s, "Bloom Decor", "sundry_creditors")
    assert s.post(f"{API}events", json={"name": "X", "client_ledger_id": cat, "event_date": T}).status_code == 400
    assert s.post(f"{API}events", json={"name": "X", "client_ledger_id": cl, "event_date": T, "budget": [{"category": "Decor", "amount": 1}, {"category": "decor", "amount": 2}]}).status_code == 400
    r = s.post(f"{API}events", json={"name": "Mehta Wedding", "client_ledger_id": cl, "event_date": T, "venue": "Lawn", "guests": 400, "quoted_amount": 500000,
                                     "budget": [{"category": "Catering", "amount": 300000}, {"category": "Decor", "amount": 100000}]})
    assert r.status_code == 200, r.text
    ev = r.json()
    assert ev["code"].startswith("EVT/")
    b1 = s.post(f"{API}events/{ev['id']}/bookings", json={"vendor_ledger_id": cat, "category": "Catering", "description": "Buffet", "amount": 280000, "booking_date": T}).json()
    b2 = s.post(f"{API}events/{ev['id']}/bookings", json={"vendor_ledger_id": dec, "category": "Decor", "description": "Stage", "amount": 110000, "booking_date": T}).json()
    assert s.post(f"{API}events/{ev['id']}/bookings", json={"vendor_ledger_id": cl, "category": "Decor", "description": "x", "amount": 1, "booking_date": T}).status_code == 400
    r = s.post(f"{API}events/bookings/{b2['id']}/bill", json={"bill_no": "BD-1", "date": T, "advance_paid": 50000, "money_ledger_id": money(s)})
    assert r.status_code == 200, r.text
    assert r.json()["bill_total"] == 129800
    assert s.post(f"{API}events/bookings/{b2['id']}/bill", json={"bill_no": "BD-2", "date": T}).status_code == 400
    assert s.post(f"{API}events/bookings/{b2['id']}/cancel").status_code == 400
    r = s.post(f"{API}events/{ev['id']}/invoice", json={"date": T, "lines": [{"description": "Event management", "amount": 500000, "gst_rate": 18}]})
    assert r.status_code == 200 and r.json()["total"] == 590000
    assert s.post(f"{API}events/{ev['id']}/receipt", json={"date": T, "amount": 200000, "money_ledger_id": money(s)}).status_code == 200
    d = s.get(f"{API}events/{ev['id']}").json()
    p = d["pnl"]
    assert p["income"] == 500000 and p["billed_cost"] == 110000 and p["committed_cost"] == 280000 and p["profit"] == 110000 and p["margin"] == 22.0
    assert p["received"] == 200000 and p["client_due"] == 390000
    rows = {x["category"]: x for x in p["budget_rows"]}
    assert rows["Decor"]["over"] is True and rows["Catering"]["variance"] == 20000
    assert {x["voucher_type"] for x in d["documents"]} == {"purchase", "payment", "sales", "receipt"}
    assert s.post(f"{API}events/bookings/{b1['id']}/cancel").status_code == 200
    assert s.get(f"{API}events").json()[0]["pnl"]["profit"] == 390000
    # client cannot change once billed
    other = led(s, "Other Client", "sundry_debtors")
    assert s.put(f"{API}events/{ev['id']}", json={"name": "Mehta Wedding", "client_ledger_id": other, "event_date": T}).status_code == 400
    assert s.put(f"{API}events/{ev['id']}", json={"name": "Mehta Wedding Reception", "client_ledger_id": cl, "event_date": T, "status": "Completed"}).status_code == 200


def test_module_off_blocks_server(s):
    assert s.put(f"{API}modules", json={"modules": {"events": False}}).status_code == 200
    r = s.get(f"{API}events")
    assert r.status_code == 403 and "switched off" in r.text
    s.put(f"{API}modules", json={"modules": {"events": True}})
    assert s.get(f"{API}events").status_code == 200


def test_cancelled_event_booking_cannot_be_billed(s):
    cl, ven = led(s, "Gala Client", "sundry_debtors"), led(s, "Gala Sound", "sundry_creditors")
    ev = s.post(f"{API}events", json={"name": "Gala", "client_ledger_id": cl, "event_date": T}).json()
    bk = s.post(f"{API}events/{ev['id']}/bookings", json={"vendor_ledger_id": ven, "category": "Sound & light", "description": "DJ", "amount": 1000, "booking_date": T}).json()
    assert s.put(f"{API}events/{ev['id']}", json={"name": "Gala", "client_ledger_id": cl, "event_date": T, "status": "Cancelled"}).status_code == 200
    r = s.post(f"{API}events/bookings/{bk['id']}/bill", json={"bill_no": "S-1", "date": T})
    assert r.status_code == 400 and "cancelled" in r.text
