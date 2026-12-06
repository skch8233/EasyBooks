"""UI setup for Round 27B final pass: fresh firm (own books: overdue customer + sales invoice) + CA client. `cleanup` arg deletes by id."""
import json
import os
import sys
import uuid

import requests
from pymongo import MongoClient

API = os.environ["REACT_APP_BACKEND_URL"].rstrip("/") + "/api"
_env = dict(l.strip().split("=", 1) for l in open("/app/backend/.env") if "=" in l)
DB = MongoClient(_env["MONGO_URL"].strip('"'))[_env["DB_NAME"].strip('"')]
F = "/tmp/r27bfui.json"

if len(sys.argv) > 1 and sys.argv[1] == "cleanup":
    d = json.load(open(F))
    for col in DB.list_collection_names():
        DB[col].delete_many({"business_id": {"$in": d["bids"]}})
    DB.businesses.delete_many({"id": {"$in": d["bids"]}})
    DB.users.delete_many({"email": {"$in": d["emails"]}})
    print("cleaned", d["bids"])
    sys.exit(0)

U = uuid.uuid4().hex[:6]
em = f"t27bfui{U}@test.in"
r = requests.post(f"{API}/auth/signup", json={"business_name": f"TEST_27BF UI Firm {U}", "name": "Owner", "email": em, "password": "Test@1234",
                                              "state": "27-Maharashtra", "industry_type": "services"}).json()
s = requests.Session(); s.headers.update({"Authorization": f"Bearer {r['token']}"})
L = {l["group"]: l for l in s.get(f"{API}/ledgers").json()}
cust = s.post(f"{API}/ledgers", json={"name": f"TEST Cust {U}", "group": "sundry_debtors", "phone": "9876543210", "email": "cust@test.in", "credit_days": 1}).json()
v = s.post(f"{API}/vouchers", json={"voucher_type": "sales", "date": "2026-04-05", "party_ledger_id": cust["id"], "account_ledger_id": L["sales"]["id"], "gst_type": "intra",
                                    "items": [{"name": "Svc", "qty": 1, "rate": 1000, "gst_rate": 18, "unit": "Nos"}]}).json()
tdsp = s.post(f"{API}/ledgers", json={"name": f"TEST Contractor {U}", "group": "sundry_creditors", "tds_section": "194C", "pan": "ABCDE1234F"}).json()
c = s.post(f"{API}/ca/clients", json={"business_name": f"TEST_27BF UI Client {U}", "state": "Maharashtra", "business_type": "proprietorship"}).json()
d = {"email": em, "client": c["id"], "cust": cust["id"], "cust_name": cust["name"], "voucher": v["id"], "contractor": tdsp["id"], "contractor_name": tdsp["name"],
     "bids": [r["user"]["business_id"], c["id"]], "emails": [em]}
json.dump(d, open(F, "w"))
print(json.dumps(d))
