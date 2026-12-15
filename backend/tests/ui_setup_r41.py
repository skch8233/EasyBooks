"""Seed a retail shop with hardware module on and barcoded items. Prints login."""
import os
import sys
import uuid

sys.path.insert(0, os.path.dirname(__file__))
import conftest  # noqa: E402

conftest.pytest_configure(object())
import requests  # noqa: E402

API = os.environ["REACT_APP_BACKEND_URL"].rstrip("/") + "/api/"
U = uuid.uuid4().hex[:6]
em = f"r41ui{U}@test.in"
r = requests.post(f"{API}auth/signup", json={"business_name": f"TEST_Kirana {U}", "name": "Owner", "email": em, "password": "Test@1234", "state": "27-Maharashtra", "industry_type": "retail"})
x = requests.Session()
x.headers.update({"Authorization": f"Bearer {r.json()['token']}"})
x.put(f"{API}modules", json={"modules": {"hardware": True}})
for n, b, mrp in (("Parle-G 100g", "8901719110016", 10), ("Tata Salt 1kg", "8904043901015", 28)):
    print(x.post(f"{API}stock-items", json={"name": n, "barcode": b, "unit": "PCS", "hsn": "1905", "gst_rate": 5, "mrp": mrp, "sale_rate": mrp, "opening_qty": 50, "opening_rate": mrp * 0.8, "expiry_date": "2027-12-31"}).status_code, end=" ")
print({"email": em, "password": "Test@1234"})
