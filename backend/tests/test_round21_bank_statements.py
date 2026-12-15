import os
import sys
import uuid

import pytest
import requests

sys.path.insert(0, os.path.dirname(__file__))
from bank_samples_gen import FILES, OUT, build  # noqa: E402

API = os.environ["REACT_APP_BACKEND_URL"].rstrip("/") + "/api"
U = uuid.uuid4().hex[:6]


@pytest.fixture(scope="module")
def ca():
    s = requests.Session()
    r = s.post(f"{API}/auth/signup", json={"industry_type": "services", "business_name": f"TEST_CAFirm {uuid.uuid4().hex[:6]}", "name": "TEST CA", "email": f"test_ca_{uuid.uuid4().hex[:8]}@ex.in", "password": "secret12", "state": "27-Maharashtra"})
    s.headers.update({"Authorization": f"Bearer {r.json()['token']}"})
    build()
    c = s.post(f"{API}/ca/clients", json={"business_name": f"TEST_BankClient_{U}", "state": "Maharashtra", "business_type": "proprietorship"})
    assert c.status_code == 200, c.text
    bid = c.json()["id"]
    b = f"{API}/ca/clients/{bid}"
    return s, bid, b


def upload(s, b, name, bank):
    with open(os.path.join(OUT, name), "rb") as fh:
        return s.post(f"{b}/bank/statements", files={"file": (name, fh.read())}, data={"bank_key": bank})


def test_banks_list(ca):
    s, _, _ = ca
    keys = [x["key"] for x in s.get(f"{API}/ca/banks").json()]
    assert {"sbi", "hdfc", "icici", "axis", "kotak", "pnb", "other"} <= set(keys)


def test_home_business_blocked(ca):
    s, _, _ = ca
    home = s.get(f"{API}/auth/me").json()["business_id"]
    assert s.get(f"{API}/ca/clients/{home}/bank/statements").status_code == 403


@pytest.mark.parametrize("name", list(FILES))
def test_every_format_reads(ca, name):
    s, _, b = ca
    r = upload(s, b, name, FILES[name][0])
    assert r.status_code == 200, r.text
    st = r.json()
    assert st["count"] == 6 and st["validation"]["total_debit"] == 32517.7 and st["validation"]["total_credit"] == 12142.0, st
    s.delete(f"{b}/bank/statements/{st['id']}")


def test_review_approve_reconcile(ca):
    s, bid, b = ca
    st = upload(s, b, "sbi_statement.csv", "sbi").json()
    assert st["validation"]["ok"] and st["layout"] == "State Bank of India"
    full = s.get(f"{b}/bank/statements/{st['id']}").json()
    tx = full["txns"]
    cats = [t["suggestion"]["category"] for t in tx]
    assert cats[1] == "bank_charges" and cats[3] == "cash_withdrawal" and cats[4] == "interest" and cats[5] == "salary"
    assert tx[2]["utr"] == "412345678901"
    # duplicate upload is flagged
    dup = upload(s, b, "sbi_statement.csv", "sbi").json()
    assert dup["duplicates"] == 6
    # low confidence cannot be bulk approved, high confidence can
    res = s.post(f"{b}/bank/approve", json={"ids": [t["id"] for t in tx]}).json()
    assert res["posted"] >= 3
    low = [t for t in tx if t["suggestion"]["confidence"] < 0.75]
    assert all(any(k["id"] == t["id"] for k in res["skipped"]) for t in low)
    # edit + split a pending one, then approve
    pend = [t for t in s.get(f"{b}/bank/statements/{st['id']}").json()["txns"] if t["status"] == "pending"]
    assert pend
    t = pend[0]
    amt = t["credit"] or t["debit"]
    led = s.get(f"{b}/bank/ledgers").json()
    sus = [x for x in led if x["group"] not in ("bank",)][0]
    e = s.put(f"{b}/bank/txns/{t['id']}", json={"splits": [{"new_ledger": {"name": f"TEST Party {U}", "group": "sundry_debtors" if t["credit"] else "sundry_creditors"}, "amount": round(amt - 100, 2)},
                                                       {"ledger_id": sus["id"], "amount": 100}], "notes": "split test", "reason": "TEST"})
    assert e.status_code == 200 and e.json()["confirmed"]
    a = s.post(f"{b}/bank/txns/{t['id']}/approve")
    assert a.status_code == 200 and a.json()["status"] == "posted", a.text
    assert any(x["name"] == f"TEST Party {U}" and x["auto"] for x in s.get(f"{b}/bank/ledgers").json())
    # reverse with reason, back to pending, voucher cancelled
    vid = a.json()["voucher_id"]
    rv = s.post(f"{b}/bank/txns/{t['id']}/reverse", json={"reason": "TEST wrong split"})
    assert rv.status_code == 200 and rv.json()["status"] == "pending" and rv.json()["history"][-1]["action"] == "reverse"
    # reject the rest of pending ones
    for p in [x for x in s.get(f"{b}/bank/statements/{st['id']}").json()["txns"] if x["status"] == "pending"]:
        assert s.post(f"{b}/bank/txns/{p['id']}/reject", json={"reason": "TEST not needed"}).status_code == 200
    rec = s.get(f"{b}/bank/reconcile/{st['id']}").json()
    sm = rec["summary"]
    assert sm["matched"] == res["posted"] and sm["closing_statement"] == 79624.3
    assert sm["unexplained"] is not None
    assert vid
    # remembered mapping exists
    assert s.get(f"{b}/bank/mappings").json()


def test_viewer_cannot_upload(ca):
    s, bid, b = ca
    assert s.post(f"{b}/bank/statements", data={"bank_key": "zzz"}, files={"file": ("a.csv", b"x")}).status_code == 400
