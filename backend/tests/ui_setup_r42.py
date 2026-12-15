"""Round 42 UI setup: fresh services + hotel + construction businesses (no projects). Writes tokens to /tmp/r42.json. Run with 'clean' to delete them."""
import json
import sys
import uuid

import requests
from pymongo import MongoClient

_env = {k: v.strip().strip('"') for k, v in (l.strip().split("=", 1) for l in open("/app/backend/.env") if "=" in l)}
_fe = {k: v.strip() for k, v in (l.strip().split("=", 1) for l in open("/app/frontend/.env") if "=" in l)}
DB = MongoClient(_env["MONGO_URL"])[_env["DB_NAME"]]
API = _fe["REACT_APP_BACKEND_URL"].rstrip("/") + "/api/"

if len(sys.argv) > 1 and sys.argv[1] == "clean":
    d = json.load(open("/tmp/r42.json"))
    bids = [x["bid"] for x in d.values()]
    for c in DB.list_collection_names():
        DB[c].delete_many({"business_id": {"$in": bids}})
    DB.businesses.delete_many({"id": {"$in": bids}})
    DB.users.delete_many({"email": {"$in": [x["email"] for x in d.values()]}})
    print("cleaned", bids)
    sys.exit()

U = uuid.uuid4().hex[:6]
out = {}
for i, ind in enumerate(["services", "hotel", "construction"]):
    em = f"r42ui{ind[:3]}{U}@test.in"
    r = requests.post(f"{API}auth/signup", json={"business_name": f"TEST_R42UI {ind} {U}", "name": "Owner", "email": em, "password": "Test@1234",
                                                 "state": "27-Maharashtra", "industry_type": ind, "phone": f"9{uuid.uuid4().int % 10**9:09d}"})
    assert r.status_code == 200, r.text
    tok = r.json()["token"]
    out[ind] = {"email": em, "token": tok, "bid": r.json()["user"]["business_id"]}
    s = requests.Session(); s.headers["Authorization"] = f"Bearer {tok}"
    if ind == "services":
        s.post(f"{API}ledgers", json={"name": "Old Client", "group": "sundry_debtors"})
        s.post(f"{API}ledgers", json={"name": "Old Supplier", "group": "sundry_creditors"})
    if ind == "hotel":
        print(s.post(f"{API}hotel/menu", json={"name": "Masala dosa", "price": 120, "code": "400"}).status_code)
        print(s.post(f"{API}hotel/tables", json={"name": "T1"}).status_code)
json.dump(out, open("/tmp/r42.json", "w"))
print(json.dumps({k: v["email"] for k, v in out.items()}))
