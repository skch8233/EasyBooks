# Seeds a client + project for the Round 23 UI TEST_ construction account (args: email)
import os, sys, requests
API = os.environ["REACT_APP_BACKEND_URL"].rstrip("/") + "/api"
tok = requests.post(f"{API}/auth/login", json={"email": sys.argv[1], "password": "Test@1234"}).json()["token"]
s = requests.Session(); s.headers.update({"Authorization": f"Bearer {tok}"})
c = s.post(f"{API}/erp/parties", json={"kind": "client", "company_name": "TEST UI PWD", "state": "27-Maharashtra"}).json()
p = s.post(f"{API}/erp/projects", json={"name": "TEST UI School", "client_id": c["id"], "contract_value": 2000000}).json()
v = s.post(f"{API}/erp/parties", json={"kind": "vendor", "company_name": "TEST UI SubCon", "state": "27-Maharashtra"}).json()
print(p["id"], p.get("code"), c["ledger_id"], v.get("ledger_id"), s.get(f"{API}/auth/me").json()["business_id"])
