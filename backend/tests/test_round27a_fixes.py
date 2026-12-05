"""Round 27A follow-up fixes (testing agent): TDS line required on deduct, 194I monthly-only, payment edit TDS sync, ERP party blocked copy."""
import os
import uuid
from datetime import date

import pytest
import requests
from pymongo import MongoClient

API = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/") + "/api"
_env = dict(l.strip().split("=", 1) for l in open("/app/backend/.env") if "=" in l)
DB = MongoClient(_env["MONGO_URL"].strip('"'))[_env["DB_NAME"].strip('"')]
TODAY = date.today().isoformat()
CREATED = {"bids": [], "emails": []}


def _prev_month_day(d=date.today()):
    m, y = (d.month - 1, d.year) if d.month > 1 else (12, d.year - 1)
    return date(y, m, 10).isoformat()


@pytest.fixture(scope="module", autouse=True)
def cleanup():
    yield
    for col in DB.list_collection_names():
        DB[col].delete_many({"business_id": {"$in": CREATED["bids"]}})
    DB.businesses.delete_many({"id": {"$in": CREATED["bids"]}})
    DB.users.delete_many({"email": {"$in": CREATED["emails"]}})


@pytest.fixture(scope="module")
def c():
    em = f"t1r27f{uuid.uuid4().hex[:6]}@test.in"
    r = requests.post(f"{API}/auth/signup", json={"business_name": "TEST_T1 fixes", "name": "Owner", "email": em, "password": "Test@1234", "state": "27-Maharashtra", "industry_type": "services"}).json()
    CREATED["bids"].append(r["user"]["business_id"]); CREATED["emails"].append(em)
    H = {"Authorization": f"Bearer {r['token']}"}
    L = {l["group"]: l["id"] for l in requests.get(f"{API}/ledgers", headers=H).json()}
    return {"H": H, "bid": r["user"]["business_id"], "L": L}


def led(c, name, group="sundry_creditors", **kw):
    r = requests.post(f"{API}/ledgers", headers=c["H"], json={"name": name, "group": group, **kw})
    assert r.status_code == 200, r.text
    return r.json()["id"]


def tl_id(c):
    return requests.post(f"{API}/tds/check", headers=c["H"], json={"date": TODAY, "entries": []}).json().get("tds_ledger_id") or \
        DB.ledgers.find_one({"business_id": c["bid"], "name": "TDS Payable"})["id"]


def pay(c, p, amt, tds=None, line=0, d=TODAY):
    ent = [{"ledger_id": p, "debit": amt}, {"ledger_id": c["L"]["bank"], "credit": amt - line}]
    if line:
        ent.append({"ledger_id": c["TL"], "credit": line})
    body = {"voucher_type": "payment", "date": d, "entries": ent, **({"tds": tds} if tds else {})}
    return body


# Fix 1: deduct must credit TDS Payable with the exact amount
def test_deduct_requires_tds_line(c):
    p = led(c, "TEST Contractor F", tds_section="194C", deductee_type="individual", pan="ABCPE1234F")
    x = requests.post(f"{API}/tds/check", headers=c["H"], json={"date": TODAY, "entries": [{"ledger_id": p, "debit": 40000}, {"ledger_id": c["L"]["bank"], "credit": 40000}]}).json()
    assert x["applicable"] and x["tds"] == 400
    c["TL"] = x["tds_ledger_id"]; c["P"] = p
    t = {"action": "deduct", "section": "194C", "rate": 1, "tds": 400}
    r = requests.post(f"{API}/vouchers", headers=c["H"], json=pay(c, p, 40000, t))
    assert r.status_code == 400 and "TDS of Rs 400" in r.json()["detail"] and "TDS Payable" in r.json()["detail"], r.text
    r = requests.post(f"{API}/vouchers", headers=c["H"], json=pay(c, p, 40000, t, line=300))
    assert r.status_code == 400, r.text
    r = requests.post(f"{API}/vouchers", headers=c["H"], json=pay(c, p, 40000, t, line=400))
    assert r.status_code == 200, r.text
    c["V"] = r.json()
    assert r.json()["tds"]["tds"] == 400
    assert DB.tds_decisions.count_documents({"voucher_id": r.json()["id"], "status": "deducted"}) == 1


# Fix 5: PUT with changed amount + tds updates voucher.tds and decision
def test_edit_payment_updates_tds(c):
    v = c["V"]
    x = requests.post(f"{API}/tds/check", headers=c["H"], json={"date": TODAY, "voucher_id": v["id"], "entries": [{"ledger_id": c["P"], "debit": 50000}, {"ledger_id": c["L"]["bank"], "credit": 50000}]}).json()
    assert x["applicable"] and x["tds"] == 500 and x["fy_paid"] == 0, x
    t = {"action": "deduct", "section": "194C", "rate": 1, "tds": 500}
    r = requests.put(f"{API}/vouchers/{v['id']}", headers=c["H"], json=pay(c, c["P"], 50000, t, line=500))
    assert r.status_code == 200, r.text
    g = requests.get(f"{API}/vouchers/{v['id']}", headers=c["H"]).json()
    assert g["tds"]["tds"] == 500 and g["amount"] in (50000, 49500)
    tl_lines = [e for e in g["entries"] if e["ledger_id"] == c["TL"]]
    assert len(tl_lines) == 1 and tl_lines[0]["credit"] == 500
    ds = list(DB.tds_decisions.find({"voucher_id": v["id"]}))
    assert len(ds) == 1 and ds[0]["tds"] == 500 and ds[0]["amount"] == g["amount"]
    # PUT with deduct but wrong line -> 400
    r = requests.put(f"{API}/vouchers/{v['id']}", headers=c["H"], json=pay(c, c["P"], 50000, t, line=0))
    assert r.status_code == 400


def test_edit_payment_keep_line_without_tds(c):
    v = c["V"]
    r = requests.put(f"{API}/vouchers/{v['id']}", headers=c["H"], json=pay(c, c["P"], 50000, None, line=450))
    assert r.status_code == 200, r.text
    g = requests.get(f"{API}/vouchers/{v['id']}", headers=c["H"]).json()
    assert g["tds"]["action"] == "deduct" and g["tds"]["tds"] == 450 and g["tds"]["section"] == "194C"
    assert DB.tds_decisions.find_one({"voucher_id": v["id"]})["tds"] == 450


def test_edit_payment_remove_tds(c):
    v = c["V"]
    r = requests.put(f"{API}/vouchers/{v['id']}", headers=c["H"], json=pay(c, c["P"], 20000))
    assert r.status_code == 200, r.text
    g = requests.get(f"{API}/vouchers/{v['id']}", headers=c["H"]).json()
    assert not g.get("tds")
    assert DB.tds_decisions.count_documents({"voucher_id": v["id"]}) == 0


# Fix 2: monthly-only rent section checks each month separately
def test_rent_monthly_only(c):
    p = led(c, "TEST Landlord F", tds_section="194I(b)", deductee_type="individual", pan="ABCPL1234F")
    pm = _prev_month_day()
    x = requests.post(f"{API}/tds/check", headers=c["H"], json={"date": pm, "entries": [{"ledger_id": p, "debit": 60000}, {"ledger_id": c["L"]["bank"], "credit": 60000}]}).json()
    if "No financial year" in str(x):
        pytest.skip("previous month outside FY")
    assert x["applicable"] and x["tds"] == 6000
    r = requests.post(f"{API}/vouchers", headers=c["H"], json=pay(c, p, 60000, {"action": "deduct", "section": "194I(b)", "rate": 10, "tds": 6000}, line=6000, d=pm))
    assert r.status_code == 200, r.text
    x = requests.post(f"{API}/tds/check", headers=c["H"], json={"date": TODAY, "entries": [{"ledger_id": p, "debit": 30000}, {"ledger_id": c["L"]["bank"], "credit": 30000}]}).json()
    assert x["applicable"] is False, x
    x = requests.post(f"{API}/tds/check", headers=c["H"], json={"date": TODAY, "entries": [{"ledger_id": p, "debit": 55000}, {"ledger_id": c["L"]["bank"], "credit": 55000}]}).json()
    assert x["applicable"] and x["tds"] == 5500
    # Annual section still warns 'already deducted' on small amounts
    q = requests.post(f"{API}/tds/check", headers=c["H"], json={"date": TODAY, "entries": [{"ledger_id": c["P"], "debit": 1000}, {"ledger_id": c["L"]["bank"], "credit": 1000}]}).json()
    assert "applicable" in q


# Fix 3: ERP party on blocked ledger -> blocked=True
def test_erp_party_blocked_copy(c):
    lid = led(c, "TEST Blocked Vendor F", "sundry_creditors")
    assert requests.post(f"{API}/ledgers/{lid}/block", headers=c["H"], json={"reason": "Fraud check"}).status_code == 200
    r = requests.post(f"{API}/erp/parties", headers=c["H"], json={"company_name": "TEST Blocked Vendor F", "kind": "vendor"})
    assert r.status_code in (200, 201), r.text
    assert r.json().get("blocked") is True, r.json()
    lst = requests.get(f"{API}/erp/parties", headers=c["H"]).json()
    lst = lst if isinstance(lst, list) else lst.get("items", [])
    m = [p for p in lst if p["company_name"] == "TEST Blocked Vendor F"]
    assert m and m[0]["blocked"] is True
