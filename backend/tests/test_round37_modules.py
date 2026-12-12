"""Round 37 Phase 1: module switchboard (per business, admin only, industry-specific modules, data kept)."""
import os
import uuid

import pytest
import requests
from pymongo import MongoClient

_env = {k: v.strip().strip('"') for k, v in (l.strip().split("=", 1) for l in open("/app/backend/.env") if "=" in l)}
DB = MongoClient(_env["MONGO_URL"])[_env["DB_NAME"]]
API = os.environ["REACT_APP_BACKEND_URL"].rstrip("/") + "/api"
U = uuid.uuid4().hex[:6]
C = {"emails": [], "bids": []}


@pytest.fixture(scope="module", autouse=True)
def cleanup():
    yield
    for c in DB.list_collection_names():
        DB[c].delete_many({"business_id": {"$in": C["bids"]}})
    DB.businesses.delete_many({"id": {"$in": C["bids"]}})
    DB.users.delete_many({"email": {"$in": C["emails"]}})


def signup(ind):
    em = f"r37mod{ind}{U}@test.in"
    r = requests.post(f"{API}/auth/signup", json={"business_name": f"TEST_37 {ind}", "name": "Owner", "email": em, "password": "Test@1234",
                                                  "state": "27-Maharashtra", "industry_type": ind})
    assert r.status_code == 200, r.text
    C["emails"].append(em); C["bids"].append(r.json()["user"]["business_id"])
    s = requests.Session()
    s.headers.update({"Authorization": f"Bearer {r.json()['token']}"})
    return s


def test_defaults_and_industry_specific():
    m = signup("retail").get(f"{API}/modules").json()["modules"]
    assert m["pos"]["on"] and m["stock"]["on"] and m["erp"]["nav"] == ["erp"]
    assert "manufacturing" not in m and "construction" not in m
    mf = signup("manufacturing").get(f"{API}/modules").json()["modules"]
    assert mf["manufacturing"]["on"] and "pos" not in mf


def test_switch_off_keeps_data_and_admin_only():
    s = signup("wholesale")
    loc = s.post(f"{API}/stock-locations", json={"name": f"Godown {U}"})
    r = s.put(f"{API}/modules", json={"modules": {"stock": False, "eway": False}})
    assert r.status_code == 200 and not r.json()["modules"]["stock"]["on"] and not r.json()["modules"]["eway"]["on"]
    assert s.put(f"{API}/modules", json={"modules": {"pos": True}}).status_code == 400
    assert s.get(f"{API}/stock-locations").status_code == 200
    on = s.put(f"{API}/modules", json={"modules": {"stock": True}}).json()["modules"]
    assert on["stock"]["on"] and not on["eway"]["on"]
    if loc.status_code == 200:
        assert f"Godown {U}" in str(s.get(f"{API}/stock-locations").json())
    em = f"r37view{U}@test.in"
    C["emails"].append(em)
    s.post(f"{API}/users", json={"name": "Viewer", "email": em, "password": "View@1234", "role": "viewer"})
    v = requests.Session()
    v.headers.update({"Authorization": f"Bearer {requests.post(f'{API}/auth/login', json={'email': em, 'password': 'View@1234'}).json()['token']}"})
    assert v.get(f"{API}/modules").json()["modules"]["eway"]["on"] is False
    assert v.put(f"{API}/modules", json={"modules": {"eway": True}}).status_code == 403
    assert DB.audit_logs.find_one({"business_id": C["bids"][-1], "action": "modules"})
