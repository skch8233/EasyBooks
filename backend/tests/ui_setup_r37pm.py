"""Seed a CA firm with 2 clients, staff and practice data for UI checks. Prints login."""
import os
import sys
import uuid
from datetime import date, timedelta

sys.path.insert(0, os.path.dirname(__file__))
import conftest  # noqa: E402

conftest.pytest_configure(object())
import requests  # noqa: E402

API = os.environ["REACT_APP_BACKEND_URL"].rstrip("/") + "/api/"
U = uuid.uuid4().hex[:6]
em = f"r37pmui{U}@test.in"
r = requests.post(f"{API}auth/signup", json={"business_name": f"TEST_Sharma & Co {U}", "name": "CA Sharma", "email": em, "password": "Test@1234", "state": "27-Maharashtra", "industry_type": "services"})
x = requests.Session()
x.headers.update({"Authorization": f"Bearer {r.json()['token']}"})
cl = [x.post(f"{API}ca/clients", json={"industry_type": "wholesale", "business_name": n, "business_type": "company", "state": "27-Maharashtra"}).json()["id"] for n in ("Alpha Traders", "Beta Pvt Ltd")]
x.post(f"{API}users", json={"name": "Priya (Article)", "email": f"r37pmst{U}@test.in", "password": "Test@1234", "role": "accountant"})
x.put(f"{API}modules", json={"modules": {"practice": True}})
m = x.get(f"{API}practice/meta").json()
staff = next(s["id"] for s in m["staff"] if s["name"].startswith("Priya"))
D = lambda n: (date.today() + timedelta(days=n)).isoformat()
x.post(f"{API}practice/tasks", json={"client_id": cl[0], "title": "GSTR-3B November", "kind": "GST return", "assigned_to": staff, "due_date": D(-1), "fee": 2000})
t = x.post(f"{API}practice/tasks", json={"client_id": cl[1], "title": "Tax audit 3CD", "kind": "Tax audit", "assigned_to": m["me"], "due_date": D(5), "fee": 25000}).json()
x.put(f"{API}practice/tasks/{t['id']}", json={**{k: t[k] for k in ("client_id", "title", "kind", "period", "assigned_to", "due_date", "priority", "fee", "notes")}, "status": "done"})
x.post(f"{API}practice/time", json={"date": D(0), "task_id": t["id"], "hours": 3})
x.post(f"{API}practice/dsc", json={"client_id": cl[0], "holder_name": "Ramesh Gupta", "pan": "ABCPG1234K", "issued_by": "eMudhra", "valid_to": D(12)})
print({"email": em, "password": "Test@1234", "staff": f"r37pmst{U}@test.in"})
