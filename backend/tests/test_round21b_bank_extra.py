# Round 21b: extra bank-statement checks (access/viewer, invoice match, day book, mappings, link, manual match, docs, edit guards)
import csv
import io
import os
import uuid

import pytest
import requests

API = os.environ["REACT_APP_BACKEND_URL"].rstrip("/") + "/api"
U = uuid.uuid4().hex[:6].translate(str.maketrans("0123456789", "ghijklmnop"))  # letters only: party_name() drops tokens with 4+ digits
CREATED = {"bids": [], "emails": []}


def sess(tok):
    s = requests.Session()
    s.headers.update({"Authorization": f"Bearer {tok}"})
    return s


def sbi(rows, opening=50000.0):
    b = io.StringIO()
    w = csv.writer(b)
    w.writerows([["Account Name : TEST CLIENT"], ["Account Number : 00000099998888"], ["IFSC Code : SBIN0001234"], [f"Opening Balance : {opening:,.2f}"], []])
    w.writerow(["Txn Date", "Value Date", "Description", "Ref No./Cheque No.", "Debit", "Credit", "Balance"])
    bal = opening
    for d, desc, ref, dr, cr in rows:
        bal = round(bal - dr + cr, 2)
        w.writerow([d, d, desc, ref, f"{dr:,.2f}" if dr else "", f"{cr:,.2f}" if cr else "", f"{bal:,.2f}"])
    return b.getvalue().encode()


@pytest.fixture(scope="module")
def env():
    r = requests.post(f"{API}/auth/signup", json={"industry_type": "services", "business_name": f"TEST_CAFirm {uuid.uuid4().hex[:6]}", "name": "TEST CA", "email": f"test_ca_{uuid.uuid4().hex[:8]}@ex.in", "password": "secret12", "state": "27-Maharashtra"})
    s = sess(r.json()["token"])
    c = s.post(f"{API}/ca/clients", json={"business_name": f"TEST_BankX_{U}", "state": "Maharashtra", "business_type": "proprietorship"})
    assert c.status_code == 200, c.text
    bid = c.json()["id"]
    sw = s.post(f"{API}/ca/switch", json={"business_id": bid}).json()["token"]
    yield {"s": s, "bid": bid, "b": f"{API}/ca/clients/{bid}", "cs": sess(sw)}
    from pymongo import MongoClient
    from dotenv import load_dotenv
    load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))
    d = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
    ids = [bid] + CREATED["bids"]
    for n in d.list_collection_names():
        if n == "businesses":
            d[n].delete_many({"id": {"$in": ids}})
        else:
            d[n].delete_many({"business_id": {"$in": ids}})
    d.users.delete_many({"email": {"$in": CREATED["emails"]}})


def up(env, rows, name="x.csv", led=""):
    return env["s"].post(f"{env['b']}/bank/statements", files={"file": (name, sbi(rows))}, data={"bank_key": "sbi", "bank_ledger_id": led})


def txns(env, sid):
    return env["s"].get(f"{env['b']}/bank/statements/{sid}").json()["txns"]


# Access: non-member and viewer
def test_access_non_member_and_viewer(env):
    em = f"test_r21v_{U}@example.com"
    CREATED["emails"].append(em)
    r = requests.post(f"{API}/auth/signup", json={"name": "TEST Viewer", "email": em, "password": "secret1", "business_name": f"TEST_BankV {U}", "industry_type": "services", "industry_mode": "complete"})
    assert r.status_code == 200, r.text
    vs = sess(r.json()["token"])
    other_bid = r.json()["user"]["business_id"]
    CREATED["bids"].append(other_bid)
    assert env["s"].get(f"{API}/ca/clients/{other_bid}/bank/statements").status_code == 403
    assert vs.get(f"{env['b']}/bank/statements").status_code == 403
    g = env["cs"].post(f"{API}/ca/access", json={"email": em, "role": "viewer"})
    assert g.status_code == 200, g.text
    assert vs.get(f"{env['b']}/bank/statements").status_code == 200
    u = vs.post(f"{env['b']}/bank/statements", files={"file": ("v.csv", sbi([("02 Nov 2026", f"TEST V {U}", "", 10, 0)]))}, data={"bank_key": "sbi"})
    assert u.status_code == 403, u.text
    st = up(env, [("02 Nov 2026", f"SMS CHARGES V{U}", "", 11.8, 0)]).json()
    t = txns(env, st["id"])[0]
    assert vs.post(f"{env['b']}/bank/txns/{t['id']}/approve").status_code == 403
    assert vs.post(f"{env['b']}/bank/approve", json={"ids": [t["id"]]}).status_code == 403
    assert vs.put(f"{env['b']}/bank/txns/{t['id']}", json={"notes": "x"}).status_code == 403
    assert vs.post(f"{env['b']}/bank/txns/{t['id']}/reject", json={"reason": "nope"}).status_code == 403
    assert vs.delete(f"{env['b']}/bank/statements/{st['id']}").status_code == 403
    env["s"].delete(f"{env['b']}/bank/statements/{st['id']}")


# Posting -> Day Book voucher with narration, remembered mapping on next upload
def test_post_daybook_and_mapping(env):
    st = up(env, [("04 Nov 2026", f"NEFT CR-HDFC0001-ZETA{U.upper()} SUPPLIES-PAY", "", 0, 4321)]).json()
    t = txns(env, st["id"])[0]
    assert t["suggestion"]["new_ledger"] and t["suggestion"]["confidence"] < 0.75
    a = env["s"].post(f"{env['b']}/bank/txns/{t['id']}/approve")
    assert a.status_code == 400 and "Low-confidence" in a.text
    sug = t["suggestion"]["new_ledger"]
    e = env["s"].put(f"{env['b']}/bank/txns/{t['id']}", json={"new_ledger": sug, "reason": "ok"})
    assert e.status_code == 200 and e.json()["confirmed"]
    a = env["s"].post(f"{env['b']}/bank/txns/{t['id']}/approve")
    assert a.status_code == 200, a.text
    vid = a.json()["voucher_id"]
    v = env["cs"].get(f"{API}/vouchers/{vid}").json()
    assert v["voucher_type"] == "receipt" and "[bank statement State Bank of India]" in v["narration"], v
    vl = env["cs"].get(f"{API}/vouchers", params={"from_date": "2026-11-01", "to_date": "2026-11-30"}).json()
    items = vl["items"] if isinstance(vl, dict) else vl
    assert any(x["id"] == vid for x in items)
    st2 = up(env, [("20 Nov 2026", f"NEFT CR-HDFC0002-ZETA{U.upper()} SUPPLIES-PAY", "", 0, 999)]).json()
    t2 = txns(env, st2["id"])[0]
    print("INV2 SUGGESTION", t2["suggestion"])
    assert t2["suggestion"]["confidence"] >= 0.95 and "Remembered" in t2["suggestion"]["reason"], t2["suggestion"]
    env["s"].delete(f"{env['b']}/bank/statements/{st2['id']}")


# Duplicate ledger avoidance: two txns proposing the same new ledger -> one ledger
def test_no_duplicate_auto_ledger(env):
    nm = f"TEST Dup Party {U}"
    st = up(env, [("05 Nov 2026", f"DUPA {U} one", "", 0, 100), ("06 Nov 2026", f"DUPA {U} two", "", 0, 200)]).json()
    tx = txns(env, st["id"])
    for t in tx:
        assert env["s"].put(f"{env['b']}/bank/txns/{t['id']}", json={"new_ledger": {"name": nm, "group": "sundry_debtors"}}).status_code == 200
        assert env["s"].post(f"{env['b']}/bank/txns/{t['id']}/approve").status_code == 200
    leds = [x for x in env["s"].get(f"{env['b']}/bank/ledgers").json() if x["name"].lower() == nm.lower()]
    assert len(leds) == 1 and leds[0]["auto"]


# Edit guards
def test_edit_guards(env):
    st = up(env, [("07 Nov 2026", f"GUARD {U}", "", 500, 0)]).json()
    t = txns(env, st["id"])[0]
    b = f"{env['b']}/bank/txns/{t['id']}"
    assert env["s"].put(b, json={"debit": 10, "credit": 10}).status_code == 400
    assert env["s"].put(b, json={"date": "07-11-2026"}).status_code == 400
    assert env["s"].put(b, json={"debit": -5}).status_code == 422
    led = [x for x in env["s"].get(f"{env['b']}/bank/ledgers").json() if x["group"] not in ("bank",)][0]
    assert env["s"].put(b, json={"splits": [{"ledger_id": led["id"], "amount": 100}, {"ledger_id": led["id"], "amount": 100}]}).status_code == 200
    a = env["s"].post(f"{b}/approve")
    assert a.status_code == 400 and "must add up" in a.text
    # foreign ledger id (admin home business ledger) must not 500
    home_led = env["s"].get(f"{API}/ledgers").json()
    home_led = home_led["items"] if isinstance(home_led, dict) else home_led
    env["s"].put(b, json={"splits": [], "ledger_id": home_led[0]["id"]})
    a = env["s"].post(f"{b}/approve")
    assert a.status_code in (400, 404), f"{a.status_code} {a.text[:200]}"


# Book match -> link existing, manual reconcile match
def test_link_and_manual_match(env):
    leds = env["s"].get(f"{env['b']}/bank/ledgers").json()
    bank = next(x for x in leds if x["group"] == "bank" and "State Bank" in x["name"])
    cash = next(x for x in leds if x["group"] == "cash")
    v = env["cs"].post(f"{API}/vouchers", json={"voucher_type": "contra", "date": "2026-11-08", "narration": "TEST manual deposit",
                                                "entries": [{"ledger_id": bank["id"], "debit": 7777, "credit": 0}, {"ledger_id": cash["id"], "debit": 0, "credit": 7777}]})
    assert v.status_code == 200, v.text
    v2 = env["cs"].post(f"{API}/vouchers", json={"voucher_type": "contra", "date": "2026-11-09", "narration": "TEST manual 2",
                                                 "entries": [{"ledger_id": bank["id"], "debit": 0, "credit": 3333}, {"ledger_id": cash["id"], "debit": 3333, "credit": 0}]}).json()
    st = up(env, [("08 Nov 2026", f"CASH DEP {U}", "", 0, 7777), ("09 Nov 2026", f"MISC {U} wdl", "", 3333, 0), ("09 Nov 2026", f"OTHER {U} wdl", "", 3330, 0)], led=bank["id"]).json()
    tx = txns(env, st["id"])
    assert tx[0]["book_match_voucher_id"] == v.json()["id"]
    a = env["s"].post(f"{env['b']}/bank/txns/{tx[0]['id']}/approve?link=true")
    assert a.status_code == 200 and a.json()["post_mode"] == "linked", a.text
    bad = env["s"].post(f"{env['b']}/bank/reconcile/{st['id']}/match", json={"txn_id": tx[2]["id"], "voucher_id": v2["id"]})
    assert bad.status_code == 400 and "differ" in bad.text
    m = env["s"].post(f"{env['b']}/bank/reconcile/{st['id']}/match", json={"txn_id": tx[1]["id"], "voucher_id": v2["id"]})
    assert m.status_code == 200, m.text
    # matched entry is now linked, so it cannot be posted again
    assert txns(env, st["id"])[1]["status"] == "posted"
    assert env["s"].post(f"{env['b']}/bank/txns/{tx[1]['id']}/approve").status_code == 400
    rec = env["s"].get(f"{env['b']}/bank/reconcile/{st['id']}").json()
    assert rec["summary"]["matched"] >= 2 and any(x["manual"] for x in rec["matched"]), rec["summary"]
    # reversing the linked one keeps the original voucher active
    rv = env["s"].post(f"{env['b']}/bank/txns/{tx[0]['id']}/reverse", json={"reason": "TEST unlink"})
    assert rv.status_code == 200
    assert env["cs"].get(f"{API}/vouchers/{v.json()['id']}").json()["status"] == "active"


# Supporting document attach (object storage)
def test_doc_attach(env):
    st = up(env, [("10 Nov 2026", f"DOC {U}", "", 50, 0)]).json()
    t = txns(env, st["id"])[0]
    r = env["s"].post(f"{env['b']}/bank/txns/{t['id']}/docs", files={"file": ("bill.txt", b"TEST doc", "text/plain")})
    print("DOC ATTACH", r.status_code, r.text[:300])
    assert r.status_code == 200, r.text


# ERP invoice match records the payment on the invoice; changing the ledger should drop the match
def test_invoice_match(env):
    cs = env["cs"]
    if not cs.get(f"{API}/erp/status").json().get("active"):
        pytest.skip("ERP not active on client")
    p = cs.post(f"{API}/erp/parties", json={"kind": "client", "company_name": f"TEST Omega{U} Industries", "state": "", "email": f"test_om_{U}@example.com"}).json()
    line = {"description": "TEST_w", "hsn": "9954", "unit": "nos", "qty": 1, "rate": 1000 + sum(map(ord, U)) % 500, "discount": 0, "gst_rate": 18}
    inv = cs.post(f"{API}/erp/invoices", json={"date": "2026-11-02", "client_id": p["id"], "items": [line]}).json()
    assert cs.post(f"{API}/erp/invoices/{inv['id']}/finalize").status_code == 200
    inv = cs.get(f"{API}/erp/invoices/{inv['id']}").json()
    tot = inv["balance"]
    st = up(env, [("11 Nov 2026", f"NEFT CR-ICIC0001-TEST OMEGA{U.upper()} INDUSTRIES-INV", "", 0, tot)]).json()
    t = txns(env, st["id"])[0]
    assert t["suggestion"]["match"] and t["suggestion"]["match"]["id"] == inv["id"], t["suggestion"]
    a = env["s"].post(f"{env['b']}/bank/txns/{t['id']}/approve")
    assert a.status_code == 200, a.text
    assert cs.get(f"{API}/erp/invoices/{inv['id']}").json()["balance"] == 0
    rv = env["s"].post(f"{env['b']}/bank/txns/{t['id']}/reverse", json={"reason": "TEST rev"})
    print("REVERSE INVOICE PAYMENT", rv.status_code, rv.text[:200])
    # second invoice: CA re-points the ledger to Suspense-like ledger, match should no longer apply
    inv2 = cs.post(f"{API}/erp/invoices", json={"date": "2026-11-02", "client_id": p["id"], "items": [{**line, "rate": line["rate"] + 7}]}).json()
    cs.post(f"{API}/erp/invoices/{inv2['id']}/finalize")
    bal2 = cs.get(f"{API}/erp/invoices/{inv2['id']}").json()["balance"]
    st2 = up(env, [("12 Nov 2026", f"NEFT CR-ICIC0002-TEST OMEGA{U.upper()} INDUSTRIES-INV2", "", 0, bal2)]).json()
    t2 = txns(env, st2["id"])[0]
    print("INV2 SUGGESTION", t2["suggestion"])
    other = next(x for x in env["s"].get(f"{env['b']}/bank/ledgers").json() if x["group"] == "indirect_income" or x["group"] == "capital")
    e = env["s"].put(f"{env['b']}/bank/txns/{t2['id']}", json={"ledger_id": other["id"]}).json()
    print("MATCH AFTER LEDGER CHANGE", e["suggestion"].get("match"))
    a2 = env["s"].post(f"{env['b']}/bank/txns/{t2['id']}/approve")
    assert a2.status_code == 200
    after = cs.get(f"{API}/erp/invoices/{inv2['id']}").json()["balance"]
    vv = cs.get(f"{API}/vouchers/{a2.json()['voucher_id']}").json()
    print("INV2 balance after", after, "voucher ledgers", [x["ledger_name"] for x in vv["entries"]])
    assert after == bal2, "Invoice still settled although CA chose a different ledger"


# Remembered mapping (0.95) should not hide an exact open-invoice match; changing the ledger should drop the match
def test_invoice_match_ledger_change(env):
    cs = env["cs"]
    if not cs.get(f"{API}/erp/status").json().get("active"):
        pytest.skip("ERP not active on client")
    p = cs.post(f"{API}/erp/parties", json={"kind": "client", "company_name": f"TEST Sigma{U} Corp", "state": "", "email": f"test_sg_{U}@example.com"}).json()
    line = {"description": "TEST_w", "hsn": "9954", "unit": "nos", "qty": 1, "rate": 2000 + sum(map(ord, U)) % 500, "discount": 0, "gst_rate": 18}
    inv = cs.post(f"{API}/erp/invoices", json={"date": "2026-11-02", "client_id": p["id"], "items": [line]}).json()
    cs.post(f"{API}/erp/invoices/{inv['id']}/finalize")
    bal = cs.get(f"{API}/erp/invoices/{inv['id']}").json()["balance"]
    st = up(env, [("13 Nov 2026", f"NEFT CR-ICIC0003-TEST SIGMA{U.upper()} CORP-INV", "", 0, bal)]).json()
    t = txns(env, st["id"])[0]
    assert t["suggestion"]["match"], t["suggestion"]
    other = next(x for x in env["s"].get(f"{env['b']}/bank/ledgers").json() if x["group"] == "capital")
    e = env["s"].put(f"{env['b']}/bank/txns/{t['id']}", json={"ledger_id": other["id"]}).json()
    print("MATCH KEPT AFTER LEDGER CHANGE:", e["suggestion"].get("match"))
    a = env["s"].post(f"{env['b']}/bank/txns/{t['id']}/approve")
    vv = cs.get(f"{API}/vouchers/{a.json()['voucher_id']}").json()
    after = cs.get(f"{API}/erp/invoices/{inv['id']}").json()["balance"]
    print("posted ledgers", [x["ledger_name"] for x in vv["entries"]], "invoice bal", bal, "->", after)
    assert after == bal, "Invoice was settled although the CA chose Capital Account as the ledger"
