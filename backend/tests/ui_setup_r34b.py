"""UI seed for Round 34 Part 2: paid referrer with 2 referrals (1 rewarded), a saved bank and one submitted claim; plus a trial user. Prints JSON."""
import json
import os
import sys
import uuid

sys.path.insert(0, os.path.dirname(__file__))
import conftest  # noqa: E402

conftest.pytest_configure(object())
import requests  # noqa: E402

API = os.environ["REACT_APP_BACKEND_URL"].rstrip("/") + "/api"
U = uuid.uuid4().hex[:5]
sup = requests.Session()
sup.headers.update({"Authorization": f"Bearer {requests.post(f'{API}/auth/login', json={'email': 'admin@easybooks.in', 'password': 'Admin@123'}).json()['token']}"})


def signup(tag, code=""):
    em = f"r34ui{tag}{U}@test.in"
    r = requests.post(f"{API}/auth/signup", json={"business_name": f"TEST_34UI {tag}", "name": f"CA {tag.title()}", "email": em, "password": "Test@1234",
                                                  "state": "27-Maharashtra", "industry_type": "services", "referral_code": code}).json()
    s = requests.Session()
    s.headers.update({"Authorization": f"Bearer {r['token']}"})
    return s, r["user"]


def pay(bid):
    sup.post(f"{API}/super/orgs/{bid}/extend", json={"period": "year", "amount": 2500, "method": "UPI", "reference": f"UTR{uuid.uuid4().hex[:8]}"})


s, a = signup("ref")
pay(a["business_id"])
code = s.get(f"{API}/share-earn").json()["code"]
_, b = signup("paid", code)
pay(b["business_id"])
_, c = signup("pend", code)
tok = conftest._db()
s.put(f"{API}/share-earn/bank", json={"holder": "CA Ref", "bank_name": "HDFC Bank", "account_no": "50100123456789", "ifsc": "HDFC0000123", "branch": "Andheri"})
cl = s.post(f"{API}/share-earn/redeem", json={"credits": 100}).json()
_, t = signup("trial")
print(json.dumps({"referrer": {"email": a["email"], "password": "Test@1234", "code": code}, "trial_user": {"email": t["email"], "password": "Test@1234"},
                  "referred_paid": b["email"], "referred_pending": c["email"], "claim": cl.get("number"),
                  "bids": [x["business_id"] for x in (a, b, c, t)], "uids": [x["id"] for x in (a, b, c, t)]}))
