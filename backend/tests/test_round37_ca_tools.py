"""Round 37 Phase 2: CA tools (3CD / CARO schedules, 26AS import recon, UDIN register, GSTR-9/9C) + switchboard defaults."""
import os
import uuid

import pytest
import requests
from pymongo import MongoClient

_env = {k: v.strip().strip('"') for k, v in (l.strip().split("=", 1) for l in open("/app/backend/.env") if "=" in l)}
DB = MongoClient(_env["MONGO_URL"])[_env["DB_NAME"]]
API = os.environ["REACT_APP_BACKEND_URL"].rstrip("/") + "/api/"
U = uuid.uuid4().hex[:6]
FY = "2026-27"
C = {"emails": [], "bids": []}


@pytest.fixture(scope="module", autouse=True)
def cleanup():
    yield
    for c in DB.list_collection_names():
        DB[c].delete_many({"business_id": {"$in": C["bids"]}})
    DB.udin_register.delete_many({"firm_id": {"$in": C["bids"]}})
    DB.businesses.delete_many({"id": {"$in": C["bids"]}})
    DB.users.delete_many({"email": {"$in": C["emails"]}})


@pytest.fixture(scope="module")
def s():
    em = f"r37ca{U}@test.in"
    r = requests.post(f"{API}auth/signup", json={"business_name": f"TEST_37CA {U}", "name": "CA", "email": em, "password": "Test@1234", "state": "27-Maharashtra", "industry_type": "services"})
    assert r.status_code == 200, r.text
    C["emails"].append(em); C["bids"].append(r.json()["user"]["business_id"])
    x = requests.Session()
    x.headers.update({"Authorization": f"Bearer {r.json()['token']}"})
    led = lambda n, g: x.post(f"{API}ledgers", json={"name": n, "group": g}).json()["id"]
    cust, tds, rent, loan = led("Alpha Industries Pvt Ltd", "sundry_debtors"), led("TDS Receivable", "current_assets"), led("Office Rent", "indirect_expense"), led("Loan from Ravi", "loans")
    sales = next(l["id"] for l in x.get(f"{API}ledgers").json() if l["group"] == "sales")
    cash = next(l["id"] for l in x.get(f"{API}ledgers").json() if l["group"] == "cash")
    j = lambda d, cr, amt, date="2026-06-10": x.post(f"{API}vouchers", json={"voucher_type": "journal", "date": date, "narration": "t",
                                                                          "entries": [{"ledger_id": d, "debit": amt, "credit": 0}, {"ledger_id": cr, "debit": 0, "credit": amt}]})
    for a in (j(cust, sales, 100000), j(tds, cust, 10000), j(rent, cash, 15000), j(cash, loan, 50000), j(rent, cash, 5000)):
        assert a.status_code == 200, a.text
    return x


def test_ca_tools_default_off_and_switch(s):
    m = s.get(f"{API}modules").json()["modules"]
    assert all(not m[k]["on"] and m[k]["group"] == "CA tools" for k in ("ca_audit", "ais_recon", "udin", "gstr9"))
    on = s.put(f"{API}modules", json={"modules": {k: True for k in ("ca_audit", "ais_recon", "udin", "gstr9")}}).json()["modules"]
    assert on["udin"]["on"] and on["gstr9"]["on"]


def test_3cd_and_caro(s):
    d = s.get(f"{API}ca-tools/audit/3cd", params={"fy": FY}).json()
    a = d["data"]
    assert len(a["cash_40a3"]) == 1 and a["cash_40a3"][0]["amount"] == 20000  # 15000 + 5000 same payee, same day
    assert len(a["cash_269"]) == 1 and a["cash_269"][0]["type"].startswith("taken")
    assert {c["no"] for c in d["clauses"]} >= {"21b", "31", "40", "44"}
    assert s.put(f"{API}ca-tools/audit/3cd", params={"fy": FY}, json={"no": "21b", "status": "qualified", "remark": "Rent paid in cash"}).status_code == 200
    assert s.put(f"{API}ca-tools/audit/3cd", params={"fy": FY}, json={"no": "zz"}).status_code == 400
    d2 = s.get(f"{API}ca-tools/audit/3cd", params={"fy": FY}).json()
    assert next(c for c in d2["clauses"] if c["no"] == "21b")["remark"] == "Rent paid in cash"
    caro = s.get(f"{API}ca-tools/audit/caro", params={"fy": FY}).json()
    assert len(caro["clauses"]) == 21 and "borrowing" in next(c for c in caro["clauses"] if c["no"] == "ix")["auto"]
    x = s.get(f"{API}ca-tools/audit/3cd/xlsx", params={"fy": FY})
    assert x.status_code == 200 and x.content[:2] == b"PK"


def test_26as_import_recon(s):
    txt = ("Form 26AS^\nSr. No.^Name of Deductor^TAN of Deductor^^^^Total Amount Paid / Credited(Rs.)^Total Tax Deducted(Rs.)^Total TDS Deposited(Rs.)\n"
           "1^ALPHA INDUSTRIES PRIVATE LIMITED^MUMA12345B^^^^100000.00^10000.00^10000.00\n2^BETA TRADERS^PNEB54321C^^^^30000.00^3000.00^3000.00\n")
    assert s.post(f"{API}ca-tools/26as/import", params={"fy": FY}, files={"file": ("x.txt", b"nothing here", "text/plain")}).status_code == 400
    r = s.post(f"{API}ca-tools/26as/import", params={"fy": FY}, files={"file": ("26AS.txt", txt.encode(), "text/plain")})
    assert r.status_code == 200, r.text
    d = r.json()
    rows = {x["tan"]: x for x in d["rows"]}
    assert rows["MUMA12345B"]["status"] == "matched" and rows["MUMA12345B"]["books_ledger"] == "Alpha Industries Pvt Ltd"
    assert rows["PNEB54321C"]["status"] == "only_26as" and d["summary"]["tds_26as"] == 13000 and d["summary"]["tds_books"] == 10000


def test_udin_register(s):
    base = {"date": "2026-09-30", "client_name": "Alpha Industries", "doc_type": "Tax audit report (3CA/3CB-3CD)", "fy": "2025-26", "fees": 25000}
    assert s.post(f"{API}ca-tools/udin", json={**base, "udin": "26123456ABCDEFG12!"}).status_code in (400, 422)
    u = f"26123456AB{uuid.uuid4().hex[:8].upper()}"
    r = s.post(f"{API}ca-tools/udin", json={**base, "udin": u.lower()})
    assert r.status_code == 200 and r.json()["udin"] == u
    assert s.post(f"{API}ca-tools/udin", json={**base, "udin": u}).status_code == 400
    assert s.post(f"{API}ca-tools/udin/{r.json()['id']}/revoke", json={"reason": "Wrong client"}).status_code == 200
    assert s.get(f"{API}ca-tools/udin", params={"q": "alpha"}).json()["rows"][0]["status"] == "revoked"
    assert s.get(f"{API}ca-tools/udin/xlsx").content[:2] == b"PK"


def test_gstr9_and_9c(s):
    d = s.get(f"{API}ca-tools/gstr9", params={"fy": FY}).json()
    assert {"table4", "table5", "table6", "table9", "table17_hsn", "gstr9c"} <= set(d)
    c = d["gstr9c"]
    assert c["turnover_books"] == 100000 and c["unreconciled_turnover"] == 100000 - c["turnover_gstr9"]
    assert s.put(f"{API}ca-tools/gstr9/adjustments", params={"fy": FY}, json={"lines": [{"label": "Journal sales not in GST returns", "amount": -100000}]}).status_code == 200
    c2 = s.get(f"{API}ca-tools/gstr9", params={"fy": FY}).json()["gstr9c"]
    assert c2["adjusted_turnover"] == 0 and c2["unreconciled_turnover"] == -c2["turnover_gstr9"]
    assert s.get(f"{API}ca-tools/gstr9/xlsx", params={"fy": FY}).content[:2] == b"PK"
