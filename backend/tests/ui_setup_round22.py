# Round 22 UI setup helper: create a TEST_ throwaway user and insert reset tokens (valid, expired) for UI testing
import hashlib, json, secrets, sys, uuid
from datetime import datetime, timezone, timedelta
import requests
from pymongo import MongoClient

env = dict(l.strip().split("=", 1) for l in open("/app/backend/.env") if "=" in l)
fenv = dict(l.strip().split("=", 1) for l in open("/app/frontend/.env") if "=" in l)
db = MongoClient(env["MONGO_URL"].strip('"'))[env["DB_NAME"].strip('"')]
API = fenv["REACT_APP_BACKEND_URL"].strip('"').rstrip("/") + "/api"


def tok(uid, minutes=60):
    t = secrets.token_urlsafe(32)
    now = datetime.now(timezone.utc)
    db.password_reset_tokens.insert_one({"token_hash": hashlib.sha256(t.encode()).hexdigest(), "user_id": uid, "used": False,
                                         "created_at": now, "expires_at": now + timedelta(minutes=minutes)})
    return t


if sys.argv[1] == "setup":
    U = uuid.uuid4().hex[:6]
    email = f"test_r22pw_{U}@example.com"
    r = requests.post(f"{API}/auth/signup", json={"name": "TEST PW", "email": email, "password": "OldPw@1",
                                                 "business_name": f"TEST_R22PW {U}", "industry_type": "services", "industry_mode": "billing"})
    u = r.json()["user"]
    print(json.dumps({"email": email, "bid": u["business_id"], "valid": tok(u["id"]), "expired": tok(u["id"], -5)}))
elif sys.argv[1] == "cleanup":
    bids = sys.argv[2:]
    db.password_reset_tokens.delete_many({"user_id": {"$in": [u["id"] for u in db.users.find({"business_id": {"$in": bids}})]}})
    for name in db.list_collection_names():
        if name == "businesses":
            db[name].delete_many({"id": {"$in": bids}})
        else:
            db[name].delete_many({"business_id": {"$in": bids}})
    uids = [u["id"] for u in db.users.find({"business_id": {"$in": bids}})]
    print("cleaned", bids)
