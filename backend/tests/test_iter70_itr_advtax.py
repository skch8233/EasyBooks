"""Iteration 70: ITR follow-ups (44AE, PAN 4th letter, audit wording, 5% limits) + advance tax (234B/234C, payments, gate, reminders)."""
import asyncio
import os
import random
import sys
import uuid
from datetime import date, timedelta

import pytest
import requests

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
API = os.environ["REACT_APP_BACKEND_URL"].rstrip("/") + "/api"
PROFILE = {"pan": "ABCPS1234K", "name": "TEST Sharma", "dob": "1985-05-10", "father_name": "Ram Lal", "flat": "12", "area": "MG Road", "city": "Pune",
           "pincode": "411001", "email": "t@ex.in", "mobile": "9876543210", "verifier_name": "TEST Sharma", "verifier_pan": "ABCPS1234K", "place": "Pune"}


def signup(prefix="TEST_P5I70"):
    r = requests.post(f"{API}/auth/signup", json={"industry_type": "services", "business_name": f"{prefix} {uuid.uuid4().hex[:5]}", "name": "TEST I70",
                                                   "email": f"test_i70_{uuid.uuid4().hex[:8]}@ex.in", "password": "Test@1234", "state": "27-Maharashtra",
                                                   "phone": f"9{random.randint(100000000, 999999999)}"})
    assert r.status_code == 200, r.text
    s = requests.Session()
    s.headers["Authorization"] = f"Bearer {r.json()['token']}"
    return s


@pytest.fixture(scope="module")
def itr_s():
    s = signup()
    assert s.put(f"{API}/modules", json={"modules": {"itr": True}}).status_code == 200
    return s


# --- A1 44AE
def test_44ae_maths_unit():
    from itr import income_44ae
    r = income_44ae([{"reg_no": "A", "tonnage": 20, "months": 12, "ownership": "OWN"}, {"reg_no": "B", "tonnage": 8, "months": 6, "ownership": "OWN"},
                     {"reg_no": "C", "tonnage": 12, "months": 12, "ownership": "OWN"}])
    assert [x["income"] for x in r] == [240000, 45000, 90000]  # exactly 12 t is not 'over 12 t'


def test_44ae_api(itr_s):
    s = itr_s
    s.put(f"{API}/itr/profile", json={**PROFILE, "status": "individual", "vehicles": []})
    e = s.get(f"{API}/itr/prepare", params={"presumptive": "44AE"})
    assert e.status_code == 400 and "vehicle" in e.text.lower()
    veh = [{"reg_no": "MH12AB1234", "tonnage": 20, "months": 12, "ownership": "OWN"}, {"reg_no": "MH12CD5678", "tonnage": 8, "months": 6, "ownership": "LEASE"}]
    assert s.put(f"{API}/itr/profile", json={**PROFILE, "status": "individual", "vehicles": veh}).status_code == 200
    r = s.get(f"{API}/itr/prepare", params={"presumptive": "44AE"}).json()
    assert r["form"] == "ITR-4" and r["valid"] and r["calc"]["income"] == 285000 and len(r["calc"]["vehicles"]) == 2
    rows = s.get(f"{API}/itr/json", params={"presumptive": "44AE"}).json()["ITR"]["ITR4"]["ScheduleBP"]["GoodsDtlsUs44AE"]
    assert [x["RegNumberGoodsCarriage"] for x in rows] == ["MH12AB1234", "MH12CD5678"] and rows[1]["OwnedLeasedHiredFlag"] == "LEASE"
    assert s.put(f"{API}/itr/profile", json={**PROFILE, "vehicles": [{"reg_no": "X", "tonnage": 5, "months": 13}]}).status_code == 422


# --- A2 PAN 4th letter
@pytest.mark.parametrize("status,good,bad", [("huf", "ABCHS1234K", "ABCPS1234K"), ("firm", "ABCFS1234K", "ABCCS1234K"), ("llp", "ABCFS1234K", "ABCPS1234K"),
                                             ("aop", "ABCAS1234K", "ABCBS1234K"), ("boi", "ABCBS1234K", "ABCAS1234K"), ("company", "ABCCS1234K", "ABCFS1234K"),
                                             ("trust", "ABCTS1234K", "ABCAS1234K"), ("society", "ABCAS1234K", "ABCGS1234K"), ("institution", "ABCGS1234K", "ABCPS1234K"),
                                             ("political_party", "ABCTS1234K", "ABCHS1234K")])
def test_pan_4th_letter(itr_s, status, good, bad):
    s = itr_s
    s.put(f"{API}/itr/profile", json={**PROFILE, "status": status, "pan": bad, "vehicles": []})
    r = s.get(f"{API}/itr/prepare").json()
    assert not r["valid"] and any("4th letter" in e["message"] for e in r["errors"])
    assert s.get(f"{API}/itr/json").status_code == 400
    s.put(f"{API}/itr/profile", json={**PROFILE, "status": status, "pan": good})
    r = s.get(f"{API}/itr/prepare").json()
    assert not any("4th letter" in e["message"] for e in r["errors"]), r["errors"]


# --- A3 audit wording and 5% limits
def test_tax_audit_and_limits_unit():
    from itr import choose_form, tax_audit
    assert tax_audit("individual", "ITR-3", None, 15000000, False, False)[0] is True
    req, msg = tax_audit("individual", "ITR-3", None, 15000000, True, False)
    assert req is False and "Rs 10 crore" in msg and "5% or less" in msg
    assert "Rs 1 crore" in tax_audit("company", "ITR-6", None, 15000000, False, False)[1] and tax_audit("company", "ITR-6", None, 15000000, False, False)[0]
    assert tax_audit("individual", "ITR-3", None, 6000000, False, True)[0] is True  # profession > 50 lakh
    assert tax_audit("individual", "ITR-3", None, 6000000, True, True)[0] is False  # within 75 lakh
    assert "Form 10B" in tax_audit("trust", "ITR-7", None, 99999999, False, False)[1]
    assert tax_audit("individual", "ITR-4", "44AD", 25000000, True, False)[0] is False
    assert choose_form("individual", "44AD", 25000000, 2000000, False)[0] == "ITR-3"
    assert choose_form("individual", "44AD", 25000000, 2000000, True)[0] == "ITR-4"
    assert choose_form("individual", "44ADA", 6000000, 3000000, False)[0] == "ITR-3"
    assert choose_form("individual", "44ADA", 6000000, 3000000, True)[0] == "ITR-4"


# --- B advance tax
@pytest.fixture(scope="module")
def adv_s():
    s = signup("TEST_P5ADV70")
    return s


def test_adv_gate_and_module(adv_s):
    s = adv_s
    assert s.get(f"{API}/advance-tax").status_code == 403
    mods = s.get(f"{API}/modules").json()
    txt = str(mods)
    assert "advance_tax" in txt and "Advance tax" in txt
    assert s.put(f"{API}/modules", json={"modules": {"advance_tax": True}}).status_code == 200
    d = s.get(f"{API}/advance-tax").json()
    assert d["fy"] == "2026-27" and "rows" in d and "next" in d


def test_adv_example_and_presumptive(adv_s):
    s = adv_s
    fy = "2025-26"
    # individual new regime: find income whose tax ~ any; just check 234 consistency for the user's numbers
    d = s.put(f"{API}/advance-tax/settings", params={"fy": fy}, json={"estimated_income": 3000000, "expected_tds": 0, "presumptive": False, "reminders": True, "filing_date": "2026-07-31"}).json()
    tax = d["net_tax"]
    assert [r["cum_pct"] for r in d["rows"]] == [15, 45, 75, 100] and [r["due"] for r in d["rows"]] == ["2025-06-15", "2025-09-15", "2025-12-15", "2026-03-15"]
    exp_c = [int(tax * p / 100 / 100) * 100 * m // 100 for p, m in ((15, 3), (45, 3), (75, 3), (100, 1))]
    assert [r["interest_234c"] for r in d["rows"]] == exp_c
    assert d["interest_234b"] == int(tax / 100) * 100 * 4 // 100 and d["total_interest"] == d["interest_234b"] + d["interest_234c"]
    assert d["next"] is None  # previous FY, all due dates passed
    p = s.put(f"{API}/advance-tax/settings", params={"fy": fy}, json={"estimated_income": 3000000, "expected_tds": 0, "presumptive": True, "reminders": True, "filing_date": "2026-07-31"}).json()
    assert len(p["rows"]) == 1 and p["rows"][0]["due"] == "2026-03-15"
    n = s.put(f"{API}/advance-tax/settings", params={"fy": fy}, json={"estimated_income": 1300000, "expected_tds": 75000, "presumptive": False, "reminders": True}).json()
    assert n["net_tax"] == 3000 and n["applies"] is False and n["rows"] == [] and n["total_interest"] == 0


def test_adv_payments_from_ledger(adv_s):
    s = adv_s
    lr = s.post(f"{API}/ledgers", json={"name": "Advance Tax", "group": "current_assets"})
    assert lr.status_code == 200, lr.text
    adv = lr.json()["id"]
    ls = s.get(f"{API}/ledgers").json()
    bank = next(l["id"] for l in ls if l["group"] in ("bank", "cash"))
    s.put(f"{API}/advance-tax/settings", json={"estimated_income": 3000000, "expected_tds": 0, "presumptive": False, "reminders": True, "filing_date": "2027-07-31"})
    before = s.get(f"{API}/advance-tax").json()
    v = s.post(f"{API}/vouchers", json={"voucher_type": "journal", "date": "2026-06-10", "narration": "TEST adv tax", "entries": [{"ledger_id": adv, "debit": 20000, "credit": 0}, {"ledger_id": bank, "debit": 0, "credit": 20000}]})
    assert v.status_code == 200, v.text
    d = s.get(f"{API}/advance-tax").json()
    assert d["paid"] == 20000 and len(d["payments"]) == 1 and d["payments"][0]["date"] == "2026-06-10"
    assert d["rows"][0]["paid_by_due"] == 20000 and d["rows"][0]["shortfall"] < before["rows"][0]["shortfall"]
    nxt = {15: .15, 45: .45, 75: .75, 100: 1}[d["next"]["cum_pct"]]  # next instalment depends on today's date
    assert d["next"]["due"] >= date.today().isoformat() and d["next"]["pay_now"] == max(round(d["net_tax"] * nxt) - 20000, 0)
    assert s.get(f"{API}/advance-tax", params={"fy": "2025-26"}).json()["paid"] == 0  # outside FY


def test_adv_validation(adv_s):
    s = adv_s
    assert s.put(f"{API}/advance-tax/settings", json={"filing_date": "31-07-2026"}).status_code == 400
    assert s.put(f"{API}/advance-tax/settings", json={"estimated_income": -5}).status_code == 422
    assert s.get(f"{API}/advance-tax", params={"fy": "bad"}).status_code == 400


# --- B5 reminders logic (in-process, emails mocked, fake business id)
def test_reminder_once_per_due():
    import advance_tax as A
    import emailer
    import modules
    from db import db
    bid = f"TEST_P5REM_{uuid.uuid4().hex[:8]}"
    sent = []
    due = (date.today() + timedelta(days=7)).isoformat()

    async def fake_eff(b):
        return {"advance_tax": {"on": True}}

    async def fake_est(b, fy=None):
        return {"fy": "2026-27", "applies": True, "settings": {"reminders": True}, "next": {"due": due, "pay_now": 5000, "days_left": 7, "cum_pct": 75}}

    async def fake_send(**kw):
        sent.append(kw)

    async def run():
        o = (modules.effective, A.estimate, emailer.send_email)
        modules.effective, A.estimate, emailer.send_email = fake_eff, fake_est, fake_send
        try:
            await db.users.insert_one({"id": bid, "business_id": bid, "role": "admin", "email": "test_rem@ex.in", "test": True})
            await A._remind_one(bid, date.today())
            await A._remind_one(bid, date.today())
            return await db.advance_tax_reminders.count_documents({"business_id": bid})
        finally:
            modules.effective, A.estimate, emailer.send_email = o
            await db.users.delete_one({"id": bid})
            await db.advance_tax_reminders.delete_many({"business_id": bid})

    n = asyncio.get_event_loop().run_until_complete(run()) if False else asyncio.run(run())
    assert n == 1 and len(sent) == 1 and "Advance tax due" in sent[0]["subject"]
