"""Round 25e: real backend-restart migration check (run manually: python tests/manual_r25e_restart_migration.py)."""
import os, subprocess, time, uuid, requests
from pymongo import MongoClient

API = os.environ["REACT_APP_BACKEND_URL"].rstrip("/") + "/api"
DB = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]


def restart():
    subprocess.run(["sudo", "supervisorctl", "restart", "backend"], check=True)
    for _ in range(60):
        try:
            if requests.get(f"{API}/auth/me", timeout=3).status_code in (401, 403, 200):
                time.sleep(2)
                return
        except Exception:
            pass
        time.sleep(1)


em = f"r25eq{uuid.uuid4().hex[:6]}@test.in"
r = requests.post(f"{API}/auth/signup", json={"business_name": "TEST_R25EQ Firm", "name": "CA Q", "email": em, "password": "Test@1234", "state": "27-Maharashtra", "industry_type": "services"}).json()
H = {"Authorization": f"Bearer {r['token']}"}
fid = r["user"]["business_id"]
cid = requests.post(f"{API}/ca/clients", headers=H, json={"business_name": "TEST_R25EQ Client", "business_type": "proprietorship", "state": "27-Maharashtra"}).json()["id"]
ok = True
try:
    def bal(b):
        return (DB.ai_wallets.find_one({"business_id": b}) or {}).get("balance", 0)
    before = bal(fid)
    DB.ai_wallets.update_one({"business_id": cid}, {"$set": {"balance": 23}}, upsert=True)
    restart()
    a1 = bal(fid); c1 = bal(cid)
    aud = DB.audit_logs.count_documents({"entity": "ai_credits", "action": "move_to_firm", "entity_id": cid})
    print("after restart1: firm", before, "->", a1, "client", c1, "audit", aud)
    ok &= a1 == before + 23 and c1 == 0 and aud == 1
    restart()
    a2 = bal(fid); aud2 = DB.audit_logs.count_documents({"entity": "ai_credits", "action": "move_to_firm", "entity_id": cid})
    print("after restart2: firm", a2, "audit", aud2, "moved_in logs", DB.ai_credit_log.count_documents({"client_bid": cid, "kind": "moved_in"}))
    ok &= a2 == a1 and aud2 == 1
    w = requests.get(f"{API}/ai/wallet", headers=H).json()
    print("wallet:", w["balance"], w["firm_name"], w["can_topup"])
    ok &= w["balance"] == 23 and w["firm_name"] == "TEST_R25EQ Firm"
finally:
    ids = [fid, cid]
    for col in DB.list_collection_names():
        DB[col].delete_many({"business_id": {"$in": ids}})
    DB.audit_logs.delete_many({"entity_id": {"$in": ids}})
    DB.businesses.delete_many({"id": {"$in": ids}})
    DB.users.delete_many({"email": em})
print("RESULT:", "PASS" if ok else "FAIL")
