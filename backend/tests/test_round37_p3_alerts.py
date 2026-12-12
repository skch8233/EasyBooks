"""Round 37 Phase 3 part 1: Rule 37 / MSME alerts, 40A(3) per payee per day, damaged 26AS Excel, server-side module gate."""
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
D = lambda n: (date.today() - timedelta(days=n)).isoformat()


@pytest.fixture(scope="module", autouse=True)
def cleanup():
    yield
    for c in DB.list_collection_names():
        DB[c].delete_many({"business_id": {"$in": C["bids"]}})
    DB.businesses.delete_many({"id": {"$in": C["bids"]}})
    DB.users.delete_many({"email": {"$in": C["emails"]}})


@pytest.fixture(scope="module")
def s():
    em = f"r37p3{U}@test.in"
    r = requests.post(f"{API}auth/signup", json={"business_name": f"TEST_37P3 {U}", "name": "Owner", "email": em, "password": "Test@1234", "state": "27-Maharashtra", "industry_type": "wholesale"})
    assert r.status_code == 200, r.text
    C["emails"].append(em); C["bids"].append(r.json()["user"]["business_id"])
    x = requests.Session()
    x.headers.update({"Authorization": f"Bearer {r.json()['token']}"})
    return x


def purchase(s, sup, days, rate=100):
    ls = s.get(f"{API}ledgers").json()
    pur = next(l["id"] for l in ls if l["group"] == "purchase")
    r = s.post(f"{API}vouchers", json={"voucher_type": "purchase", "date": D(days), "party_ledger_id": sup, "account_ledger_id": pur, "gst_type": "intra",
                                       "items": [{"description": "Goods", "hsn": "8471", "qty": 10, "rate": rate, "gst_rate": 18}]})
    assert r.status_code == 200, r.text
    return r.json()


def test_gate_and_alerts(s):
    assert s.get(f"{API}alerts/payables").status_code == 403
    assert s.get(f"{API}ca-tools/udin").status_code == 403
    assert s.put(f"{API}modules", json={"modules": {"payables_alerts": True}}).status_code == 200
    sup = s.post(f"{API}ledgers", json={"name": "Micro Supplier", "group": "sundry_creditors", "msme_udyam": "UDYAM-MH-01-0012345", "msme_category": "micro", "msme_written_agreement": True}).json()["id"]
    big = s.post(f"{API}ledgers", json={"name": "Big Supplier", "group": "sundry_creditors"}).json()["id"]
    purchase(s, big, 160)
    purchase(s, big, 190)
    purchase(s, big, 20)
    purchase(s, sup, 50)
    purchase(s, sup, 40)
    d = s.get(f"{API}alerts/payables").json()
    r37 = {x["age_days"]: x for x in d["rule37"]}
    assert set(r37) == {160, 190} and r37[190]["status"] == "reverse_itc" and r37[160]["status"] == "nearing" and r37[160]["days_left"] == 20
    assert r37[160]["itc_at_risk"] == 180 and d["summary"]["itc_to_reverse"] == 180
    ms = {x["age_days"]: x for x in d["msme"]}
    assert ms[50]["status"] == "overdue" and ms[50]["interest_s16"] > 0 and ms[40]["status"] == "due_soon" and ms[40]["days_left"] == 5
    assert all(x["party"] == "Micro Supplier" for x in d["msme"])


def test_40a3_per_payee_per_day_and_bad_excel(s):
    s.put(f"{API}modules", json={"modules": {"ca_audit": True, "ais_recon": True}})
    ls = s.get(f"{API}ledgers").json()
    cash = next(l["id"] for l in ls if l["group"] == "cash")
    rent = s.post(f"{API}ledgers", json={"name": "Labour charges", "group": "direct_expense"}).json()["id"]
    for amt in (6000, 6000):
        assert s.post(f"{API}vouchers", json={"voucher_type": "journal", "date": D(3), "narration": "cash", "entries": [{"ledger_id": rent, "debit": amt, "credit": 0}, {"ledger_id": cash, "debit": 0, "credit": amt}]}).status_code == 200
    y = date.today().year if date.today().month > 3 else date.today().year - 1
    a = s.get(f"{API}ca-tools/audit/3cd", params={"fy": f"{y}-{str(y + 1)[2:]}"}).json()["data"]
    assert any(x["ledger"] == "Labour charges" and x["amount"] == 12000 for x in a["cash_40a3"])
    bad = s.post(f"{API}ca-tools/26as/import", params={"fy": "2026-27"}, files={"file": ("26as.xlsx", b"not a zip", "application/octet-stream")})
    assert bad.status_code == 400 and "damaged" in bad.json()["detail"]
    old = s.post(f"{API}ca-tools/26as/import", params={"fy": "2026-27"}, files={"file": ("26as.xls", b"x", "application/octet-stream")})
    assert old.status_code == 400 and ".xls" in old.json()["detail"]
