"""Round 26b: Retail expiry API spot checks - expired sale blocked, expiring-today OK, PUT expiry, expiry-alerts, wholesale unaffected."""
import os
import uuid
from datetime import date, timedelta

import pytest
import requests
from pymongo import MongoClient

API = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/") + "/api"
DB = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
D = lambda n: (date.today() + timedelta(days=n)).isoformat()


def biz(ind):
    em = f"r26b{ind[:3]}{uuid.uuid4().hex[:6]}@test.in"
    r = requests.post(f"{API}/auth/signup", json={"business_name": f"TEST_R26b {ind}", "name": "O", "email": em, "password": "Test@1234",
                                                  "state": "27-Maharashtra", "industry_type": ind})
    assert r.status_code == 200, r.text
    r = r.json()
    return {"H": {"Authorization": f"Bearer {r['token']}"}, "bid": r["user"]["business_id"], "em": em}


@pytest.fixture(scope="module")
def ctx():
    r, w = biz("retail"), biz("wholesale")
    yield {"r": r, "w": w}
    ids = [r["bid"], w["bid"]]
    for c in DB.list_collection_names():
        DB[c].delete_many({"business_id": {"$in": ids}})
    DB.businesses.delete_many({"id": {"$in": ids}})
    DB.users.delete_many({"email": {"$in": [r["em"], w["em"]]}})


def item(c, name, **kw):
    return requests.post(f"{API}/stock-items", headers=c["H"], json={"name": name, "sale_rate": 100, "gst_rate": 0, "opening_qty": 10, "opening_rate": 50, **kw})


def sell(c, iid, on=None, vt="sales"):
    led = {l["group"]: l["id"] for l in requests.get(f"{API}/ledgers", headers=c["H"]).json()}
    return requests.post(f"{API}/vouchers", headers=c["H"], json={"voucher_type": vt, "date": on or date.today().isoformat(), "party_ledger_id": led["cash"],
                                                                 "account_ledger_id": led["sales"], "gst_type": "intra",
                                                                 "items": [{"item_id": iid, "description": "x", "qty": 1, "rate": 100, "gst_rate": 0}]})


# Expired sale blocked with clear message
def test_expired_sale_blocked(ctx):
    c = ctx["r"]
    iid = item(c, "TEST_Curd", expiry_date=D(60)).json()["id"]
    p = requests.put(f"{API}/stock-items/{iid}/expiry", headers=c["H"], json={"expiry_date": D(-3)})
    assert p.status_code == 200 and p.json()["expired"] is True and p.json()["days_to_expiry"] == -3
    r = sell(c, iid)
    assert r.status_code == 400
    exp_dmy = (date.today() - timedelta(days=3)).strftime("%d-%m-%Y")
    assert "TEST_Curd" in r.json()["detail"] and exp_dmy in r.json()["detail"] and "cannot be sold" in r.json()["detail"]
    # backdated bill before expiry is allowed
    assert sell(c, iid, on=D(-5)).status_code == 200


# Expiring today is still sellable
def test_expiring_today_ok(ctx):
    c = ctx["r"]
    iid = item(c, "TEST_Bread", expiry_date=D(0)).json()["id"]
    assert sell(c, iid).status_code == 200


# PUT expiry validation
def test_put_expiry_validation(ctx):
    c = ctx["r"]
    iid = item(c, "TEST_Jam", expiry_date=D(90)).json()["id"]
    assert requests.put(f"{API}/stock-items/{iid}/expiry", headers=c["H"], json={"expiry_date": ""}).status_code == 400
    assert requests.put(f"{API}/stock-items/{iid}/expiry", headers=c["H"], json={"expiry_date": "31-12-2026"}).status_code == 400
    assert requests.put(f"{API}/stock-items/nope/expiry", headers=c["H"], json={"expiry_date": D(5)}).status_code == 404
    r = requests.put(f"{API}/stock-items/{iid}/expiry", headers=c["H"], json={"expiry_date": D(5)})
    assert r.status_code == 200 and r.json()["expiring"] is True
    row = next(i for i in requests.get(f"{API}/stock-items", headers=c["H"]).json()["items"] if i["id"] == iid)
    assert row["expiry_date"] == D(5) and row["days_to_expiry"] == 5


# Editing an old item requires a date
def test_edit_requires_date(ctx):
    c = ctx["r"]
    iid = str(uuid.uuid4())
    DB.stock_items.insert_one({"id": iid, "business_id": c["bid"], "name": "TEST_OldOil", "name_lower": "test_oldoil", "unit": "Nos", "gst_rate": 0, "sale_rate": 40,
                               "opening_qty": 5, "opening_rate": 20, "reorder_level": 0, "active": True})
    body = {"name": "TEST_OldOil", "sale_rate": 40, "gst_rate": 0, "opening_qty": 5, "opening_rate": 20}
    r = requests.put(f"{API}/stock-items/{iid}", headers=c["H"], json=body)
    assert r.status_code == 400 and "Expiry date is required" in r.json()["detail"]
    assert requests.put(f"{API}/stock-items/{iid}", headers=c["H"], json={**body, "expiry_date": D(100)}).status_code == 200


# Expiry alerts buckets
def test_expiry_alerts(ctx):
    c = ctx["r"]
    a = requests.get(f"{API}/stock-items/expiry-alerts", headers=c["H"])
    assert a.status_code == 200
    a = a.json()
    assert a["enabled"] is True and a["days"] == 30
    names = lambda k: [x["name"] for x in a[k]]
    assert "TEST_Curd" in names("expired")
    assert "TEST_Bread" in names("expiring") and "TEST_Jam" in names("expiring")
    assert "TEST_Curd" not in names("expiring")
    # 31-day item not in expiring
    item(c, "TEST_Honey", expiry_date=D(31))
    item(c, "TEST_Ghee", expiry_date=D(30))
    a = requests.get(f"{API}/stock-items/expiry-alerts", headers=c["H"]).json()
    assert "TEST_Ghee" in [x["name"] for x in a["expiring"]] and "TEST_Honey" not in [x["name"] for x in a["expiring"]]


# Wholesale unaffected
def test_wholesale_unaffected(ctx):
    c = ctx["w"]
    a = requests.get(f"{API}/stock-items/expiry-alerts", headers=c["H"]).json()
    assert a["enabled"] is False
    iid = item(c, "TEST_Nut", expiry_date=D(60)).json()["id"]
    requests.put(f"{API}/stock-items/{iid}/expiry", headers=c["H"], json={"expiry_date": D(-3)})
    assert sell(c, iid).status_code == 200
    lst = requests.get(f"{API}/stock-items", headers=c["H"]).json()
    assert lst["expiry_required"] is False and "expired_count" not in lst
