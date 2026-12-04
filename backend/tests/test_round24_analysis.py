import os
import uuid

import pytest
import requests
from pymongo import MongoClient

API = (os.environ.get("REACT_APP_BACKEND_URL") or open("/app/frontend/.env").read().split("REACT_APP_BACKEND_URL=")[1].split()[0]).rstrip("/") + "/api"
_env = dict(l.strip().split("=", 1) for l in open("/app/backend/.env") if "=" in l)
DB = MongoClient(_env["MONGO_URL"].strip('"'))[_env["DB_NAME"].strip('"')]
FY = {"from_date": "2026-04-01", "to_date": "2027-03-31"}


@pytest.fixture(scope="module")
def s():
    em = f"test_r24fa_{uuid.uuid4().hex[:8]}@test.in"
    r = requests.post(f"{API}/auth/signup", json={"business_name": "TEST_R24 FA", "name": "O", "email": em, "password": "Test@1234", "state": "27-Maharashtra", "industry_type": "services"}).json()
    ss = requests.Session()
    ss.headers.update({"Authorization": f"Bearer {r['token']}"})
    bid = r["user"]["business_id"]
    L = {l["name"]: l["id"] for l in ss.get(f"{API}/ledgers").json()}
    def mk(name, group, ob=0, t="Dr", **kw):
        r = ss.post(f"{API}/ledgers", json={"name": name, "group": group, "opening_balance": ob, "opening_type": t, **kw})
        assert r.status_code == 200, r.text
        return r.json()["id"]
    cap, loan, fa = mk("Owner Capital", "capital", 100000, "Cr"), mk("Bank Loan", "loans"), mk("Machinery", "fixed_assets")
    dep, intr, cust, rev = mk("TEST Depreciation on machinery", "indirect_expense"), mk("Interest on Loan", "indirect_expense", expense_kind="interest"), mk("TEST Customer", "sundry_debtors"), mk("Service Income", "sales")
    bank = [v for k, v in L.items() if k == "Bank Account"][0]
    ss.put(f"{API}/ledgers/{bank}", json={**[l for l in ss.get(f"{API}/ledgers").json() if l["id"] == bank][0], "opening_balance": 100000, "opening_type": "Dr"})
    j = lambda d, dr, cr, a, vt="journal": ss.post(f"{API}/vouchers", json={"voucher_type": vt, "date": d, "entries": [{"ledger_id": dr, "debit": a}, {"ledger_id": cr, "credit": a}]})
    assert j("2026-05-01", bank, loan, 50000, "receipt").status_code == 200
    assert j("2026-05-02", fa, bank, 80000, "payment").status_code == 200
    assert j("2026-06-01", cust, rev, 60000).status_code == 200
    assert j("2026-07-01", bank, cust, 40000, "receipt").status_code == 200
    assert j("2027-03-31", dep, fa, 8000).status_code == 200
    assert j("2027-03-31", intr, bank, 5000, "payment").status_code == 200
    yield ss
    for c in DB.list_collection_names():
        DB[c].delete_many({"business_id": bid})
    DB.businesses.delete_one({"id": bid})


def test_statements_reconcile(s):
    d = s.get(f"{API}/reports/analysis", params={**FY, "period": "quarter", "compare": "true"}).json()
    p, cf, ff = d["profit"], d["cash_flow"], d["fund_flow"]
    assert (p["revenue"], p["depreciation"], p["interest"], p["net_profit"]) == (60000, 8000, 5000, 47000)
    assert cf["operating"]["total"] == 40000  # 47000 + 8000 + 5000 - 20000 debtors
    assert cf["investing"]["total"] == -80000 and cf["financing"]["total"] == 45000
    assert cf["net_change"] == 5000 and cf["opening_cash"] == 100000 and cf["closing_cash"] == 105000 and cf["difference"] == 0
    assert ff["funds_from_operations"] == 55000 and ff["difference"] == 0 and ff["wc_change"] == 25000
    r = {x["key"]: x["value"] for x in d["ratios"]}
    assert r["net_profit"] == 78.33 and r["debt_equity"] == round(50000 / 147000, 2) and r["current"] is None
    assert [x["label"] for x in d["periods"]] == ["Apr–Jun 2026", "Jul–Sep 2026", "Oct–Dec 2026", "Jan–Mar 2027"]
    assert sum(x["net_cash_flow"] for x in d["periods"]) == 5000
    assert d["previous"]["profit"]["net_profit"] == 0


def test_validation_and_billing_block(s):
    assert s.get(f"{API}/reports/analysis", params={"from_date": "2027-03-31", "to_date": "2026-04-01"}).status_code == 400
    assert s.get(f"{API}/reports/analysis", params={"from_date": "2020-04-01", "to_date": "2027-03-31"}).status_code == 400
    em = f"test_r24fb_{uuid.uuid4().hex[:8]}@test.in"
    r = requests.post(f"{API}/auth/signup", json={"business_name": "TEST_R24 FB", "name": "O", "email": em, "password": "Test@1234", "industry_type": "services", "industry_mode": "billing"}).json()
    try:
        assert requests.get(f"{API}/reports/analysis", params=FY, headers={"Authorization": f"Bearer {r['token']}"}).status_code == 403
    finally:
        bid = r["user"]["business_id"]
        for c in DB.list_collection_names():
            DB[c].delete_many({"business_id": bid})
        DB.businesses.delete_one({"id": bid})


def test_classified_by_group_not_name():
    import uuid, requests as rq
    em = f"r24cls{uuid.uuid4().hex[:8]}@test.in"
    r = rq.post(f"{API}/auth/signup", json={"business_name": "TEST_R24 CLS", "name": "O", "email": em, "password": "Test@1234", "state": "27-Maharashtra", "industry_type": "services"}).json()
    ss = rq.Session(); ss.headers["Authorization"] = f"Bearer {r['token']}"
    bid = r["user"]["business_id"]
    try:
        L = {l["name"]: l["id"] for l in ss.get(f"{API}/ledgers").json()}
        mk = lambda n, g, **kw: ss.post(f"{API}/ledgers", json={"name": n, "group": g, **kw}).json()["id"]
        fa, loan = mk("Plant", "fixed_assets"), mk("Term Loan", "loans")
        dep, chg, emi = mk("Dep. on plant", "indirect_expense"), mk("Bank charges", "indirect_expense"), mk("Finance cost", "indirect_expense")
        cap = mk("Owner", "capital")
        bank = L["Bank Account"]
        v = lambda d, es, vt="journal": ss.post(f"{API}/vouchers", json={"voucher_type": vt, "date": d, "entries": es})
        assert v("2026-04-02", [{"ledger_id": bank, "debit": 100000}, {"ledger_id": cap, "credit": 100000}], "receipt").status_code == 200
        assert v("2026-04-05", [{"ledger_id": fa, "debit": 50000}, {"ledger_id": bank, "credit": 50000}], "payment").status_code == 200
        assert v("2026-05-01", [{"ledger_id": chg, "debit": 300}, {"ledger_id": bank, "credit": 300}], "payment").status_code == 200
        assert v("2026-06-01", [{"ledger_id": emi, "debit": 2000}, {"ledger_id": loan, "credit": 2000}]).status_code == 200
        assert v("2027-03-31", [{"ledger_id": dep, "debit": 5000}, {"ledger_id": fa, "credit": 5000}]).status_code == 200
        d = ss.get(f"{API}/reports/analysis", params={**FY, "period": "year"}).json()
        p, cf = d["profit"], d["cash_flow"]
        assert (p["depreciation"], p["interest"], p["interest_accrued"]) == (5000, 2000, 2000)
        fin = {x["label"]: x["amount"] for x in cf["financing"]["rows"]}
        assert "Interest paid" not in fin and "Loans taken" not in fin and fin["Capital introduced"] == 100000
        assert cf["difference"] == 0 and d["fund_flow"]["difference"] == 0
    finally:
        for c in DB.list_collection_names():
            DB[c].delete_many({"business_id": bid})
        DB.businesses.delete_one({"id": bid}); DB.users.delete_many({"email": em})
