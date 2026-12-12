"""Round 39: new price list; Billing Only and 3-8 user plans unchanged."""
import os

import requests

API = os.environ["REACT_APP_BACKEND_URL"].rstrip("/") + "/api/"


def test_price_list():
    r = requests.get(f"{API}public/plans")
    assert r.status_code == 200
    data = r.json()
    p = {x["key"]: x for x in (data if isinstance(data, list) else data.get("plans", data.values()))}
    want = {"retail_complete": 6000, "services_complete": 6000, "college_complete": 15000, "hospital_complete": 15000, "events_complete": 15000, "hotel_complete": 15000,
            "wholesale_complete": 10000, "construction_complete": 10000, "manufacturing_complete": 10000, "mfg_addon": 10000,
            "wholesale_billing": 2500, "services_billing": 2500, "construction_complete_multi": 15000, "manufacturing_complete_multi": 15000, "retail_complete_multi": 9000, "events_complete_multi": 22500, "hotel_complete_multi": 22500, "wholesale_billing_multi": 3750}
    for k, v in want.items():
        assert p[k]["price"] == v, k
    assert p["events_complete"]["total"] == 17700
