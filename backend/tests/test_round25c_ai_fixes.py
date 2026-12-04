"""Round 25 fixes: expense/asset bills post as journals, group checks before Ready, no orphan ledgers, third-party documents ask the CA."""
import os
import sys
import uuid

import pytest
import requests
from pymongo import MongoClient

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
API = (os.environ.get("REACT_APP_BACKEND_URL") or open("/app/frontend/.env").read().split("REACT_APP_BACKEND_URL=")[1].split()[0]).rstrip("/") + "/api"
_env = dict(l.strip().split("=", 1) for l in open("/app/backend/.env") if "=" in l)
DB = MongoClient(_env["MONGO_URL"].strip('"'))[_env["DB_NAME"].strip('"')]


@pytest.fixture(scope="module")
def c():
    em = f"r25c{uuid.uuid4().hex[:8]}@test.in"
    r = requests.post(f"{API}/auth/signup", json={"business_name": "TEST_R25C CA", "name": "CA C", "email": em, "password": "Test@1234", "state": "27-Maharashtra", "industry_type": "services"}).json()
    H, home = {"Authorization": f"Bearer {r['token']}"}, r["user"]["business_id"]
    bid = requests.post(f"{API}/ca/clients", headers=H, json={"business_name": "TEST_R25C Client", "business_type": "proprietorship", "state": "27-Maharashtra"}).json()["id"]
    yield {"H": H, "bid": bid}
    for col in DB.list_collection_names():
        DB[col].delete_many({"business_id": {"$in": [home, bid]}})
    DB.businesses.delete_many({"id": {"$in": [home, bid]}})
    DB.users.delete_many({"email": em})


def U(c, p):
    return f"{API}/ca/clients/{c['bid']}/ai/{p}"


def draft(c):
    eid = str(uuid.uuid4())
    DB.ai_entries.insert_one({"id": eid, "business_id": c["bid"], "doc_id": None, "source": {}, "plan": {"voucher_type": "journal", "date": "2026-06-01", "amount": 0, "lines": []},
                              "issues": [], "status": "review", "confirmed": False, "history": []})
    return eid


def edit(c, eid, **kw):
    body = {"voucher_type": "purchase", "date": "2026-06-10", "taxable": 1000, "gst_rate": 18, "gst_type": "intra", "narration": "Office chairs", "reference_no": f"B-{eid[:6]}",
            "party": {"name": f"TEST Furniture Mart {eid[:4]}", "group": "sundry_creditors"}, "account": {"name": f"TEST Furniture {eid[:4]}", "group": "fixed_assets"}, "confirmed": True, **kw}
    return requests.put(U(c, f"entries/{eid}"), headers=c["H"], json=body)


def test_asset_bill_posts_as_journal_with_gst(c):
    eid = draft(c)
    r = edit(c, eid)
    assert r.status_code == 200 and r.json()["status"] == "ready", r.text
    a = requests.post(U(c, f"entries/{eid}/approve"), headers=c["H"])
    assert a.status_code == 200, a.text
    v = DB.vouchers.find_one({"business_id": c["bid"], "ai_entry_id": eid})
    assert v["voucher_type"] == "journal" and v["amount"] == 1180
    names = {e["ledger_name"]: (e["debit"], e["credit"]) for e in v["entries"]}
    assert names[f"TEST Furniture {eid[:4]}"] == (1000, 0) and names["CGST"] == (90, 0) and names["SGST"] == (90, 0) and names[f"TEST Furniture Mart {eid[:4]}"] == (0, 1180)
    e = DB.ai_entries.find_one({"id": eid})
    assert e["plan"]["party"].get("ledger_id") and not e["plan"]["party"].get("new")


def test_cash_expense_bill_is_payment(c):
    eid = draft(c)
    cash = DB.ledgers.find_one({"business_id": c["bid"], "group": "cash"})
    r = edit(c, eid, taxable=500, gst_rate=0, gst_type="none", party={"ledger_id": cash["id"]}, account={"name": f"TEST Tea {eid[:4]}", "group": "indirect_expense"})
    assert r.json()["status"] == "ready", r.text
    assert requests.post(U(c, f"entries/{eid}/approve"), headers=c["H"]).status_code == 200
    v = DB.vouchers.find_one({"business_id": c["bid"], "ai_entry_id": eid})
    assert v["voucher_type"] == "payment" and v["amount"] == 500


def test_wrong_group_blocked_before_ready(c):
    eid = draft(c)
    r = edit(c, eid, account={"name": f"TEST Wrong {eid[:4]}", "group": "sundry_debtors"})
    assert r.json()["status"] == "review" and any("needs a" in i["msg"] for i in r.json()["issues"]), r.json()["issues"]
    assert requests.post(U(c, f"entries/{eid}/approve"), headers=c["H"]).status_code == 400


def test_failed_post_leaves_no_ledger(c):
    eid = draft(c)
    assert edit(c, eid, date="2026-06-11").json()["status"] == "ready"
    DB.ai_entries.update_one({"id": eid}, {"$set": {"plan.date": "2031-01-01"}})  # no FY -> create_voucher fails after ledgers resolved
    before = DB.ledgers.count_documents({"business_id": c["bid"]})
    r = requests.post(U(c, f"entries/{eid}/approve"), headers=c["H"])
    assert r.status_code == 400, r.text
    assert DB.ledgers.count_documents({"business_id": c["bid"]}) == before
    assert DB.ai_entries.find_one({"id": eid})["status"] == "ready"


def test_duplicate_needs_same_party_or_reference(c):
    a, b = draft(c), draft(c)
    assert edit(c, a, reference_no="SAME-1", taxable=700, gst_type="none", gst_rate=0).json()["status"] == "ready"
    assert requests.post(U(c, f"entries/{a}/approve"), headers=c["H"]).status_code == 200
    other = edit(c, b, reference_no="OTHER-9", taxable=700, gst_type="none", gst_rate=0, date="2026-06-10")
    assert not any("duplicate" in i["msg"].lower() for i in other.json()["issues"]), other.json()["issues"]
    same = edit(c, b, reference_no="SAME-1", taxable=700, gst_type="none", gst_rate=0)
    assert any("duplicate" in i["msg"].lower() for i in same.json()["issues"])


def test_third_party_document_asks():
    from ai_acct import _party_check
    owner = {"name": "Gupta Traders", "gstin": ""}
    t = _party_check({"seller": "Sharma Electricals", "buyer": "Gupta Kirana", "type": "sales"}, owner)
    assert t.get("third_party") and "Neither" in t["question"]
    assert not _party_check({"seller": "Sharma Electricals", "buyer": "Gupta Traders Pvt Ltd"}, owner).get("third_party")
    assert not _party_check({"seller": "X", "seller_gstin": "27AAAAA1111A1Z5", "buyer": "Y", "buyer_gstin": "27BBBBB2222B1Z5"}, {"name": "Z", "gstin": "27BBBBB2222B1Z5"}).get("third_party")


def test_instruction_credit_limits():
    S = {"Authorization": "Bearer " + requests.post(f"{API}/auth/login", json={"email": "admin@easybooks.in", "password": "Admin@123"}).json()["token"]}
    d = requests.get(f"{API}/super/ai", headers=S).json()["settings"]
    body = {"credits_per_page": d["credits_per_page"], "instruction_credits": 9, "packs": [{k: p[k] for k in ("key", "credits", "price")} for p in d["packs"]]}
    assert requests.put(f"{API}/super/ai/settings", headers=S, json=body).status_code == 422
