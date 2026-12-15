# Round 21d (iteration 33): reverse of manual match, party names with digits, generic mapping guard, posted_ledgers, book dup by reference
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
    c = s.post(f"{API}/ca/clients", json={"business_name": f"TEST_BankD_{U}", "state": "Maharashtra", "business_type": "proprietorship"})
    assert c.status_code == 200, c.text
    bid = c.json()["id"]
    sw = s.post(f"{API}/ca/switch", json={"business_id": bid}).json()["token"]
    yield {"s": s, "bid": bid, "b": f"{API}/ca/clients/{bid}", "cs": sess(sw)}
    from bank_cleanup import cleanup
    cleanup(ids=[bid])


def up(env, rows, led="", opening=50000.0):
    r = env["s"].post(f"{env['b']}/bank/statements", files={"file": ("x.csv", sbi(rows, opening))}, data={"bank_key": "sbi", "bank_ledger_id": led})
    assert r.status_code == 200, r.text
    return r.json()


def txns(env, sid):
    return env["s"].get(f"{env['b']}/bank/statements/{sid}").json()["txns"]


def ledgers(env):
    leds = env["s"].get(f"{env['b']}/bank/ledgers").json()
    if not any(x["group"] == "bank" and "State Bank" in x["name"] for x in leds):
        st = up(env, [("01 Nov 2026", f"SEED {U}", "", 1, 0)])
        env["s"].delete(f"{env['b']}/bank/statements/{st['id']}")
        leds = env["s"].get(f"{env['b']}/bank/ledgers").json()
    return next(x for x in leds if x["group"] == "bank" and "State Bank" in x["name"]), next(x for x in leds if x["group"] == "cash"), leds


# party_name keeps digit words; generic patterns rejected
def test_party_name_and_generic_patterns():
    import bank_stmt as b
    assert b.party_name("NEFT CR-HDFC0001234-ZETA1234 SUPPLIES-INV PAY") == "Zeta1234 Supplies"
    for p in ["pay inv", "pay", "transfer", "neft cr", "upi pay", "inv payment"]:
        assert not b.useful_pattern(p), p
    assert b.useful_pattern("zeta1234 supplies")


# Reverse a manual match: fully unlinked, recon not matched, approve works again
def test_reverse_manual_match_full(env):
    bank, cash, _ = ledgers(env)
    v = env["cs"].post(f"{API}/vouchers", json={"voucher_type": "contra", "date": "2026-11-16", "narration": "TEST mm",
                                                "entries": [{"ledger_id": bank["id"], "debit": 0, "credit": 4444}, {"ledger_id": cash["id"], "debit": 4444, "credit": 0}]}).json()
    st = up(env, [("16 Nov 2026", f"ATM WDL {U}", "", 4444, 0)], led=bank["id"])
    t = txns(env, st["id"])[0]
    mu = f"{env['b']}/bank/reconcile/{st['id']}/match"
    assert env["s"].post(mu, json={"txn_id": t["id"], "voucher_id": v["id"]}).status_code == 200
    m = txns(env, st["id"])[0]
    print("MANUAL MATCH posted_ledgers:", m.get("posted_ledgers"), "reason:", m["suggestion"].get("reason"))
    rv = env["s"].post(f"{env['b']}/bank/txns/{t['id']}/reverse", json={"reason": "TEST rev mm"})
    assert rv.status_code == 200, rv.text
    r = rv.json()
    assert r["status"] == "pending" and not r.get("recon_voucher_id") and not r.get("voucher_id")
    assert not env["cs"].get(f"{API}/vouchers/{v['id']}").json().get("bank_txn_id")
    assert env["cs"].get(f"{API}/vouchers/{v['id']}").json()["status"] == "active"  # book voucher not cancelled
    rec = env["s"].get(f"{env['b']}/bank/reconcile/{st['id']}").json()
    assert rec["summary"]["matched"] == 0, rec["summary"]
    assert any(x["id"] == v["id"] for x in rec["unmatched_books"])
    e = env["s"].put(f"{env['b']}/bank/txns/{t['id']}", json={"ledger_id": cash["id"], "reason": "TEST"})
    assert e.status_code == 200
    a = env["s"].post(f"{env['b']}/bank/txns/{t['id']}/approve")
    assert a.status_code == 200, a.text
    assert a.json()["status"] == "posted"


# Posted rows carry actual ledgers incl. auto-created; reason 'Posted'; viewer sees them
def test_posted_ledgers_autocreated(env):
    st = up(env, [("05 Nov 2026", f"NEFT CR-HDFC0001234-OMEGA{U.upper()}77 SUPPLIES-INV PAY", "", 0, 2500)])
    t = txns(env, st["id"])[0]
    assert t["suggestion"]["new_ledger"], t["suggestion"]
    nm = t["suggestion"]["new_ledger"]["name"]
    assert "77" in nm, nm
    env["s"].put(f"{env['b']}/bank/txns/{t['id']}", json={"new_ledger": t["suggestion"]["new_ledger"], "reason": "ok"})
    a = env["s"].post(f"{env['b']}/bank/txns/{t['id']}/approve")
    assert a.status_code == 200, a.text
    p = a.json()
    assert p["suggestion"]["reason"] == "Posted"
    assert [x["name"] for x in p["posted_ledgers"]] == [nm] and p["posted_ledgers"][0]["amount"] == 2500
    maps = env["s"].get(f"{env['b']}/bank/mappings").json()
    assert any(m["pattern"] == nm.lower() for m in maps), maps


# Generic remembered mapping never saved / used
def test_generic_mapping_not_saved_or_used(env):
    _, cash, _ = ledgers(env)
    st = up(env, [("06 Nov 2026", "NEFT-PAY-INV", "", 300, 0)])
    t = txns(env, st["id"])[0]
    env["s"].put(f"{env['b']}/bank/txns/{t['id']}", json={"ledger_id": cash["id"], "reason": "TEST"})
    assert env["s"].post(f"{env['b']}/bank/txns/{t['id']}/approve").status_code == 200
    maps = env["s"].get(f"{env['b']}/bank/mappings").json()
    print("MAPS", [m["pattern"] for m in maps])
    from pymongo import MongoClient
    d = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
    assert not any(not __import__("bank_stmt").useful_pattern(m["pattern"]) for m in maps), maps
    d.bank_mappings.insert_one({"business_id": env["bid"], "pattern": "pay inv", "ledger_id": cash["id"], "count": 5})
    st2 = up(env, [("07 Nov 2026", "NEFT-PAY-INV", "", 301, 0)], opening=70000)
    t2 = txns(env, st2["id"])[0]
    assert "Remembered" not in (t2["suggestion"].get("reason") or ""), t2["suggestion"]


# Book duplicates require same non-empty reference
def test_book_duplicates_reference(env):
    bank, cash, _ = ledgers(env)
    def mk(ref):
        body = {"voucher_type": "contra", "date": "2026-11-21", "narration": "TEST bd", "reference_no": ref,
                "entries": [{"ledger_id": bank["id"], "debit": 777, "credit": 0}, {"ledger_id": cash["id"], "debit": 0, "credit": 777}]}
        r = env["cs"].post(f"{API}/vouchers", json=body)
        assert r.status_code in (200, 201), r.text
        return r.json()
    a, b_, c, d_ = mk(""), mk(""), mk("R1"), mk("R2")
    st = up(env, [("21 Nov 2026", f"X {U}", "", 0, 1)], led=bank["id"])
    rec = env["s"].get(f"{env['b']}/bank/reconcile/{st['id']}").json()
    assert rec["book_duplicates"] == [], rec["book_duplicates"]
    e = mk("R1")
    rec = env["s"].get(f"{env['b']}/bank/reconcile/{st['id']}").json()
    assert len(rec["book_duplicates"]) == 1 and rec["book_duplicates"][0]["voucher_no"] == e["voucher_no"], rec["book_duplicates"]
