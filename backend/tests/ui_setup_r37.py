"""UI seed for Round 37 Phase 2 CA tools. Prints JSON with login and a sample 26AS file path."""
import json
import os
import sys
import uuid

sys.path.insert(0, os.path.dirname(__file__))
import conftest  # noqa: E402

conftest.pytest_configure(object())
import requests  # noqa: E402

API = os.environ["REACT_APP_BACKEND_URL"].rstrip("/") + "/api/"
U = uuid.uuid4().hex[:5]
em = f"r37ui{U}@test.in"
r = requests.post(f"{API}auth/signup", json={"business_name": f"TEST_37UI CA Firm {U}", "name": "CA UI", "email": em, "password": "Test@1234", "state": "27-Maharashtra", "industry_type": "services"}).json()
x = requests.Session()
x.headers.update({"Authorization": f"Bearer {r['token']}"})
led = lambda n, g: x.post(f"{API}ledgers", json={"name": n, "group": g}).json()["id"]
cust, tds, rent, loan = led("Alpha Industries Pvt Ltd", "sundry_debtors"), led("TDS Receivable", "current_assets"), led("Office Rent", "indirect_expense"), led("Loan from Ravi", "loans")
ls = x.get(f"{API}ledgers").json()
sales, cash = next(l["id"] for l in ls if l["group"] == "sales"), next(l["id"] for l in ls if l["group"] == "cash")
for d, c, a in ((cust, sales, 100000), (tds, cust, 10000), (rent, cash, 15000), (cash, loan, 50000)):
    x.post(f"{API}vouchers", json={"voucher_type": "journal", "date": "2026-06-10", "narration": "seed", "entries": [{"ledger_id": d, "debit": a, "credit": 0}, {"ledger_id": c, "debit": 0, "credit": a}]})
path = "/tmp/sample_26AS.txt"
open(path, "w").write("Sr. No.^Name of Deductor^TAN of Deductor^^^^Total Amount Paid / Credited(Rs.)^Total Tax Deducted(Rs.)^Total TDS Deposited(Rs.)\n"
                      "1^ALPHA INDUSTRIES PRIVATE LIMITED^MUMA12345B^^^^100000.00^10000.00^10000.00\n2^BETA TRADERS^PNEB54321C^^^^30000.00^3000.00^3000.00\n")
print(json.dumps({"email": em, "password": "Test@1234", "business_id": r["user"]["business_id"], "sample_26as": path}))
