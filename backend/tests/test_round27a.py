"""Round 27 Phase A: party block/unblock, TDS warning on payments, bulk GSTIN."""
import os
import uuid
from datetime import date

import pytest
import requests
from pymongo import MongoClient

API = (os.environ.get("REACT_APP_BACKEND_URL") or open("/app/frontend/.env").read().split("REACT_APP_BACKEND_URL=")[1].split()[0]).rstrip("/") + "/api"
_env = dict(l.strip().split("=", 1) for l in open("/app/backend/.env") if "=" in l)
DB = MongoClient(_env["MONGO_URL"].strip('"'))[_env["DB_NAME"].strip('"')]
TODAY = date.today().isoformat()


@pytest.fixture(scope="module")
def c():
    em = f"r27a{uuid.uuid4().hex[:6]}@test.in"
    r = requests.post(f"{API}/auth/signup", json={"business_name": "TEST_R27A", "name": "Owner", "email": em, "password": "Test@1234", "state": "27-Maharashtra", "industry_type": "services"}).json()
    H, bid = {"Authorization": f"Bearer {r['token']}"}, r["user"]["business_id"]
    vem = f"r27v{uuid.uuid4().hex[:6]}@test.in"
    assert requests.post(f"{API}/users", headers=H, json={"name": "Acc", "email": vem, "password": "Test@1234", "role": "accountant"}).status_code in (200, 201)
    A = {"Authorization": "Bearer " + requests.post(f"{API}/auth/login", json={"email": vem, "password": "Test@1234"}).json()["token"]}
    L = {l["group"]: l["id"] for l in requests.get(f"{API}/ledgers", headers=H).json()}
    yield {"H": H, "A": A, "bid": bid, "L": L}
    for col in DB.list_collection_names():
        DB[col].delete_many({"business_id": bid})
    DB.businesses.delete_one({"id": bid})
    DB.users.delete_many({"email": {"$in": [em, vem]}})


def led(c, name, group="sundry_creditors", **kw):
    r = requests.post(f"{API}/ledgers", headers=c["H"], json={"name": name, "group": group, **kw})
    assert r.status_code == 200, r.text
    return r.json()["id"]


def pay(c, lid, amount, H=None, **kw):
    return requests.post(f"{API}/vouchers", headers=H or c["H"], json={"voucher_type": "payment", "date": TODAY, "entries": [
        {"ledger_id": lid, "debit": amount}, {"ledger_id": c["L"]["bank"], "credit": amount}], **kw})


def test_block_unblock(c):
    p = led(c, "TEST Defaulter")
    assert pay(c, p, 100).status_code == 200
    assert requests.post(f"{API}/ledgers/{p}/block", headers=c["A"], json={"reason": "Payment default"}).status_code == 200
    r = pay(c, p, 100)
    assert r.status_code == 400 and "Blocked party" in r.json()["detail"] and "Payment default" in r.json()["detail"]
    assert next(l for l in requests.get(f"{API}/ledgers", headers=c["H"]).json() if l["id"] == p)["blocked"]
    assert requests.post(f"{API}/ledgers/{p}/unblock", headers=c["A"], json={"reason": "settled"}).status_code == 403
    assert requests.post(f"{API}/ledgers/{p}/unblock", headers=c["H"], json={"reason": "Dues settled"}).status_code == 200
    assert pay(c, p, 100).status_code == 200
    h = requests.get(f"{API}/ledgers/{p}/block-history", headers=c["H"]).json()
    assert [x["action"] for x in h] == ["unblock", "block"] and h[1]["by"] == "Acc"
    assert requests.post(f"{API}/ledgers/{c['L']['bank']}/block", headers=c["H"], json={"reason": "nope nope"}).status_code == 400


def test_tds_194c_and_decisions(c):
    p = led(c, "TEST Contractor", tds_section="194C", deductee_type="individual", pan="ABCPE1234F")
    chk = lambda a: requests.post(f"{API}/tds/check", headers=c["H"], json={"date": TODAY, "entries": [{"ledger_id": p, "debit": a}, {"ledger_id": c["L"]["bank"], "credit": a}]}).json()
    assert chk(20000)["applicable"] is False
    x = chk(40000)
    assert x["applicable"] and x["section"] == "194C" and x["rate"] == 1 and x["tds"] == 400 and x["net"] == 39600
    tl = x["tds_ledger_id"]
    v = requests.post(f"{API}/vouchers", headers=c["H"], json={"voucher_type": "payment", "date": TODAY, "entries": [
        {"ledger_id": p, "debit": 40000}, {"ledger_id": c["L"]["bank"], "credit": 39600}, {"ledger_id": tl, "credit": 400}],
        "tds": {"action": "deduct", "section": "194C", "rate": 1, "tds": 400}})
    assert v.status_code == 200 and v.json()["tds"]["action"] == "deduct"
    assert chk(5000)["applicable"]  # already deducted this year
    s = requests.post(f"{API}/vouchers", headers=c["A"], json={"voucher_type": "payment", "date": TODAY, "entries": [{"ledger_id": p, "debit": 5000}, {"ledger_id": c["L"]["bank"], "credit": 5000}],
                                                             "tds": {"action": "skip", "section": "194C", "rate": 1, "tds": 50, "reason": ""}})
    assert s.status_code == 400
    s = requests.post(f"{API}/vouchers", headers=c["A"], json={"voucher_type": "payment", "date": TODAY, "entries": [{"ledger_id": p, "debit": 5000}, {"ledger_id": c["L"]["bank"], "credit": 5000}],
                                                             "tds": {"action": "skip", "section": "194C", "rate": 1, "tds": 50, "reason": "Lower deduction certificate"}})
    assert s.status_code == 200
    d = requests.get(f"{API}/tds/decisions", headers=c["H"]).json()
    pend = [x for x in d if x["status"] == "pending_approval"]
    assert len(pend) == 1 and pend[0]["reason"] == "Lower deduction certificate"
    assert requests.post(f"{API}/tds/decisions/{pend[0]['id']}/approve", headers=c["A"]).status_code == 403
    assert requests.post(f"{API}/tds/decisions/{pend[0]['id']}/approve", headers=c["H"]).status_code == 200


def test_tds_no_pan_and_config(c):
    p = led(c, "TEST Consultant", group="sundry_creditors", tds_section="194J(b)", deductee_type="others")
    x = requests.post(f"{API}/tds/check", headers=c["H"], json={"date": TODAY, "entries": [{"ledger_id": p, "debit": 60000}]}).json()
    assert x["applicable"] and x["pan_missing"] and x["rate"] == 20 and x["tds"] == 12000
    cfg = requests.get(f"{API}/tds/config", headers=c["H"]).json()
    secs = [{**s, "annual_limit": 100000} if s["code"] == "194J(b)" else s for s in cfg["sections"]]
    assert requests.put(f"{API}/tds/config", headers=c["A"], json={"sections": secs, "no_pan_rate": 20}).status_code == 403
    assert requests.put(f"{API}/tds/config", headers=c["H"], json={"sections": secs, "no_pan_rate": 20}).status_code == 200
    assert requests.post(f"{API}/tds/check", headers=c["H"], json={"date": TODAY, "entries": [{"ledger_id": p, "debit": 60000}]}).json()["applicable"] is False
    assert requests.delete(f"{API}/tds/config", headers=c["H"]).json()["custom"] is False
    assert requests.post(f"{API}/ledgers", headers=c["H"], json={"name": "TEST BadPan", "group": "sundry_creditors", "pan": "12345"}).status_code == 400


def test_bulk_gstin(c):
    text = "27AAPFU0939F1ZV, 29AAACB2894G1ZJ\n27AAPFU0939F1ZV\n27AAPFU0939F1ZX  hello"
    p = requests.post(f"{API}/gstin/bulk-preview", headers=c["H"], json={"text": text}).json()
    st = [(r["gstin"], r["valid"], r["status"]) for r in p["rows"]]
    assert st[0] == ("27AAPFU0939F1ZV", True, "new") and st[1][1] and st[2][2] == "repeat" and st[3][1] is False
    s = requests.post(f"{API}/gstin/bulk-save", headers=c["H"], json={"rows": [{"gstin": "27AAPFU0939F1ZV", "name": "TEST Bulk One", "kind": "both"},
                                                                              {"gstin": "29AAACB2894G1ZJ", "name": "TEST Bulk Two", "kind": "vendor"}]}).json()
    assert s["saved"] == 2
    ls = [l for l in requests.get(f"{API}/ledgers", headers=c["H"]).json() if l.get("gstin") in ("27AAPFU0939F1ZV", "29AAACB2894G1ZJ")]
    assert sorted((l["name"], l["group"]) for l in ls) == [("TEST Bulk One", "sundry_debtors"), ("TEST Bulk One (Supplier)", "sundry_creditors"), ("TEST Bulk Two", "sundry_creditors")]
    again = requests.post(f"{API}/gstin/bulk-save", headers=c["H"], json={"rows": [{"gstin": "29AAACB2894G1ZJ", "name": "TEST Bulk Two", "kind": "vendor"}]}).json()
    assert again["skipped"] == 1
    p2 = requests.post(f"{API}/gstin/bulk-preview", headers=c["H"], json={"text": "29AAACB2894G1ZJ"}).json()["rows"][0]
    assert p2["status"] == "exists" and p2["name"] == "TEST Bulk Two"


def test_deduct_needs_tds_line_and_edit_sync(c):
    p = led(c, "TEST Builder", tds_section="194C", deductee_type="firm", pan="ABCFB1234F")
    bad = requests.post(f"{API}/vouchers", headers=c["H"], json={"voucher_type": "payment", "date": TODAY, "entries": [{"ledger_id": p, "debit": 50000}, {"ledger_id": c["L"]["bank"], "credit": 50000}],
                                                               "tds": {"action": "deduct", "section": "194C", "rate": 2, "tds": 1000}})
    assert bad.status_code == 400 and "must be credited" in bad.json()["detail"]
    tl = requests.post(f"{API}/tds/check", headers=c["H"], json={"date": TODAY, "entries": [{"ledger_id": p, "debit": 50000}]}).json()["tds_ledger_id"]
    ok = requests.post(f"{API}/vouchers", headers=c["H"], json={"voucher_type": "payment", "date": TODAY, "entries": [{"ledger_id": p, "debit": 50000}, {"ledger_id": c["L"]["bank"], "credit": 49000},
                                                              {"ledger_id": tl, "credit": 1000}], "tds": {"action": "deduct", "section": "194C", "rate": 2, "tds": 1000}}).json()
    up = requests.put(f"{API}/vouchers/{ok['id']}", headers=c["H"], json={"voucher_type": "payment", "date": TODAY, "entries": [{"ledger_id": p, "debit": 60000}, {"ledger_id": c["L"]["bank"], "credit": 58800},
                                                                        {"ledger_id": tl, "credit": 1200}], "tds": {"action": "deduct", "section": "194C", "rate": 2, "tds": 1200}})
    assert up.status_code == 200 and up.json()["tds"]["tds"] == 1200
    d = DB.tds_decisions.find_one({"voucher_id": ok["id"]})
    assert d["tds"] == 1200 and d["amount"] == 60000
    up = requests.put(f"{API}/vouchers/{ok['id']}", headers=c["H"], json={"voucher_type": "payment", "date": TODAY, "entries": [{"ledger_id": p, "debit": 100}, {"ledger_id": c["L"]["bank"], "credit": 100}]})
    assert up.status_code == 200 and up.json().get("tds") is None and not DB.tds_decisions.find_one({"voucher_id": ok["id"]})


def test_rent_monthly_rule(c):
    p = led(c, "TEST Landlord", tds_section="194I(b)", deductee_type="individual", pan="ABCPL1234F")
    tl = requests.post(f"{API}/tds/check", headers=c["H"], json={"date": "2026-05-05", "entries": [{"ledger_id": p, "debit": 60000}]}).json()
    assert tl["applicable"] and tl["tds"] == 6000
    requests.post(f"{API}/vouchers", headers=c["H"], json={"voucher_type": "payment", "date": "2026-05-05", "entries": [{"ledger_id": p, "debit": 60000}, {"ledger_id": c["L"]["bank"], "credit": 54000},
                                                         {"ledger_id": tl["tds_ledger_id"], "credit": 6000}], "tds": {"action": "deduct", "section": "194I(b)", "rate": 10, "tds": 6000}})
    later = requests.post(f"{API}/tds/check", headers=c["H"], json={"date": "2026-06-05", "entries": [{"ledger_id": p, "debit": 40000}]}).json()
    assert later["applicable"] is False
