"""Iteration 71: Round 37 Phase 5 review - ROC module (gate, tracker, profile validation, SRN, exports), advance tax TDS override / projected flags, 44AD cash split."""
import io
import os
import random
import re
import sys
import time
import uuid
from datetime import date

import pytest
import requests

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
API = os.environ["REACT_APP_BACKEND_URL"].rstrip("/") + "/api"
FY = "2025-26"
CREATED = []  # business ids created by this file, cleaned in teardown
TODAY = date.today()


def signup():
    for _ in range(3):
        r = requests.post(f"{API}/auth/signup", json={"industry_type": "services", "business_name": f"TEST_IT71 {uuid.uuid4().hex[:5]}", "name": "TEST IT71",
                                                       "email": f"test_it71_{uuid.uuid4().hex[:8]}@ex.in", "password": "Test@1234", "state": "27-Maharashtra",
                                                       "phone": f"9{random.randint(100000000, 999999999)}"})
        if r.status_code != 429:
            break
        time.sleep(5)
    assert r.status_code == 200, r.text
    s = requests.Session()
    s.headers["Authorization"] = f"Bearer {r.json()['token']}"
    CREATED.append(r.json()["user"]["business_id"])
    return s


@pytest.fixture(scope="module", autouse=True)
def cleanup():
    yield
    from pymongo import MongoClient
    from dotenv import dotenv_values
    env = dotenv_values(os.path.join(os.path.dirname(__file__), "..", ".env"))
    d = MongoClient(env["MONGO_URL"])[env["DB_NAME"]]
    for bid in CREATED:
        for c in d.list_collection_names():
            d[c].delete_many({"business_id": bid})
        d.businesses.delete_many({"id": bid})


BASE = {"entity": "company", "cin": "U12345MH2020PTC123456", "registered_office": "Pune", "email": "a@b.in", "directors": [{"name": "A Kumar", "din": "01234567", "designation": "Director"}],
        "shareholders": 2, "authorised_capital": 1000000, "paid_up_capital": 100000, "board_meetings": 4, "agm_date": "", "auditor_name": "TEST & Co", "auditor_frn": "123456W"}


@pytest.fixture(scope="module")
def roc():
    s = signup()
    # B1 gate off by default
    assert s.get(f"{API}/roc/tracker", params={"fy": FY}).status_code == 403
    m = s.get(f"{API}/modules").json()
    assert "roc" in str(m)
    assert s.put(f"{API}/modules", json={"modules": {"roc": True}}).status_code == 200
    return s


# B1 default off flag in module list
def test_b1_module_default_off():
    from modules import MODULES
    assert MODULES["roc"][0] == "ROC filings" and MODULES["roc"][1] == "Income tax & ROC" and MODULES["roc"][5] is False


# B2 tracker without AGM -> 30 Sep basis, statuses, late fees
def test_b2_tracker_no_agm(roc):
    t = roc.get(f"{API}/roc/tracker", params={"fy": FY}).json()
    by = {}
    for r in t:
        by.setdefault(r["form"], []).append(r)
    assert by["DPT-3"][0]["due"] == "2026-06-30"
    assert sorted(r["due"] for r in by["MSME-1"]) == ["2026-04-30", "2026-10-31"]
    assert by["AGM"][0]["due"] == "2026-09-30" and by["DIR-3 KYC"][0]["due"] == "2026-09-30"
    assert by["ADT-1"][0]["due"] == "2026-10-15" and by["AOC-4"][0]["due"] == "2026-10-30" and by["MGT-7"][0]["due"] == "2026-11-29"
    aoc = by["AOC-4"][0]
    days = (date(2026, 10, 30) - TODAY).days
    assert aoc["days_left"] == days and aoc["status"] == "overdue" and aoc["late_fee"] == 100 * -days
    assert by["DPT-3"][0]["late_fee"] == 0 and by["ADT-1"][0]["late_fee"] == 0
    assert "30 September" in aoc["basis"]


# B2/B4 tracker keys must be unique (two MSME-1 rows)
def test_b2_tracker_keys_unique(roc):
    t = roc.get(f"{API}/roc/tracker", params={"fy": FY}).json()
    keys = [r["key"] for r in t]
    assert len(keys) == len(set(keys)), f"duplicate tracker keys: {keys}"


# B4 marking one MSME-1 must not mark the other
def test_b4_msme_rows_independent(roc):
    t = roc.get(f"{API}/roc/tracker", params={"fy": FY}).json()
    msme = [r for r in t if r["form"] == "MSME-1"]
    t2 = roc.put(f"{API}/roc/tracker/filed", params={"fy": FY}, json={"key": msme[0]["key"], "srn": "MS1234567", "filed_on": "2026-04-20"}).json()
    st = [r["status"] for r in t2 if r["form"] == "MSME-1"]
    roc.put(f"{API}/roc/tracker/filed", params={"fy": FY}, json={"key": msme[0]["key"], "srn": "", "filed_on": ""})
    assert st.count("filed") == 1, f"filing one MSME-1 marked: {st}"


# B3 profile validation
def test_b3_profile_validation(roc):
    p = lambda **k: roc.put(f"{API}/roc/profile", params={"fy": FY}, json={**BASE, **k})
    r = p(cin="BAD")
    assert r.status_code == 400 and "U12345MH2020PTC123456" in r.json()["detail"]
    r = p(directors=[{"name": "X", "din": "1234567"}])
    assert r.status_code == 400 and "8 digits" in r.json()["detail"]
    r = p(directors=[{"name": "X", "din": "1234567a"}])
    assert r.status_code == 400
    assert p(agm_date="2026-03-31").status_code == 400
    assert p(agm_date="2027-01-05").status_code == 400
    assert p(agm_date="31-09-2026").status_code == 400
    assert p(incorporated_on="2020/01/01").status_code == 400
    assert p(entity="llp", cin="U12345MH2020PTC123456").status_code == 400
    assert p(cin="u12345mh2020ptc123456").json()["cin"] == "U12345MH2020PTC123456"


# B3 empty director name -> should be a plain (not pydantic) error
def test_b3_empty_director_name(roc):
    r = roc.put(f"{API}/roc/profile", params={"fy": FY}, json={**BASE, "directors": [{"name": "", "din": "01234567"}]})
    print("empty director:", r.status_code, r.text[:300])
    assert r.status_code in (400, 422)


# B2/B3 AGM date moves ADT-1/AOC-4/MGT-7
def test_b3_agm_and_persist(roc):
    r = roc.put(f"{API}/roc/profile", params={"fy": FY}, json={**BASE, "agm_date": "2026-09-20", "small_company": True})
    assert r.status_code == 200 and r.json()["agm_date"] == "2026-09-20"
    g = roc.get(f"{API}/roc/profile", params={"fy": FY}).json()
    assert g["cin"] == "U12345MH2020PTC123456" and g["directors"][0]["din"] == "01234567" and g["small_company"] is True
    assert roc.get(f"{API}/roc/profile", params={"fy": "2024-25"}).json()["agm_date"] == ""
    t = {r["form"]: r["due"] for r in roc.get(f"{API}/roc/tracker", params={"fy": FY}).json()}
    assert t["ADT-1"] == "2026-10-05" and t["AOC-4"] == "2026-10-20" and t["MGT-7A"] == "2026-11-19"
    roc.put(f"{API}/roc/profile", params={"fy": FY}, json={**BASE, "agm_date": "2026-09-20"})


# B4 SRN rules
def test_b4_srn(roc):
    t = roc.get(f"{API}/roc/tracker", params={"fy": FY}).json()
    aoc = next(r for r in t if r["form"] == "AOC-4")
    assert roc.put(f"{API}/roc/tracker/filed", params={"fy": FY}, json={"key": aoc["key"], "srn": "AB1234567", "filed_on": ""}).status_code == 400
    assert roc.put(f"{API}/roc/tracker/filed", params={"fy": FY}, json={"key": aoc["key"], "srn": "AB-12", "filed_on": "2026-10-15"}).status_code == 400
    assert roc.put(f"{API}/roc/tracker/filed", params={"fy": FY}, json={"key": "nope", "srn": "AB1234567", "filed_on": "2026-10-15"}).status_code == 404
    t2 = roc.put(f"{API}/roc/tracker/filed", params={"fy": FY}, json={"key": aoc["key"], "srn": "ab1234567", "filed_on": "2026-10-15"}).json()
    row = next(r for r in t2 if r["key"] == aoc["key"])
    assert row["status"] == "filed" and row["srn"] == "AB1234567" and row["late_fee"] == 0
    row = next(r for r in roc.get(f"{API}/roc/tracker", params={"fy": FY}).json() if r["key"] == aoc["key"])
    assert row["filed_on"] == "2026-10-15"


# B5 forms + exports + LLP
def test_b5_forms_exports_llp(roc):
    f = roc.get(f"{API}/roc/forms", params={"fy": FY}).json()
    assert f["missing"] == [] and f["entity"] == "company"
    pl = f["aoc4"]["profit_and_loss"]
    assert set(pl) >= {"revenue_from_operations", "profit_before_tax", "profit_after_tax"}
    x = roc.get(f"{API}/roc/export/aoc4", params={"fy": FY, "fmt": "xlsx"})
    assert x.status_code == 200 and "AOC-4_FY2025-26.xlsx" in x.headers["content-disposition"]
    from openpyxl import load_workbook
    ws = load_workbook(io.BytesIO(x.content)).active
    vals = [str(c.value) for c in ws["B"]]
    assert "U12345MH2020PTC123456" in vals and "01234567" in vals
    assert roc.get(f"{API}/roc/export/aoc4", params={"fy": FY, "fmt": "json"}).json()["general"]["cin"] == "U12345MH2020PTC123456"
    m = roc.get(f"{API}/roc/export/mgt7", params={"fy": FY, "fmt": "xlsx"})
    assert m.status_code == 200 and len(m.content) > 1000
    assert roc.get(f"{API}/roc/export/mgt7", params={"fy": FY, "fmt": "json"}).json()["share_capital"]["authorised"] == 1000000
    assert roc.get(f"{API}/roc/export/xyz", params={"fy": FY}).status_code == 422
    # missing list on a blank profile
    r = roc.put(f"{API}/roc/profile", params={"fy": FY}, json={**BASE, "cin": "", "auditor_name": "", "directors": []})
    miss = roc.get(f"{API}/roc/forms", params={"fy": FY}).json()["missing"]
    assert {"CIN", "Auditor name", "AGM date", "At least one director with DIN"} <= set(miss), miss
    assert roc.put(f"{API}/roc/profile", params={"fy": FY}, json={**BASE, "entity": "llp", "cin": "AAB-1234"}).status_code == 200
    e = roc.get(f"{API}/roc/export/aoc4", params={"fy": FY})
    assert e.status_code == 400 and "LLP" in e.json()["detail"]
    t = {r["form"] for r in roc.get(f"{API}/roc/tracker", params={"fy": FY}).json()}
    assert t == {"LLP Form 11", "LLP Form 8", "DIR-3 KYC"}


# A1/A2/A5 advance tax
def test_a_advance_tax():
    s = signup()
    assert s.put(f"{API}/modules", json={"modules": {"advance_tax": True}}).status_code == 200
    fy = "2026-27"
    e = s.put(f"{API}/advance-tax/settings", params={"fy": fy}, json={"estimated_income": 3000000, "expected_tds": None}).json()
    assert e["fy"] == fy and e["settings"]["expected_tds"] is None and e["tds"] == 0
    full = e["tax"]["total"]
    e = s.put(f"{API}/advance-tax/settings", params={"fy": fy}, json={"estimated_income": 3000000, "expected_tds": 50000}).json()
    assert e["tds"] == 50000 and e["net_tax"] == full - 50000
    e = s.put(f"{API}/advance-tax/settings", params={"fy": fy}, json={"estimated_income": 3000000, "expected_tds": 0}).json()
    assert e["tds"] == 0 and e["net_tax"] == full and e["settings"]["expected_tds"] == 0
    g = s.get(f"{API}/advance-tax", params={"fy": fy}).json()
    assert g["settings"]["expected_tds"] == 0 and g["tds"] == 0
    rows = {r["due"]: r for r in g["rows"]}
    assert rows["2027-03-15"]["projected"] is True and rows["2026-06-15"]["projected"] is False and rows["2027-03-15"]["interest_234c"] > 0
    assert g["projected_234b"] is True
    # other FY isolated
    o = s.get(f"{API}/advance-tax", params={"fy": "2025-26"}).json()
    assert o["fy"] == "2025-26" and o["estimated_by_user"] is False
    assert s.get(f"{API}/advance-tax", params={"fy": "2026"}).status_code == 400


# A7 Pay now link
def test_a7_pay_now_link():
    src = open(os.path.join(os.path.dirname(__file__), "..", "advance_tax.py")).read()
    assert "https://eportal.incometax.gov.in/iec/foservices/#/e-pay-tax-prelogin/user-details" in src and "Pay now" in src and "{EPAY}" in src


# A6 44AD cash from books via cash sale in FY 2025-26
def test_a6_44ad_cash_from_books():
    from test_round37_p5_itr import PROFILE
    s = signup()
    s.put(f"{API}/modules", json={"modules": {"itr": True}})
    s.get(f"{API}/financial-years")
    print("fy create", s.post(f"{API}/financial-years", json={"start_year": 2025}).status_code)
    led = s.get(f"{API}/ledgers").json()
    sales = next(l["id"] for l in led if l["group"] == "sales")
    cash = next(l["id"] for l in led if l["group"] == "cash")
    bank = next((l["id"] for l in led if l["group"] == "bank"), None)
    v = s.post(f"{API}/vouchers", json={"voucher_type": "sales", "date": "2025-12-10", "party_ledger_id": cash, "account_ledger_id": sales, "gst_type": "intra",
                                        "invoice_no": "IT71-C1", "items": [{"description": "x", "qty": 1, "rate": 100000, "gst_rate": 0}]})
    print("cash sale", v.status_code, v.text[:200])
    assert v.status_code == 200
    if bank:
        v2 = s.post(f"{API}/vouchers", json={"voucher_type": "sales", "date": "2025-12-11", "party_ledger_id": bank, "account_ledger_id": sales, "gst_type": "intra",
                                             "invoice_no": "IT71-B1", "items": [{"description": "y", "qty": 1, "rate": 300000, "gst_rate": 0}]})
        print("bank sale", v2.status_code, v2.text[:200])
    s.put(f"{API}/itr/profile", json={**PROFILE, "status": "individual"})
    r = s.get(f"{API}/itr/prepare", params={"presumptive": "44AD"}).json()
    sp = r["calc"]["split_44ad"]
    print("books", r["books"]["turnover"], r["books"].get("cash_receipts"), sp, r["calc"]["income"])
    assert sp["source"] == "books" and sp["cash"] == 100000 and sp["digital"] == r["books"]["turnover"] - 100000
    exp = sp["digital"] * 0.06 + sp["cash"] * 0.08
    assert abs(r["calc"]["income"] - max(exp, r["books"]["pbt"])) <= 1
    s.put(f"{API}/itr/profile", json={**PROFILE, "status": "individual", "cash_receipts": 999999999})
    sp = s.get(f"{API}/itr/prepare", params={"presumptive": "44AD"}).json()["calc"]["split_44ad"]
    assert sp["source"] == "profile" and sp["cash"] == r["books"]["turnover"] and sp["digital"] == 0
