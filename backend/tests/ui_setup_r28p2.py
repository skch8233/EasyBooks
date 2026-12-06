"""UI setup for Round 28 P2 testing: one business (admin+accountant) with ledgers, subgroup, cost centres, open bills. Prints JSON."""
import json
import os
import uuid

import requests

API = os.environ["REACT_APP_BACKEND_URL"].rstrip("/") + "/api"
U = uuid.uuid4().hex[:5]
H = {"X-Test-Run": os.environ.get("PYTEST_RUN_TAG", "ui-r28p2")}


def signup(tag):
    em = f"ui28p2{tag}{U}@test.in"
    r = requests.post(f"{API}/auth/signup", headers=H, json={"business_name": f"TEST_UI28P2 {tag} {U}", "name": "Owner", "email": em, "password": "Test@1234",
                                                             "state": "27-Maharashtra", "industry_type": "services"}).json()
    s = requests.Session()
    s.headers.update({"Authorization": f"Bearer {r['token']}", **H})
    return s, em, r["user"]["business_id"]


s, em, bid = signup("main")
acc = f"ui28p2acc{U}@test.in"
s.post(f"{API}/users", json={"name": "Accy", "email": acc, "password": "Test@1234", "role": "accountant"})
L = {l["system_key"] or l["name"]: l for l in s.get(f"{API}/ledgers").json()}
fy = [f for f in s.get(f"{API}/financial-years").json() if f.get("is_active")][0]
d = fy["start_date"][:8] + "10"
sg = s.post(f"{API}/subgroups", json={"name": f"Office Exp {U}", "parent_group": "indirect_expense"}).json()
rent = s.post(f"{API}/ledgers", json={"name": f"Rent {U}", "group": "indirect_expense", "subgroup_id": sg["id"]}).json()
cust = s.post(f"{API}/ledgers", json={"name": f"Cust {U}", "group": "sundry_debtors"}).json()
sup = s.post(f"{API}/ledgers", json={"name": f"Supp {U}", "group": "sundry_creditors"}).json()
cat = s.post(f"{API}/cost-categories", json={"name": f"Branches {U}"}).json()
cc = s.post(f"{API}/cost-centres", json={"name": f"Pune {U}", "category_id": cat["id"]}).json()
bills = []
for amt in (1000, 2000):
    bills.append(s.post(f"{API}/vouchers", json={"voucher_type": "journal", "date": d, "entries": [{"ledger_id": cust["id"], "debit": amt}, {"ledger_id": L["sales"]["id"], "credit": amt}]}).json()["voucher_no"])
pb = s.post(f"{API}/vouchers", json={"voucher_type": "journal", "date": d, "entries": [{"ledger_id": rent["id"], "debit": 3000}, {"ledger_id": sup["id"], "credit": 3000}]}).json()
p = s.post(f"{API}/vouchers", json={"voucher_type": "payment", "date": d, "entries": [{"ledger_id": rent["id"], "debit": 777}, {"ledger_id": L["cash"]["id"], "credit": 777}]}).json()
# second business for year-close UI test
s2, em2, bid2 = signup("close")
L2 = {l["system_key"] or l["name"]: l for l in s2.get(f"{API}/ledgers").json()}
fy2 = [f for f in s2.get(f"{API}/financial-years").json() if f.get("is_active")][0]
s2.post(f"{API}/ledgers", json={"name": f"Owner Capital {U}", "group": "capital"})
s2.post(f"{API}/vouchers", json={"voucher_type": "journal", "date": fy2["start_date"][:8] + "10", "entries": [{"ledger_id": L2["cash"]["id"], "debit": 5000}, {"ledger_id": L2["sales"]["id"], "credit": 5000}]})
print(json.dumps({"U": U, "admin": em, "acc": acc, "bid": bid, "bid2": bid2, "admin2": em2, "rent": rent["id"], "rent_name": rent["name"], "cust": cust["name"], "sup": sup["name"],
                  "cc": cc["name"], "bills": bills, "pay_no": p["voucher_no"], "pay_id": p["id"], "fy": fy["name"], "sg": sg["name"]}))
