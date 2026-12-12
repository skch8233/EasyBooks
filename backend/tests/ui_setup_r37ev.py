"""Seed an Event Management business for UI checks. Prints login."""
import os
import sys
import uuid
from datetime import date

sys.path.insert(0, os.path.dirname(__file__))
import conftest  # noqa: E402

conftest.pytest_configure(object())
import requests  # noqa: E402

API = os.environ["REACT_APP_BACKEND_URL"].rstrip("/") + "/api/"
U = uuid.uuid4().hex[:6]
T = date.today().isoformat()
em = f"r37evui{U}@test.in"
r = requests.post(f"{API}auth/signup", json={"business_name": f"TEST_Utsav Events {U}", "name": "Owner", "email": em, "password": "Test@1234", "state": "27-Maharashtra", "industry_type": "events"})
x = requests.Session()
x.headers.update({"Authorization": f"Bearer {r.json()['token']}"})
L = lambda n, g: x.post(f"{API}ledgers", json={"name": n, "group": g}).json()["id"]
cl, cat, dec = L("Mehta Family", "sundry_debtors"), L("Annapurna Caterers", "sundry_creditors"), L("Bloom Decor", "sundry_creditors")
ev = x.post(f"{API}events", json={"name": "Mehta Wedding", "client_ledger_id": cl, "event_date": T, "venue": "Royal Lawn", "guests": 400, "quoted_amount": 500000,
                                  "budget": [{"category": "Catering", "amount": 300000}, {"category": "Decor", "amount": 100000}]}).json()
x.post(f"{API}events/{ev['id']}/bookings", json={"vendor_ledger_id": cat, "category": "Catering", "description": "Buffet for 400", "amount": 280000, "booking_date": T})
b = x.post(f"{API}events/{ev['id']}/bookings", json={"vendor_ledger_id": dec, "category": "Decor", "description": "Stage and lights", "amount": 110000, "booking_date": T}).json()
x.post(f"{API}events/bookings/{b['id']}/bill", json={"bill_no": "BD-1", "date": T})
x.post(f"{API}events/{ev['id']}/invoice", json={"date": T, "lines": [{"description": "Event management", "amount": 500000, "gst_rate": 18}]})
print({"email": em, "password": "Test@1234", "erp_projects": x.get(f"{API}erp/projects").status_code})
