import time, uuid, requests, json
API = open('/app/frontend/.env').read().split("REACT_APP_BACKEND_URL=")[1].split()[0] + "/api"
em = f"r25ca{uuid.uuid4().hex[:6]}@test.in"
r = requests.post(f"{API}/auth/signup", json={"business_name": "R25 Probe CA Firm", "name": "CA Smoke", "email": em, "password": "Test@1234", "state": "27-Maharashtra", "industry_type": "services"}).json()
H = {"Authorization": f"Bearer {r['token']}"}
home = r["user"]["business_id"]
c = requests.post(f"{API}/ca/clients", headers=H, json={"business_name": "R25 Probe Client", "business_type": "proprietorship", "state": "27-Maharashtra"}).json()
bid = c["id"]
print("client", bid)
up = lambda: requests.post(f"{API}/ca/clients/{bid}/ai/docs", headers=H, files=[("files", ("inv.pdf", open("/app/backend/tests/r25_inv.pdf", "rb"), "application/pdf"))])
x = up(); print("no credits:", x.status_code, x.text[:150])
sa = requests.post(f"{API}/auth/login", json={"email": "admin@easybooks.in", "password": "Admin@123"}).json()
S = {"Authorization": f"Bearer {sa['token']}"}
print("grant", requests.post(f"{API}/super/ai/credits", headers=S, json={"business_id": home, "credits": 50, "reference": "CASH-1", "amount": 49}).json())
x = up(); print("upload", x.status_code, x.json())
for _ in range(40):
    d = requests.get(f"{API}/ca/clients/{bid}/ai/docs", headers=H).json()
    if d[0]["status"] != "processing":
        break
    time.sleep(2)
print("doc", {k: d[0].get(k) for k in ("status", "doc_type", "entries", "summary", "error")})
es = requests.get(f"{API}/ca/clients/{bid}/ai/entries", headers=H).json()
for e in es:
    print("entry", e["status"], json.dumps(e["plan"])[:400], e["issues"])
i = requests.post(f"{API}/ca/clients/{bid}/ai/instruct", headers=H, json={"text": "Treat all transactions of Sharma Electricals as purchase of electrical goods, ledger 'Purchase - Electricals' under purchase accounts"}).json()
print("instruct", json.dumps(i)[:700])
es = requests.get(f"{API}/ca/clients/{bid}/ai/entries", headers=H).json()
for e in es:
    print("entry2", e["status"], e["plan"].get("account"), e["plan"].get("party"), e["issues"])
    if e["status"] == "review":
        p = e["plan"]
        body = {"voucher_type": p["voucher_type"], "date": p["date"], "amount": p["amount"], "taxable": p["taxable"], "gst_rate": p["gst_rate"], "gst_type": p["gst_type"],
                "narration": p["narration"], "reference_no": p["reference_no"], "party": p.get("party"), "account": p.get("account"), "confirmed": True}
        ee = requests.put(f"{API}/ca/clients/{bid}/ai/entries/{e['id']}", headers=H, json=body); print("edit", ee.status_code, ee.json().get("status") if ee.ok else ee.text)
    a = requests.post(f"{API}/ca/clients/{bid}/ai/entries/{e['id']}/approve", headers=H); print("approve", a.status_code, a.text[:200])
s = requests.get(f"{API}/ca/clients/{bid}/ai/summary", headers=H).json()
print("summary", json.dumps({k: s[k] for k in ("entries", "ledgers_created", "tb_difference", "ready_for_final", "credits")}))
print("wallet", json.dumps(requests.get(f"{API}/ai/wallet", headers=H).json()["per_client"]))
print("HOME", home, "CLIENT", bid, "EMAIL", em)
