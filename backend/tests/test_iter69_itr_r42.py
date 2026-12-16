"""Iteration 69: Round 37 Phase 5 Part 1 (ITR-3/4/5/6 JSON + 3CD) and Round 42 quick fixes (search, invoice-no history, GSTIN checksum).
Run: set -a; . /app/backend/.env; set +a; REACT_APP_BACKEND_URL=... pytest tests/test_iter69_itr_r42.py -n 0
All sign-ups are tracked and deleted by business id at module teardown."""
import os
import time
import uuid

import pytest
import requests
from pymongo import MongoClient

API = os.environ["REACT_APP_BACKEND_URL"].rstrip("/") + "/api"
DB = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
BIDS = []
PROFILE = {"pan": "ABCPS1234K", "name": "TEST Sharma", "dob": "1985-05-10", "father_name": "Ram Lal", "flat": "12", "area": "MG Road", "city": "Pune",
           "pincode": "411001", "email": "t@ex.in", "mobile": "9876543210", "verifier_name": "TEST Sharma", "verifier_pan": "ABCPS1234K", "place": "Pune"}
L4 = {"individual": "P", "huf": "H", "firm": "F", "llp": "F", "aop": "A", "boi": "B", "company": "C", "trust": "T", "society": "A", "institution": "T", "political_party": "A"}


def prof(status, **kw):
    """Profile with a PAN whose 4th letter fits the legal status (checked since the PAN fix)."""
    return {**PROFILE, "status": status, "pan": f"ABC{L4[status]}S1234K", **kw}


def signup(ind="services"):
    r = requests.post(f"{API}/auth/signup", json={"industry_type": ind, "business_name": f"TEST_I69 {uuid.uuid4().hex[:5]}", "name": "TEST I69",
                                                   "email": f"test_i69_{uuid.uuid4().hex[:8]}@ex.in", "password": "Test@1234", "state": "27-Maharashtra",
                                                   "phone": f"9{uuid.uuid4().int % 10**9:09d}"})
    assert r.status_code == 200, r.text
    BIDS.append(r.json()["user"]["business_id"])
    s = requests.Session()
    s.headers["Authorization"] = f"Bearer {r.json()['token']}"
    return s


@pytest.fixture(scope="module", autouse=True)
def cleanup():
    yield
    for c in DB.list_collection_names():
        DB[c].delete_many({"business_id": {"$in": BIDS}})
    DB.businesses.delete_many({"id": {"$in": BIDS}})
    DB.users.delete_many({"business_id": {"$in": BIDS}})


def L(s, group, name=None):
    ls = s.get(f"{API}/ledgers").json()
    return next(l["id"] for l in ls if l["group"] == group and (name is None or l["name"] == name))


def newled(s, name, group):
    r = s.post(f"{API}/ledgers", json={"name": name, "group": group})
    assert r.status_code == 200, r.text
    return r.json()["id"]


def jv(s, d, dr, cr, amt):
    r = s.post(f"{API}/vouchers", json={"voucher_type": "journal", "date": d, "narration": "TEST", "entries": [{"ledger_id": dr, "debit": amt, "credit": 0}, {"ledger_id": cr, "debit": 0, "credit": amt}]})
    assert r.status_code == 200, r.text


@pytest.fixture(scope="module")
def itr_biz():
    s = signup()
    st = {}
    st["pre_off"] = s.get(f"{API}/itr/prepare").status_code
    st["json_off"] = s.get(f"{API}/itr/json").status_code
    st["mods"] = s.get(f"{API}/modules").json()["modules"]
    assert s.put(f"{API}/modules", json={"modules": {"itr": True}}).status_code == 200
    if not any(f["name"] == "2025-26" for f in s.get(f"{API}/financial-years").json()):
        r = s.post(f"{API}/financial-years", json={"start_year": 2025})
        assert r.status_code == 200, r.text
    cash, sales = L(s, "cash"), L(s, "sales")
    exp = newled(s, "TEST Rent", "indirect_expense")
    tds = newled(s, "TDS Receivable", "current_assets")
    adv = newled(s, "Advance Tax", "current_assets")
    jv(s, "2025-04-01", cash, sales, 1000000)
    jv(s, "2026-03-31", cash, sales, 500000)
    jv(s, "2025-10-10", exp, cash, 300000)
    jv(s, "2025-11-10", tds, sales, 0.01) if False else None
    jv(s, "2025-12-15", tds, cash, 10000)
    jv(s, "2026-03-15", adv, cash, 20000)
    jv(s, "2026-04-05", cash, sales, 777777)  # FY 2026-27: must NOT count
    return s, st


# --- B1 module gate ---
def test_module_off_by_default(itr_biz):
    s, st = itr_biz
    assert st["pre_off"] == 403 and st["json_off"] == 403
    m = st["mods"]["itr"]
    assert m["on"] is False and m.get("group") == "Income tax & ROC", m


# --- B5 figures + JSON (individual, 87A rebate) ---
def test_individual_figures_and_json(itr_biz):
    s, _ = itr_biz
    assert s.put(f"{API}/itr/profile", json=prof("individual")).status_code == 200
    r = s.get(f"{API}/itr/prepare").json()
    b, c = r["books"], r["calc"]
    assert r["form"] == "ITR-3" and r["valid"], r["errors"]
    assert b["turnover"] == 1500000, b
    assert b["pbt"] == 1200000, b
    assert b["tds"] == 10000 and b["advance_tax"] == 20000, b
    assert c["income"] == 1200000 and c["total"] == 0 and c["rebate"] == 60000, c
    assert c["refund"] == 30000, c
    assert r["tax_audit_data"] is not None and r["tax_audit_data"]["turnover"] == 1500000
    j = s.get(f"{API}/itr/json")
    assert j.status_code == 200 and "attachment" in j.headers.get("content-disposition", "")
    d = j.json()["ITR"]["ITR3"]
    assert d["PartB-TI"]["TotalIncome"] == 1200000
    assert d["TradingAccount"]["TotRevenueFrmOperations"] == 1500000
    assert d["PartB_TTI"]["TaxPaid"]["TaxesPaid"]["TDS"] == 10000
    assert d["CreationInfo"]["SWCreatedBy"] == "SW00000000"


# --- B5 company 115BAA and firm 30% ---
@pytest.mark.parametrize("status,form,root,total", [("company", "ITR-6", "ITR6", 302016), ("firm", "ITR-5", "ITR5", 374400), ("llp", "ITR-5", "ITR5", 374400),
                                                     ("aop", "ITR-5", "ITR5", None), ("boi", "ITR-5", "ITR5", None), ("huf", "ITR-3", "ITR3", 62400)])
def test_status_forms_and_tax(itr_biz, status, form, root, total):
    s, _ = itr_biz
    assert s.put(f"{API}/itr/profile", json=prof(status)).status_code == 200
    r = s.get(f"{API}/itr/prepare").json()
    assert r["form"] == form and r["allowed"] == [form] and r["valid"], (status, r["errors"][:5])
    if total is not None:
        assert r["calc"]["total"] == total, r["calc"]
    if form in ("ITR-5", "ITR-6"):
        assert r["tax_audit_data"] is not None
    j = s.get(f"{API}/itr/json")
    assert j.status_code == 200 and root in j.json()["ITR"]
    assert j.json()["ITR"][root]["PartB-TI"]["TotalIncome"] == 1200000
    time.sleep(0.3)


# --- B2 presumptive ITR-4 ---
def test_presumptive_itr4(itr_biz):
    s, _ = itr_biz
    s.put(f"{API}/itr/profile", json=prof("individual"))
    for p in ("44AD", "44ADA"):
        r = s.get(f"{API}/itr/prepare", params={"presumptive": p}).json()
        assert r["form"] == "ITR-4" and r["valid"] and set(r["allowed"]) == {"ITR-3", "ITR-4"}, r["errors"][:5]
        assert r["tax_audit_data"] is None
        j = s.get(f"{API}/itr/json", params={"presumptive": p})
        assert j.status_code == 200 and "ITR4" in j.json()["ITR"]
    r = s.get(f"{API}/itr/prepare", params={"presumptive": "44AD", "form": "ITR-3"}).json()
    assert r["form"] == "ITR-3"
    assert s.get(f"{API}/itr/prepare", params={"form": "ITR-5"}).status_code == 400
    assert s.get(f"{API}/itr/prepare", params={"form": "ITR-4"}).status_code == 400  # no presumptive chosen


def test_firm_cannot_pick_itr4(itr_biz):
    s, _ = itr_biz
    s.put(f"{API}/itr/profile", json=prof("company"))
    assert s.get(f"{API}/itr/prepare", params={"form": "ITR-4", "presumptive": "44AD"}).status_code == 400
    s.put(f"{API}/itr/profile", json=prof("individual"))


# --- B3 profile validation ---
@pytest.mark.parametrize("field,val,msg", [("pan", "BAD12", "PAN"), ("pincode", "01234", "PIN"), ("mobile", "12345", "mobile"), ("dob", "10-05-1985", "YYYY-MM-DD"),
                                           ("verifier_pan", "abc", "PAN")])
def test_profile_bad_values(itr_biz, field, val, msg):
    s, _ = itr_biz
    r = s.put(f"{API}/itr/profile", json={**PROFILE, field: val})
    assert r.status_code == 400 and msg.lower() in r.text.lower(), r.text


def test_profile_persist(itr_biz):
    s, _ = itr_biz
    s.put(f"{API}/itr/profile", json={**PROFILE, "status": "huf", "city": "Nashik", "pan": "abcps1234k"})
    p = s.get(f"{API}/itr/profile").json()
    assert p["status"] == "huf" and p["city"] == "Nashik" and p["pan"] == "ABCPS1234K"
    s.put(f"{API}/itr/profile", json=prof("individual"))


# --- B4 empty profile plain errors ---
def test_empty_profile_errors():
    s = signup()
    s.put(f"{API}/modules", json={"modules": {"itr": True}})
    r = s.get(f"{API}/itr/prepare").json()
    assert not r["valid"]
    msgs = [e["message"] for e in r["errors"]]
    assert any(m == "Fill in PAN in the ITR profile" for m in msgs), msgs
    j = s.get(f"{API}/itr/json")
    assert j.status_code == 400 and "errors" in j.json()["detail"], j.text


# --- A5 GSTIN checksum on ledger + ERP party ---
def test_gstin_checksum_ledger_and_party():
    s = signup("construction")
    r = s.post(f"{API}/ledgers", json={"name": "TEST bad", "group": "sundry_debtors", "gstin": "27AAPFU0939F1ZX"})
    assert r.status_code == 400 and "Check digit does not match" in r.text, r.text
    assert s.post(f"{API}/ledgers", json={"name": "TEST good", "group": "sundry_debtors", "gstin": "27AAPFU0939F1ZV"}).status_code == 200
    r = s.post(f"{API}/erp/parties", json={"kind": "client", "company_name": "TEST bad party", "gstin": "27AAPFU0939F1ZX"})
    assert r.status_code == 400 and "Check digit does not match" in r.text, r.text
    r = s.post(f"{API}/erp/parties", json={"kind": "client", "company_name": "TEST good party", "gstin": "27AAPFU0939F1ZV"})
    assert r.status_code == 200, r.text
    pid = r.json()["id"]
    r = s.put(f"{API}/erp/parties/{pid}", json={"kind": "client", "company_name": "TEST good party", "gstin": "27AAPFU0939F1ZX"})
    assert r.status_code == 400 and "Check digit" in r.text


# --- A1 search by custom invoice no + A4 history after successful edit only ---
def test_search_and_invoice_no_history():
    s = signup()
    from datetime import date
    T = date.today().isoformat()
    party = newled(s, "TEST Client", "sundry_debtors")
    sales = L(s, "sales")
    body = {"voucher_type": "sales", "date": T, "party_ledger_id": party, "account_ledger_id": sales, "gst_type": "intra",
            "invoice_no": "ZQX-501", "items": [{"description": "x", "qty": 1, "rate": 100, "gst_rate": 18}]}
    v1 = s.post(f"{API}/vouchers", json=body).json()
    v2 = s.post(f"{API}/vouchers", json={**body, "invoice_no": "ZQX-777"}).json()
    hits = s.get(f"{API}/vouchers", params={"q": "ZQX-501"}).json()
    assert [h["id"] for h in hits] == [v1["id"]], hits
    # failed edit (duplicate number) must not write history
    bad = s.put(f"{API}/vouchers/{v1['id']}", json={**body, "invoice_no": "ZQX-777"})
    assert bad.status_code == 400, bad.text
    h = s.get(f"{API}/vouchers/{v1['id']}").json().get("history", [])
    assert not any(x["action"] == "invoice_no_change" for x in h), h
    ok = s.put(f"{API}/vouchers/{v1['id']}", json={**body, "invoice_no": "ZQX-502"})
    assert ok.status_code == 200, ok.text
    h = s.get(f"{API}/vouchers/{v1['id']}").json().get("history", [])
    notes = [x.get("note") for x in h if x["action"] == "invoice_no_change"]
    assert notes == ["ZQX-501 → ZQX-502"], h
    assert any(x["id"] == v1["id"] for x in s.get(f"{API}/vouchers", params={"q": "ZQX-502"}).json())
