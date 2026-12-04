"""Round 25 iteration_40 verification: expense/asset/cash/stock bills via real AI upload + edit, group checks, orphan ledgers,
third-party docs, merge of cash/lines, duplicate logic, viewer top-up, instruction credit limits."""
import os
import sys
import time
import uuid

import pymupdf
import pytest
import requests
from pymongo import MongoClient

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
API = (os.environ.get("REACT_APP_BACKEND_URL") or open("/app/frontend/.env").read().split("REACT_APP_BACKEND_URL=")[1].split()[0]).rstrip("/") + "/api"
_env = dict(l.strip().split("=", 1) for l in open("/app/backend/.env") if "=" in l)
DB = MongoClient(_env["MONGO_URL"].strip('"'))[_env["DB_NAME"].strip('"')]
REAL_LLM = os.environ.get("R25D_LLM") == "1"
TAG = uuid.uuid4().hex[:5]


def _pdf(lines):
    d = pymupdf.open()
    pg = d.new_page()
    y = 60
    for ln in lines:
        pg.insert_text((50, y), ln, fontsize=11)
        y += 18
    b = d.tobytes()
    d.close()
    return b


@pytest.fixture(scope="module")
def c():
    sup = {"Authorization": "Bearer " + requests.post(f"{API}/auth/login", json={"email": "admin@easybooks.in", "password": "Admin@123"}).json()["token"]}
    em = f"r25d{TAG}@test.in"
    r = requests.post(f"{API}/auth/signup", json={"business_name": f"TEST_R25D CA {TAG}", "name": "CA D", "email": em, "password": "Test@1234", "state": "27-Maharashtra", "industry_type": "services"}).json()
    H, home = {"Authorization": f"Bearer {r['token']}"}, r["user"]["business_id"]
    cl = requests.post(f"{API}/ca/clients", headers=H, json={"business_name": f"TEST_R25D Verma Textiles {TAG}", "business_type": "proprietorship", "state": "27-Maharashtra"}).json()
    bid = cl["id"]
    g = requests.post(f"{API}/super/ai/credits", headers=sup, json={"business_id": home, "credits": 50, "reference": "TEST_R25D", "amount": 0})
    assert g.status_code == 200, g.text
    vem = f"r25dv{TAG}@test.in"
    vu = requests.post(f"{API}/users", headers=H, json={"name": "TEST Viewer", "email": vem, "password": "Test@1234", "role": "viewer"})
    ctx = {"H": H, "bid": bid, "home": home, "em": em, "vem": vem, "vu": vu, "sup": sup}
    yield ctx
    for col in DB.list_collection_names():
        DB[col].delete_many({"business_id": {"$in": [home, bid]}})
    DB.memberships.delete_many({"business_id": {"$in": [home, bid]}})
    DB.businesses.delete_many({"id": {"$in": [home, bid]}})
    DB.users.delete_many({"email": {"$in": [em, vem]}})


def U(c, p):
    return f"{API}/ca/clients/{c['bid']}/ai/{p}"


def draft(c):
    eid = str(uuid.uuid4())
    DB.ai_entries.insert_one({"id": eid, "business_id": c["bid"], "doc_id": None, "source": {}, "plan": {"voucher_type": "journal", "date": "2026-06-01", "amount": 0, "lines": []},
                              "issues": [], "status": "review", "confirmed": False, "history": []})
    return eid


def edit(c, eid, **kw):
    body = {"voucher_type": "purchase", "date": "2026-07-10", "taxable": 1000, "gst_rate": 18, "gst_type": "intra", "narration": "x", "reference_no": f"R-{eid[:6]}",
            "party": {"name": f"TEST Party {eid[:4]}", "group": "sundry_creditors"}, "account": {"name": f"TEST Acc {eid[:4]}", "group": "indirect_expense"}, "confirmed": True, **kw}
    return requests.put(U(c, f"entries/{eid}"), headers=c["H"], json=body)


def led(c, name, group):
    if "CH" not in c:
        c["CH"] = {"Authorization": "Bearer " + requests.post(f"{API}/ca/switch", headers=c["H"], json={"business_id": c["bid"]}).json()["token"]}
    return requests.post(f"{API}/ledgers", headers=c["CH"], json={"name": name, "group": group})


def vouch(c, eid):
    return DB.vouchers.find_one({"business_id": c["bid"], "ai_entry_id": eid})


# ---- edit-driven postings
def test_electricity_bill_journal(c):
    eid = draft(c)
    r = edit(c, eid, account={"name": f"TEST Electricity {TAG}", "group": "indirect_expense"}, party={"name": f"TEST MSEDCL {TAG}", "group": "sundry_creditors"})
    assert r.json()["status"] == "ready", r.json()
    a = requests.post(U(c, f"entries/{eid}/approve"), headers=c["H"])
    assert a.status_code == 200, a.text
    v = vouch(c, eid)
    assert v["voucher_type"] == "journal" and v["amount"] == 1180
    e = requests.get(U(c, "entries"), headers=c["H"]).json()
    me = next(x for x in e if x["id"] == eid)
    assert me["status"] == "approved" and not me["plan"]["party"].get("new") and not me["plan"]["account"].get("new")


def test_stock_purchase_normal_voucher(c):
    eid = draft(c)
    pur = DB.ledgers.find_one({"business_id": c["bid"], "group": "purchase"})
    r = edit(c, eid, account={"ledger_id": pur["id"]}, party={"name": f"TEST Supplier {TAG}", "group": "sundry_creditors"})
    assert r.json()["status"] == "ready", r.json()
    assert requests.post(U(c, f"entries/{eid}/approve"), headers=c["H"]).status_code == 200
    assert vouch(c, eid)["voucher_type"] == "purchase"


def test_bank_income_is_receipt(c):
    eid = draft(c)
    bank = DB.ledgers.find_one({"business_id": c["bid"], "group": "bank"})
    if not bank:
        pytest.skip("no bank ledger")
    r = edit(c, eid, voucher_type="sales", taxable=2000, gst_rate=0, gst_type="none", party={"ledger_id": bank["id"]}, account={"name": f"TEST Interest {TAG}", "group": "indirect_income"})
    assert r.json()["status"] == "ready", r.json()
    assert requests.post(U(c, f"entries/{eid}/approve"), headers=c["H"]).status_code == 200
    v = vouch(c, eid)
    assert v["voucher_type"] == "receipt" and v["amount"] == 2000


def test_invalid_party_group_blocked(c):
    eid = draft(c)
    r = edit(c, eid, party={"name": f"TEST BadParty {eid[:4]}", "group": "indirect_expense"})
    assert r.json()["status"] == "review" and any("party of a bill" in i["msg"] for i in r.json()["issues"]), r.json()


def test_payment_without_cash_blocked(c):
    eid = draft(c)
    r = edit(c, eid, voucher_type="payment", amount=500, gst_type="none", gst_rate=0, taxable=0, account=None, cash={"name": f"TEST NotCash {eid[:4]}", "group": "indirect_expense"})
    assert r.json()["status"] == "review" and any("cash or bank" in i["msg"] for i in r.json()["issues"]), r.json()


def test_wrong_group_via_name_match_bypass(c):
    """New account typed with a name equal to an existing Sundry Debtor: issues use the typed group, _resolve picks the debtor ledger."""
    nm = f"TEST Debtor Clash {TAG}"
    lr = led(c, nm, "sundry_debtors")
    if lr.status_code not in (200, 201):
        DB.ledgers.insert_one({"id": str(uuid.uuid4()), "business_id": c["bid"], "name": nm, "group": "sundry_debtors", "active": True, "opening_balance": 0, "opening_type": "Dr"})
    eid = draft(c)
    r = edit(c, eid, account={"name": nm, "group": "indirect_expense"})
    st = r.json()["status"]
    a = requests.post(U(c, f"entries/{eid}/approve"), headers=c["H"]) if st == "ready" else None
    v = vouch(c, eid)
    posted_to_debtor = bool(v and any(x["ledger_name"] == nm and x["debit"] > 0 for x in v["entries"]))
    assert not posted_to_debtor, f"status={st}, approve={a and a.status_code}: bill debited Sundry Debtor '{nm}' as its expense account"


def test_failed_post_no_orphan(c):
    eid = draft(c)
    assert edit(c, eid, date="2026-07-12").json()["status"] == "ready"
    DB.ai_entries.update_one({"id": eid}, {"$set": {"plan.date": "2032-01-01"}})
    before = DB.ledgers.count_documents({"business_id": c["bid"]})
    r = requests.post(U(c, f"entries/{eid}/approve"), headers=c["H"])
    assert r.status_code == 400
    assert DB.ledgers.count_documents({"business_id": c["bid"]}) == before
    assert DB.ai_entries.find_one({"id": eid})["status"] == "ready"


def test_duplicate_logic(c):
    a, b, d = draft(c), draft(c), draft(c)
    party = {"name": f"TEST DupParty {TAG}", "group": "sundry_creditors"}
    assert edit(c, a, reference_no="", taxable=333, gst_type="none", gst_rate=0, date="2026-07-20", party=party).json()["status"] == "ready"
    assert requests.post(U(c, f"entries/{a}/approve"), headers=c["H"]).status_code == 200
    pid = DB.ledgers.find_one({"business_id": c["bid"], "name": party["name"]})["id"]
    # same amount + date, different party, no ref -> not dup
    r1 = edit(c, b, reference_no="", taxable=333, gst_type="none", gst_rate=0, date="2026-07-20", party={"name": f"TEST Other {TAG}", "group": "sundry_creditors"})
    assert not any("duplicate" in i["msg"].lower() for i in r1.json()["issues"]), r1.json()["issues"]
    # same amount + date + same party -> dup
    r2 = edit(c, d, reference_no="", taxable=333, gst_type="none", gst_rate=0, date="2026-07-20", party={"ledger_id": pid})
    assert any("duplicate" in i["msg"].lower() for i in r2.json()["issues"]), r2.json()["issues"]


def test_merge_updates_cash_and_lines(c):
    x = led(c, f"TEST Cash Two {TAG}", "cash")
    y = led(c, f"TEST Misc A {TAG}", "indirect_expense")
    assert x.status_code in (200, 201) and y.status_code in (200, 201), (x.text, y.text)
    cash2, miscA = x.json()["id"], y.json()["id"]
    cash1 = DB.ledgers.find_one({"business_id": c["bid"], "group": "cash", "id": {"$ne": cash2}})
    miscB = led(c, f"TEST Misc B {TAG}", "indirect_expense").json()["id"]
    p = draft(c)
    assert edit(c, p, voucher_type="payment", amount=100, taxable=0, gst_type="none", gst_rate=0, account=None, cash={"ledger_id": cash2},
                party={"name": f"TEST Payee {TAG}", "group": "sundry_creditors"}).status_code == 200
    j = draft(c)
    assert edit(c, j, voucher_type="journal", gst_type="none", gst_rate=0, taxable=0, party=None, account=None,
                lines=[{"ledger_id": miscA, "debit": 50, "credit": 0}, {"ledger_id": cash1["id"], "debit": 0, "credit": 50}]).status_code == 200
    m1 = requests.post(U(c, "ledgers/merge"), headers=c["H"], json={"from_id": cash2, "into_id": cash1["id"]})
    m2 = requests.post(U(c, "ledgers/merge"), headers=c["H"], json={"from_id": miscA, "into_id": miscB})
    assert m1.status_code == 200 and m2.status_code == 200, (m1.text, m2.text)
    assert DB.ai_entries.find_one({"id": p})["plan"]["cash"]["ledger_id"] == cash1["id"]
    assert DB.ai_entries.find_one({"id": j})["plan"]["lines"][0]["ledger_id"] == miscB


def test_viewer_topup_403(c):
    assert c["vu"].status_code in (200, 201), c["vu"].text
    t = requests.post(f"{API}/auth/login", json={"email": c["vem"], "password": "Test@1234"}).json()["token"]
    r = requests.post(f"{API}/ai/topup/order", headers={"Authorization": f"Bearer {t}"}, json={"pack": "p500"})
    assert r.status_code == 403, r.text
    a = requests.post(f"{API}/ai/topup/order", headers=c["H"], json={"pack": "p500"})
    assert a.status_code == 503, a.text


def test_instruction_credits_limits(c):
    d = requests.get(f"{API}/super/ai", headers=c["sup"]).json()["settings"]
    packs = [{k: p[k] for k in ("key", "credits", "price")} for p in d["packs"]]
    for v, code in ((9, 422), (1, 422)):
        assert requests.put(f"{API}/super/ai/settings", headers=c["sup"], json={"credits_per_page": d["credits_per_page"], "instruction_credits": v, "packs": packs}).status_code == code


# ---- real LLM uploads (R25D_LLM=1)
def _upload(c, name, lines):
    r = requests.post(U(c, "docs"), headers=c["H"], files=[("files", (name, _pdf(lines), "application/pdf"))])
    assert r.status_code == 200, r.text
    did = r.json()["docs"][0]["id"]
    for _ in range(45):
        d = next(x for x in requests.get(U(c, "docs"), headers=c["H"]).json() if x["id"] == did)
        if d["status"] != "processing":
            break
        time.sleep(3)
    assert d["status"] == "done", d
    return [e for e in requests.get(U(c, "entries"), headers=c["H"]).json() if e.get("doc_id") == did]


@pytest.mark.skipif(not REAL_LLM, reason="real LLM upload")
def test_llm_third_party_invoice(c):
    es = _upload(c, "tp.pdf", ["TAX INVOICE  No: SE/2026/118   Date: 05-07-2026", "Seller: Sharma Electricals, Pune  GSTIN 27ABCPS1234K1Z5",
                               "Buyer: Gupta Kirana, Nashik  GSTIN 27AAKPG5678L1Z2", "LED Bulbs 50 x 100 = 5,000.00", "CGST 9% 450.00  SGST 9% 450.00", "Total 5,900.00"])
    assert es, "no entries"
    e = es[0]
    print("TP issues", e["issues"], e["status"])
    assert e["status"] == "review" and any(i["level"] == "ask" and i["msg"].startswith("Neither the seller") for i in e["issues"])
    assert requests.post(U(c, f"entries/{e['id']}/approve"), headers=c["H"]).status_code == 400


@pytest.mark.skipif(not REAL_LLM, reason="real LLM upload")
def test_llm_electricity_and_furniture(c):
    nm = f"TEST_R25D Verma Textiles {TAG}"
    el = _upload(c, "elec.pdf", ["MAHARASHTRA STATE ELECTRICITY DISTRIBUTION CO LTD (MSEDCL)  GSTIN 27AAECM2933K1ZB", f"Bill to: {nm}",
                                 "Electricity Bill No: EB-778812   Bill Date: 08-07-2026", "Energy charges for June 2026: 8,000.00",
                                 "CGST 9%: 720.00   SGST 9%: 720.00", "Total payable: 9,440.00  (due 25-07-2026)"])
    fu = _upload(c, "furn.pdf", ["TAX INVOICE  Invoice No: FW-2026-044   Date: 09-07-2026", "Seller: Woodcraft Furniture Works, Mumbai GSTIN 27AAFFW1111Q1Z9",
                                 f"Buyer: {nm}", "Office Desk (asset) 2 x 12,500 = 25,000.00", "CGST 9% 2,250.00  SGST 9% 2,250.00", "Grand Total 29,500.00"])
    out = {}
    for tag, es in (("elec", el), ("furn", fu)):
        assert es, tag
        e = es[0]
        print(tag, e["status"], e["plan"].get("account"), e["plan"].get("party"), e["issues"])
        if e["status"] != "ready":
            p = e["plan"]
            body = {"voucher_type": p["voucher_type"], "date": p["date"], "taxable": p["taxable"], "gst_rate": p["gst_rate"], "gst_type": p["gst_type"], "amount": p["amount"],
                    "narration": p.get("narration", ""), "reference_no": p.get("reference_no", ""), "party": p.get("party"), "account": p.get("account"), "confirmed": True}
            e = requests.put(U(c, f"entries/{e['id']}"), headers=c["H"], json=body).json()
            print(tag, "after confirm", e["status"], e["issues"])
        a = requests.post(U(c, f"entries/{e['id']}/approve"), headers=c["H"])
        assert a.status_code == 200, f"{tag}: {a.text}"
        out[tag] = vouch(c, e["id"])
    assert out["elec"]["voucher_type"] == "journal" and out["elec"]["amount"] == 9440
    assert out["furn"]["voucher_type"] == "journal" and out["furn"]["amount"] == 29500
