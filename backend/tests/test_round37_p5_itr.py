"""Round 37 Phase 5 Part 1: ITR-3/4/5/6 JSON from the books, validated against the official AY 2026-27 schema. Also the Round 42 leftovers."""
import os
import random
import uuid
from datetime import date

import requests

API = os.environ["REACT_APP_BACKEND_URL"].rstrip("/") + "/api"
PROFILE = {"pan": "ABCPS1234K", "name": "TEST Sharma", "dob": "1985-05-10", "father_name": "Ram Lal", "flat": "12", "area": "MG Road", "city": "Pune",
           "pincode": "411001", "email": "t@ex.in", "mobile": "9876543210", "verifier_name": "TEST Sharma", "verifier_pan": "ABCPS1234K", "place": "Pune"}


def signup(ind="services"):
    r = requests.post(f"{API}/auth/signup", json={"industry_type": ind, "business_name": f"TEST_P5 {uuid.uuid4().hex[:5]}", "name": "TEST P5", "email": f"test_p5_{uuid.uuid4().hex[:8]}@ex.in",
                                                   "password": "Test@1234", "state": "27-Maharashtra", "phone": f"9{random.randint(100000000, 999999999)}"})
    assert r.status_code == 200, r.text
    s = requests.Session()
    s.headers["Authorization"] = f"Bearer {r.json()['token']}"
    return s


def test_itr_forms_by_status_and_schema():
    s = signup()
    assert s.get(f"{API}/itr/prepare").status_code == 403  # module off by default
    assert s.put(f"{API}/modules", json={"modules": {"itr": True}}).status_code == 200
    ls = s.get(f"{API}/ledgers").json()
    sales = next(l["id"] for l in ls if l["group"] == "sales")
    cash = next(l["id"] for l in ls if l["group"] == "cash")
    d = "2025-09-15" if any(f["name"] == "2025-26" for f in s.get(f"{API}/financial-years").json()) else None
    if d:
        s.post(f"{API}/vouchers", json={"voucher_type": "journal", "date": d, "narration": "TEST sale", "entries": [{"ledger_id": cash, "debit": 900000, "credit": 0}, {"ledger_id": sales, "debit": 0, "credit": 900000}]})
    assert s.put(f"{API}/itr/profile", json={**PROFILE, "pan": "BAD"}).status_code == 400
    for status, form in (("individual", "ITR-3"), ("huf", "ITR-3"), ("firm", "ITR-5"), ("llp", "ITR-5"), ("company", "ITR-6")):
        pan = {"individual": "ABCPS1234K", "huf": "ABCHS1234K", "firm": "ABCFS1234K", "llp": "ABCFS1234K", "company": "ABCCS1234K"}[status]
        assert s.put(f"{API}/itr/profile", json={**PROFILE, "status": status, "pan": pan}).status_code == 200
        r = s.get(f"{API}/itr/prepare").json()
        assert r["form"] == form and r["valid"], (status, r["errors"])
        j = s.get(f"{API}/itr/json")
        assert j.status_code == 200 and form.replace("-", "") in j.json()["ITR"]
    s.put(f"{API}/itr/profile", json={**PROFILE, "status": "individual"})
    r = s.get(f"{API}/itr/prepare", params={"presumptive": "44AD"}).json()
    assert r["form"] == "ITR-4" and r["valid"] and set(r["allowed"]) == {"ITR-3", "ITR-4"}
    assert s.get(f"{API}/itr/prepare", params={"form": "ITR-6"}).status_code == 400  # not allowed for an individual
    s.put(f"{API}/itr/profile", json={**PROFILE, "status": "individual", "pan": "", "verifier_pan": ""})
    bad = s.get(f"{API}/itr/prepare").json()
    assert not bad["valid"] and any("PAN" in e["message"] for e in bad["errors"])
    assert s.get(f"{API}/itr/json").status_code == 400


def test_new_regime_tax_and_rebate():
    import sys
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
    from itr import choose_form, tax_for
    assert tax_for("individual", 1200000)["total"] == 0  # 87A rebate up to Rs 12 lakh
    assert tax_for("individual", 1600000)["tax"] == 120000
    assert tax_for("company", 1000000)["total"] == 251680
    assert choose_form("individual", "44AD", 40000000, 3000000)[0] == "ITR-3"  # turnover over Rs 3 crore


def test_round42_leftovers_search_and_gstin_checksum():
    s = signup()
    assert s.post(f"{API}/ledgers", json={"name": "TEST bad gstin", "group": "sundry_debtors", "gstin": "27AAPFU0939F1ZX"}).status_code == 400
    p = s.post(f"{API}/ledgers", json={"name": "TEST good gstin", "group": "sundry_debtors", "gstin": "27AAPFU0939F1ZV"})
    assert p.status_code == 200, p.text
    sales = next(l["id"] for l in s.get(f"{API}/ledgers").json() if l["group"] == "sales")
    v = s.post(f"{API}/vouchers", json={"voucher_type": "sales", "date": date.today().isoformat(), "party_ledger_id": p.json()["id"], "account_ledger_id": sales, "gst_type": "intra",
                                        "invoice_no": "CUSTSRCH-9", "items": [{"description": "x", "qty": 1, "rate": 100, "gst_rate": 18}]})
    assert v.status_code == 200, v.text
    assert any(r["id"] == v.json()["id"] for r in s.get(f"{API}/vouchers", params={"q": "CUSTSRCH"}).json())


def test_itr7_firm_itr4_and_marginal_relief():
    import sys
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
    from itr import tax_for
    assert tax_for("individual", 1200001)["total"] == 1 and tax_for("individual", 1250000)["total"] == 52000
    s = signup()
    s.put(f"{API}/modules", json={"modules": {"itr": True}})
    for st in ("trust", "society", "institution", "political_party"):
        assert s.put(f"{API}/itr/profile", json={**PROFILE, "status": st, "pan": "AABTS1234K"}).status_code == 200
        r = s.get(f"{API}/itr/prepare").json()
        assert r["form"] == "ITR-7" and r["valid"] and r["draft_schema"] and r["schema_version"] == "V0.1", r["errors"]
        assert "ITR7" in s.get(f"{API}/itr/json").json()["ITR"]
    s.put(f"{API}/itr/profile", json={**PROFILE, "status": "firm", "pan": "AABFS1234K"})
    r = s.get(f"{API}/itr/prepare", params={"presumptive": "44AD"}).json()
    assert r["form"] == "ITR-4" and r["valid"] and r["schema_version"] == "V1.1"
    assert s.get(f"{API}/itr/json", params={"presumptive": "44AD"}).json()["ITR"]["ITR4"]["PersonalInfo"]["Status"] == "F"


def test_44ae_pan_letter_and_audit_reason():
    s = signup()
    s.put(f"{API}/modules", json={"modules": {"itr": True}})
    s.put(f"{API}/itr/profile", json={**PROFILE, "status": "individual"})
    assert s.get(f"{API}/itr/prepare", params={"presumptive": "44AE"}).status_code == 400  # no vehicles yet
    veh = [{"reg_no": "MH12AB1234", "tonnage": 20, "months": 12, "ownership": "OWN"}, {"reg_no": "MH12CD5678", "tonnage": 8, "months": 6, "ownership": "HIRED"}]
    assert s.put(f"{API}/itr/profile", json={**PROFILE, "status": "individual", "vehicles": veh}).status_code == 200
    r = s.get(f"{API}/itr/prepare", params={"presumptive": "44AE"}).json()
    assert r["form"] == "ITR-4" and r["calc"]["income"] == 240000 + 45000 and r["valid"], r["errors"]
    bp = s.get(f"{API}/itr/json", params={"presumptive": "44AE"}).json()["ITR"]["ITR4"]["ScheduleBP"]
    assert len(bp["GoodsDtlsUs44AE"]) == 2 and bp["PersumptiveInc44AE"]["TotPersumInc44AE"] == 285000
    assert "44AE" in r["calc"]["tax_audit_reason"]
    s.put(f"{API}/itr/profile", json={**PROFILE, "status": "company"})  # individual PAN (4th letter P) on a company
    bad = s.get(f"{API}/itr/prepare").json()
    assert not bad["valid"] and "4th letter" in bad["errors"][0]["message"]
    s.put(f"{API}/itr/profile", json={**PROFILE, "status": "company", "pan": "ABCCS1234K", "cash_le_5pct": True})
    ok = s.get(f"{API}/itr/prepare").json()
    assert ok["valid"] and "44AB(a) is not required" in ok["calc"]["tax_audit_reason"] and "5% or less" in ok["calc"]["tax_audit_reason"]


def test_44ad_digital_cash_split():
    s = signup()
    s.put(f"{API}/modules", json={"modules": {"itr": True}})
    s.put(f"{API}/itr/profile", json={**PROFILE, "status": "individual", "cash_receipts": 0})
    r = s.get(f"{API}/itr/prepare", params={"presumptive": "44AD"}).json()
    assert r["calc"]["split_44ad"] == {"cash": 0, "digital": r["books"]["turnover"], "source": "profile"}
    s.put(f"{API}/itr/profile", json={**PROFILE, "status": "individual"})
    assert s.get(f"{API}/itr/prepare", params={"presumptive": "44AD"}).json()["calc"]["split_44ad"]["source"] == "books"
