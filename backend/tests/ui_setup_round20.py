# UI setup for Round 20 (dashboard invoices / optional project). Usage: python ui_setup_round20.py setup|cleanup
import json
import os
import sys
import uuid

import requests
from pymongo import MongoClient

API = os.environ["REACT_APP_BACKEND_URL"].rstrip("/") + "/api"
STATE = "/tmp/ui_r20.json"


def signup(tag):
    u = uuid.uuid4().hex[:6]
    email = f"test_r20ui_{tag}_{u}@example.com"
    r = requests.post(f"{API}/auth/signup", json={"name": "TEST UI", "email": email, "password": "secret1", "business_name": f"TEST_R20UI {tag} {u}",
                                                 "industry_type": "services", "industry_mode": "complete"})
    r.raise_for_status()
    s = requests.Session()
    s.headers["Authorization"] = f"Bearer {r.json()['token']}"
    return email, r.json()["user"]["business_id"], s


def setup():
    out = {}
    adm = requests.post(f"{API}/auth/login", json={"email": "admin@easybooks.in", "password": "Admin@123"}).json()["token"]
    a = requests.Session(); a.headers["Authorization"] = f"Bearer {adm}"
    # zero projects
    e, b, s = signup("zero")
    c = s.post(f"{API}/erp/parties", json={"kind": "client", "company_name": "TEST_Zero Client", "state": ""}).json()
    out["zero"] = {"email": e, "bid": b, "client": c["id"]}
    # one project
    e, b, s = signup("one")
    c = s.post(f"{API}/erp/parties", json={"kind": "client", "company_name": "TEST_One Client", "state": ""}).json()
    p = s.post(f"{API}/erp/projects", json={"name": "TEST_Solo Project", "client_id": c["id"], "contract_value": 100000}).json()
    out["one"] = {"email": e, "bid": b, "client": c["id"], "project": p["id"]}
    # multi projects
    e, b, s = signup("multi")
    c = s.post(f"{API}/erp/parties", json={"kind": "client", "company_name": "TEST_Multi Client", "state": ""}).json()
    ps = [s.post(f"{API}/erp/projects", json={"name": f"TEST_Proj {n}", "client_id": c["id"], "contract_value": 50000}).json()["id"] for n in ("Alpha", "Beta", "Gamma")]
    out["multi"] = {"email": e, "bid": b, "client": c["id"], "projects": ps}
    # erp off
    e, b, s = signup("off")
    r = a.put(f"{API}/super/orgs/{b}/config", json={"industry_type": "services", "industry_mode": "complete", "erp": False})
    r.raise_for_status()
    out["off"] = {"email": e, "bid": b}
    json.dump(out, open(STATE, "w"))
    print(json.dumps(out, indent=1))


def cleanup():
    st = json.load(open(STATE))
    bids = [v["bid"] for v in st.values()]
    db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
    for n in db.list_collection_names():
        db[n].delete_many({"id": {"$in": bids}} if n == "businesses" else {"business_id": {"$in": bids}})
    print("cleaned", bids)


if __name__ == "__main__":
    {"setup": setup, "cleanup": cleanup}[sys.argv[1]]()
