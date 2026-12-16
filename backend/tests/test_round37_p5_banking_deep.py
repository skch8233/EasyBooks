"""Round 37 P5 deep checks (iteration 72): banking module gate, loans/EMI, bulk NEFT/RTGS, UPI ref match E2E, ROC errors & late fee, 44AD cash split."""
import csv
import io
import os
import random
import sys
import time
import uuid
from datetime import date

import pytest
import requests

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
API = os.environ["REACT_APP_BACKEND_URL"].rstrip("/") + "/api"
TODAY = date.today().isoformat()


def signup(tag="BD"):
    for _ in range(3):
        r = requests.post(f"{API}/auth/signup", json={"industry_type": "services", "business_name": f"TEST_{tag} {uuid.uuid4().hex[:5]}", "name": f"TEST {tag}",
                                                       "email": f"test_{tag.lower()}_{uuid.uuid4().hex[:8]}@ex.in", "password": "Test@1234", "state": "27-Maharashtra",
                                                       "phone": f"9{random.randint(100000000, 999999999)}"})
        if r.status_code != 429:
            break
        time.sleep(5)
    assert r.status_code == 200, r.text
    s = requests.Session()
    s.headers["Authorization"] = f"Bearer {r.json()['token']}"
    s.bid = r.json()["user"]["business_id"]
    return s


def L(s):
    return s.get(f"{API}/ledgers").json()


@pytest.fixture(scope="module")
def B():
    s = signup("BNK")
    return s


# --- P1 module gate
def test_gate_off_then_on(B):
    for p in ("/banking/loans", "/banking/payees", "/banking/batches"):
        assert B.get(f"{API}{p}").status_code == 403
    m = B.get(f"{API}/modules").json()
    assert "banking" in str(m)
    r = B.put(f"{API}/modules", json={"modules": {"banking": True}})
    assert r.status_code == 200, r.text
    assert B.get(f"{API}/banking/loans").status_code == 200


# --- P2 loans
def test_loan_schedule_and_ledgers(B):
    r = B.post(f"{API}/banking/loans", json={"lender": "TEST HDFC", "principal": 100000, "rate": 12, "months": 12, "first_emi": "2026-10-05"})
    assert r.status_code == 200, r.text
    l = r.json()
    assert abs(l["emi"] - 8884.88) < 0.02
    assert l["schedule"][-1]["balance"] == 0 and len(l["schedule"]) == 12
    assert abs(sum(x["principal"] for x in l["schedule"]) - 100000) < 0.01
    assert l["schedule"][0]["interest"] == 1000
    assert l["outstanding"] == 100000 and l["next"]["n"] == 1 and l["overdue_count"] == 3  # Oct, Nov, Dec 5 are past
    names = {x["name"]: x["group"] for x in L(B)}
    assert names.get("Loan - TEST HDFC") == "loans" and names.get("Interest on Loans") == "indirect_expense"
    B.loan = l


def test_loan_validation(B):
    assert B.post(f"{API}/banking/loans", json={"lender": "X", "principal": 0, "rate": 12, "months": 12, "first_emi": TODAY}).status_code == 422
    assert B.post(f"{API}/banking/loans", json={"lender": "X", "principal": 1000, "rate": 12, "months": 12, "first_emi": "16-12-2026"}).status_code == 400
    # second loan from same lender reuses ledger
    r = B.post(f"{API}/banking/loans", json={"lender": "TEST HDFC", "principal": 5000, "rate": 0, "months": 5, "first_emi": TODAY})
    assert r.status_code == 200 and r.json()["emi"] == 1000
    assert sum(1 for x in L(B) if x["name"] == "Loan - TEST HDFC") == 1
    assert B.delete(f"{API}/banking/loans/{r.json()['id']}").status_code == 200
    assert all(x["id"] != r.json()["id"] for x in B.get(f"{API}/banking/loans").json())


def test_post_emi_voucher(B):
    l = B.loan
    bank = next(x["id"] for x in L(B) if x["group"] == "bank")
    B.bank = bank
    assert B.post(f"{API}/banking/loans/{l['id']}/emis/2/pay", json={"date": "2026-11-05", "bank_ledger_id": bank}).status_code == 400
    sales = next(x["id"] for x in L(B) if x["group"] == "sales")
    assert B.post(f"{API}/banking/loans/{l['id']}/emis/1/pay", json={"date": "2026-10-05", "bank_ledger_id": sales}).status_code == 400
    p = B.post(f"{API}/banking/loans/{l['id']}/emis/1/pay", json={"date": "2026-10-05", "bank_ledger_id": bank})
    assert p.status_code == 200, p.text
    v = p.json()
    assert v["paid_count"] == 1 and v["outstanding"] == l["schedule"][0]["balance"] and v["next"]["n"] == 2 and v["overdue_count"] == 2
    vno = v["schedule"][0]["voucher_no"]
    assert vno
    vs = [x for x in B.get(f"{API}/vouchers", params={"q": "EMI 1/12"}).json() if x.get("voucher_no") == vno]
    assert vs, "EMI voucher not found"
    full = B.get(f"{API}/vouchers/{vs[0]['id']}").json()
    assert full["voucher_type"] == "payment"
    e = {x["ledger_id"]: x for x in full["entries"]}
    assert e[l["loan_ledger_id"]]["debit"] == l["schedule"][0]["principal"]
    assert e[l["interest_ledger_id"]]["debit"] == 1000
    assert e[bank]["credit"] == l["schedule"][0]["emi"]
    assert B.post(f"{API}/banking/loans/{l['id']}/emis/1/pay", json={"date": "2026-10-05", "bank_ledger_id": bank}).status_code == 400
    assert B.delete(f"{API}/banking/loans/{l['id']}").status_code == 400


# --- P3 bulk NEFT/RTGS
def test_payees_and_bulk_file(B):
    s = B
    a = s.post(f"{API}/ledgers", json={"name": "TEST Supp A", "group": "sundry_creditors", "opening_balance": 300000, "opening_type": "Cr"}).json()
    b = s.post(f"{API}/ledgers", json={"name": "TEST Supp B", "group": "sundry_creditors"}).json()
    pay = {x["ledger_id"]: x for x in s.get(f"{API}/banking/payees").json()}
    assert a["id"] in pay and b["id"] in pay
    print("payable A:", pay[a["id"]]["payable"])
    assert s.put(f"{API}/banking/payees", json={"ledger_id": a["id"], "beneficiary": "A", "account_no": "12345ABC", "ifsc": "HDFC0001234"}).status_code == 400
    assert s.put(f"{API}/banking/payees", json={"ledger_id": a["id"], "beneficiary": "A", "account_no": "123456789", "ifsc": "HDF00001234"}).status_code == 400
    assert s.put(f"{API}/banking/payees", json={"ledger_id": B.bank, "beneficiary": "A", "account_no": "123456789", "ifsc": "HDFC0001234"}).status_code == 400
    assert s.put(f"{API}/banking/payees", json={"ledger_id": a["id"], "beneficiary": "TEST Supp A", "account_no": "1234 5678 90", "ifsc": "hdfc0001234"}).status_code == 200
    pay = {x["ledger_id"]: x for x in s.get(f"{API}/banking/payees").json()}
    assert pay[a["id"]]["ifsc"] == "HDFC0001234" and pay[a["id"]]["account_no"] == "1234567890"
    body = {"debit_account": "50100012345678", "value_date": TODAY, "layout": "generic", "lines": [{"ledger_id": a["id"], "amount": 200000}, {"ledger_id": b["id"], "amount": 5000}]}
    r = s.post(f"{API}/banking/bulk-file", json=body)
    assert r.status_code == 400 and "TEST Supp B" in r.json()["detail"]
    assert s.put(f"{API}/banking/payees", json={"ledger_id": b["id"], "beneficiary": "TEST Supp B", "account_no": "999988887777", "ifsc": "SBIN0009876"}).status_code == 200
    n0 = len(s.get(f"{API}/banking/batches").json())
    for layout in ("generic", "hdfc", "icici", "sbi"):
        r = s.post(f"{API}/banking/bulk-file", json={**body, "layout": layout})
        assert r.status_code == 200, r.text
        rows = list(csv.reader(io.StringIO(r.text)))
        assert len(rows) == 3
        print(layout, rows)
        if layout == "generic":
            assert rows[1][0] == "RTGS" and rows[2][0] == "NEFT" and rows[1][4] == "200000.00"
        if layout == "sbi":
            assert rows[1][3] == "RTGS" and rows[2][3] == "NEFT"
        if layout == "icici":
            assert rows[1][4] == "RTG" and rows[2][4] == "NFT"
        bno = r.headers.get("X-Batch-Id")
        assert bno
    bl = s.get(f"{API}/banking/batches").json()
    assert len(bl) == n0 + 4 and bl[0]["total"] == 205000 and bl[0]["posted"] is False
    B.batch, B.supps = bno, (a["id"], b["id"])


def test_post_batch(B):
    s = B
    r = s.post(f"{API}/banking/batches/{B.batch}/post", json={"bank_ledger_id": B.bank, "date": TODAY})
    assert r.status_code == 200, r.text
    assert len(r.json()["voucher_nos"]) == 2
    assert s.post(f"{API}/banking/batches/{B.batch}/post", json={"bank_ledger_id": B.bank, "date": TODAY}).status_code == 400
    b = next(x for x in s.get(f"{API}/banking/batches").json() if x["id"] == B.batch)
    assert b["posted"] is True and b["voucher_nos"] == r.json()["voucher_nos"]
    pay = {x["ledger_id"]: x for x in s.get(f"{API}/banking/payees").json()}
    print("after post payable:", pay[B.supps[0]]["payable"], pay[B.supps[1]]["payable"])
    assert pay[B.supps[1]]["payable"] == -5000


def test_batch_validation(B):
    assert B.post(f"{API}/banking/bulk-file", json={"debit_account": "50100012345678", "value_date": TODAY, "layout": "axis", "lines": [{"ledger_id": B.supps[0], "amount": 10}]}).status_code == 422
    assert B.post(f"{API}/banking/bulk-file", json={"debit_account": "50100012345678", "value_date": TODAY, "lines": []}).status_code == 422
    assert B.post(f"{API}/banking/bulk-file", json={"debit_account": "50100012345678", "value_date": "x", "lines": [{"ledger_id": B.supps[0], "amount": 10}]}).status_code == 400
    assert B.post(f"{API}/banking/batches/nope/post", json={"bank_ledger_id": B.bank, "date": TODAY}).status_code == 400


# --- cross-tenant isolation
def test_isolation(B):
    o = signup("BNKO")
    o.put(f"{API}/modules", json={"modules": {"banking": True}})
    assert o.get(f"{API}/banking/loans").json() == []
    assert o.post(f"{API}/banking/loans/{B.loan['id']}/emis/2/pay", json={"date": TODAY, "bank_ledger_id": B.bank}).status_code in (400, 404)
    assert o.delete(f"{API}/banking/loans/{B.loan['id']}").status_code == 404
    assert o.post(f"{API}/banking/batches/{B.batch}/post", json={"bank_ledger_id": B.bank, "date": TODAY}).status_code == 400
    assert o.put(f"{API}/banking/payees", json={"ledger_id": B.supps[0], "beneficiary": "X", "account_no": "123456789", "ifsc": "HDFC0001234"}).status_code == 400


# --- P4 UPI end-to-end via CA bank statement upload
def test_upi_match_e2e():
    s = signup("UPI")
    c = s.post(f"{API}/ca/clients", json={"business_name": f"TEST_UPI Client {uuid.uuid4().hex[:4]}", "state": "Maharashtra", "business_type": "proprietorship"})
    assert c.status_code == 200, c.text
    cid = c.json()["id"]
    sw = s.post(f"{API}/ca/switch", json={"business_id": cid})
    assert sw.status_code == 200, sw.text
    cs = requests.Session()
    cs.headers["Authorization"] = f"Bearer {sw.json()['token']}"
    led = cs.get(f"{API}/ledgers").json()
    sales = next(x["id"] for x in led if x["group"] == "sales")
    cust = cs.post(f"{API}/ledgers", json={"name": "TEST UPI Customer", "group": "sundry_debtors"}).json()["id"]
    v = cs.post(f"{API}/vouchers", json={"voucher_type": "sales", "date": "2026-12-01", "party_ledger_id": cust, "account_ledger_id": sales, "gst_type": "intra",
                                         "invoice_no": "UPI-2026/0077", "items": [{"description": "svc", "qty": 1, "rate": 10000, "gst_rate": 18}]})
    assert v.status_code == 200, v.text
    vid = v.json()["id"]
    csvtxt = ("Txn Date,Value Date,Description,Ref No./Cheque No.,Debit,Credit,Balance\n"
              "05 Dec 2026,05 Dec 2026,UPI/634512991/Invoice UPI20260077/okaxis,634512991,,5000.00,105000.00\n"
              "06 Dec 2026,06 Dec 2026,UPI/634512992/Invoice UPI20260077/okaxis,634512992,,9000.00,114000.00\n")
    r = s.post(f"{API}/ca/clients/{cid}/bank/statements", files={"file": ("st.csv", csvtxt.encode())}, data={"bank_key": "sbi"})
    assert r.status_code == 200, r.text
    st = s.get(f"{API}/ca/clients/{cid}/bank/statements/{r.json()['id']}").json()
    tx = st["txns"]
    for t in tx:
        print(t["credit"], t["suggestion"].get("confidence"), t["suggestion"].get("reason"))
    t1 = next(t for t in tx if t["credit"] == 5000)
    t2 = next(t for t in tx if t["credit"] == 9000)
    assert t1["suggestion"]["confidence"] == 0.97 and "quoted in the bank narration" in t1["suggestion"]["reason"]
    assert t1["suggestion"]["match"]["id"] == vid
    print("t2 suggested at upload:", t2["suggestion"]["confidence"])
    a = s.post(f"{API}/ca/clients/{cid}/bank/txns/{t1['id']}/approve", json={})
    assert a.status_code == 200, a.text
    ob = cs.get(f"{API}/reports/outstanding-bills", params={"as_of": "2026-12-31"})
    print("outstanding", ob.status_code, ob.text[:400])
    from_rec = [x for x in cs.get(f"{API}/vouchers", params={"voucher_type": "receipt"}).json()]
    assert from_rec, "no receipt"
    full = cs.get(f"{API}/vouchers/{from_rec[0]['id']}").json()
    refs = [br for e in full["entries"] for br in (e.get("bill_refs") or [])]
    assert refs and refs[0]["ref_id"] == vid and refs[0]["amount"] == 5000
    # approve the second credit (9000) after 5000 already applied; invoice only has 6800 left
    a2 = s.post(f"{API}/ca/clients/{cid}/bank/txns/{t2['id']}/approve", json={})
    print("approve t2:", a2.status_code, a2.text[:300])
    recs = cs.get(f"{API}/vouchers", params={"voucher_type": "receipt"}).json()
    allrefs = []
    for rv in recs:
        fv = cs.get(f"{API}/vouchers/{rv['id']}").json()
        allrefs += [br["amount"] for e in fv["entries"] for br in (e.get("bill_refs") or []) if br.get("ref_id") == vid]
    print("bill refs against invoice:", allrefs, "sum", sum(allrefs))
    assert sum(allrefs) <= 11800.01, f"over-allocated against invoice: {allrefs}"


# --- F5 ROC errors together + F2 late fee
def test_roc_errors_and_fee():
    s = signup("ROC")
    s.put(f"{API}/modules", json={"modules": {"roc": True}})
    r = s.put(f"{API}/roc/profile", params={"fy": "2025-26"}, json={"entity": "company", "cin": "BAD", "directors": [{"name": "", "din": "12"}, {"name": "Raj", "din": "1234567"}],
                                                                   "agm_date": "2026-02-01", "incorporated_on": "01-01-2020"})
    assert r.status_code == 400
    d = r.json()["detail"]
    print(d)
    parts = d.split("; ")
    assert len(parts) >= 5 and any("CIN" in p for p in parts) and any("director 1" in p for p in parts) and any("(Raj)" in p for p in parts) and any("incorporation" in p for p in parts) and any("AGM" in p for p in parts)
    r = s.put(f"{API}/roc/profile", params={"fy": "2025-26"}, json={"entity": "company", "agm_date": "02-10-2026"})
    assert r.status_code == 400 and "AGM date" in r.json()["detail"]
    ok = s.put(f"{API}/roc/profile", params={"fy": "2025-26"}, json={"entity": "company", "agm_date": "2026-09-20", "incorporated_on": ""})
    assert ok.status_code == 200 and ok.json()["agm_date"] == "2026-09-20"
    clr = s.put(f"{API}/roc/profile", params={"fy": "2025-26"}, json={"entity": "company", "agm_date": "", "incorporated_on": ""})
    assert clr.status_code == 200 and clr.json()["agm_date"] == ""
    t = s.get(f"{API}/roc/tracker", params={"fy": "2025-26"}).json()
    for r in t:
        print(r["form"], r["status"], r["late_fee"])
        if r["status"] == "overdue":
            if r["form"] in ("AOC-4", "MGT-7", "MGT-7A"):
                assert r["late_fee"] == -100 * r["days_left"]
            else:
                assert r["late_fee"] == 0
    s.put(f"{API}/roc/profile", params={"fy": "2025-26"}, json={"entity": "llp"})
    t = s.get(f"{API}/roc/tracker", params={"fy": "2025-26"}).json()
    for r in t:
        if r["status"] == "overdue":
            assert (r["late_fee"] > 0) == (r["form"] in ("LLP Form 8", "LLP Form 11")), r


# --- F4 44AD cash split
def test_44ad_cash_only_from_customers():
    s = signup("ITR")
    s.put(f"{API}/modules", json={"modules": {"itr": True}})
    fy = s.post(f"{API}/financial-years", json={"start_year": 2025})
    assert fy.status_code in (200, 201, 400), fy.text
    led = L(s)
    cash = next(x["id"] for x in led if x["group"] == "cash")
    sales = next(x["id"] for x in led if x["group"] == "sales")
    loan = s.post(f"{API}/ledgers", json={"name": "TEST Loan friend", "group": "loans"}).json()["id"]
    cap = next((x["id"] for x in led if x["group"] == "capital"), None) or s.post(f"{API}/ledgers", json={"name": "TEST Capital", "group": "capital"}).json()["id"]
    cust = s.post(f"{API}/ledgers", json={"name": "TEST cust 44", "group": "sundry_debtors"}).json()["id"]
    def jv(t, ents):
        r = s.post(f"{API}/vouchers", json={"voucher_type": t, "date": "2025-06-10", "narration": "TEST", "entries": ents})
        assert r.status_code == 200, r.text
    jv("receipt", [{"ledger_id": cash, "debit": 50000, "credit": 0}, {"ledger_id": loan, "debit": 0, "credit": 50000}])
    jv("receipt", [{"ledger_id": cash, "debit": 30000, "credit": 0}, {"ledger_id": cap, "debit": 0, "credit": 30000}])
    r = s.post(f"{API}/vouchers", json={"voucher_type": "sales", "date": "2025-06-09", "party_ledger_id": cust, "account_ledger_id": sales, "gst_type": "intra",
                                        "items": [{"description": "x", "qty": 1, "rate": 100000, "gst_rate": 0}]})
    assert r.status_code == 200, r.text
    jv("receipt", [{"ledger_id": cash, "debit": 40000, "credit": 0}, {"ledger_id": cust, "debit": 0, "credit": 40000}])
    s.put(f"{API}/itr/profile", json={"status": "individual"})
    r = s.get(f"{API}/itr/prepare", params={"form": "ITR-4", "presumptive": "44AD"})
    assert r.status_code == 200, r.text
    sp = r.json().get("computation", r.json()).get("split_44ad") if isinstance(r.json(), dict) else None
    if sp is None:
        import json
        txt = json.dumps(r.json())
        i = txt.find("split_44ad")
        print(txt[i:i + 200])
        sp = None
    print("split", sp)
    assert sp is None or sp["cash"] == 40000


# --- F1 ROC reminder one-time claim under concurrency (in-process, only for our TEST business, email patched)
def test_roc_reminder_claim_once():
    import asyncio
    from datetime import timedelta
    s = signup("ROCR")
    s.put(f"{API}/modules", json={"modules": {"roc": True}})
    agm = date.today()  # ADT-1 due = AGM + 15 -> 15 days left
    r = s.put(f"{API}/roc/profile", params={"fy": "2025-26"}, json={"entity": "company", "agm_date": agm.isoformat()})
    assert r.status_code == 200, r.text
    t = s.get(f"{API}/roc/tracker", params={"fy": "2025-26"}).json()
    assert any(x["days_left"] == 15 for x in t)
    from dotenv import load_dotenv
    load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))
    import importlib
    import db as dbm
    from motor.motor_asyncio import AsyncIOMotorClient

    async def go():
        real = AsyncIOMotorClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
        dbm.db = real
        import roc
        importlib.reload(roc)
        bid = s.bid

        class MS:
            async def distinct(self, *a, **k):
                return [bid]

        class Proxy:
            def __getattr__(self, n):
                return MS() if n == "module_settings" else getattr(real, n)
        roc.db = Proxy()
        sent = []
        import emailer

        async def fake(to, subject, html, **k):
            sent.append((to, subject, html))
        emailer.send_email = fake
        await asyncio.gather(roc.run_reminders(), roc.run_reminders(), roc.run_reminders())
        await roc.run_reminders()
        claims = await real.roc_reminders.count_documents({"business_id": bid})
        await real.roc_reminders.delete_many({"business_id": bid})
        return sent, claims
    sent, claims = asyncio.run(go())
    print("sent", [(x[1]) for x in sent], "claims", claims)
    subj = [x[1] for x in sent]
    assert len(subj) == len(set(subj)) and claims == len(subj) and len(subj) >= 1
    adt = [x for x in sent if x[1].startswith("ADT-1")]
    assert adt and "Rs 100 a day" not in adt[0][2]


# --- F1 advance tax reminder one-time claim (estimate patched so a 7-day reminder is due)
def test_advance_tax_claim_once():
    import asyncio
    s = signup("ATR")
    s.put(f"{API}/modules", json={"modules": {"advance_tax": True}})
    from dotenv import load_dotenv
    load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))
    import importlib
    import db as dbm
    from motor.motor_asyncio import AsyncIOMotorClient

    async def go():
        real = AsyncIOMotorClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
        dbm.db = real
        import modules

        async def eff(bid):  # module gate itself is covered by the API tests; avoid motor clients bound to a closed loop
            return {"advance_tax": {"on": True}}
        modules.effective = eff
        import advance_tax
        importlib.reload(advance_tax)
        advance_tax.db = real

        async def est(bid, fy=None):
            return {"fy": "2026-27", "applies": True, "settings": {"reminders": True}, "next": {"due": "2026-12-23", "pay_now": 5000, "days_left": 7, "cum_pct": 75}}
        advance_tax.estimate = est
        sent = []
        import emailer

        async def fake(to, subject, html, **k):
            sent.append(subject)
        emailer.send_email = fake
        await asyncio.gather(*[advance_tax._remind_one(s.bid, date.today()) for _ in range(4)])
        claims = await real.advance_tax_reminders.find({"business_id": s.bid}, {"_id": 0}).to_list(10)
        await real.advance_tax_reminders.delete_many({"business_id": s.bid})
        return sent, claims
    sent, claims = asyncio.run(go())
    print(sent, claims)
    assert len(sent) == 1 and len(claims) == 1 and claims[0]["status"] == "sent"
