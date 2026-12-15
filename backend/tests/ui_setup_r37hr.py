"""Seed HR data (module on, 2 employees, attendance, leave, last month's salary, ESS login). Prints logins."""
import calendar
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
em = f"r37hrui{U}@test.in"
r = requests.post(f"{API}auth/signup", json={"business_name": f"TEST_Mehta Traders {U}", "name": "Owner", "email": em, "password": "Test@1234", "state": "27-Maharashtra", "industry_type": "wholesale"})
x = requests.Session()
x.headers.update({"Authorization": f"Bearer {r.json()['token']}"})
x.put(f"{API}modules", json={"modules": {"hr": True}})
t = date.today()
pm = date(t.year - (t.month == 1), (t.month - 2) % 12 + 1, 1).strftime("%Y-%m")
a = x.post(f"{API}hr/employees", json={"name": "Anil Kumar", "emp_code": "E001", "designation": "Accountant", "basic": 18000, "allowances": 2000, "pf": True, "uan": "100200300400", "esi": True, "esic_no": "1234567890", "deductions": 200}).json()
x.post(f"{API}hr/employees", json={"name": "Bina Shah", "emp_code": "E002", "designation": "Sales manager", "basic": 30000, "allowances": 10000, "pf": True, "uan": "100200300401"})
x.post(f"{API}hr/attendance", json={"date": f"{pm}-03", "rows": [{"staff_id": a["id"], "mark": "A"}]})
cash = next(l["id"] for l in x.get(f"{API}ledgers").json() if l["group"] in ("cash", "bank"))
x.post(f"{API}hr/payroll/run", json={"month": pm, "date": t.isoformat(), "ledger_id": cash})
ess = f"r37hress{U}@test.in"
x.post(f"{API}hr/employees/{a['id']}/login", json={"email": ess, "password": "Test@1234"})
print({"email": em, "password": "Test@1234", "employee_login": ess})
