"""Round 37 Phase 3 iteration 59: Event Management + MSME edge cases (orphan voucher on over-payment, cross-tenant, 0 agreed days, public pricing)."""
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


@pytest.fixture(scope="module", autouse=True)
def cleanup():
    yield
    for c in DB.list_collection_names():
        DB[c].delete_many({"business_id": {"$in": C["bids"]}})
    DB.businesses.delete_many({"id": {"$in": C["bids"]}})
    DB.users.delete_many({"email": {"$in": C["emails"]}})


def signup(tag, industry):
    em = f"r37ee{tag}{U}@test.in"
    r = requests.post(f"{API}auth/signup", json={"business_name": f"TEST_37EE {tag} {U}", "name": "Owner", "email": em, "password": "Test@1234",
                                                 "state": "27-Maharashtra", "industry_type": industry})
    assert r.status_code == 200, r.text
    C["emails"].append(em); C["bids"].append(r.json()["user"]["business_id"])
    x = requests.Session()
    x.headers.update({"Authorization": f"Bearer {r.json()['token']}"})
    return x


@pytest.fixture(scope="module")
def s():
    return signup("a", "events")


def led(s, name, group, **kw):
    r = s.post(f"{API}ledgers", json={"name": name, "group": group, **kw})
    assert r.status_code == 200, r.text
    return r.json()["id"]


def money(s):
    return next(l["id"] for l in s.get(f"{API}ledgers").json() if l["group"] in ("cash", "bank"))


def mk_event(s, cl, **kw):
    r = s.post(f"{API}events", json={"name": "TEST_Ev", "client_ledger_id": cl, "event_date": T, **kw})
    assert r.status_code == 200, r.text
    return r.json()


# Over-payment on bill must not leave an orphan purchase voucher
def test_overpayment_no_orphan_voucher(s):
    cl, ven = led(s, "Cl OP", "sundry_debtors"), led(s, "Ven OP", "sundry_creditors")
    ev = mk_event(s, cl)
    b = s.post(f"{API}events/{ev['id']}/bookings", json={"vendor_ledger_id": ven, "category": "Venue", "description": "Hall", "amount": 1000, "booking_date": T}).json()
    r = s.post(f"{API}events/bookings/{b['id']}/bill", json={"bill_no": "OP-1", "date": T, "advance_paid": 99999, "money_ledger_id": money(s)})
    assert r.status_code == 400
    d = s.get(f"{API}events/{ev['id']}").json()
    assert d["documents"] == [], f"orphan vouchers left after 400: {d['documents']}"
    # retry with same bill no must work
    r = s.post(f"{API}events/bookings/{b['id']}/bill", json={"bill_no": "OP-1", "date": T})
    assert r.status_code == 200, r.text


# Bad inputs
def test_validation(s):
    cl = led(s, "Cl V", "sundry_debtors")
    assert s.post(f"{API}events", json={"name": "X", "client_ledger_id": cl, "event_date": "2026/01/01"}).status_code == 422
    assert s.post(f"{API}events", json={"name": "X", "client_ledger_id": cl, "event_date": T, "end_date": "2000-01-01"}).status_code == 400
    assert s.get(f"{API}events/nope").status_code == 404
    assert s.post(f"{API}events/bookings/nope/cancel").status_code == 404
    ev = mk_event(s, cl)
    assert s.post(f"{API}events/{ev['id']}/invoice", json={"date": T, "lines": []}).status_code == 422
    assert s.post(f"{API}events/{ev['id']}/receipt", json={"date": T, "amount": 10, "money_ledger_id": cl}).status_code == 400
    assert s.get(f"{API}events/categories").json()[0] == "Venue"


# Cancelled event blocks bookings and invoices
def test_cancelled_event(s):
    cl = led(s, "Cl C", "sundry_debtors")
    ven = led(s, "Ven C", "sundry_creditors")
    ev = mk_event(s, cl, status="Cancelled")
    assert s.post(f"{API}events/{ev['id']}/bookings", json={"vendor_ledger_id": ven, "category": "Venue", "description": "x", "amount": 1, "booking_date": T}).status_code == 400
    assert s.post(f"{API}events/{ev['id']}/invoice", json={"date": T, "lines": [{"description": "x", "amount": 1}]}).status_code == 400
    assert len(s.get(f"{API}events?status=Cancelled").json()) >= 1


# Tenant isolation
def test_cross_tenant(s):
    cl = led(s, "Cl X", "sundry_debtors")
    ev = mk_event(s, cl)
    o = signup("b", "events")
    assert o.get(f"{API}events/{ev['id']}").status_code == 404
    assert o.post(f"{API}events/{ev['id']}/invoice", json={"date": T, "lines": [{"description": "x", "amount": 1}]}).status_code == 404
    assert all(e["id"] != ev["id"] for e in o.get(f"{API}events").json())


# Non-event industry: module not available
def test_wholesale_no_events():
    w = signup("w", "wholesale")
    m = w.get(f"{API}modules").json()["modules"]
    print("wholesale events module:", m.get("events"))
    assert w.get(f"{API}events").status_code in (403, 404)


# MSME ledger rules
def test_msme_ledger_rules():
    w = signup("m", "wholesale")
    base = {"group": "sundry_creditors", "msme_category": "micro"}
    assert w.post(f"{API}ledgers", json={"name": "M1", **base, "msme_agreed_days": 46, "msme_written_agreement": True}).status_code in (400, 422)
    r = w.post(f"{API}ledgers", json={"name": "M2", **base, "msme_udyam": "UDYAM-MH-1-12345"})
    assert r.status_code in (400, 422) and "UDYAM-MH-01-0012345" in r.text
    r = w.post(f"{API}ledgers", json={"name": "M3", **base, "msme_udyam": " udyam-mh-01-0012345 "})
    assert r.status_code == 200 and r.json()["msme_udyam"] == "UDYAM-MH-01-0012345"


# Alerts: 15-day default vs agreed-in-writing; 0 agreed days
def test_msme_limits():
    w = signup("l", "wholesale")
    assert w.put(f"{API}modules", json={"modules": {"payables_alerts": True}}).status_code == 200
    d0 = led(w, "NoWrit", "sundry_creditors", msme_category="micro")
    d1 = led(w, "Writ30", "sundry_creditors", msme_category="small", msme_written_agreement=True, msme_agreed_days=30)
    d2 = led(w, "Writ0", "sundry_creditors", msme_category="micro", msme_written_agreement=True, msme_agreed_days=0)
    pur = next(l["id"] for l in w.get(f"{API}ledgers").json() if l["group"] == "purchase")
    bd = (date.today() - timedelta(days=20)).isoformat()
    for i, p in enumerate([d0, d1, d2]):
        r = w.post(f"{API}vouchers", json={"voucher_type": "purchase", "date": bd, "reference_no": f"B{i}", "party_ledger_id": p, "account_ledger_id": pur,
                                          "gst_type": "intra", "items": [{"description": "x", "qty": 1, "rate": 1000, "gst_rate": 18}]})
        assert r.status_code == 200, r.text
    a = w.get(f"{API}alerts/payables").json()
    m = {x["party"]: x for x in a["msme"]}
    assert m["NoWrit"]["limit_days"] == 15 and m["NoWrit"]["status"] == "overdue"
    assert m["Writ30"]["limit_days"] == 30 and m["Writ30"]["written_agreement"] is True
    print("Writ0 limit:", m["Writ0"]["limit_days"])
    assert m["Writ0"]["limit_days"] == 0, "agreed 0 days treated as 45"
    assert w.get(f"{API}alerts/payables?as_of=bad").status_code == 400
