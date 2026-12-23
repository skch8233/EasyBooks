"""Round 46: payment details, launch offer quotes, manual UPI/NEFT payments (submit, approve, reject), lifetime offline licences + update plan."""
import os
import random
import sys
import time
import uuid

import pytest
import requests

sys.path.insert(0, os.path.dirname(__file__))
from conftest import _db  # noqa: E402

API = os.environ["REACT_APP_BACKEND_URL"].rstrip("/") + "/api"
MADE_PAY, MADE_KEYS = [], []


def utr():
    return "T" + uuid.uuid4().hex[:13].upper()


def login(email, pw):
    r = requests.post(f"{API}/auth/login", json={"email": email, "password": pw})
    assert r.status_code == 200, r.text
    s = requests.Session()
    s.headers["Authorization"] = f"Bearer {r.json()['token']}"
    return s


def signup(tag="MP"):
    for _ in range(3):
        r = requests.post(f"{API}/auth/signup", json={"industry_type": "retail", "business_name": f"TEST_{tag} {uuid.uuid4().hex[:5]}", "name": f"TEST {tag}",
                                                       "email": f"test_{tag.lower()}_{uuid.uuid4().hex[:8]}@ex.in", "password": "Test@1234", "state": "27-Maharashtra",
                                                       "phone": f"9{random.randint(100000000, 999999999)}"})
        if r.status_code != 429:
            break
        time.sleep(5)
    assert r.status_code == 200, r.text
    s = requests.Session()
    s.headers["Authorization"] = f"Bearer {r.json()['token']}"
    s.bid = r.json()["user"]["business_id"]
    return s


@pytest.fixture(scope="module")
def sa():
    return login("admin@easybooks.in", "Admin@123")


@pytest.fixture(scope="module", autouse=True)
def cleanup():
    yield
    db = _db()
    if MADE_PAY:
        db.manual_payments.delete_many({"id": {"$in": MADE_PAY}})
    if MADE_KEYS:
        db.offline_licences.delete_many({"key": {"$in": MADE_KEYS}})
        db.invoices.delete_many({"licence_key": {"$in": MADE_KEYS}})


def q(kind, plan, years=1):
    r = requests.get(f"{API}/public/quote", params={"kind": kind, "plan": plan, "years": years})
    return r


# --- public details + quotes
def test_payment_details():
    d = requests.get(f"{API}/public/payment-details").json()
    assert d["holder"] == "Hannusoft Private Limited" and d["bank"] == "YES BANK Ltd."
    assert d["account_no"] == "012761900008406" and d["ifsc"] == "YESB0000127" and d["account_type"] == "Current"
    assert d["upi_id"] == "yespay.mabs0127619IKIT8406@yesbankltd" and "Indirapuram" in d["branch"]
    o = d["offer"]
    for k in ("enabled", "limit", "used", "left", "active"):
        assert k in o
    assert o["limit"] == 2000 and o["enabled"] is True and o["left"] == 2000 - o["used"]


@pytest.mark.parametrize("plan,years,base", [("retail_complete", 1, 4000), ("retail_complete", 2, 6000), ("retail_complete_multi", 1, 6000),
                                             ("retail_complete_multi", 2, 9000), ("wholesale_billing", 1, 2500), ("wholesale_billing", 2, 5000),
                                             ("college_complete", 1, 4000)])
def test_online_quote(plan, years, base):
    r = q("online", plan, years)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["base"] == base and d["gst"] == round(base * 0.18) and d["total"] == base + round(base * 0.18)


@pytest.mark.parametrize("plan,base", [("offline_lifetime_single", 8000), ("offline_lifetime_unlimited", 10000), ("offline_updates", 2000)])
def test_offline_quote(plan, base):
    d = q("offline", plan).json()
    assert d["base"] == base and d["total"] == base + round(base * .18)


def test_bad_quote():
    assert q("online", "nope").status_code == 400
    assert q("offline", "retail_complete").status_code == 400
    assert q("online", "retail_complete", 3).status_code == 422


# --- online manual payment: submit, mine, dup/bad UTR, reject, approve
def test_online_manual_flow(sa):
    s = signup()
    u = utr()
    r = s.post(f"{API}/payments/manual", json={"kind": "online", "plan": "retail_complete", "years": 1, "method": "UPI", "utr": u})
    assert r.status_code == 200, r.text
    p = r.json()
    MADE_PAY.append(p["id"])
    assert p["status"] == "pending" and p["quote"]["base"] == 4000 and p["business_id"] == s.bid and p["email"].startswith("test_mp_")
    mine = s.get(f"{API}/payments/manual/mine").json()
    assert any(m["id"] == p["id"] for m in mine)
    dup = s.post(f"{API}/payments/manual", json={"kind": "online", "plan": "retail_complete", "method": "NEFT", "utr": u.lower()})
    assert dup.status_code == 400 and "already" in dup.text
    for bad in ("12", "ABC-123$%", "X" * 25):
        assert s.post(f"{API}/payments/manual", json={"kind": "online", "plan": "retail_complete", "utr": bad}).status_code in (400, 422)
    assert s.post(f"{API}/payments/manual", json={"kind": "offline", "plan": "offline_lifetime_single", "utr": utr()}).status_code == 400
    # non-super cannot list/approve
    assert s.get(f"{API}/platform/manual-payments").status_code in (401, 403)
    assert s.post(f"{API}/platform/manual-payments/{p['id']}/approve", json={}).status_code in (401, 403)
    pend = sa.get(f"{API}/platform/manual-payments", params={"status": "pending"}).json()
    assert any(x["id"] == p["id"] for x in pend)
    before = s.get(f"{API}/auth/me").json()
    a = sa.post(f"{API}/platform/manual-payments/{p['id']}/approve", json={"note": "TEST ok"})
    assert a.status_code == 200, a.text
    assert a.json()["ok"] and a.json().get("new_expiry"), a.json()
    assert sa.post(f"{API}/platform/manual-payments/{p['id']}/approve", json={}).status_code == 400
    assert sa.post(f"{API}/platform/manual-payments/{p['id']}/reject", json={"note": "x"}).status_code == 400
    row = [m for m in s.get(f"{API}/payments/manual/mine").json() if m["id"] == p["id"]][0]
    assert row["status"] == "approved"
    print("me before", before.get("business", {}).get("subscription_ends") if isinstance(before.get("business"), dict) else "", "new", a.json())
    # reject flow
    r2 = s.post(f"{API}/payments/manual", json={"kind": "online", "plan": "retail_complete", "years": 2, "method": "NEFT", "utr": utr()}).json()
    MADE_PAY.append(r2["id"])
    assert r2["quote"]["base"] == 6000
    assert sa.post(f"{API}/platform/manual-payments/{r2['id']}/reject", json={"note": ""}).status_code == 400
    rj = sa.post(f"{API}/platform/manual-payments/{r2['id']}/reject", json={"note": "TEST not found in bank"})
    assert rj.status_code == 200
    assert sa.post(f"{API}/platform/manual-payments/{r2['id']}/approve", json={}).status_code == 400
    # rejected UTR can be resubmitted
    r3 = s.post(f"{API}/payments/manual", json={"kind": "online", "plan": "retail_complete", "utr": r2["utr"]})
    assert r3.status_code == 200
    MADE_PAY.append(r3.json()["id"])
    sa.post(f"{API}/platform/manual-payments/{r3.json()['id']}/reject", json={"note": "TEST cleanup"})


# --- offline public submission -> lifetime key, update plan
def test_offline_lifetime_and_updates(sa):
    em = f"test_off_{uuid.uuid4().hex[:6]}@ex.in"
    body = {"kind": "offline", "plan": "offline_lifetime_unlimited", "method": "NEFT", "utr": utr(), "name": "TEST Buyer", "email": em, "phone": "9876543210",
            "business_name": "TEST_Off Co"}
    assert requests.post(f"{API}/public/payments/manual", json={**body, "name": ""}).status_code == 400
    assert requests.post(f"{API}/public/payments/manual", json={**body, "kind": "online", "plan": "retail_complete"}).status_code == 400
    r = requests.post(f"{API}/public/payments/manual", json=body)
    assert r.status_code == 200, r.text
    p = r.json()
    MADE_PAY.append(p["id"])
    assert p["status"] == "pending" and p["quote"]["base"] == 10000 and p["business_id"] == ""
    a = sa.post(f"{API}/platform/manual-payments/{p['id']}/approve", json={})
    assert a.status_code == 200, a.text
    key = a.json()["licence_key"]
    MADE_KEYS.append(key)
    assert a.json()["expires"] == "9999-12-31"
    lic = _db().offline_licences.find_one({"key": key})
    assert lic["max_pcs"] == 999 and lic["lifetime"] is True
    upd0 = lic["updates_until"]
    from datetime import date, timedelta
    assert abs((date.fromisoformat(upd0) - date.today()).days - 365) <= 1
    # updates plan
    u = requests.post(f"{API}/public/payments/manual", json={**body, "plan": "offline_updates", "utr": utr(), "licence_key": key}).json()
    MADE_PAY.append(u["id"])
    assert u["quote"]["base"] == 2000
    a2 = sa.post(f"{API}/platform/manual-payments/{u['id']}/approve", json={})
    assert a2.status_code == 200, a2.text
    assert a2.json()["expires"] == "9999-12-31"
    lic2 = _db().offline_licences.find_one({"key": key})
    assert lic2["expires"] == "9999-12-31"
    assert (date.fromisoformat(lic2["updates_until"]) - date.fromisoformat(upd0)).days == 365
    # renewal on lifetime key refused
    # Round 46b: refused at submit time now (not only at approval)
    rn = requests.post(f"{API}/public/payments/manual", json={**body, "plan": "offline_multi_renewal", "utr": utr(), "licence_key": key})
    assert rn.status_code == 400 and "lifetime" in rn.text.lower()


def test_updates_on_annual_key_refused(sa):
    em = f"test_ann_{uuid.uuid4().hex[:6]}@ex.in"
    body = {"kind": "offline", "plan": "offline_first", "method": "UPI", "utr": utr(), "name": "TEST Annual", "email": em, "phone": "9876543210", "business_name": "TEST_Ann"}
    p = requests.post(f"{API}/public/payments/manual", json=body).json()
    MADE_PAY.append(p["id"])
    a = sa.post(f"{API}/platform/manual-payments/{p['id']}/approve", json={})
    assert a.status_code == 200, a.text
    key = a.json()["licence_key"]
    MADE_KEYS.append(key)
    assert a.json()["expires"] != "9999-12-31"
    # Round 46b: refused at submit time now
    u = requests.post(f"{API}/public/payments/manual", json={**body, "plan": "offline_updates", "utr": utr(), "licence_key": key})
    assert u.status_code == 400 and "lifetime" in u.text.lower()


# --- super admin settings
def test_payment_details_editor(sa):
    cur = requests.get(f"{API}/public/payment-details").json()
    base = {k: cur[k] for k in ("holder", "bank", "branch", "account_type", "account_no", "ifsc", "upi_id")}
    assert sa.put(f"{API}/platform/payment-details", json={**base, "ifsc": "BAD"}).status_code == 400
    assert sa.put(f"{API}/platform/payment-details", json={**base, "upi_id": "noat"}).status_code == 400
    assert sa.put(f"{API}/platform/payment-details", json={**base, "account_no": "12AB5678"}).status_code == 400
    r = sa.put(f"{API}/platform/payment-details", json={**base, "ifsc": "yesb0000127"})
    assert r.status_code == 200 and r.json()["ifsc"] == "YESB0000127"
    s = signup("MPN")
    assert s.put(f"{API}/platform/payment-details", json=base).status_code in (401, 403)
    assert s.put(f"{API}/platform/launch-offer", json={"enabled": False, "limit": 1}).status_code in (401, 403)


def test_launch_offer_toggle(sa):
    try:
        r = sa.put(f"{API}/platform/launch-offer", json={"enabled": False, "limit": 2000})
        assert r.status_code == 200 and r.json()["active"] is False
        assert q("online", "retail_complete").json()["base"] == 6000
        assert q("online", "retail_complete", 2).json()["base"] == 12000
        r = sa.put(f"{API}/platform/launch-offer", json={"enabled": True, "limit": 0})
        assert r.json()["active"] is False and r.json()["left"] == 0
        assert q("online", "retail_complete").json()["base"] == 6000
    finally:
        r = sa.put(f"{API}/platform/launch-offer", json={"enabled": True, "limit": 2000})
    assert r.json()["active"] is True
    assert q("online", "retail_complete").json()["base"] == 4000
