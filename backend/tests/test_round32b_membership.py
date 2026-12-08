"""Round 32 Phase B: one trial + one subscription per CA membership, migration (earliest trial), 5-year free (apply / grant / revoke, one per ICAI no.),
manual offline memberships with 5-year offline key, trial history blocks re-registration."""
import asyncio
import os
import random
import uuid
from datetime import datetime, timedelta, timezone

import pytest
import requests
from pymongo import MongoClient

_env = dict(l.strip().split("=", 1) for l in open("/app/backend/.env") if "=" in l)
DB = MongoClient(_env["MONGO_URL"].strip('"'))[_env["DB_NAME"].strip('"')]
API = os.environ["REACT_APP_BACKEND_URL"].rstrip("/") + "/api"
U = uuid.uuid4().hex[:6]
CREATED = {"bids": [], "emails": [], "mids": [], "icai": []}
ICAI = lambda: str(random.randint(100000, 999999))


@pytest.fixture(scope="module", autouse=True)
def cleanup():
    yield
    mids = CREATED["mids"] + [m["id"] for m in DB.ca_memberships.find({"$or": [{"home_business_id": {"$in": CREATED["bids"]}}, {"registered_email": {"$in": CREATED["emails"]}}]})]
    for col in DB.list_collection_names():
        DB[col].delete_many({"business_id": {"$in": CREATED["bids"]}})
    DB.ca_memberships.delete_many({"id": {"$in": mids}})
    DB.ca_trial_history.delete_many({"membership_id": {"$in": mids}})
    DB.ca_free_claims.delete_many({"membership_id": {"$in": mids}})
    DB.offline_licences.delete_many({"ca_membership_id": {"$in": mids}})
    DB.audit_logs.delete_many({"entity": "ca_membership", "entity_id": {"$in": mids}})
    for c in ("archive_records", "deleted_clients", "client_deletion_requests"):
        DB[c].delete_many({"client_id": {"$in": CREATED["bids"]}})
    DB.businesses.delete_many({"id": {"$in": CREATED["bids"]}})
    DB.users.delete_many({"email": {"$in": CREATED["emails"]}})


def signup(tag):
    em = f"t32b{tag}{U}@test.in"
    r = requests.post(f"{API}/auth/signup", json={"business_name": f"TEST_32B {tag}", "name": f"CA {tag}", "email": em, "password": "Test@1234",
                                                  "state": "27-Maharashtra", "industry_type": "services"}).json()
    CREATED["bids"].append(r["user"]["business_id"]); CREATED["emails"].append(em)
    s = requests.Session()
    s.headers.update({"Authorization": f"Bearer {r['token']}"})
    return s, r["user"]


def client(s, n):
    c = s.post(f"{API}/ca/clients", json={"business_name": f"TEST_32B {n} {U}", "state": "Maharashtra"}).json()
    CREATED["bids"].append(c["id"])
    return c["id"]


@pytest.fixture(scope="module")
def sup():
    r = requests.post(f"{API}/auth/login", json={"email": "admin@easybooks.in", "password": "Admin@123"})
    s = requests.Session()
    s.headers.update({"Authorization": f"Bearer {r.json()['token']}"})
    return s


@pytest.fixture(scope="module")
def ca():
    s, u = signup("ca")
    return {"s": s, "u": u}


biz = lambda bid: DB.businesses.find_one({"id": bid})


def test_one_trial_for_many_clients(ca):
    s, u = ca["s"], ca["u"]
    assert s.get(f"{API}/ca/membership").json() == {"membership": None}
    home_trial = biz(u["business_id"])["trial_ends"]
    cl = [client(s, f"C{i}") for i in range(4)]
    ca["clients"] = cl
    m = s.get(f"{API}/ca/membership").json()["membership"]
    assert m["number"].startswith("CAM-") and m["clients"] == 4 and m["state"] == "trial" and m["trial_ends"] == home_trial
    assert m["registered_email"] == u["email"]
    assert {biz(b)["trial_ends"] for b in cl + [u["business_id"]]} == {home_trial}
    assert DB.ca_memberships.count_documents({"home_business_id": u["business_id"]}) == 1
    assert DB.ca_trial_history.count_documents({"membership_id": m["id"], "event": "trial_started"}) == 1
    ca["m"] = m


def test_delete_and_recreate_keeps_trial(ca, sup):
    s = ca["s"]
    req = s.post(f"{API}/ca/clients/{ca['clients'][0]}/deletion-request", json={"reason": "Testing recreate of client", "action": "delete", "ca_membership_no": "111111"}).json()
    assert s.post(f"{API}/ca/deletion-requests/{req['id']}/approve", json={"password": "Test@1234"}).status_code == 200
    new = client(s, "Again")
    assert biz(new)["trial_ends"] == ca["m"]["trial_ends"] and biz(new)["membership_id"] == ca["m"]["id"]


def test_extend_applies_to_all(ca, sup):
    bid = ca["clients"][1]
    r = sup.post(f"{API}/super/orgs/{bid}/extend", json={"period": "trial14"})
    assert r.status_code == 200, r.text
    m = DB.ca_memberships.find_one({"id": ca["m"]["id"]})
    assert m["trial_ends"] > ca["m"]["trial_ends"]
    assert all(b["trial_ends"] == m["trial_ends"] for b in DB.businesses.find({"membership_id": m["id"]}))
    r = sup.post(f"{API}/super/orgs/{bid}/extend", json={"period": "year", "amount": 0, "method": "None"})
    assert r.status_code == 200, r.text
    subs = {b["subscription_ends"] for b in DB.businesses.find({"membership_id": m["id"]})}
    assert len(subs) == 1 and None not in subs


def test_five_year_apply_grant_revoke(ca, sup):
    s, mid = ca["s"], ca["m"]["id"]
    assert s.post(f"{API}/ca/membership/five-year-apply", json={"icai_no": "12345"}).status_code == 422
    icai = ICAI()
    r = s.post(f"{API}/ca/membership/five-year-apply", json={"icai_no": icai})
    assert r.status_code == 200, r.text
    assert r.json()["five_year"]["status"] == "applied"
    assert s.post(f"{API}/ca/membership/five-year-apply", json={"icai_no": icai}).status_code == 400
    s2, _ = signup("ca2")
    client(s2, "X")
    dup = s2.post(f"{API}/ca/membership/five-year-apply", json={"icai_no": icai})
    assert dup.status_code == 400 and "already registered" in dup.text
    lst = sup.get(f"{API}/super/memberships", params={"state": "applied", "q": icai}).json()
    assert [x["id"] for x in lst["rows"]] == [mid]
    g = sup.post(f"{API}/super/memberships/{mid}/five-year/grant", json={"note": "Verified on ICAI portal"})
    assert g.status_code == 200, g.text
    j = g.json()
    assert j["state"] == "free5y" and j["five_year"]["ends"][:4] == str(datetime.now(timezone.utc).year + 5)
    assert {b["subscription_ends"] for b in DB.businesses.find({"membership_id": mid})} == {j["five_year"]["ends"]}
    assert sup.post(f"{API}/super/memberships/{mid}/five-year/grant", json={}).status_code == 400
    m2 = s2.get(f"{API}/ca/membership").json()["membership"]
    assert sup.post(f"{API}/super/memberships/{m2['id']}/five-year/grant", json={"icai_no": icai}).status_code == 400
    d = sup.get(f"{API}/super/memberships/{mid}").json()
    assert len(d["businesses"]) == 5 and any(a["action"] == "five_year_granted" for a in d["audit"])
    rv = sup.post(f"{API}/super/memberships/{mid}/five-year/revoke", json={"note": "Wrong number"})
    assert rv.status_code == 200 and rv.json()["state"] == "paid"


def test_manual_offline_membership_key(sup):
    em, icai = f"t32boff{U}@test.in", ICAI()
    CREATED["emails"].append(em)
    r = sup.post(f"{API}/super/memberships", json={"firm_name": "TEST_32B Offline CA", "email": em, "icai_no": icai})
    assert r.status_code == 200, r.text
    mid = r.json()["id"]
    CREATED["mids"].append(mid)
    assert sup.post(f"{API}/super/memberships", json={"firm_name": "Dup", "email": em, "icai_no": ICAI()}).status_code == 400
    assert sup.post(f"{API}/super/memberships/{mid}/offline-key", json={}).status_code == 400
    assert sup.post(f"{API}/super/memberships/{mid}/five-year/grant", json={}).status_code == 200
    k = sup.post(f"{API}/super/memberships/{mid}/offline-key", json={"tier": "single"})
    assert k.status_code == 200 and k.json()["key"].startswith("EB-")
    lic = DB.offline_licences.find_one({"key": k.json()["key"]})
    assert lic["expires"][:4] == str(datetime.now(timezone.utc).year + 5) and lic["ca_membership_id"] == mid
    assert sup.post(f"{API}/super/memberships/{mid}/offline-key", json={}).status_code == 400


def test_trial_history_blocks_new_trial(ca):
    email = ca["u"]["email"]
    DB.users.update_one({"email": email}, {"$set": {"email": f"moved-{email}"}})
    CREATED["emails"].append(f"moved-{email}")
    r = requests.post(f"{API}/auth/signup", json={"business_name": "TEST_32B again", "name": "CA", "email": email, "password": "Test@1234", "state": "27-Maharashtra",
                                                  "industry_type": "services"})
    assert r.status_code == 400 and "already exists" in r.json()["detail"]
    DB.ca_memberships.update_one({"registered_email": email}, {"$set": {"registered_email": f"moved-{email}"}})
    r = requests.post(f"{API}/auth/signup", json={"business_name": "TEST_32B again", "name": "CA", "email": email, "password": "Test@1234", "state": "27-Maharashtra",
                                                  "industry_type": "services"})
    assert r.status_code == 200, r.text
    bid = r.json()["user"]["business_id"]
    CREATED["bids"].append(bid)
    b = biz(bid)
    assert b.get("trial_blocked") and b["trial_ends"] <= datetime.now(timezone.utc).isoformat()


def test_migration_earliest_trial():
    s, u = signup("mig")
    home = u["business_id"]
    now = datetime.now(timezone.utc)
    early, paid_end = (now + timedelta(days=5)).isoformat(), (now + timedelta(days=200)).isoformat()
    ids = []
    for i, (tr, sub) in enumerate([(early, None), ((now + timedelta(days=25)).isoformat(), paid_end)]):
        bid = f"t32b-mig-{U}-{i}"
        DB.businesses.insert_one({"id": bid, "name": f"TEST_32B mig {i}", "owner_email": u["email"], "plan": "services_complete" if sub else "trial", "trial_ends": tr,
                                  "subscription_ends": sub, "created_at": now.isoformat()})
        DB.memberships.insert_one({"user_id": u["id"], "business_id": bid, "role": "admin", "added_by": u["id"], "added_at": now.isoformat()})
        CREATED["bids"].append(bid); ids.append(bid)
    DB.businesses.update_one({"id": home}, {"$set": {"trial_ends": (now + timedelta(days=20)).isoformat()}})
    import sys
    sys.path.insert(0, "/app/backend")
    os.environ.setdefault("MONGO_URL", _env["MONGO_URL"].strip('"')); os.environ.setdefault("DB_NAME", _env["DB_NAME"].strip('"'))
    import ca_membership
    asyncio.run(ca_membership.migrate_existing())
    m = DB.ca_memberships.find_one({"home_business_id": home})
    assert m and m["source"] == "migration" and m["trial_ends"] == early and m["subscription_ends"] == paid_end
    for b in [home] + ids:
        x = biz(b)
        assert x["trial_ends"] == early and x["membership_id"] == m["id"] and x["subscription_ends"] == paid_end
