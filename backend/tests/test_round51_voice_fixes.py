# Round 50/51 retest: voice fixes (line group wins, report links, fixed replies, speak/cancel ownership, two-ledger rollback,
# free-grant marker, voice_used), plus Round 51 Google site-verification file. Live AI: run alone with -n 0.
import os
import random
import uuid

import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
API = f"{BASE_URL}/api"
T = 90
ST = {}
GOOGLE = "google-site-verification: google7fc798589c74cf66.html"


def _db():
    from conftest import _db as d
    return d()


def _login(email, pw):
    r = requests.post(f"{API}/auth/login", json={"email": email, "password": pw}, timeout=30)
    assert r.status_code == 200, r.text
    s = requests.Session()
    s.headers.update({"Authorization": f"Bearer {r.json()['token']}"})
    return s


def _ask(s, text, lang=""):
    return s.post(f"{API}/voice/ask", json={"text": text, "language": lang}, timeout=T)


def _leds(s):
    return {l["name"].lower(): l for l in s.get(f"{API}/ledgers").json()}


@pytest.fixture(scope="module")
def sup():
    return _login("admin@easybooks.in", "Admin@123")


@pytest.fixture(scope="module")
def biz(sup):
    u = uuid.uuid4().hex[:8]
    email = f"test_r51v_{u}@example.com"
    r = requests.post(f"{API}/auth/signup", json={"business_name": f"TEST_R51V {u}", "name": "TEST R51", "email": email, "password": "Test@1234",
                                                 "phone": f"9{random.randint(100000000, 999999999)}", "state": "27-Maharashtra", "gstin": "27AAPFU0939F1ZV",
                                                 "industry_type": "wholesale", "industry_mode": "complete"}, timeout=60)
    assert r.status_code == 200, r.text
    s = requests.Session()
    s.headers.update({"Authorization": f"Bearer {r.json()['token']}"})
    bid = s.get(f"{API}/auth/me").json()["business_id"]
    yield {"s": s, "bid": bid, "email": email}
    db = _db()  # cleanup only this business
    for c in db.list_collection_names():
        db[c].delete_many({"business_id": bid})
    db.ai_credit_log.delete_many({"client_bid": bid})
    db.voice_free_grants.delete_many({"business_id": bid})
    db.businesses.delete_many({"id": bid})


# ---------- Round 51 Google verification file ----------
class TestGoogleFile:
    def test_exact_body(self):
        r = requests.get(f"{BASE_URL}/google7fc798589c74cf66.html", timeout=30)
        assert r.status_code == 200
        assert r.content == GOOGLE.encode(), r.content[:200]
        assert "text/html" in r.headers.get("content-type", "")


# ---------- free grant + voice_used ----------
class TestGrant:
    def test_free_grant_marker_done(self, biz):
        d = biz["s"].get(f"{API}/voice/status").json()
        assert d["balance"] == 10
        m = _db().voice_free_grants.find_one({"business_id": biz["bid"]})
        assert m and m.get("done") is True and m["credits"] == 10, m
        biz["s"].get(f"{API}/voice/status")
        assert len([x for x in biz["s"].get(f"{API}/voice/status").json()["log"] if x["kind"] == "free"]) == 1

    def test_top_up(self, sup, biz):
        r = sup.post(f"{API}/super/ai/credits", json={"business_id": biz["bid"], "credits": 20, "reference": "TEST_R51", "own_books": True}, timeout=30)
        assert r.status_code == 200, r.text


# ---------- entries ----------
class TestEntryFixes:
    def test_sales_line_group_wins(self, biz):
        s = biz["s"]
        r = _ask(s, "Sold 4 shirts at 250 each with 5% GST to TEST_Group Party on credit")
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["reply"] == "The entry is ready. Please check it and approve.", d["reply"]
        p = d["proposal"]
        assert p["party"]["new"], p["party"]
        # UI changes only voice-line-group-0 (the party line); party copy keeps the old group
        for l in p["lines"]:
            if l.get("new"):
                l["group"] = "sundry_creditors"
        q = s.post(f"{API}/voice/sessions/{d['id']}/preview", json={"entry": p}, timeout=30).json()
        assert any("Sundry Creditors" in i for i in q["issues"]), q["issues"]
        nl = [l for l in q["lines"] if l.get("new")][0]
        assert nl["group"] == "sundry_creditors" and q["party"]["group"] == "sundry_creditors", (nl, q["party"])
        r = s.post(f"{API}/voice/sessions/{d['id']}/approve", json={"entry": q}, timeout=60)
        assert r.status_code == 200, r.text
        assert _leds(s)["test_group party"]["group"] == "sundry_creditors"

    def test_two_new_ledgers_rollback(self, biz):
        s = biz["s"]
        d = _ask(s, "Paid 600 cash for office cleaning").json()
        assert d["intent"] == "entry", d
        bad_name = "TEST_RB B " + "x" * 130  # over the 120-char ledger name limit -> 2nd ledger fails
        e = {"voucher_type": "journal", "date": d["proposal"]["date"], "narration": "TEST rollback", "reference_no": "",
             "lines": [{"ledger": "TEST_RB A Zqx", "new": True, "group": "indirect_expenses", "debit": 100, "credit": 0},
                       {"ledger": bad_name, "new": True, "group": "indirect_incomes", "debit": 0, "credit": 100}]}
        q = s.post(f"{API}/voice/sessions/{d['id']}/preview", json={"entry": e}, timeout=30).json()
        assert q["balanced"], q
        r = s.post(f"{API}/voice/sessions/{d['id']}/approve", json={"entry": e}, timeout=60)
        ST["rb_code"] = r.status_code
        assert r.status_code >= 400, r.text
        L = _leds(s)
        assert "test_rb a zqx" not in L, "1st new ledger left behind"
        assert not any(k.startswith("test_rb b") for k in L)
        sess = [x for x in s.get(f"{API}/voice/sessions").json() if x["id"] == d["id"]][0]
        assert sess["status"] == "draft", sess["status"]
        ST["rb_sid"] = d["id"]

    def test_wrong_sales_account_blocks(self, biz):
        s = biz["s"]
        d = _ask(s, "Sold 1 bag at 400 with 0% GST to TEST_Blocky on credit").json()
        p = d["proposal"]
        for l in p["lines"]:
            if l.get("new"):
                l["group"] = "sundry_debtors"
        p["account"] = {"ledger": "Cash", "new": False}
        r = s.post(f"{API}/voice/sessions/{d['id']}/approve", json={"entry": p}, timeout=60)
        assert r.status_code == 400 and "Fix these first" in r.json()["detail"] and "must be a" in r.json()["detail"], r.text
        assert "test_blocky" not in _leds(s)
        ST["blocky"] = d["id"]


# ---------- questions ----------
class TestLinks:
    def test_receivables_payables_link(self, biz):
        s = biz["s"]
        d = _ask(s, "How much do customers owe me?").json()
        assert d["answer"]["link"] == "/reports/receivables", d.get("answer")
        d = _ask(s, "How much do I owe to suppliers?").json()
        assert d["answer"]["link"] == "/reports/payables", d.get("answer")


# ---------- ownership ----------
class TestOwnership:
    def test_speak_cancel_other_user(self, biz):
        s = biz["s"]
        em = f"test_r51de_{uuid.uuid4().hex[:6]}@example.com"
        r = s.post(f"{API}/users", json={"name": "TEST R51 DE", "email": em, "password": "Test@1234", "role": "data_entry"})
        assert r.status_code == 200, r.text
        de = _login(em, "Test@1234")
        # data_entry: admin's session -> speak 404, cancel 403
        assert de.post(f"{API}/voice/speak", json={"session_id": ST["blocky"]}, timeout=30).status_code == 404
        assert de.post(f"{API}/voice/sessions/{ST['blocky']}/cancel").status_code == 403
        # data_entry's own session: admin can cancel, admin cannot speak it
        d = _ask(de, "Paid 300 cash for tea").json()
        assert s.post(f"{API}/voice/speak", json={"session_id": d["id"]}, timeout=30).status_code == 404
        assert s.post(f"{API}/voice/sessions/{d['id']}/cancel").status_code == 200

    def test_voice_used_matches_log(self, sup):
        g = sup.get(f"{API}/platform/voice-ai").json()
        rows = list(_db().ai_credit_log.find({"kind": {"$in": ["usage", "refund"]}, "note": {"$regex": "^Voice: "}}, {"credits": 1}))
        exp = -round(sum(x["credits"] for x in rows), 2)
        assert g["voice_used"] >= 0 and abs(g["voice_used"] - exp) < 0.02, (g["voice_used"], exp)
