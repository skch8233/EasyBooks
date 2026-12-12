"""Round 37 P3 edge cases (testing agent): module gate for eway / gst-recon, bank rate validation & RBAC, MSME fields validation,
partial payments (ITC share), agreed days, medium category, 40A(3) different payees / days."""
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
    em = f"r37p3e{U}@test.in"
    r = requests.post(f"{API}auth/signup", json={"business_name": f"TEST_37P3E {U}", "name": "Owner", "email": em, "password": "Test@1234", "state": "27-Maharashtra", "industry_type": "wholesale"})
    assert r.status_code == 200, r.text
    C["emails"].append(em); C["bids"].append(r.json()["user"]["business_id"])
    x = requests.Session()
    x.headers.update({"Authorization": f"Bearer {r.json()['token']}"})
    return x


def L(s, g):
    return next(l["id"] for l in s.get(f"{API}ledgers").json() if l["group"] == g)


def purchase(s, sup, days, rate=100):
    r = s.post(f"{API}vouchers", json={"voucher_type": "purchase", "date": D(days), "party_ledger_id": sup, "account_ledger_id": L(s, "purchase"), "gst_type": "intra",
                                       "items": [{"description": "Goods", "hsn": "8471", "qty": 10, "rate": rate, "gst_rate": 18}]})
    assert r.status_code == 200, r.text
    return r.json()


def test_gate_eway_gstrecon(s):
    assert s.get(f"{API}eway-bills").status_code != 403
    assert s.put(f"{API}modules", json={"modules": {"eway": False, "gst_recon": False}}).status_code == 200
    r = s.get(f"{API}eway-bills")
    assert r.status_code == 403 and "switched off" in r.json()["detail"]
    g = s.get(f"{API}gst-recon")
    assert g.status_code in (403, 404, 405)
    s.put(f"{API}modules", json={"modules": {"eway": True, "gst_recon": True}})
    assert s.get(f"{API}eway-bills").status_code == 200
    # unauthenticated
    assert requests.get(f"{API}alerts/payables").status_code == 401


def test_bank_rate_validation_and_rbac(s):
    s.put(f"{API}modules", json={"modules": {"payables_alerts": True}})
    assert s.get(f"{API}alerts/payables").json()["bank_rate"] == 5.75
    assert s.put(f"{API}alerts/payables/bank-rate", json={"bank_rate": 0}).status_code == 400
    assert s.put(f"{API}alerts/payables/bank-rate", json={"bank_rate": 25}).status_code == 422
    r = s.put(f"{API}alerts/payables/bank-rate", json={"bank_rate": 6.5})
    assert r.status_code == 200 and r.json()["bank_rate"] == 6.5
    assert s.get(f"{API}alerts/payables").json()["bank_rate"] == 6.5
    em = f"r37p3v{U}@test.in"
    assert s.post(f"{API}users", json={"name": "TEST V", "email": em, "password": "Test@1234", "role": "viewer"}).status_code == 200
    C["emails"].append(em)
    t = requests.post(f"{API}auth/login", json={"email": em, "password": "Test@1234"}).json()["token"]
    h = {"Authorization": f"Bearer {t}"}
    assert requests.get(f"{API}alerts/payables", headers=h).status_code == 200
    assert requests.put(f"{API}alerts/payables/bank-rate", headers=h, json={"bank_rate": 7}).status_code == 403


def test_msme_field_validation(s):
    assert s.post(f"{API}ledgers", json={"name": "TEST bad days", "group": "sundry_creditors", "msme_category": "micro", "msme_agreed_days": 46}).status_code == 422
    assert s.post(f"{API}ledgers", json={"name": "TEST bad cat", "group": "sundry_creditors", "msme_category": "large"}).status_code == 422
    r = s.post(f"{API}ledgers", json={"name": "TEST ok", "group": "sundry_creditors", "msme_category": "small", "msme_udyam": "UDYAM-MH-01-0000001", "msme_agreed_days": 30})
    assert r.status_code == 200
    lid = r.json()["id"]
    got = next(l for l in s.get(f"{API}ledgers").json() if l["id"] == lid)
    assert got["msme_category"] == "small" and got["msme_agreed_days"] == 30 and got["msme_udyam"] == "UDYAM-MH-01-0000001"


def test_agreed_days_medium_partial_payment(s):
    s.put(f"{API}modules", json={"modules": {"payables_alerts": True}})
    a30 = s.post(f"{API}ledgers", json={"name": "Agreed30", "group": "sundry_creditors", "msme_category": "small", "msme_written_agreement": True, "msme_agreed_days": 30}).json()["id"]
    med = s.post(f"{API}ledgers", json={"name": "MediumCo", "group": "sundry_creditors", "msme_category": "medium"}).json()["id"]
    part = s.post(f"{API}ledgers", json={"name": "PartPaid", "group": "sundry_creditors"}).json()["id"]
    purchase(s, a30, 35)
    purchase(s, med, 60)
    purchase(s, part, 170)  # 1180 total, 180 GST
    r = s.post(f"{API}vouchers", json={"voucher_type": "payment", "date": D(1), "entries": [{"ledger_id": part, "debit": 590}, {"ledger_id": L(s, "bank"), "credit": 590}]})
    assert r.status_code == 200, r.text
    d = s.get(f"{API}alerts/payables").json()
    m = {x["party"]: x for x in d["msme"]}
    assert "MediumCo" not in m
    assert m["Agreed30"]["limit_days"] == 30 and m["Agreed30"]["status"] == "overdue" and m["Agreed30"]["days_left"] == -5
    p = next(x for x in d["rule37"] if x["party"] == "PartPaid")
    assert p["pending"] == 590 and p["itc_at_risk"] == 90


def test_40a3_different_payees_and_days(s):
    s.put(f"{API}modules", json={"modules": {"ca_audit": True}})
    cash = L(s, "cash")
    a = s.post(f"{API}ledgers", json={"name": "PayeeA", "group": "direct_expense"}).json()["id"]
    b = s.post(f"{API}ledgers", json={"name": "PayeeB", "group": "direct_expense"}).json()["id"]
    c = s.post(f"{API}ledgers", json={"name": "PayeeC", "group": "direct_expense"}).json()["id"]
    for led, days, amt in ((a, 3, 6000), (b, 3, 6000), (c, 3, 6000), (c, 4, 6000)):
        assert s.post(f"{API}vouchers", json={"voucher_type": "journal", "date": D(days), "narration": "cash", "entries": [{"ledger_id": led, "debit": amt}, {"ledger_id": cash, "credit": amt}]}).status_code == 200
    y = date.today().year if date.today().month > 3 else date.today().year - 1
    rows = s.get(f"{API}ca-tools/audit/3cd", params={"fy": f"{y}-{str(y + 1)[2:]}"}).json()["data"]["cash_40a3"]
    assert not any(x["payee"] in ("PayeeA", "PayeeB", "PayeeC") for x in rows), rows


def test_msme_default_15_days_and_udyam_format(s):
    s.put(f"{API}modules", json={"modules": {"payables_alerts": True}})
    r = s.post(f"{API}ledgers", json={"name": "TEST udyam", "group": "sundry_creditors", "msme_category": "micro", "msme_udyam": "UDYAM-MH-1-12345"})
    assert r.status_code == 422 and "UDYAM-MH-01-0012345" in r.text
    r = s.post(f"{API}ledgers", json={"name": "TEST days", "group": "sundry_creditors", "msme_category": "micro", "msme_written_agreement": True, "msme_agreed_days": 60})
    assert r.status_code == 422 and "45 days at most" in r.text
    d15 = s.post(f"{API}ledgers", json={"name": "NoAgreement", "group": "sundry_creditors", "msme_category": "micro", "msme_udyam": "udyam-ka-05-0000123"}).json()
    assert d15["msme_udyam"] == "UDYAM-KA-05-0000123"
    purchase(s, d15["id"], 20)
    m = next(x for x in s.get(f"{API}alerts/payables").json()["msme"] if x["party"] == "NoAgreement")
    assert m["limit_days"] == 15 and m["status"] == "overdue" and m["written_agreement"] is False
