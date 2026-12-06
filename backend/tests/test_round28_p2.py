"""Round 28 Phase 2: subgroups, cost centres, bill-wise allocation, voucher approval, reversing entries, year-end closing, search, prefs."""
import os
import uuid

import pytest
import requests

API = os.environ["REACT_APP_BACKEND_URL"].rstrip("/") + "/api"
U = uuid.uuid4().hex[:6]


def _signup(tag):
    em = f"t28p2{tag}{U}@test.in"
    r = requests.post(f"{API}/auth/signup", json={"business_name": f"TEST_28P2 {tag}", "name": "Owner", "email": em, "password": "Test@1234",
                                                  "state": "27-Maharashtra", "industry_type": "services"}).json()
    s = requests.Session()
    s.headers.update({"Authorization": f"Bearer {r['token']}"})
    return s


@pytest.fixture(scope="module")
def S():
    s = _signup("a")
    L = {l["system_key"] or l["name"]: l for l in s.get(f"{API}/ledgers").json()}
    fy = [f for f in s.get(f"{API}/financial-years").json() if f.get("is_active")][0]
    return {"s": s, "L": L, "fy": fy, "d": fy["start_date"][:8] + "10"}


def led(S, name, group, **kw):
    r = S["s"].post(f"{API}/ledgers", json={"name": f"{name} {U}", "group": group, **kw})
    assert r.status_code == 200, r.text
    return r.json()


def jv(S, entries, vtype="journal", date=None, **kw):
    return S["s"].post(f"{API}/vouchers", json={"voucher_type": vtype, "date": date or S["d"], "entries": entries, **kw})


def test_subgroups_and_reports(S):
    s = S["s"]
    g = s.post(f"{API}/subgroups", json={"name": f"Office Exp {U}", "parent_group": "indirect_expense"}).json()
    child = s.post(f"{API}/subgroups", json={"name": f"Rent {U}", "parent_group": "indirect_expense", "parent_id": g["id"]}).json()
    assert s.post(f"{API}/subgroups", json={"name": "X", "parent_group": "sales", "parent_id": g["id"]}).status_code == 400
    assert s.post(f"{API}/subgroups", json={"name": f"Office Exp {U}", "parent_group": "indirect_expense"}).status_code == 400
    assert s.put(f"{API}/subgroups/{g['id']}", json={"name": "loop", "parent_group": "indirect_expense", "parent_id": child["id"]}).status_code == 400
    assert s.post(f"{API}/ledgers", json={"name": f"Bad {U}", "group": "sales", "subgroup_id": child["id"]}).status_code == 400
    rent = led(S, "Rent", "indirect_expense", subgroup_id=child["id"])
    assert jv(S, [{"ledger_id": rent["id"], "debit": 1000}, {"ledger_id": S["L"]["cash"]["id"], "credit": 1000}], "payment").status_code == 200
    tb = s.get(f"{API}/reports/trial-balance").json()
    assert any(r["ledger_id"] == rent["id"] and "Rent" in r["group"] and "›" in r["group"] for r in tb["rows"])
    gs = s.get(f"{API}/reports/group-summary").json()["rows"]
    assert any(r.get("subgroup_id") == g["id"] and r["debit"] == 1000 for r in gs)
    # ledger update without subgroup_id keeps it
    body = {k: rent[k] for k in ("name", "group")}
    assert s.put(f"{API}/ledgers/{rent['id']}", json=body).json()["subgroup_id"] == child["id"]
    assert s.delete(f"{API}/subgroups/{child['id']}").status_code == 400
    S["rent"] = rent


def test_cost_centres(S):
    s = S["s"]
    cat = s.post(f"{API}/cost-categories", json={"name": f"Branches {U}"}).json()
    a = s.post(f"{API}/cost-centres", json={"name": f"Pune {U}", "category_id": cat["id"]}).json()
    b = s.post(f"{API}/cost-centres", json={"name": f"Mumbai {U}", "category_id": cat["id"]}).json()
    rent = S["rent"]
    r = jv(S, [{"ledger_id": rent["id"], "debit": 600, "cost_centre_id": a["id"]}, {"ledger_id": rent["id"], "debit": 400, "cost_centre_id": b["id"]},
               {"ledger_id": S["L"]["cash"]["id"], "credit": 1000}], "payment")
    assert r.status_code == 200, r.text
    assert jv(S, [{"ledger_id": rent["id"], "debit": 1}, {"ledger_id": S["L"]["cash"]["id"], "credit": 1, "cost_centre_id": a["id"]}], "payment").status_code == 400
    sales = s.post(f"{API}/vouchers", json={"voucher_type": "sales", "date": S["d"], "party_ledger_id": S["L"]["cash"]["id"], "account_ledger_id": S["L"]["sales"]["id"],
                                             "gst_type": "none", "cost_centre_id": a["id"], "items": [{"description": "Svc", "qty": 1, "rate": 5000}]})
    assert sales.status_code == 200, sales.text
    rep = {x["cost_centre"]: x for x in s.get(f"{API}/reports/cost-centres", params={"from_date": S["fy"]["start_date"], "to_date": S["fy"]["end_date"]}).json()["rows"]}
    assert rep[f"Pune {U}"]["expense"] == 600 and rep[f"Pune {U}"]["income"] == 5000 and rep[f"Mumbai {U}"]["net"] == -400
    assert rep["Not allocated"]["expense"] == 1000
    assert s.delete(f"{API}/cost-centres/{a['id']}").status_code == 400


def test_billwise(S):
    s = S["s"]
    c = led(S, "Cust", "sundry_debtors", opening_balance=0)
    bills = []
    for amt, day in ((1000, "05"), (2000, "06")):
        r = jv(S, [{"ledger_id": c["id"], "debit": amt}, {"ledger_id": S["L"]["sales"]["id"], "credit": amt}], date=S["fy"]["start_date"][:8] + day)
        bills.append(r.json())
    ob = s.get(f"{API}/bills/open", params={"ledger_id": c["id"]}).json()
    assert [b["pending"] for b in ob["bills"]] == [1000, 2000]
    # receipt of 1500: 1500 against the 2nd bill explicitly
    rc = jv(S, [{"ledger_id": S["L"]["cash"]["id"], "debit": 1500},
                {"ledger_id": c["id"], "credit": 1500, "bill_refs": [{"type": "against", "ref_id": bills[1]["id"], "amount": 1500}]}], "receipt")
    assert rc.status_code == 200, rc.text
    ob = s.get(f"{API}/bills/open", params={"ledger_id": c["id"]}).json()
    assert {b["voucher_no"]: b["pending"] for b in ob["bills"]} == {bills[0]["voucher_no"]: 1000, bills[1]["voucher_no"]: 500}
    # over-allocation refused
    over = jv(S, [{"ledger_id": S["L"]["cash"]["id"], "debit": 900},
                  {"ledger_id": c["id"], "credit": 900, "bill_refs": [{"type": "against", "ref_id": bills[1]["id"], "amount": 900}]}], "receipt")
    assert over.status_code == 400 and "pending" in over.json()["detail"]
    # unallocated receipt -> FIFO oldest
    assert jv(S, [{"ledger_id": S["L"]["cash"]["id"], "debit": 700}, {"ledger_id": c["id"], "credit": 700}], "receipt").status_code == 200
    rep = s.get(f"{API}/reports/bill-outstanding", params={"kind": "receivable", "to_date": S["fy"]["end_date"]}).json()
    p = [x for x in rep["parties"] if x["ledger_id"] == c["id"]][0]
    assert {b["voucher_no"]: b["pending"] for b in p["bills"]} == {bills[0]["voucher_no"]: 300, bills[1]["voucher_no"]: 500}
    # edit the explicit receipt keeps its own allocation valid (excluded from its own check)
    body = {"voucher_type": "receipt", "date": S["d"], "entries": [{"ledger_id": S["L"]["cash"]["id"], "debit": 1500},
            {"ledger_id": c["id"], "credit": 1500, "bill_refs": [{"type": "against", "ref_id": bills[1]["id"], "amount": 1500}]}]}
    assert s.put(f"{API}/vouchers/{rc.json()['id']}", json=body).status_code == 200


def test_reverse(S):
    s = S["s"]
    r = jv(S, [{"ledger_id": S["rent"]["id"], "debit": 250}, {"ledger_id": S["L"]["cash"]["id"], "credit": 250}], "payment").json()
    rv = s.post(f"{API}/vouchers/{r['id']}/reverse", json={"date": S["d"], "reason": "Wrong entry"})
    assert rv.status_code == 200, rv.text
    e = {x["ledger_id"]: x for x in rv.json()["entries"]}
    assert e[S["rent"]["id"]]["credit"] == 250 and e[S["L"]["cash"]["id"]]["debit"] == 250 and rv.json()["reverses"] == r["id"]
    assert s.post(f"{API}/vouchers/{r['id']}/reverse", json={"date": S["d"], "reason": "again"}).status_code == 400
    assert s.get(f"{API}/vouchers/{r['id']}").json()["reversed_by_no"] == rv.json()["voucher_no"]


def test_approval_flow(S):
    s = S["s"]
    em = f"t28p2acc{U}@test.in"
    assert s.post(f"{API}/users", json={"name": "Acc", "email": em, "password": "Test@1234", "role": "accountant"}).status_code in (200, 201)
    acc = requests.Session()
    acc.headers.update({"Authorization": f"Bearer {requests.post(f'{API}/auth/login', json={'email': em, 'password': 'Test@1234'}).json()['token']}"})
    assert acc.put(f"{API}/approval-settings", json={"enabled": True}).status_code == 403
    assert s.put(f"{API}/approval-settings", json={"enabled": True, "types": ["payment", "journal"], "min_amount": 500}).status_code == 200
    small = acc.post(f"{API}/vouchers", json={"voucher_type": "payment", "date": S["d"], "entries": [{"ledger_id": S["rent"]["id"], "debit": 100}, {"ledger_id": S["L"]["cash"]["id"], "credit": 100}]})
    assert small.json().get("voucher_no"), small.text
    before = len(s.get(f"{API}/vouchers").json())
    big = acc.post(f"{API}/vouchers", json={"voucher_type": "payment", "date": S["d"], "entries": [{"ledger_id": S["rent"]["id"], "debit": 900}, {"ledger_id": S["L"]["cash"]["id"], "credit": 900}]}).json()
    assert big["pending_approval"] and len(s.get(f"{API}/vouchers").json()) == before
    bad = acc.post(f"{API}/vouchers", json={"voucher_type": "payment", "date": S["d"], "entries": [{"ledger_id": S["rent"]["id"], "debit": 900}, {"ledger_id": S["L"]["cash"]["id"], "credit": 800}]})
    assert bad.status_code == 400
    did = big["draft"]["id"]
    assert acc.post(f"{API}/approvals/{did}/approve").status_code == 403
    ok = s.post(f"{API}/approvals/{did}/approve")
    assert ok.status_code == 200 and ok.json()["maker"] == "Acc"
    assert s.post(f"{API}/approvals/{did}/approve").status_code == 400
    d2 = acc.post(f"{API}/vouchers", json={"voucher_type": "journal", "date": S["d"], "entries": [{"ledger_id": S["rent"]["id"], "debit": 800}, {"ledger_id": S["L"]["cash"]["id"], "credit": 800}]}).json()
    assert s.post(f"{API}/approvals/{d2['draft']['id']}/reject", json={"reason": "no"}).status_code == 400
    assert s.post(f"{API}/approvals/{d2['draft']['id']}/reject", json={"reason": "Not needed"}).status_code == 200
    assert [x["status"] for x in acc.get(f"{API}/approvals", params={"status": ""}).json()][:2] == ["rejected", "approved"]
    s.put(f"{API}/approval-settings", json={"enabled": False})


def test_search_and_prefs(S):
    s = S["s"]
    r = s.get(f"{API}/search", params={"q": f"Rent {U}"}).json()
    assert r["ledgers"] and r["vouchers"]
    assert s.get(f"{API}/search", params={"q": "250"}).json()["vouchers"]
    assert s.put(f"{API}/prefs/report:trial-balance", json={"hidden_columns": ["group"], "filters": [{"name": "Q1", "params": {"to": "2026-06-30"}}]}).status_code == 200
    assert s.get(f"{API}/prefs/report:trial-balance").json()["hidden_columns"] == ["group"]
    assert s.put(f"{API}/prefs/BAD KEY!", json={}).status_code in (400, 404)


def test_year_end_close_and_reopen(S):
    s, fy = S["s"], S["fy"]
    cap = led(S, "Owner Capital", "capital")
    pv = s.get(f"{API}/year-end/{fy['id']}/preview").json()
    assert pv["can_close"] and pv["lines"]
    pl_before = s.get(f"{API}/reports/profit-loss", params={"from_date": fy["start_date"], "to_date": fy["end_date"]}).json()["net_profit"]
    bs_before = s.get(f"{API}/reports/balance-sheet", params={"to_date": fy["end_date"]}).json()
    assert pv["net_profit"] == pl_before
    assert s.post(f"{API}/year-end/{fy['id']}/close", json={"transfer_ledger_id": S["L"]["cash"]["id"]}).status_code == 400
    r = s.post(f"{API}/year-end/{fy['id']}/close", json={"transfer_ledger_id": cap["id"]})
    assert r.status_code == 200, r.text
    # P&L of the closed year unchanged; balance sheet still balances with profit now inside capital
    assert s.get(f"{API}/reports/profit-loss", params={"from_date": fy["start_date"], "to_date": fy["end_date"]}).json()["net_profit"] == pl_before
    bs = s.get(f"{API}/reports/balance-sheet", params={"to_date": fy["end_date"]}).json()
    assert bs["balanced"] and abs(bs["profit_loss"]) < 0.01 and bs["total_assets"] == bs_before["total_assets"]
    assert s.get(f"{API}/reports/trial-balance", params={"to_date": fy["end_date"]}).json()["balanced"]
    assert jv(S, [{"ledger_id": S["rent"]["id"], "debit": 1}, {"ledger_id": S["L"]["cash"]["id"], "credit": 1}], "payment").status_code == 400
    assert s.post(f"{API}/year-end/{fy['id']}/close", json={"transfer_ledger_id": cap["id"]}).status_code == 400
    cv = [v for v in s.get(f"{API}/vouchers").json() if v.get("closing")][0]
    assert s.post(f"{API}/vouchers/{cv['id']}/cancel", json={"reason": "x"}).status_code == 400
    assert any(f["start_date"] > fy["end_date"] for f in s.get(f"{API}/financial-years").json())
    assert s.post(f"{API}/year-end/{fy['id']}/reopen", json={"reason": "Audit adjustment"}).status_code == 200
    bs2 = s.get(f"{API}/reports/balance-sheet", params={"to_date": fy["end_date"]}).json()
    assert bs2["profit_loss"] == bs_before["profit_loss"] and bs2["balanced"]
