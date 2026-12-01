# Round 23 UI setup: fresh TEST_ Billing Only wholesale business with one finalized invoice (prints email, bid, invoice number)
import os, time, datetime, requests
API = os.environ["REACT_APP_BACKEND_URL"].rstrip("/") + "/api"
em = f"test_r23bo_{int(time.time())}@test.in"
r = requests.post(f"{API}/auth/signup", json={"business_name": "TEST_R23 BO", "name": "TEST Owner", "email": em, "password": "Test@1234",
                                               "state": "27-Maharashtra", "industry_type": "wholesale", "industry_mode": "billing"}).json()
s = requests.Session(); s.headers.update({"Authorization": f"Bearer {r['token']}"})
c = s.post(f"{API}/erp/parties", json={"kind": "client", "company_name": "TEST BO Client", "state": "27-Maharashtra"}).json()
inv = s.post(f"{API}/erp/invoices", json={"date": datetime.date.today().isoformat(), "client_id": c["id"], "template": "gst_goods",
                                          "items": [{"description": "TEST item", "hsn": "9954", "unit": "nos", "qty": 1, "rate": 1000, "discount": 0, "gst_rate": 18}]}).json()
f = s.post(f"{API}/erp/invoices/{inv['id']}/finalize").json()
print(em, r["user"]["business_id"], f.get("number"))
