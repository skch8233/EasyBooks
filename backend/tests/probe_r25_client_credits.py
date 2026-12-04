"""Probe: Super Admin credits to a CA client business must reach the CA firm (run: python tests/probe_r25_client_credits.py)."""
import uuid
import requests

API = open("/app/frontend/.env").read().split("REACT_APP_BACKEND_URL=")[1].split()[0] + "/api"
em = f"r25p{uuid.uuid4().hex[:6]}@test.in"
r = requests.post(f"{API}/auth/signup", json={"business_name": "R25 Probe Firm", "name": "CA P", "email": em, "password": "Test@1234", "state": "27-Maharashtra", "industry_type": "services"}).json()
H = {"Authorization": f"Bearer {r['token']}"}
firm = r["user"]["business_id"]
client = requests.post(f"{API}/ca/clients", headers=H, json={"business_name": "R25 Probe Client", "business_type": "proprietorship", "state": "27-Maharashtra"}).json()["id"]
S = {"Authorization": "Bearer " + requests.post(f"{API}/auth/login", json={"email": "admin@easybooks.in", "password": "Admin@123"}).json()["token"]}
g = requests.post(f"{API}/super/ai/credits", headers=S, json={"business_id": client, "credits": 25, "reference": "PROBE-1", "amount": 25})
print("grant to client:", g.status_code, g.json())
w = requests.get(f"{API}/ai/wallet", headers=H).json()
print("CA wallet balance:", w["balance"])
s = requests.get(f"{API}/ca/clients/{client}/ai/summary", headers=H).json()
print("AI tab balance:", s["credits"]["balance"])
print("FIRM", firm, "CLIENT", client, "EMAIL", em)
