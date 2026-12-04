"""Round 25d UI setup (not pytest): CA firm + client + 20 credits + firm viewer with client access + 2 draft entries. --cleanup <json> removes it."""
import json
import sys
import uuid

import requests
from pymongo import MongoClient

API = open("/app/frontend/.env").read().split("REACT_APP_BACKEND_URL=")[1].split()[0].rstrip("/") + "/api"
_env = dict(l.strip().split("=", 1) for l in open("/app/backend/.env") if "=" in l)
DB = MongoClient(_env["MONGO_URL"].strip('"'))[_env["DB_NAME"].strip('"')]

if len(sys.argv) > 2 and sys.argv[1] == "--cleanup":
    d = json.load(open(sys.argv[2]))
    ids = [d["home"], d["bid"]]
    for col in DB.list_collection_names():
        DB[col].delete_many({"business_id": {"$in": ids}})
    DB.memberships.delete_many({"business_id": {"$in": ids}})
    DB.businesses.delete_many({"id": {"$in": ids}})
    DB.users.delete_many({"email": {"$in": [d["email"], d["vemail"]]}})
    print("cleaned", ids)
    sys.exit()

t = uuid.uuid4().hex[:5]
em, vem = f"r25dui{t}@test.in", f"r25duiv{t}@test.in"
j = requests.post(f"{API}/auth/signup", json={"business_name": f"TEST_R25D UI CA {t}", "name": "R25D CA", "email": em, "password": "Test@1234", "state": "27-Maharashtra", "industry_type": "services"}).json()
H = {"Authorization": f"Bearer {j['token']}"}
c = requests.post(f"{API}/ca/clients", headers=H, json={"business_name": f"TEST_R25D UI Verma Textiles {t}", "business_type": "proprietorship", "state": "27-Maharashtra"}).json()
S = {"Authorization": "Bearer " + requests.post(f"{API}/auth/login", json={"email": "admin@easybooks.in", "password": "Admin@123"}).json()["token"]}
requests.post(f"{API}/super/ai/credits", headers=S, json={"business_id": j["user"]["business_id"], "credits": 20, "reference": "TEST_R25D-UI", "amount": 0})
v = requests.post(f"{API}/users", headers=H, json={"name": "TEST R25D Viewer", "email": vem, "password": "Test@1234", "role": "viewer"}).json()
DB.memberships.insert_one({"user_id": v["id"], "business_id": c["id"], "role": "viewer", "added_by": j["user"]["id"], "added_at": "2026-12-01"})
ids = []
for src in ({"seller": "Woodcraft Furniture", "type": "purchase"}, {}):
    eid = str(uuid.uuid4())
    ids.append(eid)
    DB.ai_entries.insert_one({"id": eid, "business_id": c["id"], "doc_id": None, "source": src, "created_at": "2026-12-01",
                              "plan": {"voucher_type": "purchase", "date": "2026-07-15", "amount": 0, "taxable": 0, "tax": 0, "gst_type": "none", "gst_rate": 0, "narration": "TEST draft", "reference_no": f"UI-{eid[:5]}"},
                              "issues": [{"level": "block", "msg": "Amount is missing"}], "status": "review", "confirmed": False, "history": []})
out = {"email": em, "password": "Test@1234", "home": j["user"]["business_id"], "bid": c["id"], "vemail": vem, "drafts": ids}
json.dump(out, open("/tmp/r25dui.json", "w"))
print(json.dumps(out))
