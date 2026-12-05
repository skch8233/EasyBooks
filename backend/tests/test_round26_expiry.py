"""Round 26: Retail stock expiry dates - required on create/edit, old items keep working, POS/sales blocked after expiry, 30-day alerts."""
import os
import uuid
from datetime import date, timedelta

import pytest
import requests
from pymongo import MongoClient

API = (os.environ.get("REACT_APP_BACKEND_URL") or open("/app/frontend/.env").read().split("REACT_APP_BACKEND_URL=")[1].split()[0]).rstrip("/") + "/api"
_env = dict(l.strip().split("=", 1) for l in open("/app/backend/.env") if "=" in l)
DB = MongoClient(_env["MONGO_URL"].strip('"'))[_env["DB_NAME"].strip('"')]
D = lambda n: (date.today() + timedelta(days=n)).isoformat()


def biz(ind):
    em = f"r26{ind[:3]}{uuid.uuid4().hex[:6]}@test.in"
    r = requests.post(f"{API}/auth/signup", json={"business_name": f"TEST_R26 {ind}", "name": "O", "email": em, "password": "Test@1234", "state": "27-Maharashtra", "industry_type": ind}).json()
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


def sell(c, iid, on=None):
    led = {l["group"]: l["id"] for l in requests.get(f"{API}/ledgers", headers=c["H"]).json()}
    return requests.post(f"{API}/vouchers", headers=c["H"], json={"voucher_type": "sales", "date": on or date.today().isoformat(), "party_ledger_id": led["cash"],
                                                                 "account_ledger_id": led["sales"], "gst_type": "intra", "items": [{"item_id": iid, "description": "x", "qty": 1, "rate": 100, "gst_rate": 0}]})


def test_required_for_retail_only(ctx):
    r = item(ctx["r"], "TEST Milk")
    assert r.status_code == 400 and "Expiry date is required" in r.json()["detail"]
    assert item(ctx["r"], "TEST Milk", expiry_date="2026-13-40").status_code == 400
    assert item(ctx["r"], "TEST Milk", expiry_date=D(60)).status_code == 200
    w = item(ctx["w"], "TEST Bolt")
    assert w.status_code == 200 and sell(ctx["w"], w.json()["id"]).status_code == 200


def test_old_item_without_date_keeps_working(ctx):
    c = ctx["r"]
    iid = str(uuid.uuid4())
    DB.stock_items.insert_one({"id": iid, "business_id": c["bid"], "name": "TEST Old Soap", "name_lower": "test old soap", "unit": "Nos", "gst_rate": 0, "sale_rate": 40,
                               "opening_qty": 5, "opening_rate": 20, "reorder_level": 0, "active": True, "created_at": "2026-01-01"})
    lst = requests.get(f"{API}/stock-items", headers=c["H"]).json()
    row = next(i for i in lst["items"] if i["id"] == iid)
    assert row["needs_expiry"] and not row["expired"] and lst["expiry_required"] and lst["needs_expiry_count"] >= 1
    assert sell(c, iid).status_code == 200
    a = requests.get(f"{API}/stock-items/expiry-alerts", headers=c["H"]).json()
    assert any(x["id"] == iid for x in a["needs_expiry"])
    body = {k: row[k] for k in ("name", "unit", "gst_rate", "sale_rate", "opening_qty", "opening_rate")}
    assert requests.put(f"{API}/stock-items/{iid}", headers=c["H"], json=body).status_code == 400
    assert requests.put(f"{API}/stock-items/{iid}/expiry", headers=c["H"], json={"expiry_date": D(10)}).json()["expiring"]
    assert DB.audit_logs.find_one({"entity_id": iid, "action": "set_expiry"})


def test_expired_blocked_and_alerts(ctx):
    c = ctx["r"]
    old = item(c, "TEST Curd", expiry_date=D(-1)).json()
    soon = item(c, "TEST Bread", expiry_date=D(5)).json()
    today = item(c, "TEST Paneer", expiry_date=D(0)).json()
    r = sell(c, old["id"])
    assert r.status_code == 400 and "expired on" in r.json()["detail"] and "TEST Curd" in r.json()["detail"]
    assert sell(c, old["id"], on=D(-2)).status_code == 200  # back-dated bill before expiry
    assert sell(c, soon["id"]).status_code == 200 and sell(c, today["id"]).status_code == 200
    a = requests.get(f"{API}/stock-items/expiry-alerts", headers=c["H"]).json()
    assert a["days"] == 30 and [x["name"] for x in a["expired"]] == ["TEST Curd"]
    assert {"TEST Bread", "TEST Paneer"} <= {x["name"] for x in a["expiring"]} and "TEST Milk" not in {x["name"] for x in a["expiring"]}
    w = requests.get(f"{API}/stock-items/expiry-alerts", headers=ctx["w"]["H"]).json()
    assert w["enabled"] is False


def test_refusal_names_every_expired_item(ctx):
    c = ctx["r"]
    a = item(c, "TEST Yogurt", expiry_date=D(-3)).json()
    b = item(c, "TEST Cheese", expiry_date=D(-5)).json()
    led = {l["group"]: l["id"] for l in requests.get(f"{API}/ledgers", headers=c["H"]).json()}
    r = requests.post(f"{API}/vouchers", headers=c["H"], json={"voucher_type": "sales", "date": date.today().isoformat(), "party_ledger_id": led["cash"], "account_ledger_id": led["sales"],
                                                               "gst_type": "intra", "items": [{"item_id": x["id"], "description": "x", "qty": 1, "rate": 10, "gst_rate": 0} for x in (a, b)]})
    assert r.status_code == 400 and "TEST Yogurt" in r.json()["detail"] and "TEST Cheese" in r.json()["detail"] and "them" in r.json()["detail"]
