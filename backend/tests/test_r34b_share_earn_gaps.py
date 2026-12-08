"""Round 34 Part 2 gap probes: offline sales with a referral code must only reward a NEW membership (not existing online users / renewals)."""
import os
import uuid

import pytest
import requests
from pymongo import MongoClient

_env = {k: v.strip().strip('"') for k, v in (l.strip().split("=", 1) for l in open("/app/backend/.env") if "=" in l)}
DB = MongoClient(_env["MONGO_URL"])[_env["DB_NAME"]]
API = os.environ["REACT_APP_BACKEND_URL"].rstrip("/") + "/api"
U = uuid.uuid4().hex[:6]
C = {"emails": [], "bids": [], "uids": [], "keys": []}


@pytest.fixture(scope="module", autouse=True)
def cleanup():
    yield
    uids = C["uids"]
    for col in ("credit_txns", "redemptions", "payout_banks", "redeem_locks", "referral_codes"):
        DB[col].delete_many({"user_id": {"$in": uids}})
    DB.referrals.delete_many({"referrer_user_id": {"$in": uids}})
    DB.offline_licences.delete_many({"email": {"$in": C["emails"]}})
    DB.hs_invoices.delete_many({"buyer.email": {"$in": C["emails"]}})
    for c in DB.list_collection_names():
        DB[c].delete_many({"business_id": {"$in": C["bids"]}})
    DB.businesses.delete_many({"id": {"$in": C["bids"]}})
    DB.users.delete_many({"email": {"$in": C["emails"]}})


def signup(tag, code=""):
    em = f"r34gap{tag}{U}@test.in"
    r = requests.post(f"{API}/auth/signup", json={"business_name": f"TEST_34GAP {tag}", "name": f"TEST_ {tag}", "email": em, "password": "Test@1234",
                                                  "state": "27-Maharashtra", "industry_type": "services", "referral_code": code})
    assert r.status_code == 200, r.text
    u = r.json()["user"]
    C["emails"].append(em); C["bids"].append(u["business_id"]); C["uids"].append(u["id"])
    s = requests.Session(); s.headers.update({"Authorization": f"Bearer {r.json()['token']}"})
    return s, u


@pytest.fixture(scope="module")
def sup():
    s = requests.Session()
    s.headers.update({"Authorization": f"Bearer {requests.post(f'{API}/auth/login', json={'email': 'admin@easybooks.in', 'password': 'Admin@123'}).json()['token']}"})
    return s


@pytest.fixture(scope="module")
def ref(sup):
    s, u = signup("a")
    assert sup.post(f"{API}/super/orgs/{u['business_id']}/extend", json={"period": "year", "amount": 2500, "method": "UPI", "reference": f"UTR{U}"}).status_code == 200
    d = s.get(f"{API}/share-earn").json()
    assert d["eligible"]
    return {"s": s, "u": u, "code": d["code"]}


def avail(ref):
    return ref["s"].get(f"{API}/share-earn").json()["stats"]["available_credits"]


def test_existing_online_member_buying_offline_is_not_new(ref, sup):
    _, old = signup("old")  # existing online account, signed up WITHOUT a code
    r = sup.post(f"{API}/platform/offline-licences", json={"plan": "offline_first", "name": "TEST_ old", "email": old["email"], "referral_code": ref["code"]})
    assert r.status_code == 200, r.text
    assert avail(ref) == 0, "existing online member buying an offline licence with a code was rewarded as a NEW referral"


def test_offline_renewal_with_code_is_not_new(ref, sup):
    em = f"r34gapoff{U}@test.in"; C["emails"].append(em)
    r = sup.post(f"{API}/platform/offline-licences", json={"plan": "offline_first", "name": "TEST_ off", "email": em})
    assert r.status_code == 200, r.text
    before = avail(ref)
    r2 = sup.post(f"{API}/platform/offline-licences", json={"plan": "offline_renewal", "name": "TEST_ off", "email": em, "licence_key": r.json()["key"], "referral_code": ref["code"]})
    assert r2.status_code == 200, r2.text
    assert avail(ref) == before, "renewal of an existing offline licence with a code was rewarded as a NEW referral"
