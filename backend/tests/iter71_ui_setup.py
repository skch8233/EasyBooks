"""Iteration 71 UI setup: one TEST_ business with FY 2025-26 and 2026-27; modules left OFF so the UI can switch ROC on."""
import json
import os
import random
import uuid

import requests

API = os.environ["REACT_APP_BACKEND_URL"].rstrip("/") + "/api"
r = requests.post(f"{API}/auth/signup", json={"industry_type": "services", "business_name": f"TEST_IT71UI {uuid.uuid4().hex[:5]}", "name": "TEST IT71 UI",
                                               "email": f"test_it71ui_{uuid.uuid4().hex[:8]}@ex.in", "password": "Test@1234", "state": "27-Maharashtra",
                                               "phone": f"9{random.randint(100000000, 999999999)}"})
r.raise_for_status()
tok = r.json()["token"]
s = requests.Session()
s.headers["Authorization"] = f"Bearer {tok}"
s.get(f"{API}/financial-years")
s.post(f"{API}/financial-years", json={"start_year": 2025})
s.put(f"{API}/modules", json={"modules": {"itr": True, "advance_tax": True}})
s.put(f"{API}/advance-tax/settings", params={"fy": "2026-27"}, json={"estimated_income": 3000000, "expected_tds": None})
print(json.dumps({"token": tok, "bid": r.json()["user"]["business_id"], "email": r.json()["user"]["email"]}))
