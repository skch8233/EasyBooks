"""Round 27A UI setup (testing agent): services business + accountant, parties, ERP client; writes /tmp/r27ui.json. 'cleanup' arg deletes."""
import json
import os
import sys
import uuid

import requests
from pymongo import MongoClient

API = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/") + "/api"
DB = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]

if len(sys.argv) > 1 and sys.argv[1] == "cleanup":
    d = json.load(open("/tmp/r27ui.json"))
    for c in DB.list_collection_names():
        DB[c].delete_many({"business_id": d["bid"]})
    DB.businesses.delete_many({"id": d["bid"]})
    DB.users.delete_many({"email": {"$in": [d["em"], d["acc"]]}})
    print("cleaned", d["bid"])
    sys.exit()

em, acc = f"t1r27ui{uuid.uuid4().hex[:6]}@test.in", f"t1r27acc{uuid.uuid4().hex[:6]}@test.in"
r = requests.post(f"{API}/auth/signup", json={"business_name": "TEST_R27UI", "name": "Owner", "email": em, "password": "Test@1234", "state": "27-Maharashtra", "industry_type": "services"}).json()
H, bid = {"Authorization": f"Bearer {r['token']}"}, r["user"]["business_id"]
requests.post(f"{API}/users", headers=H, json={"name": "Acc", "email": acc, "password": "Test@1234", "role": "accountant"})
mk = lambda n, g, **kw: requests.post(f"{API}/ledgers", headers=H, json={"name": n, "group": g, **kw}).json()["id"]
ids = {"debtor": mk("TEST_Defaulter Co", "sundry_debtors"), "contractor": mk("TEST_Builder Contractor", "sundry_creditors"),
       "nopan": mk("TEST_NoPan Consultant", "sundry_creditors", tds_section="194J(b)", deductee_type="others")}
cl = requests.post(f"{API}/erp/parties", headers=H, json={"kind": "client", "company_name": "TEST_ERP Client"})
ids["erp_client"] = cl.json() if cl.status_code == 200 else None
json.dump({"bid": bid, "em": em, "acc": acc, "ids": ids}, open("/tmp/r27ui.json", "w"))
print(json.dumps({"em": em, "acc": acc, "ids": ids, "erp": cl.status_code}))
