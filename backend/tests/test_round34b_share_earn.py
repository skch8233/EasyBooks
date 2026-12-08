"""Round 34 Part 2: Share & Earn referrals, rewards only on PAID activation, wallet, redemption claims and Super Admin payouts."""
import os
import uuid
from datetime import date

import pytest
import requests
from pymongo import MongoClient

_env = {k: v.strip().strip('"') for k, v in (l.strip().split("=", 1) for l in open("/app/backend/.env") if "=" in l)}
DB = MongoClient(_env["MONGO_URL"])[_env["DB_NAME"]]
API = os.environ["REACT_APP_BACKEND_URL"].rstrip("/") + "/api"
U = uuid.uuid4().hex[:6]
C = {"emails": [], "bids": [], "uids": []}


@pytest.fixture(scope="module", autouse=True)
def cleanup():
    yield
    uids = C["uids"]
    DB.credit_txns.delete_many({"user_id": {"$in": uids}})
    DB.redemptions.delete_many({"user_id": {"$in": uids}})
    DB.payout_banks.delete_many({"user_id": {"$in": uids}})
    DB.redeem_locks.delete_many({"user_id": {"$in": uids}})
    DB.referral_codes.delete_many({"user_id": {"$in": uids}})
    DB.referrals.delete_many({"referrer_user_id": {"$in": uids}})
    DB.offline_licences.delete_many({"email": {"$in": C["emails"]}})
    for c in DB.list_collection_names():
        DB[c].delete_many({"business_id": {"$in": C["bids"]}})
    DB.businesses.delete_many({"id": {"$in": C["bids"]}})
    DB.users.delete_many({"email": {"$in": C["emails"]}})


def signup(tag, code=""):
    em = f"r34se{tag}{U}@test.in"
    r = requests.post(f"{API}/auth/signup", json={"business_name": f"TEST_34SE {tag}", "name": f"User {tag}", "email": em, "password": "Test@1234",
                                                  "state": "27-Maharashtra", "industry_type": "services", "referral_code": code})
    assert r.status_code == 200, r.text
    u = r.json()["user"]
    C["emails"].append(em); C["bids"].append(u["business_id"]); C["uids"].append(u["id"])
    s = requests.Session()
    s.headers.update({"Authorization": f"Bearer {r.json()['token']}"})
    return s, u


@pytest.fixture(scope="module")
def sup():
    s = requests.Session()
    s.headers.update({"Authorization": f"Bearer {requests.post(f'{API}/auth/login', json={'email': 'admin@easybooks.in', 'password': 'Admin@123'}).json()['token']}"})
    return s


def pay(sup, bid, amount=2500, period="year"):
    r = sup.post(f"{API}/super/orgs/{bid}/extend", json={"period": period, "amount": amount, "method": "UPI", "reference": f"UTR{U}{amount}"})
    assert r.status_code == 200, r.text


@pytest.fixture(scope="module")
def ref(sup):
    s, u = signup("a")
    assert s.get(f"{API}/share-earn").json()["eligible"] is False
    pay(sup, u["business_id"])
    d = s.get(f"{API}/share-earn").json()
    assert d["eligible"] and d["code"].startswith("ET") and d["link"].endswith(f"/signup?ref={d['code']}") and d["stats"]["available_credits"] == 0
    assert s.get(f"{API}/share-earn").json()["code"] == d["code"]
    return {"s": s, "u": u, "code": d["code"]}


def stats(ref):
    return ref["s"].get(f"{API}/share-earn").json()["stats"]


def test_trial_and_free_earn_nothing_paid_earns_once(ref, sup):
    sb, b = signup("b", ref["code"])
    r = DB.referrals.find_one({"referred_email": b["email"]})
    assert r and r["status"] == "pending" and r["referrer_user_id"] == ref["u"]["id"]
    assert stats(ref)["pending"] == 1 and stats(ref)["available_credits"] == 0
    assert sb.get(f"{API}/share-earn").json()["eligible"] is False
    pay(sup, b["business_id"], period="trial14", amount=0)
    pay(sup, b["business_id"], amount=0)
    assert stats(ref)["available_credits"] == 0
    pay(sup, b["business_id"], amount=2500)
    st = stats(ref)
    assert st["successful"] == 1 and st["available_credits"] == 100 and st["earned_amount"] == 1000
    pay(sup, b["business_id"], amount=2500)
    assert stats(ref)["available_credits"] == 100
    ref["b"] = b


def test_bad_and_duplicate_codes(ref):
    _, x = signup("x", "ETNOPE00")
    assert not DB.referrals.find_one({"referred_email": x["email"]})
    assert DB.audit_logs.find_one({"entity_id": x["business_id"], "action": "referral", "note": "Referral code not found"})


def test_offline_sale_counts_as_paid(ref, sup):
    em = f"r34seoff{U}@test.in"
    C["emails"].append(em)
    r = sup.post(f"{API}/platform/offline-licences", json={"plan": "offline_first", "name": "Off Buyer", "email": em, "referral_code": ref["code"]})
    assert r.status_code == 200, r.text
    assert DB.referrals.find_one({"referred_email": em})["status"] == "converted"
    assert stats(ref)["available_credits"] == 200
    r2 = sup.post(f"{API}/platform/offline-licences", json={"plan": "offline_first", "name": "Off Buyer", "email": em, "referral_code": ref["code"]})
    assert r2.status_code == 200 and stats(ref)["available_credits"] == 200


def test_redeem_rules_and_bank_masking(ref):
    s = ref["s"]
    assert s.post(f"{API}/share-earn/redeem", json={"credits": 50}).status_code == 400
    assert s.post(f"{API}/share-earn/redeem", json={"credits": 100}).json()["detail"].startswith("Add your bank")
    assert s.put(f"{API}/share-earn/bank", json={"holder": "CA A", "bank_name": "SBI", "account_no": "123456789012", "ifsc": "BADD0XXXXX!"}).status_code == 400
    b = s.put(f"{API}/share-earn/bank", json={"holder": "CA A", "bank_name": "SBI", "account_no": "123456789012", "ifsc": "sbin0001234", "branch": "Fort"})
    assert b.status_code == 200 and b.json()["account_masked"] == "XXXX9012" and "123456789012" not in b.text
    assert "123456789012" not in str(DB.payout_banks.find_one({"user_id": ref["u"]["id"]}))
    assert s.post(f"{API}/share-earn/redeem", json={"credits": 300}).status_code == 400
    c = s.post(f"{API}/share-earn/redeem", json={"credits": 100})
    assert c.status_code == 200 and c.json()["status"] == "submitted" and c.json()["amount"] == 1000 and "123456789012" not in c.text
    assert stats(ref)["available_credits"] == 100 and stats(ref)["locked_credits"] == 100
    ref["c1"] = c.json()["id"]


def test_super_reject_restores_then_full_payout(ref, sup):
    s = ref["s"]
    assert s.get(f"{API}/super/share-earn/claims").status_code == 403
    act = lambda cid, **kw: sup.post(f"{API}/super/share-earn/claims/{cid}/action", json=kw)
    assert act(ref["c1"], action="reject").status_code == 400
    assert act(ref["c1"], action="reject", note="Name mismatch").json()["status"] == "rejected"
    assert stats(ref)["available_credits"] == 200
    cid = s.post(f"{API}/share-earn/redeem", json={"credits": 200}).json()["id"]
    lst = sup.get(f"{API}/super/share-earn/claims", params={"q": ref["u"]["email"]}).json()
    row = next(x for x in lst["claims"] if x["id"] == cid)
    assert row["bank"]["account_masked"] == "XXXX9012" and "account_no" not in row["bank"] and row["display_status"] == "submitted"
    d = sup.get(f"{API}/super/share-earn/claims/{cid}").json()
    assert d["bank"]["account_no"] == "123456789012" and d["bank"]["ifsc"] == "SBIN0001234"
    assert act(cid, action="approve").status_code == 400
    assert act(cid, action="verify_bank").json()["bank_verification"] == "verified"
    assert act(cid, action="review").json()["status"] == "under_review"
    assert act(cid, action="approve").json()["status"] == "approved"
    assert act(cid, action="initiate").json()["status"] == "payment_processing"
    assert act(cid, action="failed", note="Account frozen").json()["status"] == "payment_failed"
    assert act(cid, action="retry").json()["status"] == "payment_processing"
    assert act(cid, action="paid", utr="").status_code == 400
    assert act(cid, action="paid", utr=f"UTR{U}X1", paid_on="2999-01-01").status_code == 400
    p = act(cid, action="paid", utr=f"utr{U}x1", paid_on=date.today().isoformat())
    assert p.status_code == 200 and p.json()["status"] == "paid" and p.json()["utr"] == f"UTR{U}X1".upper() and p.json()["handled_by"] == "admin@easybooks.in"
    st = stats(ref)
    assert st["redeemed_credits"] == 200 and st["available_credits"] == 0 and st["locked_credits"] == 0
    assert act(cid, action="paid", utr="ZZZ999999", paid_on=date.today().isoformat()).status_code == 400
    ref["paid"] = cid


def test_refund_reverses_reward_and_overdue(ref, sup):
    r = DB.referrals.find_one({"referred_email": ref["b"]["email"]})
    assert sup.post(f"{API}/super/share-earn/referrals/{r['id']}/reverse", json={"reason": "Payment refunded"}).status_code == 200
    assert sup.post(f"{API}/super/share-earn/referrals/{r['id']}/reverse", json={"reason": "again"}).status_code == 400
    st = stats(ref)
    assert st["available_credits"] == -100 and st["reversed"] == 1
    DB.credit_txns.insert_one({"id": uuid.uuid4().hex, "user_id": ref["u"]["id"], "kind": "test_topup", "credits": 200, "ref": "t", "note": "test", "at": "2026-01-01"})
    cid = ref["s"].post(f"{API}/share-earn/redeem", json={"credits": 100}).json()["id"]
    DB.redemptions.update_one({"id": cid}, {"$set": {"deadline": "2020-01-01T00:00:00+00:00"}})
    lst = sup.get(f"{API}/super/share-earn/claims", params={"status": "overdue"}).json()
    assert any(x["id"] == cid and x["display_status"] == "overdue" for x in lst["claims"]) and lst["overdue"] >= 1


def test_min_redeem_config(ref, sup):
    assert ref["s"].put(f"{API}/super/share-earn/config", json={"min_redeem_credits": 50}).status_code == 403
    try:
        assert sup.put(f"{API}/super/share-earn/config", json={"min_redeem_credits": 50}).json()["min_redeem_credits"] == 50
        assert ref["s"].get(f"{API}/share-earn").json()["min_redeem_credits"] == 50
    finally:
        sup.put(f"{API}/super/share-earn/config", json={"min_redeem_credits": 100})
