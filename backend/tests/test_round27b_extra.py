"""Round 27B extra checks: messaging permissions/edge cases, report scoping, schedules validation, bank instruction edge cases, TDS skip on PUT."""
import os
import sys
import uuid
from datetime import date

import pytest
import requests
from pymongo import MongoClient

sys.path.insert(0, os.path.dirname(__file__))
from bank_samples_gen import OUT, build  # noqa: E402

API = os.environ["REACT_APP_BACKEND_URL"].rstrip("/") + "/api"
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
    em = f"t27bx{tag}{U}@test.in"
    r = requests.post(f"{API}/auth/signup", json={"business_name": f"TEST_27BX {tag}", "name": "Owner", "email": em, "password": "Test@1234",
                                                  "state": "27-Maharashtra", "industry_type": "services"}).json()
    CREATED["bids"].append(r["user"]["business_id"]); CREATED["emails"].append(em)
    s = requests.Session()
    s.headers.update({"Authorization": f"Bearer {r['token']}"})
    return s, r["user"]["business_id"]


@pytest.fixture(scope="module")
def ca():
    s, home = _signup("ca")
    out = []
    for i in range(2):
        c = s.post(f"{API}/ca/clients", json={"business_name": f"TEST_27BX Client{i} {U}", "state": "Maharashtra", "business_type": "proprietorship"})
        assert c.status_code == 200, c.text
        CREATED["bids"].append(c.json()["id"]); out.append(c.json()["id"])
    return s, home, out


@pytest.fixture(scope="module")
def acc(ca):
    s, _, _ = ca
    em = f"t27bxacc{U}@test.in"
    CREATED["emails"].append(em)
    assert s.post(f"{API}/users", json={"name": "Acc", "email": em, "password": "Test@1234", "role": "accountant"}).status_code in (200, 201)
    tok = requests.post(f"{API}/auth/login", json={"email": em, "password": "Test@1234"}).json()["token"]
    return {"Authorization": f"Bearer {tok}"}


# Messaging: accountant can't test/delete; GET shows view without cipher
def test_accountant_cannot_delete_or_test(ca, acc):
    s, _, _ = ca
    assert s.put(f"{API}/messaging/whatsapp", json={"provider": "meta", "phone_number_id": "1234567890", "access_token": "EAAtoken5678"}).status_code == 200
    assert requests.delete(f"{API}/messaging/whatsapp", headers=acc).status_code == 403
    assert requests.post(f"{API}/messaging/whatsapp/test", headers=acc, json={"to": "9876543210"}).status_code == 403
    g = requests.get(f"{API}/messaging/accounts", headers=acc).json()
    assert g["whatsapp"]["view"]["phone_number_id"] == "1234567890" and "cipher" not in g["whatsapp"] and "EAAtoken" not in str(g)
    s.delete(f"{API}/messaging/whatsapp")


# Messaging: Twilio re-save with blank secrets keeps them; switching provider requires new token
def test_twilio_keep_and_switch(ca):
    s, home, _ = ca
    sid = "AC" + "a" * 32
    r = s.put(f"{API}/messaging/whatsapp", json={"provider": "twilio", "account_sid": sid, "auth_token": "tok123456", "from_number": "+14155238886"})
    assert r.status_code == 200, r.text
    v = r.json()["whatsapp"]["view"]
    assert v["account_sid"].endswith("aaaa") and sid not in str(r.json())
    r = s.put(f"{API}/messaging/whatsapp", json={"provider": "twilio", "account_sid": "", "auth_token": "", "from_number": "+14155238886"})
    assert r.status_code == 200, r.text
    assert s.put(f"{API}/messaging/whatsapp", json={"provider": "meta", "phone_number_id": "1234567890", "access_token": ""}).status_code == 400
    bad = s.put(f"{API}/messaging/whatsapp", json={"provider": "twilio", "account_sid": sid, "auth_token": "x", "from_number": "12"})
    assert bad.status_code == 400 and "sender number" in bad.json()["detail"]
    s.delete(f"{API}/messaging/whatsapp")


# Messaging: test with nothing connected / bad email
def test_test_send_not_connected(ca):
    s, _, _ = ca
    r = s.post(f"{API}/messaging/whatsapp/test", json={"to": "9876543210"})
    assert r.status_code == 400 and "Connect your WhatsApp" in r.json()["detail"]
    r = s.post(f"{API}/messaging/email/test", json={"to": "notanemail"})
    assert r.status_code == 400
    assert s.put(f"{API}/messaging/email", json={"host": "smtp.gmail.com", "username": "a@b.in", "password": "", "from_email": "a@b.in"}).status_code == 400


# Reports: ledger of another client is not readable
def test_ledger_scoped_to_client(ca):
    s, _, (c0, c1) = ca
    other = s.get(f"{API}/ca/clients/{c1}/reports-meta").json()["ledgers"][0]["id"]
    r = s.get(f"{API}/ca/clients/{c0}/reports/ledger", params={"ledger_id": other})
    assert r.status_code == 404, r.text


# Reports: ledger PDF + xlsx and public xlsx link via one-tap email
def test_ledger_file_and_one_tap_email(ca):
    s, _, (c0, _) = ca
    b = f"{API}/ca/clients/{c0}"
    led = s.get(f"{b}/reports-meta").json()["ledgers"][0]["id"]
    assert s.get(f"{b}/reports/ledger/file", params={"fmt": "pdf", "ledger_id": led}).content[:4] == b"%PDF"
    r = s.post(f"{b}/reports/send", json={"kind": "ledger", "ledger_id": led, "channel": "email", "to": "client@test.in", "fmt": "xlsx"})
    assert r.status_code == 200 and r.json()["mode"] == "one_tap", r.text
    assert "Download:" in r.json()["text"]
    f = requests.get(r.json()["link"])
    assert f.status_code == 200 and f.content[:2] == b"PK"
    h = s.get(f"{b}/reports-history").json()[0]
    assert h["status"] == "one_tap" and h["channel"] == "email" and "_id" not in h


# Schedules: validation
def test_schedule_validation(ca):
    s, _, (c0, _) = ca
    b = f"{API}/ca/clients/{c0}"
    assert s.post(f"{b}/report-schedules", json={"reports": ["pl"], "frequency": "daily", "phones": ["123"]}).status_code == 400
    assert s.post(f"{b}/report-schedules", json={"reports": ["pl"], "frequency": "daily", "emails": ["bad"]}).status_code == 422
    assert s.post(f"{b}/report-schedules", json={"reports": ["ledger"], "frequency": "daily", "emails": ["a@b.in"]}).status_code == 422
    assert s.post(f"{b}/report-schedules", json={"reports": ["pl"], "frequency": "daily", "hour": 24, "emails": ["a@b.in"]}).status_code == 422
    assert s.put(f"{b}/report-schedules/nope", json={"reports": ["pl"], "frequency": "daily", "emails": ["a@b.in"]}).status_code == 404
    assert s.post(f"{b}/report-schedules/nope/run").status_code == 404


# Bank instructions: preview edge cases and too long text
def test_instruction_preview_edges(ca):
    s, _, (c0, _) = ca
    b = f"{API}/ca/clients/{c0}"
    pv = s.post(f"{b}/bank/instructions/preview", json={"text": "Treat SWIGGY as Staff Welfare\nPayments to RENT -> Office Rent (expense)\nSkip SWEEP\n# comment\nab = x"}).json()
    assert len(pv["rules"]) == 3, pv
    assert pv["not_understood"] == ["ab = x"]
    build()
    with open(os.path.join(OUT, "sbi_statement.csv"), "rb") as fh:
        r = s.post(f"{b}/bank/statements", files={"file": ("sbi.csv", fh.read())}, data={"bank_key": "sbi", "instructions": "x" * 4001})
    assert r.status_code == 400


# TDS: PUT a payment with skip + TDS Payable line is refused too
def test_tds_skip_refused_on_put():
    s, _ = _signup("tds")
    L = {l["group"]: l for l in s.get(f"{API}/ledgers").json()}
    party = s.post(f"{API}/ledgers", json={"name": f"TEST_Con {U}", "group": "sundry_creditors", "tds_section": "194C", "pan": "ABCDE1234F"}).json()
    tl = s.post(f"{API}/tds/check", json={"date": TODAY, "entries": [{"ledger_id": party["id"], "debit": 40000}]}).json()["tds_ledger_id"]
    bank = L["bank"]["id"] if "bank" in L else L["cash"]["id"]
    body = {"voucher_type": "payment", "date": TODAY, "narration": "t", "entries": [{"ledger_id": party["id"], "debit": 40000, "credit": 0},
            {"ledger_id": bank, "debit": 0, "credit": 39600}, {"ledger_id": tl, "debit": 0, "credit": 400}],
            "tds": {"action": "deduct", "section": "194C", "rate": 1, "tds": 400}}
    r = s.post(f"{API}/vouchers", json=body)
    assert r.status_code == 200, r.text
    vid = r.json()["id"]
    body["tds"] = {"action": "skip", "section": "194C", "rate": 1, "tds": 400, "reason": "Form 15G on file"}
    r = s.put(f"{API}/vouchers/{vid}", json=body)
    assert r.status_code == 400 and "Choose Deduct TDS" in r.json()["detail"], r.text
    # removing TDS line at 20k (below limit) saves with bank = full amount
    body2 = {**body, "entries": [{"ledger_id": party["id"], "debit": 20000, "credit": 0}, {"ledger_id": bank, "debit": 0, "credit": 20000}]}
    body2.pop("tds")
    r = s.put(f"{API}/vouchers/{vid}", json=body2)
    assert r.status_code == 200, r.text
    v = s.get(f"{API}/vouchers/{vid}").json()
    assert not v.get("tds") and all(e["ledger_id"] != tl for e in v["entries"])
