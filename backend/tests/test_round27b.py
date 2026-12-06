"""Round 27B: own email/WhatsApp accounts, CA client reports + schedules + history, bank instruction box, TDS follow-ups."""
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
    DB.memberships.delete_many({"business_id": {"$in": CREATED["bids"]}})


def _signup(tag, industry="services"):
    em = f"t27b{tag}{U}@test.in"
    r = requests.post(f"{API}/auth/signup", json={"business_name": f"TEST_27B {tag}", "name": "Owner", "email": em, "password": "Test@1234",
                                                  "state": "27-Maharashtra", "industry_type": industry}).json()
    CREATED["bids"].append(r["user"]["business_id"]); CREATED["emails"].append(em)
    s = requests.Session()
    s.headers.update({"Authorization": f"Bearer {r['token']}"})
    return s, r["user"]["business_id"]


@pytest.fixture(scope="module")
def ca():
    s, home = _signup("ca")
    c = s.post(f"{API}/ca/clients", json={"business_name": f"TEST_27B Client {U}", "state": "Maharashtra", "business_type": "proprietorship"})
    assert c.status_code == 200, c.text
    bid = c.json()["id"]
    CREATED["bids"].append(bid)
    return s, home, bid, f"{API}/ca/clients/{bid}"


def test_email_account_encrypted_and_masked(ca):
    s, home, _, _ = ca
    r = s.put(f"{API}/messaging/email", json={"provider": "other", "host": "127.0.0.1", "port": 1, "security": "starttls", "username": "me@firm.in",
                                               "password": "abcd efgh ijkl mnop", "from_email": "me@firm.in", "from_name": "Firm"})
    assert r.status_code == 200, r.text
    v = r.json()["email"]["view"]
    assert v["password"].endswith("op") and "abcd" not in v["password"]
    row = DB.msg_accounts.find_one({"business_id": home, "kind": "email"})
    assert "abcdefgh" not in row["cipher"] and "me@firm.in" not in row["cipher"]
    assert "cipher" not in s.get(f"{API}/messaging/accounts").json()["email"]
    # blank password keeps the saved one
    r = s.put(f"{API}/messaging/email", json={**v, "password": "", "from_email": "me@firm.in"})
    assert r.status_code == 200, r.text
    t = s.post(f"{API}/messaging/email/test", json={"to": "x@y.in"})
    assert t.status_code == 400 and "Could not reach 127.0.0.1:1" in t.json()["detail"]
    assert s.get(f"{API}/messaging/accounts").json()["email"]["last_test"]["ok"] is False


def test_whatsapp_validation_and_mask(ca):
    s, home, _, _ = ca
    assert s.put(f"{API}/messaging/whatsapp", json={"provider": "twilio", "account_sid": "bad", "auth_token": "x", "from_number": "+14155238886"}).status_code == 400
    r = s.put(f"{API}/messaging/whatsapp", json={"provider": "meta", "phone_number_id": "123456789012", "access_token": "EAAGsecrettoken1234"})
    assert r.status_code == 200, r.text
    assert "secret" not in r.json()["whatsapp"]["view"]["access_token"]
    assert s.delete(f"{API}/messaging/whatsapp").json()["whatsapp"] is None


def test_non_admin_cannot_edit(ca):
    s, home, _, _ = ca
    em = f"t27bacc{U}@test.in"
    CREATED["emails"].append(em)
    assert s.post(f"{API}/users", json={"name": "Acc", "email": em, "password": "Test@1234", "role": "accountant"}).status_code in (200, 201)
    tok = requests.post(f"{API}/auth/login", json={"email": em, "password": "Test@1234"}).json()["token"]
    H = {"Authorization": f"Bearer {tok}"}
    assert requests.put(f"{API}/messaging/email", headers=H, json={"host": "smtp.gmail.com", "username": "a@b.in", "password": "x", "from_email": "a@b.in"}).status_code == 403
    assert requests.get(f"{API}/messaging/accounts", headers=H).json()["can_edit"] is False


@pytest.mark.parametrize("kind", ["pl", "bs", "tb", "receivables", "payables"])
def test_reports_view_and_files(ca, kind):
    s, _, _, b = ca
    for p in ({"period": "day", "on": TODAY}, {"period": "week", "on": TODAY}, {"period": "month", "on": TODAY[:7]}, {"period": "custom", "from_date": TODAY[:8] + "01", "to_date": TODAY}):
        r = s.get(f"{b}/reports/{kind}", params=p)
        assert r.status_code == 200, r.text
        assert r.json()["sections"]
    assert s.get(f"{b}/reports/{kind}/file", params={"fmt": "pdf"}).content[:4] == b"%PDF"
    assert s.get(f"{b}/reports/{kind}/file", params={"fmt": "xlsx"}).content[:2] == b"PK"


def test_report_bad_dates_and_ledger(ca):
    s, _, bid, b = ca
    assert s.get(f"{b}/reports/pl", params={"period": "custom", "from_date": "2026-12-10", "to_date": "2026-12-01"}).status_code == 400
    assert s.get(f"{b}/reports/pl", params={"period": "day", "on": "2026-13-45"}).status_code == 400
    assert s.get(f"{b}/reports/ledger").status_code == 400
    led = s.get(f"{b}/reports-meta").json()["ledgers"][0]["id"]
    r = s.get(f"{b}/reports/ledger", params={"ledger_id": led})
    assert r.status_code == 200 and r.json()["sections"][0]["rows"][0]["particulars"] == "Opening balance"


def test_week_and_month_ranges(ca):
    s, _, _, b = ca
    r = s.get(f"{b}/reports/pl", params={"period": "week", "on": "2026-12-10"}).json()
    assert (r["from_date"], r["to_date"]) == ("2026-12-07", "2026-12-13")
    r = s.get(f"{b}/reports/pl", params={"period": "month", "on": "2026-02"}).json()
    assert (r["from_date"], r["to_date"]) == ("2026-02-01", "2026-02-28")


def test_send_one_tap_and_failed_and_history(ca):
    s, home, _, b = ca
    r = s.post(f"{b}/reports/send", json={"kind": "pl", "channel": "whatsapp", "to": "9876543210"})
    assert r.status_code == 200 and r.json()["mode"] == "one_tap"
    link = r.json()["link"]
    f = requests.get(link)
    assert f.status_code == 200 and f.content[:4] == b"%PDF", link
    r = s.post(f"{b}/reports/send", json={"kind": "tb", "channel": "email", "to": "client@test.in", "fmt": "xlsx"})
    assert r.status_code == 400 and "Could not reach" in r.json()["detail"]
    h = s.get(f"{b}/reports-history").json()
    assert [x["status"] for x in h[:2]] == ["failed", "one_tap"]
    assert requests.get(link.replace(link.split("/")[-2], "nope")).status_code == 404


def test_schedules_crud_and_run(ca):
    s, home, _, b = ca
    assert s.post(f"{b}/report-schedules", json={"reports": ["pl"], "frequency": "daily"}).status_code == 400
    r = s.post(f"{b}/report-schedules", json={"reports": ["pl", "bs"], "frequency": "weekly", "hour": 9, "emails": ["c@test.in"], "phones": ["9876543210"]})
    assert r.status_code == 200, r.text
    sc = r.json()
    assert sc["phones"] == ["+919876543210"] and any("WhatsApp" in w for w in sc["warnings"])
    run = s.post(f"{b}/report-schedules/{sc['id']}/run").json()
    assert run["failed"] == 1 and run["not_connected"] == 1, run
    h = s.get(f"{b}/reports-history").json()
    assert {x["status"] for x in h if x["schedule_id"] == sc["id"]} == {"failed", "not_connected"}
    r = s.put(f"{b}/report-schedules/{sc['id']}", json={"reports": ["tb"], "frequency": "monthly", "emails": ["c@test.in"], "active": False})
    assert r.status_code == 200 and r.json()["next_run"][8:10] in ("01", "31", "30", "28", "29")
    assert s.delete(f"{b}/report-schedules/{sc['id']}").json()["ok"]


def test_scheduler_runs_due(ca):
    import asyncio
    s, home, bid, b = ca
    sc = s.post(f"{b}/report-schedules", json={"reports": ["receivables"], "frequency": "daily", "emails": ["c@test.in"]}).json()
    DB.report_schedules.update_one({"id": sc["id"]}, {"$set": {"next_run": "2000-01-01T00:00:00+00:00"}})
    os.environ.setdefault("MONGO_URL", _env["MONGO_URL"].strip('"'))
    for k, v in _env.items():
        os.environ.setdefault(k, v.strip('"'))
    sys.path.insert(0, "/app/backend")
    import client_reports
    asyncio.run(client_reports.run_due())
    after = DB.report_schedules.find_one({"id": sc["id"]})
    assert after["next_run"] > TODAY and after["last_status"]
    s.delete(f"{b}/report-schedules/{sc['id']}")


def test_bank_instructions(ca):
    s, _, bid, b = ca
    build()
    text = "SALARY = Staff Salary (expense)\nIgnore SMS CHARGES\nReceipts from ACME -> Acme Traders (customer)\nMatch within 5 days\nblah blah"
    pv = s.post(f"{b}/bank/instructions/preview", json={"text": text}).json()
    assert len(pv["rules"]) == 3 and pv["match_days"] == 5 and pv["not_understood"] == ["blah blah"]
    with open(os.path.join(OUT, "sbi_statement.csv"), "rb") as fh:
        r = s.post(f"{b}/bank/statements", files={"file": ("sbi.csv", fh.read())}, data={"bank_key": "sbi", "instructions": text, "save_instructions": "true"})
    assert r.status_code == 200, r.text
    st = r.json()
    assert [x["count"] for x in st["instructions"]["rules"]] == [1, 1, 1] and st["instructions"]["match_days"] == 5
    tx = {t["description"]: t for t in s.get(f"{b}/bank/statements/{st['id']}").json()["txns"]}
    sal = tx["SALARY NOV STAFF"]
    assert sal["suggestion"]["new_ledger"] == {"name": "Staff Salary", "group": "indirect_expense"} and sal["suggestion"]["reason"].startswith("Your instruction")
    assert tx["SMS CHARGES QTR"]["status"] == "rejected"
    assert tx["NEFT CR-HDFC0001234-ACME TRADERS-INV PAY"]["suggestion"]["new_ledger"]["group"] == "sundry_debtors"
    assert s.get(f"{b}/bank/instructions").json()["text"] == text
    s.post(f"{b}/bank/txns/{tx['SMS CHARGES QTR']['id']}/reverse", json={"reason": "restore it"})
    s.delete(f"{b}/bank/statements/{st['id']}")


def test_tds_skip_with_tds_line_refused():
    s, bid = _signup("tds")
    L = {l["group"]: l for l in s.get(f"{API}/ledgers").json()}
    party = s.post(f"{API}/ledgers", json={"name": f"TEST_Contractor {U}", "group": "sundry_creditors", "tds_section": "194C", "pan": "ABCDE1234F"}).json()
    tl = s.post(f"{API}/tds/check", json={"date": TODAY, "entries": [{"ledger_id": party["id"], "debit": 40000}]}).json()["tds_ledger_id"]
    body = {"voucher_type": "payment", "date": TODAY, "narration": "t", "entries": [{"ledger_id": party["id"], "debit": 40000, "credit": 0},
                                                                                  {"ledger_id": L["bank"]["id"] if "bank" in L else L["cash"]["id"], "debit": 0, "credit": 39600},
                                                                                  {"ledger_id": tl, "debit": 0, "credit": 400}],
            "tds": {"action": "skip", "section": "194C", "rate": 1, "tds": 400, "reason": "Form 15G on file"}}
    r = s.post(f"{API}/vouchers", json=body)
    assert r.status_code == 400 and "Choose Deduct TDS" in r.json()["detail"], r.text
    body["tds"]["action"] = "deduct"
    assert s.post(f"{API}/vouchers", json=body).status_code == 200


def test_business_tagged_with_run():
    s, bid = _signup("tag")
    assert DB.businesses.find_one({"id": bid})["test_run"] == os.environ["PYTEST_RUN_TAG"]


def test_missing_key_fails_safely():
    import subprocess
    base = {k: v.strip('"') for k, v in _env.items() if k not in ("MSG_ENCRYPTION_KEY", "JWT_SECRET")}
    base["PATH"] = os.environ["PATH"]
    code = "import msg_accounts as m; print(m._box is None); print(m._box.decrypt(m._box.encrypt(b'x')) if m._box else '')"
    run = lambda env: subprocess.run([sys.executable, "-c", code], cwd="/app/backend", env=env, capture_output=True, text=True)
    out = run(base)
    assert out.returncode == 0 and out.stdout.startswith("True"), out.stderr
    out = run({**base, "MSG_ENCRYPTION_KEY": "short"})
    assert out.stdout.startswith("True"), out.stderr
    # derived from JWT_SECRET: deterministic across processes (same key after a redeploy)
    jwt = {**base, "JWT_SECRET": _env["JWT_SECRET"].strip('"')}
    enc = subprocess.run([sys.executable, "-c", "import msg_accounts as m; print(m._box.encrypt(b'hello').decode())"], cwd="/app/backend", env=jwt,
                         capture_output=True, text=True).stdout.strip()
    dec = subprocess.run([sys.executable, "-c", f"import msg_accounts as m; print(m._box.decrypt(b'{enc}').decode())"], cwd="/app/backend", env=jwt,
                         capture_output=True, text=True)
    assert dec.stdout.strip() == "hello", dec.stderr


def test_invoice_share_and_reminder_use_own_account():
    s, bid = _signup("share")
    L = {l["group"]: l for l in s.get(f"{API}/ledgers").json()}
    cust = s.post(f"{API}/ledgers", json={"name": f"TEST_Cust {U}", "group": "sundry_debtors", "phone": "9876543210", "email": "cust@test.in", "credit_days": 1}).json()
    v = s.post(f"{API}/vouchers", json={"voucher_type": "sales", "date": "2026-04-05", "party_ledger_id": cust["id"], "account_ledger_id": L["sales"]["id"], "gst_type": "intra",
                                        "items": [{"name": "Svc", "qty": 1, "rate": 1000, "gst_rate": 18, "unit": "Nos"}]})
    assert v.status_code == 200, v.text
    vid = v.json()["id"]
    r = s.post(f"{API}/vouchers/{vid}/share", json={"channel": "email"}).json()
    assert r["mode"] == "one_tap" and r["to"] == "cust@test.in" and "/i/" in r["text"]
    assert s.post(f"{API}/vouchers/{vid}/share").json()["phone"] == "9876543210"
    rm = s.post(f"{API}/reminders/{cust['id']}/send", json={"channel": "whatsapp"})
    assert rm.status_code == 200 and rm.json()["mode"] == "one_tap" and "overdue" in rm.json()["text"], rm.text
    s.put(f"{API}/messaging/email", json={"provider": "other", "host": "127.0.0.1", "port": 1, "username": "me@b.in", "password": "x", "from_email": "me@b.in"})
    f = s.post(f"{API}/vouchers/{vid}/share", json={"channel": "email"})
    assert f.status_code == 400 and "Could not reach" in f.json()["detail"]
    assert s.post(f"{API}/vouchers/{vid}/share", json={"channel": "whatsapp"}).json()["mode"] == "one_tap"
    assert s.post(f"{API}/reminders/{cust['id']}/send", json={"channel": "email"}).status_code == 400
    assert DB.reminders.find_one({"business_id": bid})["mode"] == "one_tap"


def test_clear_saved_instructions(ca):
    s, _, _, b = ca
    s.post(f"{b}/bank/instructions/preview", json={"text": "x"})
    DB.bank_instructions.update_one({"business_id": ca[2]}, {"$set": {"business_id": ca[2], "text": "Ignore SWEEP"}}, upsert=True)
    assert s.get(f"{b}/bank/instructions").json()["text"] == "Ignore SWEEP"
    assert s.delete(f"{b}/bank/instructions").json()["ok"]
    assert s.get(f"{b}/bank/instructions").json()["text"] == ""
