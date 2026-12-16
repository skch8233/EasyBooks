"""Round 37 Phase 5 Part 3: ROC - AOC-4 / MGT-7 data, due date tracker, SRN, reminders."""
import io
import os
import random
import sys
import uuid
from datetime import date

import requests

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
API = os.environ["REACT_APP_BACKEND_URL"].rstrip("/") + "/api"
FY = "2025-26"


def signup():
    r = requests.post(f"{API}/auth/signup", json={"industry_type": "services", "business_name": f"TEST_ROC {uuid.uuid4().hex[:5]}", "name": "TEST ROC", "email": f"test_roc_{uuid.uuid4().hex[:8]}@ex.in",
                                                   "password": "Test@1234", "state": "27-Maharashtra", "phone": f"9{random.randint(100000000, 999999999)}"})
    assert r.status_code == 200, r.text
    s = requests.Session()
    s.headers["Authorization"] = f"Bearer {r.json()['token']}"
    return s


def test_due_dates_from_agm():
    from roc import due_list
    rows = {r["form"]: r["due"] for r in due_list(FY, "company", date(2026, 9, 20), False)}
    assert rows["ADT-1"] == date(2026, 10, 5) and rows["AOC-4"] == date(2026, 10, 20) and rows["MGT-7"] == date(2026, 11, 19) and rows["DPT-3"] == date(2026, 6, 30)
    assert "MGT-7A" in {r["form"] for r in due_list(FY, "company", None, True)}
    assert {r["form"] for r in due_list(FY, "llp", None, False)} == {"LLP Form 11", "LLP Form 8", "DIR-3 KYC"}


def test_roc_flow():
    s = signup()
    assert s.get(f"{API}/roc/tracker", params={"fy": FY}).status_code == 403
    assert s.put(f"{API}/modules", json={"modules": {"roc": True}}).status_code == 200
    base = {"entity": "company", "cin": "U12345MH2020PTC123456", "registered_office": "Pune", "email": "a@b.in", "directors": [{"name": "A Kumar", "din": "01234567", "designation": "Director"}],
            "shareholders": 2, "authorised_capital": 1000000, "paid_up_capital": 100000, "board_meetings": 4, "agm_date": "2026-09-20", "auditor_name": "TEST & Co", "auditor_frn": "123456W"}
    assert s.put(f"{API}/roc/profile", params={"fy": FY}, json={**base, "cin": "BAD"}).status_code == 400
    assert s.put(f"{API}/roc/profile", params={"fy": FY}, json={**base, "directors": [{"name": "X", "din": "12"}]}).status_code == 400
    assert s.put(f"{API}/roc/profile", params={"fy": FY}, json={**base, "agm_date": "2026-02-01"}).status_code == 400
    assert s.put(f"{API}/roc/profile", params={"fy": FY}, json=base).status_code == 200
    t = s.get(f"{API}/roc/tracker", params={"fy": FY}).json()
    aoc = next(r for r in t if r["form"] == "AOC-4")
    assert aoc["due"] == "2026-10-20"
    assert s.put(f"{API}/roc/tracker/filed", params={"fy": FY}, json={"key": aoc["key"], "srn": "AB1234567", "filed_on": ""}).status_code == 400
    t2 = s.put(f"{API}/roc/tracker/filed", params={"fy": FY}, json={"key": aoc["key"], "srn": "AB1234567", "filed_on": "2026-10-15"}).json()
    assert next(r for r in t2 if r["key"] == aoc["key"])["status"] == "filed"
    f = s.get(f"{API}/roc/forms", params={"fy": FY}).json()
    assert f["missing"] == [] and f["mgt7"]["directors"][0]["din"] == "01234567"
    x = s.get(f"{API}/roc/export/aoc4", params={"fy": FY, "fmt": "xlsx"})
    assert x.status_code == 200
    from openpyxl import load_workbook
    ws = load_workbook(io.BytesIO(x.content)).active
    assert any("Cin" in str(c.value) for c in ws["A"])
    assert s.get(f"{API}/roc/export/mgt7", params={"fy": FY, "fmt": "json"}).json()["form"] == "MGT-7"
    s.put(f"{API}/roc/profile", params={"fy": FY}, json={**base, "entity": "llp", "cin": "AAB-1234"})
    assert s.get(f"{API}/roc/export/aoc4", params={"fy": FY}).status_code == 400


def test_reminders_run():
    import asyncio
    import roc
    asyncio.run(roc.run_reminders())
