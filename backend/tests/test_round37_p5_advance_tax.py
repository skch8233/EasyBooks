"""Round 37 Phase 5 Part 2: advance tax estimate, 234B/234C, reminders."""
import os
import random
import sys
import uuid
from datetime import date

import requests

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
API = os.environ["REACT_APP_BACKEND_URL"].rstrip("/") + "/api"


def signup():
    r = requests.post(f"{API}/auth/signup", json={"industry_type": "services", "business_name": f"TEST_ADV {uuid.uuid4().hex[:5]}", "name": "TEST ADV", "email": f"test_adv_{uuid.uuid4().hex[:8]}@ex.in",
                                                   "password": "Test@1234", "state": "27-Maharashtra", "phone": f"9{random.randint(100000000, 999999999)}"})
    assert r.status_code == 200, r.text
    s = requests.Session()
    s.headers["Authorization"] = f"Bearer {r.json()['token']}"
    return s


def test_234c_and_234b_maths():
    from advance_tax import interest
    tax = 100000
    none = interest(tax, [], "2025-26", False, date(2026, 7, 31))
    assert [r["interest_234c"] for r in none["rows"]] == [450, 1350, 2250, 1000]
    assert none["interest_234b"] == 4000 and none["months_234b"] == 4  # 1% x 4 months (Apr-Jul) on Rs 1,00,000
    ontime = interest(tax, [(date(2025, 6, 10), 15000), (date(2025, 9, 10), 30000), (date(2025, 12, 10), 30000), (date(2026, 3, 10), 25000)], "2025-26", False, date(2026, 7, 31))
    assert ontime["interest_234c"] == 0 and ontime["interest_234b"] == 0
    safe = interest(tax, [(date(2025, 6, 10), 12000), (date(2025, 9, 10), 24000), (date(2025, 12, 10), 39000), (date(2026, 3, 10), 25000)], "2025-26", False, date(2026, 7, 31))
    assert safe["rows"][0]["interest_234c"] == 0 and safe["rows"][1]["interest_234c"] == 0  # 12% / 36% rule
    pres = interest(tax, [], "2025-26", True, date(2026, 7, 31))
    assert len(pres["rows"]) == 1 and pres["rows"][0]["interest_234c"] == 1000
    assert interest(9000, [], "2025-26", False, date(2026, 7, 31))["applies"] is False


def test_endpoint_and_gate():
    s = signup()
    assert s.get(f"{API}/advance-tax").status_code == 403
    assert s.put(f"{API}/modules", json={"modules": {"advance_tax": True}}).status_code == 200
    r = s.put(f"{API}/advance-tax/settings", params={"fy": "2025-26"}, json={"estimated_income": 3000000, "presumptive": False, "expected_tds": 50000, "reminders": True, "filing_date": "2026-07-31"})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["income"] == 3000000 and d["estimated_by_user"] and d["tds"] == 50000 and d["applies"]
    assert d["net_tax"] == d["tax"]["total"] - 50000 and d["interest_234b"] > 0 and d["interest_234c"] > 0
    assert s.put(f"{API}/advance-tax/settings", json={"filing_date": "31-07-2026"}).status_code == 400
    assert s.get(f"{API}/advance-tax", params={"fy": "bad"}).status_code == 400


def test_tds_zero_override_and_projection():
    s = signup()
    s.put(f"{API}/modules", json={"modules": {"advance_tax": True}})
    d = s.put(f"{API}/advance-tax/settings", json={"estimated_income": 3000000, "expected_tds": 0}).json()
    assert d["tds"] == 0 and d["net_tax"] == d["tax"]["total"] and d["settings"]["expected_tds"] == 0
    assert any(r["projected"] for r in d["rows"]) and all(not r["projected"] for r in d["rows"] if r["due"] < date.today().isoformat())
    d2 = s.put(f"{API}/advance-tax/settings", json={"estimated_income": 3000000, "expected_tds": None}).json()
    assert d2["settings"]["expected_tds"] is None
