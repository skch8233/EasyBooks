"""Round 28 Phase 2 extra (testing agent): maker-checker edge cases, withdraw, reverse edge cases, year close->reopen->re-close,
nested subgroup/category deletes, bill-wise payables, search/prefs, CA P&L filename, bank ignore instruction."""
import os
import sys
import uuid

import pytest
import requests

API = os.environ["REACT_APP_BACKEND_URL"].rstrip("/") + "/api"
U = uuid.uuid4().hex[:6]


def _signup(tag):
    em = f"t28px{tag}{U}@test.in"
    r = requests.post(f"{API}/auth/signup", json={"business_name": f"TEST_28PX {tag}", "name": "Owner", "email": em, "password": "Test@1234",
                                                  "state": "27-Maharashtra", "industry_type": "services"}).json()
    s = requests.Session()
    s.headers.update({"Authorization": f"Bearer {r['token']}"})
    return s, r["user"]["business_id"]


@pytest.fixture(scope="module")
def S():
    s, bid = _signup("a")
    L = {l["system_key"] or l["name"]: l for l in s.get(f"{API}/ledgers").json()}
    fy = [f for f in s.get(f"{API}/financial-years").json() if f.get("is_active")][0]
    exp = s.post(f"{API}/ledgers", json={"name": f"Rent X {U}", "group": "indirect_expense"}).json()
    return {"s": s, "bid": bid, "L": L, "fy": fy, "d": fy["start_date"][:8] + "10", "exp": exp}


def jv(s, d, entries, vtype="payment"):
    return s.post(f"{API}/vouchers", json={"voucher_type": vtype, "date": d, "entries": entries})


def pay(S, amt, s=None):
    return jv(s or S["s"], S["d"], [{"ledger_id": S["exp"]["id"], "debit": amt}, {"ledger_id": S["L"]["cash"]["id"], "credit": amt}])


@pytest.fixture(scope="module")
def ACC(S):
    em = f"t28pxacc{U}@test.in"
    S["s"].post(f"{API}/users", json={"name": "AccX", "email": em, "password": "Test@1234", "role": "accountant"})
    a = requests.Session()
    a.headers.update({"Authorization": f"Bearer {requests.post(f'{API}/auth/login', json={'email': em, 'password': 'Test@1234'}).json()['token']}"})
    return a


# Approvals: withdraw, cross-user withdraw, and edit-bypass of maker-checker
def test_withdraw_and_listing(S, ACC):
    s = S["s"]
    assert s.put(f"{API}/approval-settings", json={"enabled": True, "types": ["payment"], "min_amount": 500}).status_code == 200
    r = pay(S, 700, ACC).json()
    assert r.get("pending_approval")
    did = r["draft"]["id"]
    assert any(d["id"] == did for d in s.get(f"{API}/approvals").json())
    assert ACC.post(f"{API}/approvals/{did}/withdraw").status_code == 200
    assert ACC.post(f"{API}/approvals/{did}/withdraw").status_code == 400
    # admin own voucher never needs approval
    assert pay(S, 9000).json().get("voucher_no")


def test_edit_cannot_bypass_approval(S, ACC):
    """Accountant posts a small payment (below limit) then edits it to a large amount: should need approval."""
    small = pay(S, 100, ACC).json()
    assert small.get("voucher_no")
    body = {"voucher_type": "payment", "date": S["d"], "entries": [{"ledger_id": S["exp"]["id"], "debit": 50000}, {"ledger_id": S["L"]["cash"]["id"], "credit": 50000}]}
    r = ACC.put(f"{API}/vouchers/{small['id']}", json=body)
    got = S["s"].get(f"{API}/vouchers/{small['id']}").json()
    S["s"].put(f"{API}/approval-settings", json={"enabled": False})
    assert not (r.status_code == 200 and got["amount"] == 50000), "maker-checker bypass: accountant edited a posted voucher above the approval limit without approval"


# Reverse edge cases
def test_reverse_edges(S):
    s = S["s"]
    sale = s.post(f"{API}/vouchers", json={"voucher_type": "sales", "date": S["d"], "party_ledger_id": S["L"]["cash"]["id"], "account_ledger_id": S["L"]["sales"]["id"],
                                           "gst_type": "none", "items": [{"description": "Svc", "qty": 1, "rate": 100}]}).json()
    assert s.post(f"{API}/vouchers/{sale['id']}/reverse", json={"date": S["d"], "reason": "test"}).status_code == 400
    p = pay(S, 333).json()
    early = S["fy"]["start_date"]
    assert s.post(f"{API}/vouchers/{p['id']}/reverse", json={"date": early, "reason": "test"}).status_code == 400
    assert s.post(f"{API}/vouchers/{p['id']}/reverse", json={"date": S["d"], "reason": "x"}).status_code == 422
    rv = s.post(f"{API}/vouchers/{p['id']}/reverse", json={"date": S["d"], "reason": "Wrong"}).json()
    assert rv["voucher_type"] == "journal" and rv["reverses_no"] == p["voucher_no"]
    # cancel the reversal -> original should become reversible again (reports stale link otherwise)
    s.post(f"{API}/vouchers/{rv['id']}/cancel", json={"reason": "undo reversal"})
    again = s.post(f"{API}/vouchers/{p['id']}/reverse", json={"date": S["d"], "reason": "Second try"})
    S["rev_after_cancel"] = (again.status_code, again.text[:150])
    assert again.status_code == 200, f"original stays marked reversed after its reversal is cancelled: {again.text[:150]}"


# Groups: nested subgroup delete, category with centres
def test_groups_and_centres_deletes(S):
    s = S["s"]
    g = s.post(f"{API}/subgroups", json={"name": f"Parent {U}", "parent_group": "indirect_expense"}).json()
    c = s.post(f"{API}/subgroups", json={"name": f"Child {U}", "parent_group": "indirect_expense", "parent_id": g["id"]}).json()
    lst = s.get(f"{API}/subgroups").json()
    assert any(x["id"] == c["id"] for x in (lst if isinstance(lst, list) else lst.get("subgroups", [])))
    assert s.delete(f"{API}/subgroups/{g['id']}").status_code == 400  # has child
    assert s.delete(f"{API}/subgroups/{c['id']}").status_code == 200
    assert s.delete(f"{API}/subgroups/{g['id']}").status_code == 200
    cat = s.post(f"{API}/cost-categories", json={"name": f"Cat {U}"}).json()
    cc = s.post(f"{API}/cost-centres", json={"name": f"CC {U}", "category_id": cat["id"]}).json()
    assert s.post(f"{API}/cost-centres", json={"name": f"CC {U}", "category_id": cat["id"]}).status_code == 400
    assert s.delete(f"{API}/cost-categories/{cat['id']}").status_code == 400
    assert s.delete(f"{API}/cost-centres/{cc['id']}").status_code == 200
    assert s.delete(f"{API}/cost-categories/{cat['id']}").status_code == 200


# Bill-wise payables with explicit allocation
def test_billwise_payables(S):
    s = S["s"]
    sup = s.post(f"{API}/ledgers", json={"name": f"Supp {U}", "group": "sundry_creditors"}).json()
    b = jv(s, S["d"], [{"ledger_id": S["exp"]["id"], "debit": 4000}, {"ledger_id": sup["id"], "credit": 4000}], "journal").json()
    ob = s.get(f"{API}/bills/open", params={"ledger_id": sup["id"]}).json()["bills"]
    assert ob and ob[0]["pending"] == 4000
    p = jv(s, S["d"], [{"ledger_id": sup["id"], "debit": 1500, "bill_refs": [{"type": "against", "ref_id": b["id"], "amount": 1500}]},
                       {"ledger_id": S["L"]["cash"]["id"], "credit": 1500}])
    assert p.status_code == 200, p.text
    rep = s.get(f"{API}/reports/bill-outstanding", params={"kind": "payable", "to_date": S["fy"]["end_date"]}).json()
    party = [x for x in rep["parties"] if x["ledger_id"] == sup["id"]][0]
    assert party["bills"][0]["pending"] == 2500


# Search & prefs
def test_search_prefs(S):
    s = S["s"]
    r = s.get(f"{API}/search", params={"q": f"Rent X {U}"}).json()
    assert r["ledgers"] and r["ledgers"][0]["id"] == S["exp"]["id"]
    assert s.get(f"{API}/search", params={"q": "333"}).json()["vouchers"]
    assert s.put(f"{API}/prefs/report:pl", json={"hidden_columns": ["x"], "filters": []}).status_code == 200
    assert s.get(f"{API}/prefs/report:pl").json()["hidden_columns"] == ["x"]


# Bank ignore instruction -> no suggested ledger
def test_bank_ignore_has_no_ledger(S):
    sys.path.insert(0, os.path.dirname(__file__))
    from bank_samples_gen import build, OUT
    build()
    s, _ = _signup("cab")
    c = s.post(f"{API}/ca/clients", json={"business_name": f"TEST_28PX BankClient {U}", "state": "Maharashtra", "business_type": "proprietorship"})
    b = f"{API}/ca/clients/{c.json()['id']}"
    data = open(os.path.join(OUT, "sbi_statement.csv"), "rb").read()
    r = s.post(f"{b}/bank/statements", files={"file": ("sbi.csv", data)}, data={"bank_key": "sbi", "instructions": "Ignore SMS CHARGES"})
    if r.status_code != 200:
        pytest.skip(f"bank upload not available: {r.status_code} {r.text[:100]}")
    tx = {t["description"]: t for t in s.get(f"{b}/bank/statements/{r.json()['id']}").json()["txns"]}
    sms = tx["SMS CHARGES QTR"]
    assert sms["status"] == "rejected" and sms["suggestion"]["ledger_id"] is None and not sms["suggestion"].get("new_ledger")
    s.delete(f"{b}/bank/statements/{r.json()['id']}")


# CA P&L file name
def test_ca_pl_filename():
    s, _ = _signup("ca")
    c = s.post(f"{API}/ca/clients", json={"business_name": f"TEST_28PX Client {U}", "state": "Maharashtra", "business_type": "proprietorship"})
    if c.status_code != 200:
        pytest.skip(c.text[:100])
    r = s.get(f"{API}/ca/clients/{c.json()['id']}/reports/pl/file", params={"fmt": "pdf"})
    assert r.status_code == 200, r.text[:200]
    cd = r.headers.get("content-disposition", "")
    assert "Profit_and_Loss" in cd and "&" not in cd, cd


# Year end: close, reopen, close again (unique voucher no / duplicate closing), next FY created once
def test_year_close_reopen_reclose(S):
    s, fy = S["s"], S["fy"]
    cap = s.post(f"{API}/ledgers", json={"name": f"Cap {U}", "group": "capital"}).json()
    for d in s.get(f"{API}/approvals").json():  # pending approvals block closing
        s.post(f"{API}/approvals/{d['id']}/reject", json={"reason": "clear before closing"})
    pv = s.get(f"{API}/year-end/{fy['id']}/preview").json()
    net = pv["net_profit"]
    assert s.post(f"{API}/year-end/{fy['id']}/close", json={"transfer_ledger_id": cap["id"]}).status_code == 200
    # accountant / locked year cannot post
    assert pay(S, 5).status_code == 400
    assert s.post(f"{API}/year-end/{fy['id']}/reopen", json={"reason": "ab"}).status_code == 400
    assert s.post(f"{API}/year-end/{fy['id']}/reopen", json={"reason": "Audit fix"}).status_code == 200
    assert s.get(f"{API}/year-end/{fy['id']}/preview").json()["net_profit"] == net
    r2 = s.post(f"{API}/year-end/{fy['id']}/close", json={"transfer_ledger_id": cap["id"]})
    assert r2.status_code == 200, r2.text
    closings = [v for v in s.get(f"{API}/vouchers", params={"status": ""}).json() if v.get("closing")]
    act = [v for v in closings if v["status"] == "active"]
    assert len(act) == 1
    fys = s.get(f"{API}/financial-years").json()
    assert len([f for f in fys if f["start_date"] > fy["end_date"]]) == 1
    # next year's P&L excludes last year's income/expense, capital carries the profit
    nxt = [f for f in fys if f["start_date"] > fy["end_date"]][0]
    pl = s.get(f"{API}/reports/profit-loss", params={"from_date": nxt["start_date"], "to_date": nxt["end_date"]}).json()
    assert abs(pl["net_profit"]) < 0.01
    bs = s.get(f"{API}/reports/balance-sheet", params={"to_date": nxt["end_date"]}).json()
    assert bs["balanced"]
    s.post(f"{API}/year-end/{fy['id']}/reopen", json={"reason": "cleanup"})
