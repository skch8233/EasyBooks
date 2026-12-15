# Round 21c: retest of iteration_31 fixes (invoice match vs mapping, manual match guards, UTR, recon rejected rows, mapping reverse, dup hash, docs GET)
import os
import uuid

import pytest
import requests

from test_round21b_bank_extra import API, sess, sbi

U = uuid.uuid4().hex[:6].translate(str.maketrans("0123456789", "ghijklmnop"))


@pytest.fixture(scope="module")
def env():
    r = requests.post(f"{API}/auth/signup", json={"industry_type": "services", "business_name": f"TEST_CAFirm {uuid.uuid4().hex[:6]}", "name": "TEST CA", "email": f"test_ca_{uuid.uuid4().hex[:8]}@ex.in", "password": "secret12", "state": "27-Maharashtra"})
    s = sess(r.json()["token"])
    c = s.post(f"{API}/ca/clients", json={"business_name": f"TEST_BankR_{U}", "state": "Maharashtra", "business_type": "proprietorship"})
    assert c.status_code == 200, c.text
    bid = c.json()["id"]
    sw = s.post(f"{API}/ca/switch", json={"business_id": bid}).json()["token"]
    yield {"s": s, "bid": bid, "b": f"{API}/ca/clients/{bid}", "cs": sess(sw)}
    from pymongo import MongoClient
    from dotenv import load_dotenv
    load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))
    d = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
    for n in d.list_collection_names():
        if n == "businesses":
            d[n].delete_many({"id": bid})
        else:
            d[n].delete_many({"business_id": bid})


def up(env, rows, led="", opening=50000.0):
    r = env["s"].post(f"{env['b']}/bank/statements", files={"file": ("x.csv", sbi(rows, opening))}, data={"bank_key": "sbi", "bank_ledger_id": led})
    assert r.status_code == 200, r.text
    return r.json()


def txns(env, sid):
    return env["s"].get(f"{env['b']}/bank/statements/{sid}").json()["txns"]


def mk_inv(cs, party_id, rate):
    line = {"description": "TEST_w", "hsn": "9954", "unit": "nos", "qty": 1, "rate": rate, "discount": 0, "gst_rate": 18}
    inv = cs.post(f"{API}/erp/invoices", json={"date": "2026-11-02", "client_id": party_id, "items": [line]}).json()
    assert cs.post(f"{API}/erp/invoices/{inv['id']}/finalize").status_code == 200
    return cs.get(f"{API}/erp/invoices/{inv['id']}").json()


# HIGH#3: remembered mapping still finds the 2nd open invoice of the same customer; HIGH#1: keeping party ledger keeps match
def test_mapping_plus_invoice_match(env):
    cs = env["cs"]
    if not cs.get(f"{API}/erp/status").json().get("active"):
        pytest.skip("ERP not active")
    p = cs.post(f"{API}/erp/parties", json={"kind": "client", "company_name": f"TEST Kappa{U} Traders", "state": "", "email": f"test_kp_{U}@example.com"}).json()
    inv1, inv2 = mk_inv(cs, p["id"], 1111), mk_inv(cs, p["id"], 1234)
    desc = f"NEFT CR-ICIC0009-TEST KAPPA{U.upper()} TRADERS-PAY"
    st = up(env, [("03 Nov 2026", desc, "", 0, inv1["balance"])])
    t = txns(env, st["id"])[0]
    assert t["suggestion"]["match"]["id"] == inv1["id"], t["suggestion"]
    # re-choose the same party ledger -> match kept
    e = env["s"].put(f"{env['b']}/bank/txns/{t['id']}", json={"ledger_id": t["suggestion"]["ledger_id"]}).json()
    assert e["suggestion"]["match"] and e["suggestion"]["match"]["id"] == inv1["id"]
    assert env["s"].post(f"{env['b']}/bank/txns/{t['id']}/approve").status_code == 200
    assert cs.get(f"{API}/erp/invoices/{inv1['id']}").json()["balance"] == 0
    st2 = up(env, [("15 Nov 2026", desc, "", 0, inv2["balance"])])
    t2 = txns(env, st2["id"])[0]
    print("2ND INV SUG", t2["suggestion"])
    assert t2["suggestion"]["match"] and t2["suggestion"]["match"]["id"] == inv2["id"], t2["suggestion"]
    assert t2["suggestion"]["confidence"] >= 0.95


# HIGH#2: manual match guards, posted+linked, unmatch -> pending; reverse after manual match
def test_manual_match_guards(env):
    leds = env["s"].get(f"{env['b']}/bank/ledgers").json()
    bank = next(x for x in leds if x["group"] == "bank" and "State Bank" in x["name"])
    cash = next(x for x in leds if x["group"] == "cash")
    v = env["cs"].post(f"{API}/vouchers", json={"voucher_type": "contra", "date": "2026-11-16", "narration": "TEST mm",
                                                "entries": [{"ledger_id": bank["id"], "debit": 0, "credit": 4444}, {"ledger_id": cash["id"], "debit": 4444, "credit": 0}]}).json()
    st = up(env, [("16 Nov 2026", f"MMA {U} wdl", "", 4444, 0), ("16 Nov 2026", f"MMB {U} other", "", 4444, 0)], led=bank["id"])
    tx = txns(env, st["id"])
    mu = f"{env['b']}/bank/reconcile/{st['id']}/match"
    assert env["s"].post(mu, json={"txn_id": tx[0]["id"], "voucher_id": v["id"]}).status_code == 200
    t0 = txns(env, st["id"])[0]
    assert t0["status"] == "posted" and t0["voucher_id"] == v["id"]
    vv = env["cs"].get(f"{API}/vouchers/{v['id']}").json()
    assert vv.get("bank_txn_id") == tx[0]["id"]
    dup = env["s"].post(mu, json={"txn_id": tx[1]["id"], "voucher_id": v["id"]})
    assert dup.status_code == 400 and "already matched" in dup.text, dup.text
    assert env["s"].post(f"{env['b']}/bank/txns/{tx[0]['id']}/approve").status_code == 400
    # unmatch -> pending
    assert env["s"].post(mu, json={"txn_id": tx[0]["id"], "voucher_id": None}).status_code == 200
    t0 = txns(env, st["id"])[0]
    assert t0["status"] == "pending" and not t0.get("recon_voucher_id")
    assert not env["cs"].get(f"{API}/vouchers/{v['id']}").json().get("bank_txn_id")
    # match again then REVERSE the matched row -> should be fully unlinked
    assert env["s"].post(mu, json={"txn_id": tx[0]["id"], "voucher_id": v["id"]}).status_code == 200
    rv = env["s"].post(f"{env['b']}/bank/txns/{tx[0]['id']}/reverse", json={"reason": "TEST"})
    assert rv.status_code == 200, rv.text
    t0 = rv.json()
    rec = env["s"].get(f"{env['b']}/bank/reconcile/{st['id']}").json()
    print("AFTER REVERSE OF MANUAL MATCH: status", t0["status"], "recon_voucher_id", t0.get("recon_voucher_id"), "matched", rec["summary"]["matched"])
    assert not t0.get("recon_voucher_id"), "reverse leaves recon_voucher_id -> row stays 'matched' in recon and approve is blocked"


# UTR needs digits; rule category kept on remembered hit; reverse drops mapping; approve writes resolved ledger
def test_utr_category_mapping_reverse(env):
    st = up(env, [("17 Nov 2026", "SMSCHARGESQTR", "", 17.7, 0)])
    t = txns(env, st["id"])[0]
    assert not (t.get("utr") or "").startswith("SMSCHARGES"), t.get("utr")
    assert t["suggestion"]["category"] == "bank_charges", t["suggestion"]
    a = env["s"].post(f"{env['b']}/bank/txns/{t['id']}/approve")
    assert a.status_code == 200, a.text
    pt = a.json()
    assert pt["suggestion"]["ledger_id"] and not pt["suggestion"].get("new_ledger")
    maps = env["s"].get(f"{env['b']}/bank/mappings").json()
    m = [x for x in maps if x["ledger_id"] == pt["suggestion"]["ledger_id"]]
    assert m, maps
    st2 = up(env, [("18 Nov 2026", "SMSCHARGESQTR", "", 17.7, 0)], opening=60000)
    t2 = txns(env, st2["id"])[0]
    assert "Remembered" in t2["suggestion"]["reason"] and t2["suggestion"]["category"] == "bank_charges", t2["suggestion"]
    env["s"].delete(f"{env['b']}/bank/statements/{st2['id']}")
    r = env["s"].post(f"{env['b']}/bank/txns/{t['id']}/reverse", json={"reason": "TEST rev"})
    assert r.status_code == 200
    maps2 = env["s"].get(f"{env['b']}/bank/mappings").json()
    assert not [x for x in maps2 if x["pattern"] == m[0]["pattern"]], maps2


# Duplicate hash includes balance; rejected rows appear in recon 'missing in books'; opening diff
def test_dups_and_recon_rejected(env):
    st = up(env, [("19 Nov 2026", f"ATM WDL {U}", "", 500, 0), ("19 Nov 2026", f"ATM WDL {U}", "", 500, 0)], opening=12345)
    tx = txns(env, st["id"])
    assert not any(x.get("duplicate_of") for x in tx), [x.get("duplicate_of") for x in tx]
    assert env["s"].post(f"{env['b']}/bank/txns/{tx[0]['id']}/reject", json={"reason": "TEST"}).status_code == 200
    rec = env["s"].get(f"{env['b']}/bank/reconcile/{st['id']}").json()
    rej = [x for x in rec["unmatched_statement"] if x["id"] == tx[0]["id"]]
    assert rej and rej[0]["status"] == "rejected"
    s = rec["summary"]
    print("RECON SUMMARY", s)
    assert "opening_difference" in s and s["unexplained"] is not None
    assert abs(s["unexplained"]) < 0.01, s


# Doc GET returns the stored file
def test_doc_get(env):
    st = up(env, [("20 Nov 2026", f"DOCG {U}", "", 60, 0)])
    t = txns(env, st["id"])[0]
    d = env["s"].post(f"{env['b']}/bank/txns/{t['id']}/docs", files={"file": ("bill.txt", b"TEST doc body", "text/plain")})
    assert d.status_code == 200, d.text
    g = env["s"].get(f"{env['b']}/bank/txns/{t['id']}/docs/{d.json()['id']}")
    assert g.status_code == 200 and g.content == b"TEST doc body"
    assert env["s"].get(f"{env['b']}/bank/txns/{t['id']}/docs/nope").status_code == 404


# OCR/text layouts: '<Bank> (line layout)', opening read, merged-word rules, no bogus UTR
@pytest.mark.parametrize("name,bank", [("pnb_photo.png", "pnb"), ("pnb_scan.pdf", "pnb"), ("axis_text.pdf", "axis")])
def test_ocr_layout_rules(env, name, bank):
    from bank_samples_gen import OUT
    with open(os.path.join(OUT, name), "rb") as fh:
        r = env["s"].post(f"{env['b']}/bank/statements", files={"file": (name, fh.read())}, data={"bank_key": bank})
    assert r.status_code == 200, r.text
    st = r.json()
    tx = txns(env, st["id"])
    print(name, "LAYOUT", st["layout"], "OPEN", st["validation"].get("opening"), "OK", st["validation"]["ok"], st["validation"]["issues"][:2])
    for t in tx:
        print("   ", t["description"][:40], "|", t["suggestion"]["category"], "|", t.get("utr"))
    env["s"].delete(f"{env['b']}/bank/statements/{st['id']}")
    assert "(line layout)" in st["layout"]
    assert st["validation"].get("opening") is not None
    cats = [t["suggestion"]["category"] for t in tx]
    assert {"bank_charges", "salary", "cash_withdrawal"} <= set(cats), cats
    assert not any((t.get("utr") or "").startswith(("SMS", "SALARY", "ATM")) for t in tx)
