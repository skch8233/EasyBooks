"""UI seed for Round 37 Phase 3 part 1 (Rule 37 & MSME alerts). Prints JSON."""
import json
import os
import sys
import uuid
from datetime import date, timedelta

sys.path.insert(0, os.path.dirname(__file__))
import conftest  # noqa: E402

conftest.pytest_configure(object())
import requests  # noqa: E402

API = os.environ["REACT_APP_BACKEND_URL"].rstrip("/") + "/api/"
U = uuid.uuid4().hex[:5]
em = f"r37p3ui{U}@test.in"
r = requests.post(f"{API}auth/signup", json={"business_name": f"TEST_37P3UI {U}", "name": "Owner", "email": em, "password": "Test@1234", "state": "27-Maharashtra", "industry_type": "wholesale"}).json()
x = requests.Session()
x.headers.update({"Authorization": f"Bearer {r['token']}"})
sup = x.post(f"{API}ledgers", json={"name": "Micro Supplier", "group": "sundry_creditors", "msme_udyam": "UDYAM-MH-01-0012345", "msme_category": "micro", "msme_written_agreement": True}).json()["id"]
big = x.post(f"{API}ledgers", json={"name": "Big Supplier", "group": "sundry_creditors"}).json()["id"]
pur = next(l["id"] for l in x.get(f"{API}ledgers").json() if l["group"] == "purchase")
for led, days in ((big, 160), (big, 190), (sup, 50), (sup, 40)):
    x.post(f"{API}vouchers", json={"voucher_type": "purchase", "date": (date.today() - timedelta(days=days)).isoformat(), "party_ledger_id": led, "account_ledger_id": pur, "gst_type": "intra",
                                   "items": [{"description": "Goods", "hsn": "8471", "qty": 10, "rate": 100, "gst_rate": 18}]})
print(json.dumps({"email": em, "password": "Test@1234"}))
