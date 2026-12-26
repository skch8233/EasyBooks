"""Round 49 UI setup: wholesale + construction businesses with GSTIN, party ledgers, sales/credit/debit notes, ERP credit note. -> /tmp/r49.json. 'clean' deletes."""
import json
import random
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
    d = json.load(open("/tmp/r49.json"))
    bids = [x["bid"] for x in d.values()]
    for c in DB.list_collection_names():
        DB[c].delete_many({"business_id": {"$in": bids}})
    DB.businesses.delete_many({"id": {"$in": bids}})
    DB.users.delete_many({"business_id": {"$in": bids}})
    print("cleaned", bids)
    sys.exit()

U = uuid.uuid4().hex[:6]
T = date.today().isoformat()
out = {}
for ind, st, g in [("wholesale", "27-Maharashtra", "27AAPFU0939F1ZV"), ("construction", "29-Karnataka", "29AAACR5055K1Z3")]:
    em = f"r49ui{ind[:4]}{U}@test.in"
    r = requests.post(f"{API}auth/signup", json={"business_name": f"TEST_R49UI {ind} {U}", "name": "Owner", "email": em, "password": "Test@1234",
                                               "phone": f"9{random.randint(100000000, 999999999)}", "state": st, "gstin": g, "industry_type": ind, "industry_mode": "complete"})
    assert r.status_code == 200, r.text
    h = {"Authorization": f"Bearer {r.json()['token']}"}
    bid = r.json()["user"]["business_id"]
    S = lambda m, p, **k: requests.request(m, API + p, headers=h, **k)
    s = S("GET", "settings").json()
    if not s.get("address"):
        S("PUT", "settings", json={**{k: v for k, v in s.items() if k not in ("id", "business_id", "_id")}, "address": "12 MG Road"})
    reg = S("POST", "ledgers", json={"name": "TEST_Reg Party", "group": "sundry_debtors", "gstin": "07AAACR5055K1Z9", "state": "07-Delhi", "address": "5 Connaught Place, New Delhi", "phone": "9876543210"}).json()
    sup = S("POST", "ledgers", json={"name": "TEST_Sup Party", "group": "sundry_creditors", "gstin": "33AAACR6013K1ZM", "state": "33-Tamil Nadu", "address": "9 Ring Rd, Chennai"}).json()
    un = S("POST", "ledgers", json={"name": "TEST_Unreg Party", "group": "sundry_debtors", "address": "Shop 2, Local Market", "state": st}).json()
    print([x.get("detail") for x in (reg, sup, un)])
    L = {l["name"]: l["id"] for l in S("GET", "ledgers").json()}
    it = [{"description": "TEST Steel rod", "hsn": "7214", "qty": 2, "unit": "kg", "rate": 30000, "gst_rate": 18}]
    vs = {}
    for vt, p, acct in [("sales", "TEST_Reg Party", "Sales"), ("credit_note", "TEST_Reg Party", "Sales"), ("debit_note", "TEST_Sup Party", "Purchase")]:
        v = S("POST", "vouchers", json={"voucher_type": vt, "date": T, "narration": f"TEST_{vt}", "party_ledger_id": L[p], "account_ledger_id": L[acct], "gst_type": "inter", "items": it})
        assert v.status_code == 200, v.text
        vs[vt] = v.json()["voucher_no"]
    erp = {}
    if ind == "construction":
        c = S("POST", "erp/parties", json={"kind": "client", "company_name": "TEST_ERP Client", "gstin": "07AAACR5055K1Z9", "state": "07-Delhi", "address": "7 Janpath, New Delhi"})
        print("party", c.status_code, c.text[:200])
        if c.status_code == 200:
            i = S("POST", "erp/invoices", json={"date": T, "client_id": c.json()["id"], "items": [{"description": "TEST work", "hsn": "9954", "qty": 1, "rate": 10000, "gst_rate": 18}]})
            print("inv", i.status_code, i.text[:200])
            if i.status_code == 200:
                f = S("POST", f"erp/invoices/{i.json()['id']}/finalize")
                print("fin", f.status_code, f.text[:150])
                n = S("POST", f"erp/invoices/{i.json()['id']}/notes", json={"kind": "credit", "date": T, "reason": "TEST discount", "items": [{"description": "TEST disc", "hsn": "9954", "qty": 1, "rate": 1000, "gst_rate": 18}]})
                print("note", n.status_code, n.text[:200])
                if n.status_code == 200:
                    erp = {"note_voucher": n.json()["voucher_no"]}
    out[ind] = {"email": em, "password": "Test@1234", "bid": bid, "token": r.json()["token"], "vouchers": vs, **erp}
json.dump(out, open("/tmp/r49.json", "w"), indent=1)
print(json.dumps({k: {kk: vv for kk, vv in v.items() if kk != "token"} for k, v in out.items()}, indent=1))
