"""Round 27A follow-up UI setup (testing agent): services biz, accountant, TDS-deducted payment, blocked ERP vendor, pending skip. Writes /tmp/r27b.json; 'cleanup' deletes."""
import json
import os
import sys
import uuid
from datetime import date

import requests
from pymongo import MongoClient

API = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/") + "/api"
DB = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
TODAY = date.today().isoformat()

if len(sys.argv) > 1 and sys.argv[1] == "cleanup":
    d = json.load(open("/tmp/r27b.json"))
    for c in DB.list_collection_names():
        DB[c].delete_many({"business_id": d["bid"]})
    DB.businesses.delete_many({"id": d["bid"]})
    DB.users.delete_many({"email": {"$in": [d["em"], d["acc"]]}})
    print("cleaned", d["bid"])
    sys.exit()

em, acc = f"t1r27b{uuid.uuid4().hex[:6]}@test.in", f"t1r27bacc{uuid.uuid4().hex[:6]}@test.in"
r = requests.post(f"{API}/auth/signup", json={"business_name": "QA_TEST_R27B", "name": "Owner", "email": em, "password": "Test@1234", "state": "27-Maharashtra", "industry_type": "services"}).json()
H, bid = {"Authorization": f"Bearer {r['token']}"}, r["user"]["business_id"]
requests.post(f"{API}/users", headers=H, json={"name": "Acc", "email": acc, "password": "Test@1234", "role": "accountant"})
A = {"Authorization": "Bearer " + requests.post(f"{API}/auth/login", json={"email": acc, "password": "Test@1234"}).json()["token"]}
L = {l["group"]: l["id"] for l in requests.get(f"{API}/ledgers", headers=H).json()}
mk = lambda n, g, **kw: requests.post(f"{API}/ledgers", headers=H, json={"name": n, "group": g, **kw}).json()["id"]
con = mk("TEST_Contractor B", "sundry_creditors", tds_section="194C", deductee_type="individual", pan="ABCPE1234F")
chk = requests.post(f"{API}/tds/check", headers=H, json={"date": TODAY, "entries": [{"ledger_id": con, "debit": 40000}, {"ledger_id": L["bank"], "credit": 40000}]}).json()
v = requests.post(f"{API}/vouchers", headers=H, json={"voucher_type": "payment", "date": TODAY, "entries": [{"ledger_id": con, "debit": 40000}, {"ledger_id": L["bank"], "credit": 39600}, {"ledger_id": chk["tds_ledger_id"], "credit": 400}],
                                                 "tds": {"action": "deduct", "section": "194C", "rate": 1, "tds": 400}}).json()
cons = mk("TEST_Consultant B", "sundry_creditors", tds_section="194J(b)", deductee_type="others", pan="ABCDE1234F")
sk = requests.post(f"{API}/vouchers", headers=A, json={"voucher_type": "payment", "date": TODAY, "entries": [{"ledger_id": cons, "debit": 60000}, {"ledger_id": L["bank"], "credit": 60000}],
                                                  "tds": {"action": "skip", "section": "194J(b)", "rate": 10, "tds": 6000, "reason": "Lower deduction certificate"}}).json()
bl = mk("TEST_Blocked Vendor B", "sundry_creditors")
requests.post(f"{API}/ledgers/{bl}/block", headers=H, json={"reason": "Fraud check"})
pb = requests.post(f"{API}/erp/parties", headers=H, json={"kind": "vendor", "company_name": "TEST_Blocked Vendor B"}).json()
pg = requests.post(f"{API}/erp/parties", headers=H, json={"kind": "vendor", "company_name": "TEST_Good Vendor B"}).json()
json.dump({"bid": bid, "em": em, "acc": acc, "vid": v["id"], "vno": v["voucher_no"], "skip": sk.get("voucher_no"), "pb": pb, "pg": pg.get("id")}, open("/tmp/r27b.json", "w"))
print(json.dumps({"em": em, "vid": v["id"], "vno": v["voucher_no"], "skip": sk.get("voucher_no"), "pb_blocked": pb.get("blocked")}))
