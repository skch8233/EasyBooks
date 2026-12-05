# Round 24 (iteration 38) - Cash Flow / Fund Flow / Ratio analysis with stock, GST, creditors, drawings, loan repayment, FA sale (hand-computed)
import os
import uuid

import pytest
import requests
from pymongo import MongoClient

API = (os.environ.get("REACT_APP_BACKEND_URL") or open("/app/frontend/.env").read().split("REACT_APP_BACKEND_URL=")[1].split()[0]).rstrip("/") + "/api"
_env = dict(l.strip().split("=", 1) for l in open("/app/backend/.env") if "=" in l)
DB = MongoClient(_env["MONGO_URL"].strip('"'))[_env["DB_NAME"].strip('"')]
FY = {"from_date": "2026-04-01", "to_date": "2027-03-31"}


def build():
    em = f"test_r24fc_{uuid.uuid4().hex[:8]}@test.in"
    r = requests.post(f"{API}/auth/signup", json={"business_name": "TEST_R24 FC", "name": "O", "email": em, "password": "Test@1234",
                                                  "state": "27-Maharashtra", "industry_type": "retail"}).json()
    ss = requests.Session()
    ss.headers.update({"Authorization": f"Bearer {r['token']}"})
    bid = r["user"]["business_id"]
    ledgers = ss.get(f"{API}/ledgers").json()
    L = {l["name"]: l for l in ledgers}

    def mk(name, group, ob=0, t="Dr", **kw):
        x = ss.post(f"{API}/ledgers", json={"name": name, "group": group, "opening_balance": ob, "opening_type": t, **kw})
        assert x.status_code == 200, x.text
        return x.json()["id"]

    def setob(name, ob):
        l = L[name]
        x = ss.put(f"{API}/ledgers/{l['id']}", json={**l, "opening_balance": ob, "opening_type": "Dr"})
        assert x.status_code == 200, x.text
        return l["id"]

    cap = mk("TEST Owner Capital", "capital", 200000, "Cr")
    draw = mk("TEST Drawings", "capital")
    loan, fa = mk("TEST Bank Loan", "loans"), mk("TEST Machinery", "fixed_assets")
    dep, intr, rent = mk("TEST Depreciation", "indirect_expense"), mk("TEST Interest on Loan", "indirect_expense", expense_kind="interest"), mk("TEST Rent", "indirect_expense")
    cust = mk("TEST Cust", "sundry_debtors", state="Maharashtra")
    supp = mk("TEST Supp", "sundry_creditors", state="Maharashtra")
    bank, cash = setob("Bank Account", 150000), setob("Cash", 50000)
    it = ss.post(f"{API}/stock-items", json={"expiry_date": "2030-12-31", "name": "TEST_Widget", "hsn": "8471", "unit": "Nos", "gst_rate": 5, "sale_rate": 200,
                                             "purchase_rate": 100, "opening_qty": 100, "opening_rate": 100})
    assert it.status_code == 200, it.text
    iid = it.json()["id"]

    def j(d, dr, cr, a, vt="journal"):
        x = ss.post(f"{API}/vouchers", json={"voucher_type": vt, "date": d, "entries": [{"ledger_id": dr, "debit": a}, {"ledger_id": cr, "credit": a}]})
        assert x.status_code == 200, x.text

    def inv(vt, d, party, acct, qty, rate):
        x = ss.post(f"{API}/vouchers", json={"voucher_type": vt, "date": d, "party_ledger_id": party, "account_ledger_id": acct, "gst_type": "intra",
                                             "items": [{"item_id": iid, "description": "w", "hsn": "8471", "qty": qty, "rate": rate, "gst_rate": 5}]})
        assert x.status_code == 200, x.text

    j("2026-04-10", bank, loan, 100000, "receipt")
    j("2026-04-15", fa, bank, 120000, "payment")
    inv("purchase", "2026-05-01", supp, L["Purchase"]["id"], 200, 100)
    inv("sales", "2026-06-01", cust, L["Sales"]["id"], 150, 200)
    j("2026-07-01", bank, cust, 20000, "receipt")
    j("2026-08-01", supp, bank, 15000, "payment")
    j("2026-09-01", draw, cash, 5000, "payment")
    j("2026-10-01", loan, bank, 30000, "payment")
    j("2026-11-01", bank, fa, 10000, "receipt")
    j("2027-01-15", rent, cash, 4000, "payment")
    j("2027-03-31", dep, fa, 12000)
    j("2027-03-31", intr, bank, 6000, "payment")
    return ss, bid, em, r["token"]


def cleanup(bid, em):
    for c in DB.list_collection_names():
        DB[c].delete_many({"business_id": bid})
    DB.businesses.delete_one({"id": bid})
    DB.users.delete_many({"email": em})


@pytest.fixture(scope="module")
def s():
    ss, bid, em, _ = build()
    yield ss
    cleanup(bid, em)


@pytest.fixture(scope="module")
def d(s):
    r = s.get(f"{API}/reports/analysis", params={**FY, "period": "quarter", "compare": "true"})
    assert r.status_code == 200, r.text
    return r.json()


def test_profit(d):
    p = d["profit"]
    assert (p["revenue"], p["purchases"], p["opening_stock"], p["closing_stock"], p["cogs"], p["gross_profit"]) == (30000, 20000, 10000, 15000, 15000, 15000)
    assert (p["depreciation"], p["interest"], p["net_profit"], p["operating_profit"]) == (12000, 6000, -7000, -1000)


def test_positions(d):
    op, cl = d["opening"], d["closing"]
    assert (op["cash_bank"], op["inventory"], op["working_capital"], op["capital"]) == (200000, 10000, 210000, 200000)
    assert (cl["cash_bank"], cl["debtors"], cl["inventory"], cl["creditors"], cl["duties_taxes"]) == (150000, 11500, 15000, 6000, 500)
    assert (cl["fixed_assets"], cl["loans"], cl["capital"], cl["net_worth"], cl["working_capital"]) == (98000, 70000, 195000, 198000, 170000)


def test_cash_flow(d):
    cf = d["cash_flow"]
    assert cf["operating"]["total"] == 1000
    assert cf["investing"]["total"] == -110000
    assert cf["financing"]["total"] == 59000
    assert (cf["net_change"], cf["opening_cash"], cf["closing_cash"], cf["difference"]) == (-50000, 200000, 150000, 0)
    rows = lambda k: {x["label"]: x["amount"] for x in cf[k]["rows"]}
    assert rows("investing") == {"Purchase of fixed assets": -120000, "Sale of fixed assets": 10000}
    assert rows("financing") == {"Loans taken": 100000, "Loans repaid": -30000, "Drawings / capital withdrawn": -5000, "Interest paid": -6000}


def test_fund_flow(d):
    ff = d["fund_flow"]
    assert ff["funds_from_operations"] == 5000 and ff["wc_change"] == -40000 and ff["difference"] == 0
    assert ff["total_sources"] == 115000 and ff["total_applications"] == 155000 and ff["net_increase_wc"] == -40000
    assert {x["label"]: x["amount"] for x in ff["sources"]} == {"Funds from operations (net profit + depreciation)": 5000, "Loans raised": 100000, "Sale of fixed assets": 10000}
    assert {x["label"]: x["amount"] for x in ff["applications"]} == {"Loans repaid": 30000, "Drawings / capital withdrawn": 5000, "Purchase of fixed assets": 120000}
    inc = sum(x["increase_wc"] for x in ff["schedule"]); dec = sum(x["decrease_wc"] for x in ff["schedule"])
    assert round(inc - dec, 2) == -40000


def test_ratios(d):
    r = {x["key"]: x["value"] for x in d["ratios"]}
    assert r["current"] == 27.15 and r["quick"] == 24.85 and r["debt_equity"] == 0.35
    assert r["gross_profit"] == 50 and r["net_profit"] == -23.33 and r["operating_profit"] == -3.33
    assert r["inventory_turnover"] == 1.2 and r["debtor_turnover"] == 5.22 and r["creditor_turnover"] == 6.67
    assert r["roce"] == round(-1000 / 268000 * 100, 2) and r["roi"] == round(-7000 / 198000 * 100, 2)
    assert all(x["formula"] for x in d["ratios"]) and len(d["ratios"]) == 11


def test_periods_sum(d, s):
    assert len(d["periods"]) == 4 and round(sum(x["net_cash_flow"] for x in d["periods"]), 2) == -50000
    m = s.get(f"{API}/reports/analysis", params={**FY, "period": "month"}).json()
    assert len(m["periods"]) == 12 and round(sum(x["net_cash_flow"] for x in m["periods"]), 2) == -50000
    assert round(sum(x["profit"]["net_profit"] for x in m["periods"]), 2) == -7000
    assert d["previous"]["from_date"] == "2025-04-01" and d["previous"]["profit"]["net_profit"] == 0


def test_validation(s):
    assert s.get(f"{API}/reports/analysis", params={"from_date": "2027-03-31", "to_date": "2026-04-01"}).status_code == 400
    assert s.get(f"{API}/reports/analysis", params={"from_date": "2024-01-01", "to_date": "2027-03-31"}).status_code == 400
    assert s.get(f"{API}/reports/analysis", params={"from_date": "2026-4-1", "to_date": "2027-03-31"}).status_code == 422
    assert requests.get(f"{API}/reports/analysis", params=FY).status_code in (401, 403)
