"""UI seed for Round 33: CA firm admin + accountant staff; staff has a pending deletion request; admin has 2 clients. Prints JSON."""
import json
import os
import sys

import requests

sys.path.insert(0, os.path.dirname(__file__))
import test_round32a_client_deletion as t  # noqa: E402

s, u = t.signup("ui33")
cl = [t.client(s, n) for n in ("Alpha", "Beta")]
staff = f"t33staff{t.U}@test.in"
s.post(f"{t.API}/users", json={"name": "Staff Acct", "email": staff, "password": "Staff@1234", "role": "accountant"})
st = requests.Session()
st.headers.update({"Authorization": f"Bearer {requests.post(f'{t.API}/auth/login', json={'email': staff, 'password': 'Staff@1234'}).json()['token']}"})
sb = st.post(f"{t.API}/ca/clients", json={"business_name": f"TEST_32 StaffClient {t.U}", "state": "Maharashtra"}).json()["id"]
req = st.post(f"{t.API}/ca/clients/{sb}/deletion-request", json=t.REQ).json()
print(json.dumps({"admin": {"email": u["email"], "password": "Test@1234"}, "staff": {"email": staff, "password": "Staff@1234"},
                  "admin_clients": cl, "staff_client": sb, "pending_request": req["number"], "bids": t.CREATED["bids"] + [sb]}))
