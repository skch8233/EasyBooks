"""Iteration 68 UI setup: services, hotel, construction, retail, wholesale + a services firm switched to wholesale with one CA client. Tokens -> /tmp/r68.json. 'clean' deletes them."""
import json
import sys
import uuid
from datetime import date

import requests
from pymongo import MongoClient

_env = {k: v.strip().strip('"') for k, v in (l.strip().split("=", 1) for l in open("/app/backend/.env") if "=" in l)}
_fe = {k: v.strip() for k, v in (l.strip().split("=", 1) for l in open("/app/frontend/.env") if "=" in l)}
DB = MongoClient(_env["MONGO_URL"])[_env["DB_NAME"]]
API = _fe["REACT_APP_BACKEND_URL"].rstrip("/") + "/api/"

if len(sys.argv) > 1 and sys.argv[1] == "clean":
    d = json.load(open("/tmp/r68.json"))
    bids = [x["bid"] for x in d.values()] + [c for x in d.values() for c in x.get("clients", [])]
    for c in DB.list_collection_names():
        DB[c].delete_many({"business_id": {"$in": bids}})
    DB.ca_memberships.delete_many({"home_business_id": {"$in": bids}})
    DB.businesses.delete_many({"id": {"$in": bids}})
    DB.users.delete_many({"email": {"$in": [x["email"] for x in d.values()]}})
    print("cleaned", bids)
    sys.exit()

U = uuid.uuid4().hex[:6]
T = date.today().isoformat()
out = {}
for ind, tag in [("services", "services"), ("hotel", "hotel"), ("construction", "construction"), ("retail", "retail"), ("wholesale", "wholesale"), ("services", "switched")]:
    em = f"r68ui{tag[:4]}{U}@test.in"
    r = requests.post(f"{API}auth/signup", json={"business_name": f"TEST_R68UI {tag} {U}", "name": "Owner", "email": em, "password": "Test@1234",
                                                 "state": "27-Maharashtra", "industry_type": ind, "phone": f"9{uuid.uuid4().int % 10**9:09d}"})
    assert r.status_code == 200, r.text
    tok = r.json()["token"]
    out[tag] = {"email": em, "token": tok, "bid": r.json()["user"]["business_id"], "clients": []}
    s = requests.Session(); s.headers["Authorization"] = f"Bearer {tok}"
    if tag in ("services", "retail"):
        c = s.post(f"{API}ledgers", json={"name": "Old Client", "group": "sundry_debtors"}).json()["id"]
        sales = next(l["id"] for l in s.get(f"{API}ledgers").json() if l["group"] == "sales")
        v = s.post(f"{API}vouchers", json={"voucher_type": "sales", "date": T, "party_ledger_id": c, "account_ledger_id": sales, "gst_type": "intra",
                                           "invoice_no": "CUST-101", "items": [{"description": "Work", "hsn": "9983", "qty": 1, "rate": 1000, "gst_rate": 18}]}).json()
        out[tag]["voucher_id"] = v["id"]; out[tag]["voucher_no"] = v["voucher_no"]
    if tag == "hotel":
        s.post(f"{API}hotel/menu", json={"name": "Masala dosa", "price": 120, "code": "400"})
        s.post(f"{API}hotel/tables", json={"name": "T1"})
    if tag == "switched":
        cid = s.post(f"{API}ca/clients", json={"business_name": f"TEST_R68UI Kept Client {U}"}).json()["id"]
        out[tag]["clients"].append(cid)
        DB.businesses.update_one({"id": out[tag]["bid"]}, {"$set": {"industry_type": "wholesale"}})
json.dump(out, open("/tmp/r68.json", "w"))
print(json.dumps({k: {kk: vv for kk, vv in v.items() if kk != "token"} for k, v in out.items()}))
