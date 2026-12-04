"""Round 25 UI setup (not a pytest file): CA firm 'R25 UI CA' + client + credits + viewer. Prints JSON. Clean up with --cleanup <json>."""
import json
import os
import sys
import uuid

import requests
from pymongo import MongoClient

API = open("/app/frontend/.env").read().split("REACT_APP_BACKEND_URL=")[1].split()[0].rstrip("/") + "/api"
_env = dict(l.strip().split("=", 1) for l in open("/app/backend/.env") if "=" in l)
DB = MongoClient(_env["MONGO_URL"].strip('"'))[_env["DB_NAME"].strip('"')]

if len(sys.argv) > 2 and sys.argv[1] == "--cleanup":
    d = json.load(open(sys.argv[2]))
    ids = [d["home"], d["bid"], d["vhome"]]
    for col in DB.list_collection_names():
        DB[col].delete_many({"business_id": {"$in": ids}})
    DB.memberships.delete_many({"user_id": {"$in": [d["uid"], d["vuid"]]}})
    DB.businesses.delete_many({"id": {"$in": ids}})
    DB.users.delete_many({"email": {"$in": [d["email"], d["vemail"]]}})
    print("cleaned", ids)
    sys.exit()


def signup(name):
    em = f"r25ui{uuid.uuid4().hex[:6]}@test.in"
    j = requests.post(f"{API}/auth/signup", json={"business_name": name, "name": "R25 UI User", "email": em, "password": "Test@1234", "state": "27-Maharashtra", "industry_type": "services"}).json()
    return j, em


j, em = signup("R25 UI CA")
H = {"Authorization": f"Bearer {j['token']}"}
c = requests.post(f"{API}/ca/clients", headers=H, json={"business_name": "R25 UI Client", "business_type": "proprietorship", "state": "27-Maharashtra"}).json()
S = {"Authorization": "Bearer " + requests.post(f"{API}/auth/login", json={"email": "admin@easybooks.in", "password": "Admin@123"}).json()["token"]}
requests.post(f"{API}/super/ai/credits", headers=S, json={"business_id": j["user"]["business_id"], "credits": 20, "reference": "R25UI-NEFT", "amount": 20})
v, vem = signup("R25 UI Viewer Home")
DB.memberships.insert_one({"user_id": v["user"]["id"], "business_id": c["id"], "role": "viewer", "added_by": j["user"]["id"], "added_at": "2026-12-01"})
out = {"email": em, "password": "Test@1234", "home": j["user"]["business_id"], "uid": j["user"]["id"], "bid": c["id"],
       "vemail": vem, "vuid": v["user"]["id"], "vhome": v["user"]["business_id"]}
json.dump(out, open("/tmp/r25ui.json", "w"))
print(json.dumps(out))
