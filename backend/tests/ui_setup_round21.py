# UI setup for Round 21 (CA bank statements). Usage: python ui_setup_round21.py setup|cleanup
import json
import os
import sys
import uuid

import requests
from pymongo import MongoClient

API = os.environ["REACT_APP_BACKEND_URL"].rstrip("/") + "/api"
STATE = "/tmp/ui_r21.json"


def setup():
    u = uuid.uuid4().hex[:6].translate(str.maketrans("0123456789", "ghijklmnop"))
    adm = requests.post(f"{API}/auth/login", json={"email": "admin@easybooks.in", "password": "Admin@123"}).json()["token"]
    a = requests.Session(); a.headers["Authorization"] = f"Bearer {adm}"
    c = a.post(f"{API}/ca/clients", json={"business_name": f"TEST_BankUI_{u}", "state": "Maharashtra", "business_type": "proprietorship"})
    c.raise_for_status()
    bid = c.json()["id"]
    cs = requests.Session(); cs.headers["Authorization"] = f"Bearer {a.post(f'{API}/ca/switch', json={'business_id': bid}).json()['token']}"
    em = f"test_r21ui_v_{u}@example.com"
    r = requests.post(f"{API}/auth/signup", json={"name": "TEST Viewer", "email": em, "password": "secret1", "business_name": f"TEST_R21UIV {u}",
                                                 "industry_type": "services", "industry_mode": "complete"})
    r.raise_for_status()
    cs.post(f"{API}/ca/access", json={"email": em, "role": "viewer"}).raise_for_status()
    # open invoice for matching
    p = cs.post(f"{API}/erp/parties", json={"kind": "client", "company_name": f"TEST Rho{u} Exports", "state": "", "email": f"test_rho_{u}@example.com"}).json()
    inv = cs.post(f"{API}/erp/invoices", json={"date": "2026-11-02", "client_id": p["id"], "items": [{"description": "TEST_w", "hsn": "9954", "unit": "nos", "qty": 1, "rate": 1500, "discount": 0, "gst_rate": 18}]}).json()
    cs.post(f"{API}/erp/invoices/{inv['id']}/finalize")
    out = {"bid": bid, "admin_token": adm, "viewer_email": em, "viewer_bid": r.json()["user"]["business_id"], "u": u, "inv_total": 1770.0, "party": f"TEST RHO{u.upper()} EXPORTS"}
    sys.path.insert(0, os.path.dirname(__file__))
    from test_round21b_bank_extra import sbi
    open("/tmp/ui_sbi.csv", "wb").write(sbi([("03 Nov 2026", f"NEFT CR-ICIC0007-{out['party']}-INV", "", 0, 1770.0),
                                              ("04 Nov 2026", "SMS CHARGES QTR", "", 17.7, 0), ("04 Nov 2026", "SMS CHARGES QTR", "", 17.7, 0),
                                              ("05 Nov 2026", f"UPI/412345678901/TEST VENDOR {u.upper()}/ybl/Payment", "", 2500, 0),
                                              ("06 Nov 2026", "SALARY NOV STAFF", "", 30000, 0), ("07 Nov 2026", "XYZQ MISC", "", 999, 0)]))
    json.dump(out, open(STATE, "w"))
    print(json.dumps(out))


def cleanup():
    st = json.load(open(STATE))
    d = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
    ids = [st["bid"], st["viewer_bid"]]
    for n in d.list_collection_names():
        if n == "businesses":
            d[n].delete_many({"id": {"$in": ids}})
        else:
            d[n].delete_many({"business_id": {"$in": ids}})
    d.users.delete_many({"email": st["viewer_email"]})
    print("cleaned", ids)


if __name__ == "__main__":
    setup() if sys.argv[1] == "setup" else cleanup()
