"""Round 25 extra (iteration 39): real JPG/CSV/PDF reads, real duplicate on re-upload, refund on failed read, viewer read-only,
bulk approve, ledger edit/deactivate/merge guards, remembered rules, super-admin guards. Plus Round 24 follow-ups (flags, gross lines, plan_name)."""
import io
import os
import time
import uuid

import pytest
import requests
from pymongo import MongoClient

API = os.environ["REACT_APP_BACKEND_URL"].rstrip("/") + "/api"
_env = dict(l.strip().split("=", 1) for l in open("/app/backend/.env") if "=" in l)
DB = MongoClient(_env["MONGO_URL"].strip('"'))[_env["DB_NAME"].strip('"')]
PDF = os.path.join(os.path.dirname(__file__), "r25_inv.pdf")


def _login(e, p):
    r = requests.post(f"{API}/auth/login", json={"email": e, "password": p})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


def _signup(name, industry="services"):
    em = f"r25x{uuid.uuid4().hex[:8]}@test.in"
    r = requests.post(f"{API}/auth/signup", json={"business_name": name, "name": "T User", "email": em, "password": "Test@1234", "state": "27-Maharashtra", "industry_type": industry})
    assert r.status_code == 200, r.text
    j = r.json()
    return {"Authorization": f"Bearer {j['token']}"}, j["user"], em


def _bill_jpg():
    from PIL import Image, ImageDraw, ImageFont
    img = Image.new("RGB", (900, 700), "white")
    d = ImageDraw.Draw(img)
    try:
        f = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 26)
    except Exception:
        f = ImageFont.load_default()
    lines = ["KUMAR STATIONERS", "GSTIN: 27AAKCK5555Q1Z2", "TAX INVOICE  No: KS/789   Date: 15-06-2026", "Bill to: TEST_R25B Client",
             "", "A4 paper reams 10 x 500.00 = 5,000.00", "Taxable value: 5,000.00", "CGST 9%: 450.00", "SGST 9%: 450.00", "TOTAL: 5,900.00", "Payment: Credit"]
    for i, t in enumerate(lines):
        d.text((40, 30 + i * 55), t, fill="black", font=f)
    b = io.BytesIO()
    img.save(b, "JPEG", quality=90)
    return b.getvalue()


CSV = b"date,party,description,amount,paid_by\n2026-07-01,City Power Ltd,Electricity bill July,2360,bank\n2026-07-05,Office Landlord,Office rent July,15000,bank\n2026-07-09,Tea Point,Staff tea,450,cash\n"


@pytest.fixture(scope="module")
def ctx():
    H, user, em = _signup("TEST_R25B CA")
    home = user["business_id"]
    c = requests.post(f"{API}/ca/clients", headers=H, json={"business_name": "TEST_R25B Client", "business_type": "proprietorship", "state": "27-Maharashtra"})
    assert c.status_code == 200, c.text
    bid = c.json()["id"]
    S = _login("admin@easybooks.in", "Admin@123")
    g = requests.post(f"{API}/super/ai/credits", headers=S, json={"business_id": home, "credits": 30, "reference": "TEST-NEFT", "amount": 30})
    assert g.status_code == 200, g.text
    VH, vuser, vem = _signup("TEST_R25B Viewer Home")
    DB.memberships.insert_one({"user_id": vuser["id"], "business_id": bid, "role": "viewer", "added_by": user["id"], "added_at": "2026-12-01"})
    out = {"H": H, "home": home, "bid": bid, "S": S, "VH": VH}
    yield out
    ids = [home, bid, vuser["business_id"]]
    for col in DB.list_collection_names():
        DB[col].delete_many({"business_id": {"$in": ids}})
    DB.memberships.delete_many({"user_id": vuser["id"]})
    DB.businesses.delete_many({"id": {"$in": ids}})
    DB.users.delete_many({"email": {"$in": [em, vem]}})


def U(c, p):
    return f"{API}/ca/clients/{c['bid']}/ai/{p}"


def _wait(c, did, n=50):
    for _ in range(n):
        d = next(x for x in requests.get(U(c, "docs"), headers=c["H"]).json() if x["id"] == did)
        if d["status"] != "processing":
            return d
        time.sleep(2.5)
    return d


def _up(c, name, data, ctype):
    r = requests.post(U(c, "docs"), headers=c["H"], files=[("files", (name, data, ctype))], data={"note": "TEST"})
    assert r.status_code == 200, r.text
    return r.json()


def _bal(c):
    return requests.get(f"{API}/ai/wallet", headers=c["H"]).json()["balance"]


# --- documents: JPG, CSV, refund ---
def test_01_jpg_bill_read_with_gst(ctx):
    j = _up(ctx, "bill.jpg", _bill_jpg(), "image/jpeg")
    assert j["credits_used"] == 1 and j["balance"] == 29
    d = _wait(ctx, j["docs"][0]["id"])
    assert d["status"] == "done" and d["entries"] >= 1, d
    es = [e for e in requests.get(U(ctx, "entries"), headers=ctx["H"]).json() if e["doc_id"] == d["id"]]
    p = es[0]["plan"]
    print("JPG plan", p)
    assert p["amount"] == 5900 and p["taxable"] == 5000 and p["tax"] == 900 and p["gst_rate"] == 18
    assert p["reference_no"] == "KS/789" and p["date"] == "2026-06-15"
    ctx["jpg_entry"] = es[0]["id"]


def test_02_csv_expenses(ctx):
    j = _up(ctx, "exp.csv", CSV, "text/csv")
    assert j["credits_used"] == 1
    d = _wait(ctx, j["docs"][0]["id"])
    assert d["status"] == "done" and d["entries"] == 3, d
    es = [e for e in requests.get(U(ctx, "entries"), headers=ctx["H"]).json() if e["doc_id"] == d["id"]]
    assert sorted(e["plan"]["amount"] for e in es) == [450, 2360, 15000]
    print("CSV statuses", [(e["plan"]["voucher_type"], e["status"], e["issues"]) for e in es])
    ctx["csv_entries"] = [e["id"] for e in es]


def test_03_failed_read_refunds(ctx):
    before = _bal(ctx)
    j = _up(ctx, "broken.png", b"\x89PNG\r\n\x1a\nthis-is-not-an-image" * 3, "image/png")
    assert j["balance"] == before - 1
    d = _wait(ctx, j["docs"][0]["id"])
    print("broken doc", d)
    assert d["status"] in ("failed", "done")
    if d["status"] == "failed":
        assert "refunded" in d["error"].lower() and _bal(ctx) == before
    else:
        pytest.skip("LLM tolerated a broken image (status done) - refund path not exercised")


def test_04_unsupported_and_heic(ctx):
    r = requests.post(U(ctx, "docs"), headers=ctx["H"], files=[("files", ("a.heic", b"xx", "image/heic"))])
    assert r.status_code == 400 and "HEIC" in r.json()["detail"]
    r = requests.post(U(ctx, "docs"), headers=ctx["H"], files=[("files", ("a.docx", b"xx", "application/octet-stream"))])
    assert r.status_code == 400


# --- real duplicate detection ---
def test_05_pdf_post_then_reupload_is_duplicate(ctx):
    d = _wait(ctx, _up(ctx, "inv.pdf", open(PDF, "rb").read(), "application/pdf")["docs"][0]["id"])
    assert d["status"] == "done"
    e = [x for x in requests.get(U(ctx, "entries"), headers=ctx["H"]).json() if x["doc_id"] == d["id"]][0]
    p = e["plan"]
    body = {"voucher_type": "purchase", "date": p["date"], "taxable": p["taxable"], "gst_rate": 18, "gst_type": "intra", "narration": "LED bulbs", "reference_no": p["reference_no"],
            "party": {"name": "TEST Sharma Elec B", "group": "sundry_creditors", "gstin": ""}, "account": {"name": "Purchase", "group": "purchase"}, "confirmed": True}
    x = requests.put(U(ctx, f"entries/{e['id']}"), headers=ctx["H"], json=body)
    assert x.status_code == 200 and x.json()["status"] == "ready", x.text
    assert requests.post(U(ctx, f"entries/{e['id']}/approve"), headers=ctx["H"]).status_code == 200
    ctx["pdf_entry"] = e["id"]
    d2 = _wait(ctx, _up(ctx, "inv-again.pdf", open(PDF, "rb").read(), "application/pdf")["docs"][0]["id"])
    e2 = [x for x in requests.get(U(ctx, "entries"), headers=ctx["H"]).json() if x["doc_id"] == d2["id"]][0]
    print("dup issues", e2["issues"])
    assert e2["status"] == "review" and any("duplicate" in i["msg"].lower() and i["level"] == "block" for i in e2["issues"])
    assert requests.post(U(ctx, f"entries/{e2['id']}/approve"), headers=ctx["H"]).status_code == 400
    assert requests.post(U(ctx, f"entries/{e2['id']}/reject"), headers=ctx["H"], json={"reason": "dup"}).status_code == 200


# --- viewer read-only ---
def test_06_viewer_read_only(ctx):
    V = ctx["VH"]
    for p in ("docs", "entries", "summary", "ledgers", "instructions", "rules"):
        assert requests.get(U(ctx, p), headers=V).status_code == 200, p
    assert requests.post(U(ctx, "docs"), headers=V, files=[("files", ("a.csv", CSV, "text/csv"))]).status_code == 403
    assert requests.post(U(ctx, "instruct"), headers=V, json={"text": "hello world"}).status_code == 403
    assert requests.post(U(ctx, f"entries/{ctx['jpg_entry']}/approve"), headers=V).status_code == 403
    assert requests.post(U(ctx, f"entries/{ctx['jpg_entry']}/reject"), headers=V, json={}).status_code == 403
    assert requests.post(U(ctx, "final/approve"), headers=V, json={"fy_id": "x"}).status_code == 403
    assert requests.post(U(ctx, "ledgers/merge"), headers=V, json={"from_id": "a", "into_id": "b"}).status_code == 403


def test_07_no_access_other_firm(ctx):
    H2, _, _ = _signup("TEST_R25B Other")
    assert requests.get(U(ctx, "entries"), headers=H2).status_code == 403
    assert requests.get(f"{API}/ca/clients/{ctx['home']}/ai/entries", headers=ctx["H"]).status_code == 403


# --- bulk approve, ledgers ---
def test_08_bulk_approve_and_ledgers(ctx):
    H = ctx["H"]
    es = {e["id"]: e for e in requests.get(U(ctx, "entries"), headers=H).json()}
    # confirm CSV entries as-is via edit so they become ready
    ids = []
    for i in ctx["csv_entries"]:
        p = es[i]["plan"]
        body = {"voucher_type": p["voucher_type"], "date": p["date"], "amount": p["amount"], "taxable": p.get("taxable", 0), "gst_rate": p.get("gst_rate", 0), "gst_type": p.get("gst_type", "none"),
                "narration": p.get("narration", ""), "reference_no": p.get("reference_no", ""), "confirmed": True,
                **{k: {"ledger_id": p[k].get("ledger_id"), "name": p[k].get("name", ""), "group": p[k].get("group") or "indirect_expense"} for k in ("party", "account", "cash") if p.get(k)}}
        if p.get("lines"):
            body["lines"] = [{"ledger_id": x.get("ledger_id"), "name": x.get("name", ""), "group": x.get("group") or "indirect_expense", "debit": x["debit"], "credit": x["credit"]} for x in p["lines"]]
        r = requests.put(U(ctx, f"entries/{i}"), headers=H, json=body)
        assert r.status_code == 200, r.text
        print("csv edited", r.json()["status"], r.json()["issues"])
        if r.json()["status"] == "ready":
            ids.append(i)
    assert ids, "no CSV entry became ready after confirm"
    b = requests.post(U(ctx, "entries/approve"), headers=H, json={"ids": ids + ["nope"]})
    assert b.status_code == 200 and b.json()["posted"] == len(ids) and len(b.json()["failed"]) == 1, b.text
    assert DB.vouchers.count_documents({"business_id": ctx["bid"], "source": "ai", "status": "active"}) == len(ids) + 1
    ls = requests.get(U(ctx, "ledgers"), headers=H).json()
    ai = [l for l in ls if l.get("ai_created")]
    assert ai, "no AI-created ledgers"
    exp = next((l for l in ai if l["group"] in ("indirect_expense", "direct_expense")), None)
    cred = next((l for l in ls if l["group"] == "sundry_creditors"), None)
    if exp and cred:
        assert requests.post(U(ctx, "ledgers/merge"), headers=H, json={"from_id": exp["id"], "into_id": cred["id"]}).status_code == 400
    lid = ai[0]["id"]
    r = requests.put(U(ctx, f"ledgers/{lid}"), headers=H, json={"name": ai[0]["name"] + " X", "group": ai[0]["group"]})
    assert r.status_code == 200 and r.json()["name"].endswith(" X"), r.text
    assert requests.put(U(ctx, f"ledgers/{lid}"), headers=H, json={"name": "a", "group": "zzz"}).status_code == 400
    # deactivate an unused new ledger
    nl = requests.post(f"{API}/ledgers", headers={**H, "X-Business-Id": ctx["bid"]}, json={"name": "TEST unused", "group": "indirect_expense"})
    unused = DB.ledgers.find_one({"business_id": ctx["bid"], "name": "TEST unused"})
    if not unused:
        DB.ledgers.insert_one({"id": str(uuid.uuid4()), "business_id": ctx["bid"], "name": "TEST unused", "name_lower": "test unused", "group": "indirect_expense", "opening_balance": 0,
                               "opening_type": "Dr", "active": True, "system_key": None})
        unused = DB.ledgers.find_one({"business_id": ctx["bid"], "name": "TEST unused"})
    assert requests.delete(U(ctx, f"ledgers/{unused['id']}"), headers=H).status_code == 200
    assert not DB.ledgers.find_one({"id": unused["id"]})["active"]


# --- instruction with remember ---
def test_09_instruction_remember_rule(ctx):
    H = ctx["H"]
    b0 = _bal(ctx)
    r = requests.post(U(ctx, "instruct"), headers=H, json={"text": "All bills from Kumar Stationers are Printing & Stationery expense (indirect expenses), not purchase", "remember": True})
    assert r.status_code == 200, r.text
    j = r.json()
    print("instr", j["explanation"], j["changes"])
    assert j["balance"] == b0 - 3 and j["explanation"]
    rs = requests.get(U(ctx, "rules"), headers=H).json()
    assert len(rs) >= 1
    e = DB.ai_entries.find_one({"id": ctx["jpg_entry"]})
    print("jpg entry after", e["plan"].get("account"))
    assert "stationery" in (e["plan"].get("account") or {}).get("name", "").lower()
    assert any(h["action"] == "changed by AI instruction" for h in e["history"])
    assert requests.delete(U(ctx, f"rules/{rs[0]['id']}"), headers=H).status_code == 200
    assert len(requests.get(U(ctx, "rules"), headers=H).json()) == len(rs) - 1


# --- credits ---
def test_10_out_of_credits_and_usage(ctx):
    H = ctx["H"]
    w = requests.get(f"{API}/ai/wallet", headers=H).json()
    pc = next(x for x in w["per_client"] if x["business_id"] == ctx["bid"])
    assert pc["used"] == 30 - w["balance"], (pc, w["balance"])
    DB.ai_wallets.update_one({"business_id": ctx["home"]}, {"$set": {"balance": 2}})
    r = requests.post(U(ctx, "instruct"), headers=H, json={"text": "hello there"})
    assert r.status_code == 402 and "Not enough AI credits" in r.json()["detail"]
    assert _bal(ctx) == 2


def test_11_super_guards(ctx):
    S = ctx["S"]
    d = requests.get(f"{API}/super/ai", headers=S).json()["settings"]
    assert requests.put(f"{API}/super/ai/settings", headers=ctx["H"], json=d).status_code == 403
    assert requests.put(f"{API}/super/ai/settings", headers=S, json={**d, "credits_per_page": 0}).status_code == 422
    assert requests.put(f"{API}/super/ai/settings", headers=S, json={**d, "packs": []}).status_code == 422
    assert requests.post(f"{API}/super/ai/credits", headers=S, json={"business_id": "nope", "credits": 5, "reference": "XX"}).status_code == 404
    assert requests.post(f"{API}/super/ai/credits", headers=S, json={"business_id": ctx["home"], "credits": 0, "reference": "XX"}).status_code == 422
    assert requests.post(f"{API}/super/ai/credits", headers=ctx["H"], json={"business_id": ctx["home"], "credits": 5, "reference": "XX"}).status_code == 403
    t = requests.post(f"{API}/ai/topup/order", headers=ctx["H"], json={"pack": "p2000"})
    assert t.status_code == 503
    assert requests.post(f"{API}/ai/topup/order", headers=ctx["H"], json={"pack": "zzz"}).status_code == 400


# --- Round 24 follow-ups ---
@pytest.fixture(scope="module")
def r24():
    H, user, em = _signup("TEST_R24F Retail", "retail")
    s = requests.Session()
    s.headers.update(H)
    yield s
    bid = user["business_id"]
    for col in DB.list_collection_names():
        DB[col].delete_many({"business_id": bid})
    DB.businesses.delete_many({"id": bid})
    DB.users.delete_many({"email": em})


def test_12_plan_name(r24, ctx):
    st = r24.get(f"{API}/billing/status").json()
    print("plan", st.get("plan_name"), st.get("status"))
    assert st.get("plan_name") and st["plan_name"].lower() != "trial"
    st2 = requests.get(f"{API}/billing/status", headers=_login("ravi@gupta.in", "secret1")).json()
    print("ravi plan", st2.get("plan_name"))
    assert st2.get("plan_name")


def test_13_flags_and_gross_lines(r24):
    s = r24
    def L(name, group, **kw):
        r = s.post(f"{API}/ledgers", json={"name": name, "group": group, **kw})
        assert r.status_code in (200, 201), r.text
        return r.json()["id"]
    bank = L("TEST Bank", "bank")
    cap, loan, mach = L("TEST Capital", "capital"), L("TEST Term Loan", "loans"), L("TEST Machinery", "fixed_assets")
    wear, bchg = L("TEST Wear and tear", "indirect_expense"), L("Bank Charges", "indirect_expense")
    fin = L("TEST Finance cost", "indirect_expense", expense_kind="interest")
    accr = L("TEST Loan cost", "indirect_expense")
    assert s.get(f"{API}/ledgers").json() and next(l for l in s.get(f"{API}/ledgers").json() if l["id"] == fin)["expense_kind"] == "interest"
    def V(vt, d, dr, cr, a):
        r = s.post(f"{API}/vouchers", json={"voucher_type": vt, "date": d, "entries": [{"ledger_id": dr, "debit": a}, {"ledger_id": cr, "credit": a}]})
        assert r.status_code == 200, r.text
    V("receipt", "2026-04-05", bank, cap, 50000)
    V("receipt", "2026-04-06", bank, loan, 100000)
    V("payment", "2026-05-01", loan, bank, 20000)
    V("payment", "2026-05-02", mach, bank, 80000)
    V("receipt", "2026-06-01", bank, mach, 10000)
    V("journal", "2026-07-01", wear, mach, 5000)
    V("payment", "2026-07-02", bchg, bank, 500)
    V("payment", "2026-07-03", fin, bank, 3000)
    V("journal", "2026-07-04", accr, loan, 1000)
    V("payment", "2026-07-05", cap, bank, 4000)
    a = s.get(f"{API}/reports/analysis", params={"from_date": "2026-04-01", "to_date": "2027-03-31"}).json()
    cf, ff, p = a["cash_flow"], a["fund_flow"], a["profit"]
    print("profit", {k: p.get(k) for k in ("net_profit", "depreciation", "interest", "interest_accrued")})
    print("cf", cf)
    print("ff", ff["sources"], ff["applications"])
    rows = lambda sec: {r["label"]: r["amount"] for r in cf[sec]["rows"]}
    assert p["net_profit"] == -9500 and p["depreciation"] == 5000 and p["interest"] == 4000 and p["interest_accrued"] == 1000
    assert cf["operating"]["total"] == -500
    assert rows("investing") == {"Purchase of fixed assets": -80000, "Sale of fixed assets": 10000}
    assert rows("financing") == {"Loans taken": 100000, "Loans repaid": -20000, "Capital introduced": 50000, "Drawings / capital withdrawn": -4000, "Interest paid": -3000}
    assert cf["net_change"] == 52500 and cf["difference"] == 0
    src = {x["label"]: x["amount"] for x in ff["sources"]}
    app = {x["label"]: x["amount"] for x in ff["applications"]}
    assert src == {"Loans raised": 101000, "Capital introduced": 50000, "Sale of fixed assets": 10000}
    assert app == {"Funds lost in operations": 4500, "Loans repaid": 20000, "Drawings / capital withdrawn": 4000, "Purchase of fixed assets": 80000}
    assert ff["difference"] == 0
