"""Round 42: editable sales invoice number (unique per FY, audit logged, used on GST reports), purchase supplier invoice no. duplicate block."""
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
    em = f"r42{U}@test.in"
    r = requests.post(f"{API}auth/signup", json={"business_name": f"TEST_R42 {U}", "name": "Owner", "email": em, "password": "Test@1234", "state": "27-Maharashtra", "industry_type": "services"})
    assert r.status_code == 200, r.text
    C["emails"].append(em); C["bids"].append(r.json()["user"]["business_id"])
    x = requests.Session()
    x.headers.update({"Authorization": f"Bearer {r.json()['token']}"})
    return x


def led(s, name, group):
    return s.post(f"{API}ledgers", json={"name": name, "group": group}).json()["id"]


def acct(s, group):
    return next(l["id"] for l in s.get(f"{API}ledgers").json() if l["group"] == group)


def sale(s, party, inv=""):
    return s.post(f"{API}vouchers", json={"voucher_type": "sales", "date": T, "party_ledger_id": party, "account_ledger_id": acct(s, "sales"), "gst_type": "intra", "invoice_no": inv,
                                          "items": [{"description": "Service", "hsn": "9983", "qty": 1, "rate": 1000, "gst_rate": 18}]})


def test_invoice_numbers(s):
    c = led(s, "Client A", "sundry_debtors")
    v1 = sale(s, c).json()
    assert v1["invoice_no"] == v1["voucher_no"]
    v2 = sale(s, c, "HS/001").json()
    assert v2["invoice_no"] == "HS/001"
    r = sale(s, c, "hs/001")
    assert r.status_code == 400 and "already used" in r.text
    assert sale(s, c, v1["voucher_no"]).status_code == 400
    body = {k: v2[k] for k in ("voucher_type", "date", "party_ledger_id", "account_ledger_id", "gst_type")}
    body["items"] = [{"description": "Service", "hsn": "9983", "qty": 1, "rate": 1000, "gst_rate": 18}]
    r = s.put(f"{API}vouchers/{v2['id']}", json={**body, "invoice_no": "HS/002"})
    assert r.status_code == 200, r.text
    assert DB.vouchers.find_one({"id": v2["id"]})["invoice_no"] == "HS/002"
    assert DB.audit_logs.find_one({"entity_id": v2["id"], "action": "invoice_no_change"})
    assert s.put(f"{API}vouchers/{v2['id']}", json={**body, "invoice_no": v1["voucher_no"]}).status_code == 400
    # blank on edit keeps the current number
    assert s.put(f"{API}vouchers/{v2['id']}", json={**body, "invoice_no": ""}).status_code == 200
    assert DB.vouchers.find_one({"id": v2["id"]})["invoice_no"] == "HS/002"


def test_purchase_supplier_invoice_duplicate(s):
    sup, sup2 = led(s, "Supplier A", "sundry_creditors"), led(s, "Supplier B", "sundry_creditors")
    p = lambda party, ref: s.post(f"{API}vouchers", json={"voucher_type": "purchase", "date": T, "party_ledger_id": party, "account_ledger_id": acct(s, "purchase"), "gst_type": "intra",
                                                         "reference_no": ref, "items": [{"description": "Goods", "hsn": "8471", "qty": 1, "rate": 500, "gst_rate": 18}]})
    assert p(sup, "INV-77").status_code == 200
    r = p(sup, "inv-77")
    assert r.status_code == 400 and "already entered" in r.text
    assert p(sup2, "INV-77").status_code == 200
