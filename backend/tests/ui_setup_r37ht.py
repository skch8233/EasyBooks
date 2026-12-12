"""Seed a Hotel & Restaurant business for UI checks. Prints login."""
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
em = f"r37htui{U}@test.in"
r = requests.post(f"{API}auth/signup", json={"business_name": f"TEST_Saffron Inn {U}", "name": "Owner", "email": em, "password": "Test@1234", "state": "27-Maharashtra", "industry_type": "hotel"})
x = requests.Session()
x.headers.update({"Authorization": f"Bearer {r.json()['token']}"})
menu = [x.post(f"{API}hotel/menu", json={"name": n, "category": c, "price": p, "veg": v}).json() for n, c, p, v in
        (("Paneer tikka", "Starters", 280, True), ("Chicken 65", "Starters", 320, False), ("Dal makhani", "Main course", 240, True), ("Butter naan", "Breads", 50, True))]
tables = [x.post(f"{API}hotel/tables", json={"name": f"T{i}", "seats": 4}).json() for i in range(1, 7)]
o = x.post(f"{API}hotel/orders", json={"table_id": tables[0]["id"], "covers": 3}).json()
x.post(f"{API}hotel/orders/{o['id']}/kot", json={"items": [{"menu_id": menu[0]["id"], "qty": 2}, {"menu_id": menu[3]["id"], "qty": 6}]})
for n, t in (("101", 4000), ("102", 4000), ("201", 9000)):
    x.post(f"{API}hotel/rooms", json={"number": n, "tariff": t, "room_type": "Suite" if t > 7500 else "Deluxe"})
room = x.get(f"{API}hotel/rooms").json()[0]
x.post(f"{API}hotel/stays", json={"room_id": room["id"], "guest_name": "Ravi Kumar", "phone": "9876543210", "check_in": (date.today() - timedelta(days=2)).isoformat()})
print({"email": em, "password": "Test@1234"})
