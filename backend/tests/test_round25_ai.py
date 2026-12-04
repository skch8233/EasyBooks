"""Round 25: AI Accounting Assistant (credits, upload/read, review, post, reverse, instructions, ledgers, final approval)."""
import os
import time
import uuid

import pytest
import requests
from pymongo import MongoClient

API = (os.environ.get("REACT_APP_BACKEND_URL") or open("/app/frontend/.env").read().split("REACT_APP_BACKEND_URL=")[1].split()[0]).rstrip("/") + "/api"
_env = dict(l.strip().split("=", 1) for l in open("/app/backend/.env") if "=" in l)
DB = MongoClient(_env["MONGO_URL"].strip('"'))[_env["DB_NAME"].strip('"')]
PDF = os.path.join(os.path.dirname(__file__), "r25_inv.pdf")


def _login(e, p):
    r = requests.post(f"{API}/auth/login", json={"email": e, "password": p})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


@pytest.fixture(scope="module")
def ctx():
    em = f"r25t{uuid.uuid4().hex[:8]}@test.in"
    r = requests.post(f"{API}/auth/signup", json={"business_name": "TEST_R25 CA", "name": "CA T", "email": em, "password": "Test@1234", "state": "27-Maharashtra", "industry_type": "services"}).json()
    H, home = {"Authorization": f"Bearer {r['token']}"}, r["user"]["business_id"]
    c = requests.post(f"{API}/ca/clients", headers=H, json={"business_name": "TEST_R25 Client", "business_type": "proprietorship", "state": "27-Maharashtra"})
    assert c.status_code == 200, c.text
    S = _login("admin@easybooks.in", "Admin@123")
    yield {"H": H, "home": home, "bid": c.json()["id"], "S": S, "em": em}
    ids = [home, c.json()["id"]]
    for col in DB.list_collection_names():
        DB[col].delete_many({"business_id": {"$in": ids}})
    DB.businesses.delete_many({"id": {"$in": ids}})
    DB.users.delete_many({"email": em})


def U(c, p):
    return f"{API}/ca/clients/{c['bid']}/ai/{p}"


def _upload(c):
    return requests.post(U(c, "docs"), headers=c["H"], files=[("files", ("inv.pdf", open(PDF, "rb"), "application/pdf"))])


def test_01_no_credits_blocks(ctx):
    r = _upload(ctx)
    assert r.status_code == 402 and "Not enough AI credits" in r.json()["detail"]
    assert requests.post(U(ctx, "instruct"), headers=ctx["H"], json={"text": "hello there"}).status_code == 402


def test_02_super_settings_and_grant(ctx):
    S = ctx["S"]
    d = requests.get(f"{API}/super/ai", headers=S).json()["settings"]
    assert d["credits_per_page"] == 1 and [(p["credits"], p["price"], p["total"]) for p in d["packs"]][:2] == [(500, 499, 588.82), (2000, 1499, 1768.82)]
    assert requests.get(f"{API}/super/ai", headers=ctx["H"]).status_code == 403
    bad = requests.put(f"{API}/super/ai/settings", headers=S, json={**d, "packs": [{"key": "a", "credits": 1, "price": 1}, {"key": "a", "credits": 2, "price": 2}]})
    assert bad.status_code in (400, 422)
    g = requests.post(f"{API}/super/ai/credits", headers=S, json={"business_id": ctx["home"], "credits": 40, "reference": "NEFT-123", "amount": 40})
    assert g.status_code == 200 and g.json()["balance"] == 40
    w = requests.get(f"{API}/ai/wallet", headers=ctx["H"]).json()
    assert w["balance"] == 40 and w["log"][0]["kind"] == "manual"
    t = requests.post(f"{API}/ai/topup/order", headers=ctx["H"], json={"pack": "p500"})
    assert t.status_code == 503 and "support" in t.json()["detail"]


def test_03_upload_read_and_post(ctx):
    r = _upload(ctx)
    assert r.status_code == 200, r.text
    assert r.json()["credits_used"] == 1 and r.json()["balance"] == 39
    for _ in range(45):
        d = requests.get(U(ctx, "docs"), headers=ctx["H"]).json()[0]
        if d["status"] != "processing":
            break
        time.sleep(2)
    assert d["status"] == "done" and d["entries"] >= 1, d
    e = requests.get(U(ctx, "entries"), headers=ctx["H"]).json()[0]
    p = e["plan"]
    assert p["amount"] == 10620 and p["taxable"] == 9000 and p["gst_rate"] == 18 and p["reference_no"] == "SE/221"
    body = {"voucher_type": "purchase", "date": p["date"], "taxable": 9000, "gst_rate": 18, "gst_type": "intra", "narration": "LED bulbs", "reference_no": "SE/221",
            "party": {"name": "TEST Sharma Electricals", "group": "sundry_creditors", "gstin": "27AAACS1234F1Z5"}, "account": {"name": "TEST Purchase Electricals", "group": "purchase"}, "confirmed": True}
    x = requests.put(U(ctx, f"entries/{e['id']}"), headers=ctx["H"], json=body)
    assert x.status_code == 200 and x.json()["status"] == "ready", x.text
    a = requests.post(U(ctx, f"entries/{e['id']}/approve"), headers=ctx["H"])
    assert a.status_code == 200 and a.json()["voucher_no"].startswith("PUR/")
    assert requests.post(U(ctx, f"entries/{e['id']}/approve"), headers=ctx["H"]).status_code == 400
    v = DB.vouchers.find_one({"business_id": ctx["bid"], "ai_entry_id": e["id"]})
    assert v and v["source"] == "ai" and v["amount"] == 10620
    led = DB.ledgers.find_one({"business_id": ctx["bid"], "name": "TEST Sharma Electricals"})
    assert led["ai_created"] and led["gstin"] == "27AAACS1234F1Z5"
    ctx["eid"], ctx["vid"] = e["id"], v["id"]


def test_04_duplicate_flag_and_reject(ctx):
    eid = new_entry(ctx)
    e = next(x for x in requests.get(U(ctx, "entries"), headers=ctx["H"]).json() if x["id"] == eid)
    assert e["status"] == "review" and any("duplicate" in i["msg"].lower() for i in e["issues"]), e["issues"]
    assert requests.post(U(ctx, f"entries/{eid}/approve"), headers=ctx["H"]).status_code == 400
    assert requests.post(U(ctx, f"entries/{eid}/reject"), headers=ctx["H"], json={"reason": "dup"}).status_code == 200


def new_entry(ctx):
    from datetime import date
    d = DB.ai_entries.find_one({"id": ctx["eid"]})
    eid = str(uuid.uuid4())
    DB.ai_entries.insert_one({"id": eid, "business_id": ctx["bid"], "doc_id": None, "source": d["source"], "plan": {**d["plan"]}, "issues": [{"level": "block", "msg": "Possible duplicate of PUR"}],
                              "status": "review", "confirmed": False, "created_by": "AI", "created_at": date.today().isoformat(), "history": []})
    return eid


def test_05_instruction_changes_draft(ctx):
    eid = new_entry(ctx)
    DB.ai_entries.update_one({"id": eid}, {"$set": {"plan.reference_no": "XX/1", "plan.amount": 590, "plan.taxable": 500, "plan.tax": 90, "plan.date": DB.ai_entries.find_one({"id": eid})["plan"]["date"],
                                                    "plan.party": {"new": True, "name": "TEST Ramesh Tea Stall", "group": "sundry_creditors", "gstin": ""},
                                                    "plan.account": {"new": True, "name": "General Expenses", "group": "indirect_expense"}, "source.type": "expense"}})
    r = requests.post(U(ctx, "instruct"), headers=ctx["H"], json={"text": "Treat all bills of TEST Ramesh Tea Stall as Staff Welfare expense (indirect expenses)"})
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["explanation"] and j["credits"] == 3 and j["balance"] == 36
    e = DB.ai_entries.find_one({"id": eid})
    assert "welfare" in (e["plan"]["account"]["name"] or "").lower(), e["plan"]
    assert requests.get(U(ctx, "instructions"), headers=ctx["H"]).json()[0]["text"].startswith("Treat")
    requests.post(U(ctx, f"entries/{eid}/reject"), headers=ctx["H"], json={"reason": "test"})


def test_06_merge_ledgers(ctx):
    H = ctx["H"]
    a = DB.ledgers.find_one({"business_id": ctx["bid"], "name": "TEST Sharma Electricals"})
    dup = {"id": str(uuid.uuid4()), "business_id": ctx["bid"], "name": "TEST Sharma Electricals Pvt Ltd", "name_lower": "test sharma electricals pvt ltd", "group": "sundry_creditors",
           "opening_balance": 0, "opening_type": "Cr", "active": True, "gstin": "", "system_key": None}
    DB.ledgers.insert_one(dict(dup))
    ls = requests.get(U(ctx, "ledgers"), headers=H).json()
    assert next(l for l in ls if l["id"] == dup["id"])["possible_duplicate"]
    r = requests.post(U(ctx, "ledgers/merge"), headers=H, json={"from_id": a["id"], "into_id": dup["id"]})
    assert r.status_code == 200, r.text
    assert DB.vouchers.find_one({"id": ctx["vid"]})["party_ledger_id"] == dup["id"]
    assert not DB.ledgers.find_one({"id": a["id"]})["active"]
    tb = requests.get(U(ctx, "summary"), headers=H).json()
    assert tb["tb_difference"] == 0


def test_07_final_approval_locks_and_reverse_blocked(ctx):
    H = ctx["H"]
    s = requests.get(U(ctx, "summary"), headers=H).json()
    assert s["entries"]["approved"] == 1 and s["ready_for_final"], s["checks"]
    a = requests.post(U(ctx, "final/approve"), headers=H, json={"fy_id": s["fy"]["id"]})
    assert a.status_code == 200, a.text
    assert DB.financial_years.find_one({"id": s["fy"]["id"]})["locked"]
    assert requests.post(U(ctx, f"entries/{ctx['eid']}/reverse"), headers=H, json={"reason": "x"}).status_code == 400
    assert requests.post(U(ctx, "final/reopen"), headers=H, json={"fy_id": s["fy"]["id"]}).status_code == 200
    r = requests.post(U(ctx, f"entries/{ctx['eid']}/reverse"), headers=H, json={"reason": "wrong bill"})
    assert r.status_code == 200, r.text
    assert DB.vouchers.find_one({"id": ctx["vid"]})["status"] == "cancelled"
    assert DB.ai_entries.find_one({"id": ctx["eid"]})["status"] == "review"
    assert DB.audit_logs.count_documents({"business_id": ctx["bid"], "entity": {"$in": ["ai_entry", "ai_final", "ai_instruction"]}}) >= 5


def test_08_final_blocked_with_pending_and_usage(ctx):
    H = ctx["H"]
    s = requests.get(U(ctx, "summary"), headers=H).json()
    assert not s["ready_for_final"]
    assert requests.post(U(ctx, "final/approve"), headers=H, json={"fy_id": s["fy"]["id"]}).status_code == 400
    w = requests.get(f"{API}/ai/wallet", headers=H).json()
    assert w["per_client"][0]["business_id"] == ctx["bid"] and w["per_client"][0]["used"] == 4
