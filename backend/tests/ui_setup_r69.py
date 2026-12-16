"""Iteration 69 UI setup: services (itr on, FY 2025-26 figures, custom invoice no), services2 (itr off), construction, hotel. Tokens -> /tmp/r69.json. 'clean' deletes them."""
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
    d = json.load(open("/tmp/r69.json"))
    bids = [x["bid"] for x in d.values()] + sys.argv[2:]
    for c in DB.list_collection_names():
        DB[c].delete_many({"business_id": {"$in": bids}})
    DB.businesses.delete_many({"id": {"$in": bids}})
    DB.users.delete_many({"business_id": {"$in": bids}})
    print("cleaned", bids)
    sys.exit()

U = uuid.uuid4().hex[:6]
T = date.today().isoformat()
out = {}
for ind, tag in [("services", "services"), ("services", "itroff"), ("construction", "construction"), ("hotel", "hotel")]:
    em = f"r69ui{tag[:4]}{U}@test.in"
    r = requests.post(f"{API}auth/signup", json={"business_name": f"TEST_R69UI {tag} {U}", "name": "Owner", "email": em, "password": "Test@1234",
                                                 "state": "27-Maharashtra", "industry_type": ind, "phone": f"9{uuid.uuid4().int % 10**9:09d}"})
    assert r.status_code == 200, r.text
    tok = r.json()["token"]
    out[tag] = {"email": em, "token": tok, "bid": r.json()["user"]["business_id"]}
    s = requests.Session(); s.headers["Authorization"] = f"Bearer {tok}"
    if tag == "services":
        s.put(f"{API}modules", json={"modules": {"itr": True}})
        s.post(f"{API}financial-years", json={"start_year": 2025})
        ls = s.get(f"{API}ledgers").json()
        cash = next(l["id"] for l in ls if l["group"] == "cash"); sales = next(l["id"] for l in ls if l["group"] == "sales")
        exp = s.post(f"{API}ledgers", json={"name": "TEST Rent", "group": "indirect_expense"}).json()["id"]
        for d, dr, cr, a in [("2025-06-01", cash, sales, 1500000), ("2025-07-01", exp, cash, 300000)]:
            s.post(f"{API}vouchers", json={"voucher_type": "journal", "date": d, "narration": "TEST", "entries": [{"ledger_id": dr, "debit": a, "credit": 0}, {"ledger_id": cr, "debit": 0, "credit": a}]})
        c = s.post(f"{API}ledgers", json={"name": "Old Client", "group": "sundry_debtors"}).json()["id"]
        v = s.post(f"{API}vouchers", json={"voucher_type": "sales", "date": T, "party_ledger_id": c, "account_ledger_id": sales, "gst_type": "intra",
                                           "invoice_no": "HSX-4471", "items": [{"description": "Work", "hsn": "9983", "qty": 1, "rate": 1000, "gst_rate": 18}]}).json()
        out[tag]["voucher_id"] = v["id"]; out[tag]["voucher_no"] = v["voucher_no"]
    if tag == "hotel":
        s.post(f"{API}hotel/menu", json={"name": "Masala dosa", "price": 120, "code": "400"})
        s.post(f"{API}hotel/tables", json={"name": "T1"})
json.dump(out, open("/tmp/r69.json", "w"))
print(json.dumps({k: {kk: vv for kk, vv in v.items() if kk != "token"} for k, v in out.items()}))
