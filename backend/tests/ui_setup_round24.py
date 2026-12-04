# UI setup for Round 24 manufacturing UI test: logs in the TEST_ UI business and creates raw/scrap items + vendor; also a TEST_ services business for add-on UI
import json, sys, uuid, requests
API = open("/app/frontend/.env").read().split("REACT_APP_BACKEND_URL=")[1].split()[0].rstrip("/") + "/api"
em = sys.argv[1]
tok = requests.post(f"{API}/auth/login", json={"email": em, "password": "Test@1234"}).json()["token"]
s = requests.Session(); s.headers.update({"Authorization": f"Bearer {tok}"})
mk = lambda **k: s.post(f"{API}/stock-items", json=k).json()
out = {"mfg_token": tok}
out["steel"] = mk(name="Steel sheet", unit="Kg", item_type="raw", opening_qty=1000, opening_rate=60)["id"]
out["paint"] = mk(name="Paint", unit="Ltr", item_type="raw", opening_qty=50, opening_rate=200)["id"]
out["scrap"] = mk(name="Steel scrap", unit="Kg", item_type="scrap", sale_rate=20)["id"]
out["vendor"] = s.post(f"{API}/erp/parties", json={"kind": "vendor", "company_name": "TEST Coater", "state": "27-Maharashtra"}).json()["ledger_id"]
r = requests.post(f"{API}/auth/signup", json={"business_name": "TEST_R24UI Services", "name": "Svc", "email": f"test_r24ui_svc_{uuid.uuid4().hex[:6]}@test.in", "password": "Test@1234", "state": "27-Maharashtra", "industry_type": "services", "industry_mode": "complete"}).json()
out["svc_token"] = r["token"]; out["svc_bid"] = r["user"]["business_id"]
r = requests.post(f"{API}/auth/signup", json={"business_name": "TEST_R24UI Billing", "name": "Bil", "email": f"test_r24ui_bil_{uuid.uuid4().hex[:6]}@test.in", "password": "Test@1234", "state": "27-Maharashtra", "industry_type": "wholesale", "industry_mode": "billing"}).json()
out["bil_token"] = r["token"]; out["bil_bid"] = r["user"]["business_id"]
out["mfg_bid"] = s.get(f"{API}/auth/me").json().get("business_id")
json.dump(out, open("/tmp/r24ui.json", "w"))
print(json.dumps(out))
