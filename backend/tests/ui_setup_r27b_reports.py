"""UI setup for Round 27B reports/messaging/bank-instructions tests: fresh CA business + client + accountant. `cleanup` arg deletes."""
import json
import os
import sys
import uuid

import requests
from pymongo import MongoClient

API = os.environ["REACT_APP_BACKEND_URL"].rstrip("/") + "/api"
_env = dict(l.strip().split("=", 1) for l in open("/app/backend/.env") if "=" in l)
DB = MongoClient(_env["MONGO_URL"].strip('"'))[_env["DB_NAME"].strip('"')]
F = "/tmp/r27bui.json"

if len(sys.argv) > 1 and sys.argv[1] == "cleanup":
    d = json.load(open(F))
    for col in DB.list_collection_names():
        DB[col].delete_many({"business_id": {"$in": d["bids"]}})
    DB.businesses.delete_many({"id": {"$in": d["bids"]}})
    DB.users.delete_many({"email": {"$in": d["emails"]}})
    print("cleaned", d["bids"])
    sys.exit(0)

U = uuid.uuid4().hex[:6]
em, acc = f"t27bui{U}@test.in", f"t27buiacc{U}@test.in"
r = requests.post(f"{API}/auth/signup", json={"business_name": f"QA_TEST_27B UI Firm {U}", "name": "Owner", "email": em, "password": "Test@1234",
                                              "state": "27-Maharashtra", "industry_type": "services"}).json()
s = requests.Session(); s.headers.update({"Authorization": f"Bearer {r['token']}"})
c = s.post(f"{API}/ca/clients", json={"business_name": f"QA_TEST_27B UI Client {U}", "state": "Maharashtra", "business_type": "proprietorship"}).json()
s.post(f"{API}/users", json={"name": "Acc", "email": acc, "password": "Test@1234", "role": "accountant"})
d = {"email": em, "acc": acc, "client": c["id"], "bids": [r["user"]["business_id"], c["id"]], "emails": [em, acc]}
json.dump(d, open(F, "w"))
print(json.dumps(d))
