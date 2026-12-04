"""Round 25 production bug: Super Admin credits picked on a CA client business must land in the managing CA firm; startup migration moves old ones once."""
import asyncio
import os
import sys
import uuid

import pytest
import requests
from pymongo import MongoClient

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
API = (os.environ.get("REACT_APP_BACKEND_URL") or open("/app/frontend/.env").read().split("REACT_APP_BACKEND_URL=")[1].split()[0]).rstrip("/") + "/api"
_env = dict(l.strip().split("=", 1) for l in open("/app/backend/.env") if "=" in l)
for k in ("MONGO_URL", "DB_NAME"):
    os.environ.setdefault(k, _env[k].strip('"'))
DB = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]


def firm(tag):
    em = f"r25e{tag}{uuid.uuid4().hex[:6]}@test.in"
    r = requests.post(f"{API}/auth/signup", json={"business_name": f"TEST_R25E Firm {tag}", "name": f"CA {tag}", "email": em, "password": "Test@1234", "state": "27-Maharashtra", "industry_type": "services"}).json()
    return {"H": {"Authorization": f"Bearer {r['token']}"}, "id": r["user"]["business_id"], "uid": r["user"]["id"], "em": em}


@pytest.fixture(scope="module")
def w():
    a, b = firm("A"), firm("B")
    c1 = requests.post(f"{API}/ca/clients", headers=a["H"], json={"business_name": "TEST_R25E Solo Client", "business_type": "proprietorship", "state": "27-Maharashtra"}).json()["id"]
    c2 = requests.post(f"{API}/ca/clients", headers=a["H"], json={"business_name": "TEST_R25E Shared Client", "business_type": "proprietorship", "state": "27-Maharashtra"}).json()["id"]
    DB.memberships.insert_one({"user_id": b["uid"], "business_id": c2, "role": "admin", "added_by": a["uid"], "added_at": "2026-12-01"})
    S = {"Authorization": "Bearer " + requests.post(f"{API}/auth/login", json={"email": "admin@easybooks.in", "password": "Admin@123"}).json()["token"]}
    yield {"a": a, "b": b, "c1": c1, "c2": c2, "S": S}
    ids = [a["id"], b["id"], c1, c2]
    for col in DB.list_collection_names():
        DB[col].delete_many({"business_id": {"$in": ids}})
    DB.businesses.delete_many({"id": {"$in": ids}})
    DB.users.delete_many({"email": {"$in": [a["em"], b["em"]]}})


def bal(bid):
    return (DB.ai_wallets.find_one({"business_id": bid}) or {}).get("balance", 0)


def grant(w, bid, n, **kw):
    return requests.post(f"{API}/super/ai/credits", headers=w["S"], json={"business_id": bid, "credits": n, "reference": "T-REF", "amount": n, **kw})


def test_firms_listed_with_client_count(w):
    d = requests.get(f"{API}/super/ai", headers=w["S"]).json()
    f = {x["id"]: x for x in d["firms"]}
    assert f[w["a"]["id"]]["clients"] == 2 and f[w["b"]["id"]]["clients"] == 1


def test_client_pick_goes_to_firm(w):
    t = requests.get(f"{API}/super/ai/target", headers=w["S"], params={"business_id": w["c1"]}).json()
    assert t["target"]["id"] == w["a"]["id"] and t["client"]["id"] == w["c1"]
    r = grant(w, w["c1"], 30).json()
    assert r["credited_business_id"] == w["a"]["id"] and r["redirected_from"] == "TEST_R25E Solo Client" and r["balance"] == 30
    assert bal(w["c1"]) == 0
    wa = requests.get(f"{API}/ai/wallet", headers=w["a"]["H"]).json()
    assert wa["balance"] == 30 and wa["firm_name"] == "TEST_R25E Firm A" and wa["can_topup"]
    s = requests.get(f"{API}/ca/clients/{w['c1']}/ai/summary", headers=w["a"]["H"]).json()
    assert s["credits"]["balance"] == 30
    assert s["credits"]["used_for_client"] == 0  # grants/moves tagged with client_bid must not count as usage


def test_shared_client_asks_which_firm(w):
    r = grant(w, w["c2"], 10)
    assert r.status_code == 409 and "2 CA firms" in r.json()["detail"]
    r = grant(w, w["c2"], 10, firm_id=w["b"]["id"]).json()
    assert r["credited_business_id"] == w["b"]["id"] and r["balance"] == 10


def test_firm_pick_direct(w):
    assert grant(w, w["a"]["id"], 5).json()["balance"] == 35


def test_migration_idempotent_and_resumable(w):
    import ai_acct

    DB.ai_wallets.update_one({"business_id": w["c1"]}, {"$set": {"balance": 12}}, upsert=True)
    DB.ai_wallets.update_one({"business_id": w["c2"]}, {"$set": {"balance": 7}}, upsert=True)

    async def run():
        await ai_acct.migrate_client_credits()
        await ai_acct.migrate_client_credits()
    loop = asyncio.new_event_loop()
    loop.run_until_complete(run())
    assert bal(w["c1"]) == 0 and bal(w["a"]["id"]) == 47
    assert DB.ai_credit_log.count_documents({"client_bid": w["c1"], "kind": "moved_in"}) == 1
    assert DB.audit_logs.count_documents({"entity": "ai_credits", "action": "move_to_firm", "entity_id": w["c1"]}) == 1
    assert bal(w["c2"]) == 7  # shared client: left for Super Admin to choose
    # crash after zeroing but before crediting -> resumed exactly once
    DB.ai_wallets.update_one({"business_id": w["c1"]}, {"$set": {"balance": 0, "move_pending": {"move_id": "TESTMOVE", "firm_id": w["a"]["id"], "credits": 3}}})
    loop.run_until_complete(run())
    loop.close()
    assert bal(w["a"]["id"]) == 50 and DB.ai_credit_log.count_documents({"ref": "TESTMOVE", "kind": "moved_in"}) == 1
    assert "move_pending" not in DB.ai_wallets.find_one({"business_id": w["c1"]})


def test_stranded_list_and_move(w):
    d = requests.get(f"{API}/super/ai", headers=w["S"]).json()
    row = next(x for x in d["stranded"] if x["business_id"] == w["c2"])
    assert row["balance"] == 7 and len(row["firms"]) == 2
    bad = requests.post(f"{API}/super/ai/move", headers=w["S"], json={"client_bid": w["c2"], "firm_id": w["a"]["id"] + "x"})
    assert bad.status_code == 400
    r = requests.post(f"{API}/super/ai/move", headers=w["S"], json={"client_bid": w["c2"], "firm_id": w["b"]["id"]}).json()
    assert r["moved"] == 7 and r["balance"] == 17 and bal(w["c2"]) == 0
    assert requests.post(f"{API}/super/ai/move", headers=w["S"], json={"client_bid": w["c2"], "firm_id": w["b"]["id"]}).json()["moved"] == 0
