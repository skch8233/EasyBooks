"""Round 50 UI setup: two TEST businesses (one with free credits, one with 0 AI credits). -> /tmp/r50.json. 'clean' deletes them."""
import json
import random
import sys
import uuid

import requests
from pymongo import MongoClient

_env = {k: v.strip().strip('"') for k, v in (l.strip().split("=", 1) for l in open("/app/backend/.env") if "=" in l)}
_fe = {k: v.strip() for k, v in (l.strip().split("=", 1) for l in open("/app/frontend/.env") if "=" in l)}
DB = MongoClient(_env["MONGO_URL"])[_env["DB_NAME"]]
API = _fe["REACT_APP_BACKEND_URL"].rstrip("/") + "/api/"

if len(sys.argv) > 1 and sys.argv[1] == "clean":
    d = json.load(open("/tmp/r50.json"))
    bids = [x["bid"] for x in d.values() if x.get("bid")]  # never pass an empty id to delete_many
    for c in DB.list_collection_names():
        DB[c].delete_many({"business_id": {"$in": bids}})
    DB.ai_wallets.delete_many({"business_id": {"$in": bids}})
    DB.businesses.delete_many({"id": {"$in": bids}})
    DB.users.delete_many({"business_id": {"$in": bids}})
    print("cleaned", bids)
    sys.exit()

U = uuid.uuid4().hex[:6]
out = {}
for k in ("main", "empty"):
    em = f"test_r50ui{k}{U}@example.com"
    r = requests.post(API + "auth/signup", json={"business_name": f"TEST_R50UI {k} {U}", "name": "TEST R50 UI", "email": em, "password": "Test@1234",
                                                 "phone": f"9{random.randint(100000000, 999999999)}", "state": "27-Maharashtra", "gstin": "27AAPFU0939F1ZV",
                                                 "industry_type": "wholesale", "industry_mode": "complete"})
    r.raise_for_status()
    tok = r.json()["token"]
    h = {"Authorization": f"Bearer {tok}"}
    me = requests.get(API + "auth/me", headers=h).json()
    requests.get(API + "voice/status", headers=h)
    if k == "empty":
        DB.ai_wallets.update_one({"business_id": me["business_id"]}, {"$set": {"balance": 0}})
    out[k] = {"email": em, "token": tok, "bid": me["business_id"]}
json.dump(out, open("/tmp/r50.json", "w"))
print(json.dumps(out))
