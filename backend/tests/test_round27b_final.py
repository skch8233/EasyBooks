"""Round 27B final pass: share/reminder channel API, scheduled history links, bank skip reason, empty instruction upload keeps saved, health."""
import os
import sys
import uuid
from datetime import date

import pytest
import requests
from pymongo import MongoClient

sys.path.insert(0, os.path.dirname(__file__))
from bank_samples_gen import OUT, build  # noqa: E402

BASE = os.environ["REACT_APP_BACKEND_URL"].rstrip("/")
API = BASE + "/api"
_env = dict(l.strip().split("=", 1) for l in open("/app/backend/.env") if "=" in l)
DB = MongoClient(_env["MONGO_URL"].strip('"'))[_env["DB_NAME"].strip('"')]
U = uuid.uuid4().hex[:6]
CREATED = {"bids": [], "emails": []}
TODAY = date.today().isoformat()


@pytest.fixture(scope="module", autouse=True)
def cleanup():
    yield
    for col in DB.list_collection_names():
        DB[col].delete_many({"business_id": {"$in": CREATED["bids"]}})
    DB.businesses.delete_many({"id": {"$in": CREATED["bids"]}})
    DB.users.delete_many({"email": {"$in": CREATED["emails"]}})


def _signup(tag):
    em = f"t27bf{tag}{U}@test.in"
    r = requests.post(f"{API}/auth/signup", json={"business_name": f"TEST_27BF {tag}", "name": "Owner", "email": em, "password": "Test@1234",
                                                  "state": "27-Maharashtra", "industry_type": "services"}).json()
    CREATED["bids"].append(r["user"]["business_id"]); CREATED["emails"].append(em)
    s = requests.Session()
    s.headers.update({"Authorization": f"Bearer {r['token']}"})
    return s, r["user"]["business_id"]


@pytest.fixture(scope="module")
def shop():
    s, bid = _signup("shop")
    L = {l["group"]: l for l in s.get(f"{API}/ledgers").json()}
    cust = s.post(f"{API}/ledgers", json={"name": f"TEST_Cust {U}", "group": "sundry_debtors", "phone": "9876543210", "email": "cust@test.in", "credit_days": 1}).json()
    nomail = s.post(f"{API}/ledgers", json={"name": f"TEST_NoMail {U}", "group": "sundry_debtors", "phone": "", "credit_days": 1}).json()
    vids = []
    for c in (cust, nomail):
        v = s.post(f"{API}/vouchers", json={"voucher_type": "sales", "date": "2026-04-05", "party_ledger_id": c["id"], "account_ledger_id": L["sales"]["id"],
                                            "gst_type": "intra", "items": [{"name": "Svc", "qty": 1, "rate": 1000, "gst_rate": 18, "unit": "Nos"}]})
        assert v.status_code == 200, v.text
        vids.append(v.json()["id"])
    return s, bid, cust, nomail, vids


# Health
def test_health():
    r = requests.get(f"{API}/health")
    assert r.status_code == 200 and r.json()["status"] == "ok"


# Share: one_tap for both channels, fields correct, party without email/phone
def test_share_one_tap_fields(shop):
    s, _, cust, nomail, (v1, v2) = shop
    e = s.post(f"{API}/vouchers/{v1}/share", json={"channel": "email"}).json()
    assert e["mode"] == "one_tap" and e["channel"] == "email" and e["to"] == "cust@test.in" and e["subject"].startswith("Invoice")
    w = s.post(f"{API}/vouchers/{v1}/share", json={"channel": "whatsapp"}).json()
    assert w["mode"] == "one_tap" and w["to"] == "9876543210" and w["token"] == e["token"]
    n = s.post(f"{API}/vouchers/{v2}/share", json={"channel": "email"}).json()
    assert n["mode"] == "one_tap" and n["to"] == ""
    assert s.post(f"{API}/vouchers/{v1}/share", json={"channel": "sms"}).status_code == 422


# Reminders: one_tap by email with ledger email, recorded channel
def test_reminder_email_one_tap(shop):
    s, bid, cust, _, _ = shop
    r = s.post(f"{API}/reminders/{cust['id']}/send", json={"channel": "email"})
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["mode"] == "one_tap" and j["channel"] == "email" and j["to"] == "cust@test.in" and "Payment reminder" in j["subject"]
    h = s.get(f"{API}/reminders/history").json()[0]
    assert h["channel"] == "email" and h["mode"] == "one_tap"
    # no body defaults to whatsapp
    assert s.post(f"{API}/reminders/{cust['id']}/send").json()["channel"] == "whatsapp"


# Connected SMTP unreachable -> 400 Could not reach; reminder not recorded on failure
def test_unreachable_smtp_errors(shop):
    s, bid, cust, nomail, (v1, v2) = shop
    before = DB.reminders.count_documents({"business_id": bid})
    assert s.put(f"{API}/messaging/email", json={"provider": "other", "host": "127.0.0.1", "port": 1, "username": "me@b.in", "password": "x", "from_email": "me@b.in"}).status_code == 200
    f = s.post(f"{API}/vouchers/{v1}/share", json={"channel": "email"})
    assert f.status_code == 400 and "Could not reach 127.0.0.1:1" in f.json()["detail"]
    r = s.post(f"{API}/reminders/{cust['id']}/send", json={"channel": "email"})
    assert r.status_code == 400 and "Could not reach" in r.json()["detail"]
    assert DB.reminders.count_documents({"business_id": bid}) == before
    # connected but customer has no email -> one_tap (no crash)
    n = s.post(f"{API}/vouchers/{v2}/share", json={"channel": "email"})
    assert n.status_code == 200 and n.json()["mode"] == "one_tap"
    # explicit bad address
    b = s.post(f"{API}/vouchers/{v1}/share", json={"channel": "email", "to": "bad"})
    assert b.status_code == 400
    s.delete(f"{API}/messaging/email")


@pytest.fixture(scope="module")
def client():
    s, home = _signup("ca")
    c = s.post(f"{API}/ca/clients", json={"business_name": f"TEST_27BF Client {U}", "state": "Maharashtra", "business_type": "proprietorship"})
    assert c.status_code == 200, c.text
    CREATED["bids"].append(c.json()["id"])
    return s, home, c.json()["id"], f"{API}/ca/clients/{c.json()['id']}"


# Scheduled run -> history rows carry links that download
def test_scheduled_history_has_links(client):
    s, _, _, b = client
    sc = s.post(f"{b}/report-schedules", json={"reports": ["pl", "tb"], "frequency": "daily", "emails": ["c@test.in"], "phones": ["9876543210"]}).json()
    run = s.post(f"{b}/report-schedules/{sc['id']}/run").json()
    assert run["not_connected"] == 2, run
    rows = [h for h in s.get(f"{b}/reports-history").json() if h.get("schedule_id") == sc["id"]]
    assert len(rows) == 2 and {r["channel"] for r in rows} == {"email", "whatsapp"}
    for r in rows:
        assert len(r["links"]) == 2
        f = requests.get(r["links"][0]["url"])
        assert f.status_code == 200 and f.content[:4] == b"%PDF"
    lst = s.get(f"{b}/report-schedules").json()
    one = next(x for x in (lst if isinstance(lst, list) else lst.get("schedules", [])) if x["id"] == sc["id"])
    assert one["last_run"] and one["next_run"]
    s.delete(f"{b}/report-schedules/{sc['id']}")


# Bank: ignore rule reason + empty instructions upload keeps saved text
def test_bank_skip_reason_and_keep_saved(client):
    s, _, _, b = client
    build()
    text = "Ignore SMS CHARGES"
    data = open(os.path.join(OUT, "sbi_statement.csv"), "rb").read()
    r = s.post(f"{b}/bank/statements", files={"file": ("sbi.csv", data)}, data={"bank_key": "sbi", "instructions": text, "save_instructions": "true"})
    assert r.status_code == 200, r.text
    st = r.json()
    tx = {t["description"]: t for t in s.get(f"{b}/bank/statements/{st['id']}").json()["txns"]}
    sms = tx["SMS CHARGES QTR"]
    assert sms["status"] == "rejected" and sms["suggestion"]["reason"] == "Skipped by your instruction: Ignore SMS CHARGES"
    s.delete(f"{b}/bank/statements/{st['id']}")
    r2 = s.post(f"{b}/bank/statements", files={"file": ("sbi.csv", data)}, data={"bank_key": "sbi", "instructions": "", "save_instructions": "true"})
    assert r2.status_code == 200, r2.text
    assert s.get(f"{b}/bank/instructions").json()["text"] == text
    s.delete(f"{b}/bank/statements/{r2.json()['id']}")
