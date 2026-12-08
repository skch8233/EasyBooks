"""UI seed for Round 30: business with 2 stock items, a Customer and Sales ledger, only the main location. Prints JSON."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
import test_round30_locations as t  # noqa: E402

s = t.signup("ui")
fy = [f for f in s.get(f"{t.API}/financial-years").json() if f.get("is_active")][0]
s.post(f"{t.API}/stock-items", json={"name": "Steel Rod", "unit": "Kg", "opening_qty": 100, "opening_rate": 10, "gst_rate": 18})
s.post(f"{t.API}/stock-items", json={"name": "Finished Gate", "unit": "Nos", "opening_qty": 20, "opening_rate": 500, "gst_rate": 18})
s.post(f"{t.API}/ledgers", json={"name": "Ravi Customer", "group": "sundry_debtors"})
print(json.dumps({"email": t.CREATED["emails"][0], "password": "Test@1234", "bids": t.CREATED["bids"], "fy": [fy["start_date"], fy["end_date"]]}))
