"""Round 26 UI setup: creates TEST_R26UI retail + wholesale businesses with expiry fixtures; writes /tmp/r26ui.json. Run with 'cleanup' arg to delete."""
import json
import os
import sys
import uuid
from datetime import date, timedelta

import requests
from pymongo import MongoClient

API = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/") + "/api"
DB = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
D = lambda n: (date.today() + timedelta(days=n)).isoformat()

if len(sys.argv) > 1 and sys.argv[1] == "cleanup":
    d = json.load(open("/tmp/r26ui.json"))
    ids = [d["r"]["bid"], d["w"]["bid"]]
    for c in DB.list_collection_names():
        DB[c].delete_many({"business_id": {"$in": ids}})
    DB.businesses.delete_many({"id": {"$in": ids}})
    DB.users.delete_many({"email": {"$in": [d["r"]["em"], d["w"]["em"]]}})
    print("cleaned", ids)
    sys.exit()


def biz(ind):
    em = f"r26ui{ind[:3]}{uuid.uuid4().hex[:6]}@test.in"
    r = requests.post(f"{API}/auth/signup", json={"business_name": f"TEST_R26UI {ind}", "name": "O", "email": em, "password": "Test@1234",
                                                  "state": "27-Maharashtra", "industry_type": ind}).json()
    return {"H": {"Authorization": f"Bearer {r['token']}"}, "bid": r["user"]["business_id"], "em": em, "pw": "Test@1234", "token": r["token"]}


r, w = biz("retail"), biz("wholesale")
ids = {}
for n, d, mrp in [("TEST_Fresh Milk", 60, 0), ("TEST_Paneer", 10, 0), ("TEST_Curd", 60, 0)]:
    ids[n] = requests.post(f"{API}/stock-items", headers=r["H"], json={"name": n, "sale_rate": 50, "gst_rate": 5, "opening_qty": 20, "opening_rate": 30, "expiry_date": D(d)}).json()["id"]
requests.put(f"{API}/stock-items/{ids['TEST_Curd']}/expiry", headers=r["H"], json={"expiry_date": D(-2)})
for n in ["TEST_Old Soap", "TEST_Old Oil", "TEST_Old Rice"]:
    iid = str(uuid.uuid4())
    DB.stock_items.insert_one({"id": iid, "business_id": r["bid"], "name": n, "name_lower": n.lower(), "unit": "Nos", "gst_rate": 0, "sale_rate": 40,
                               "opening_qty": 5, "opening_rate": 20, "reorder_level": 0, "active": True})
    ids[n] = iid
r.pop("H"); w.pop("H")
json.dump({"r": r, "w": w, "ids": ids, "curd_exp": D(-2)}, open("/tmp/r26ui.json", "w"))
print(json.dumps({"r": r["em"], "w": w["em"], "ids": ids}))
