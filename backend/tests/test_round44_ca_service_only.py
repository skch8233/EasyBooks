"""Round 44: CA Clients only for Service Agencies; own-CA invite works everywhere; existing clients kept. Round 42: hardware on for counter industries."""
import os
import uuid

import requests
from pymongo import MongoClient

API = os.environ["REACT_APP_BACKEND_URL"].rstrip("/") + "/api"
H = lambda t: {"Authorization": f"Bearer {t}"}
DB = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]


def signup(ind):
    e = f"test_r44_{uuid.uuid4().hex[:8]}@ex.in"
    r = requests.post(f"{API}/auth/signup", json={"industry_type": ind, "business_name": f"TEST_R44 {ind}", "name": "TEST R44", "email": e, "password": "secret12", "state": "27-Maharashtra"})
    assert r.status_code == 200, r.text
    return r.json()["token"], e, r.json()["user"]["business_id"]


def mods(t):
    return requests.get(f"{API}/modules", headers=H(t)).json()["modules"]


def test_service_firm_can_add_clients_and_use_ca_tools():
    t, _, _ = signup("services")
    m = mods(t)
    assert m["ca_clients"]["on"] and m["ca_clients"]["eligible"] and "practice" in m
    assert requests.post(f"{API}/ca/clients", headers=H(t), json={"business_name": "TEST_R44 client"}).status_code == 200


def test_other_industry_blocked_but_invite_works():
    t, _, _ = signup("wholesale")
    m = mods(t)
    assert not m["ca_clients"]["on"] and not m["ca_clients"]["eligible"]
    assert "practice" not in m and "ca_audit" not in m
    r = requests.post(f"{API}/ca/clients", headers=H(t), json={"business_name": "TEST_R44 nope"})
    assert r.status_code == 403 and "Service Agencies" in r.text
    assert requests.get(f"{API}/practice/tasks", headers=H(t)).status_code == 403
    assert requests.put(f"{API}/modules", headers=H(t), json={"modules": {"ca_clients": True}}).status_code == 400
    # a wholesale business can still give its own CA access by email
    ca, ca_email, _ = signup("services")
    assert requests.post(f"{API}/ca/access", headers=H(t), json={"email": ca_email, "role": "accountant"}).status_code == 200


def test_existing_clients_of_non_service_firm_keep_working():
    t, e, bid = signup("services")
    c = requests.post(f"{API}/ca/clients", headers=H(t), json={"business_name": "TEST_R44 old client"}).json()["id"]
    DB.businesses.update_one({"id": bid}, {"$set": {"industry_type": "wholesale"}})
    m = mods(t)
    assert m["ca_clients"]["on"] and not m["ca_clients"]["eligible"]
    assert requests.post(f"{API}/ca/switch", headers=H(t), json={"business_id": c}).status_code == 200
    assert requests.post(f"{API}/ca/clients", headers=H(t), json={"business_name": "TEST_R44 new"}).status_code == 403


def test_hardware_on_by_default_for_counter_industries():
    for ind, on in (("retail", True), ("hotel", True), ("hospital", True), ("services", False)):
        t, _, _ = signup(ind)
        assert mods(t)["hardware"]["on"] is on, ind
