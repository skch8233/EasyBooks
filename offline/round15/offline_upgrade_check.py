"""Seeds an offline v1.0.29 database (run against the OLD build) and later checks it after the upgrade. Usage: offline_upgrade_check.py seed|check <port>"""
import json
import sys

import requests

mode, port = sys.argv[1], sys.argv[2]
API = f"http://127.0.0.1:{port}/api"
STATE = "/tmp/offline_upgrade_state.json"
PW = "Start@2026"


def sess(password=None):
    r = requests.post(f"{API}/offline/session", json={"password": password} if password else {})
    return r


if mode == "seed":
    r = sess()
    assert r.status_code == 200, r.text
    s = requests.Session()
    s.headers.update({"Authorization": f"Bearer {r.json()['token']}"})
    bid = r.json()["user"]["business_id"]
    cash = s.post(f"{API}/ledgers", json={"name": "UPG Customer", "group": "sundry_debtors", "opening_balance": 5000}).json()
    sales = next(l for l in s.get(f"{API}/ledgers").json() if l["name"].lower().startswith("sales"))
    fy = s.get(f"{API}/financial-years").json()
    d = (fy[0]["start_date"] if isinstance(fy, list) and fy else "2026-04-01")
    v = s.post(f"{API}/vouchers", json={"voucher_type": "journal", "date": d, "narration": "upgrade check", "entries": [
        {"ledger_id": cash["id"], "debit": 1180, "credit": 0}, {"ledger_id": sales["id"], "debit": 0, "credit": 1180}]})
    assert v.status_code == 200, v.text
    client = s.post(f"{API}/ca/clients", json={"business_name": "UPG Client Pvt Ltd", "state": "Maharashtra"})
    lock = s.post(f"{API}/offline/password", json={"current_password": "", "new_password": PW})
    assert lock.status_code == 200, lock.text
    lic = requests.get(f"{API}/offline/status").json()
    json.dump({"bid": bid, "voucher": v.json()["id"], "ledger": cash["id"], "client": client.json().get("id"), "recovery": lock.json()["recovery_code"], "licence": lic}, open(STATE, "w"))
    print("seeded", bid)
else:
    st = json.load(open(STATE))
    assert sess().status_code in (401, 403), "start-up password must still be required"
    assert sess("Wrong@1111").status_code in (401, 403)
    r = sess(PW)
    assert r.status_code == 200, r.text
    s = requests.Session()
    s.headers.update({"Authorization": f"Bearer {r.json()['token']}"})
    assert r.json()["user"]["business_id"] == st["bid"]
    assert s.get(f"{API}/settings").status_code == 200
    vs = s.get(f"{API}/vouchers").json()
    vs = vs.get("items", vs) if isinstance(vs, dict) else vs
    assert any(x["id"] == st["voucher"] for x in vs), "old voucher missing"
    led = next(l for l in s.get(f"{API}/ledgers").json() if l["id"] == st["ledger"])
    assert led["opening_balance"] == 5000
    bl = s.get(f"{API}/ca/businesses").json()
    assert "UPG Client" in json.dumps(bl), "CA client missing"
    lic = requests.get(f"{API}/offline/status").json()
    print("licence before:", st["licence"])
    print("licence after :", lic)
    assert lic["status"] == st["licence"]["status"] and lic["ends_at"] == st["licence"]["ends_at"] and lic["machine_id"] == st["licence"]["machine_id"]
    for path in ("/stock-locations", "/industry", "/share-earn", "/ca/deletion-requests", "/migration", "/search?q=UPG", "/auth/captcha"):
        print(path, s.get(f"{API}{path}").status_code)
    print("UPGRADE CHECK PASSED")
