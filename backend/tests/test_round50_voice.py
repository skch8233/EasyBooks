# Round 50: Voice Accounting (AI credits wallet, free grant, ask/preview/approve, roles, questions, STT/TTS, AI credit purchase, module gate)
# Live AI calls: run this file alone, sequentially (no xdist).
import os
import random
import re
import uuid
from datetime import date

import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
API = f"{BASE_URL}/api"
T = 90
TODAY = date.today().isoformat()
ST = {}


def _db():
    from conftest import _db as d
    return d()


def _login(email, pw):
    r = requests.post(f"{API}/auth/login", json={"email": email, "password": pw}, timeout=30)
    assert r.status_code == 200, r.text
    s = requests.Session()
    s.headers.update({"Authorization": f"Bearer {r.json()['token']}"})
    return s


def _signup(tag):
    u = uuid.uuid4().hex[:8]
    email = f"test_r50{tag}_{u}@example.com"
    r = requests.post(f"{API}/auth/signup", json={"business_name": f"TEST_R50 {tag} {u}", "name": "TEST R50", "email": email, "password": "Test@1234",
                                                 "phone": f"9{random.randint(100000000, 999999999)}", "state": "27-Maharashtra", "gstin": "27AAPFU0939F1ZV",
                                                 "industry_type": "wholesale", "industry_mode": "complete"}, timeout=60)
    assert r.status_code == 200, r.text
    s = requests.Session()
    s.headers.update({"Authorization": f"Bearer {r.json()['token']}"})
    me = s.get(f"{API}/auth/me").json()
    return s, me, email


def _ask(s, text, lang=""):
    r = s.post(f"{API}/voice/ask", json={"text": text, "language": lang}, timeout=T)
    return r


def _leds(s):
    return {l["name"].lower(): l for l in s.get(f"{API}/ledgers").json()}


@pytest.fixture(scope="module")
def sup():
    return _login("admin@easybooks.in", "Admin@123")


@pytest.fixture(scope="module")
def biz(sup):
    s, me, email = _signup("a")
    ST["bid"] = me.get("business_id") or me.get("user", {}).get("business_id")
    ST["email"] = email
    return {"s": s, "me": me, "bid": ST["bid"]}


# ---------- free grant ----------
class TestFreeGrant:
    def test_first_status_grants_10(self, biz):
        r = biz["s"].get(f"{API}/voice/status")
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["balance"] == 10
        assert any(x["kind"] == "free" and x["credits"] == 10 for x in d["log"])
        assert d["can_prepare"] and d["can_post"] and d["per_command"] == 1

    def test_second_status_no_regrant(self, biz):
        d = biz["s"].get(f"{API}/voice/status").json()
        assert d["balance"] == 10
        assert len([x for x in d["log"] if x["kind"] == "free"]) == 1

    def test_same_owner_email_other_business_no_grant(self, biz):
        s2, me2, _ = _signup("b")
        bid2 = me2.get("business_id") or me2.get("user", {}).get("business_id")
        _db().businesses.update_one({"id": bid2}, {"$set": {"owner_email": ST["email"]}})
        d = s2.get(f"{API}/voice/status").json()
        assert d["balance"] == 0, d
        assert not any(x["kind"] == "free" for x in d["log"])
        ST["s2"] = s2
        ST["bid2"] = bid2

    def test_zero_balance_ask_and_stt_402(self):
        s2 = ST["s2"]
        r = _ask(s2, "cash balance kitna hai")
        assert r.status_code == 402, r.text
        assert "credit" in r.json()["detail"].lower()
        r = s2.post(f"{API}/voice/stt", files={"audio": ("a.webm", b"x" * 5000, "audio/webm")}, timeout=T)
        assert r.status_code == 402, r.text

    def test_super_grant(self, sup, biz):
        r = sup.post(f"{API}/super/ai/credits", json={"business_id": biz["bid"], "credits": 30, "reference": "TEST_R50", "own_books": True}, timeout=30)
        assert r.status_code == 200, r.text
        assert biz["s"].get(f"{API}/voice/status").json()["balance"] == 40


# ---------- entries ----------
class TestEntries:
    def test_hinglish_rent_payment(self, biz):
        s = biz["s"]
        r = _ask(s, "aaj 5000 rupaye ka kiraya cash se diya")
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["intent"] == "entry" and d["status"] == "draft", d
        p = d["proposal"]
        assert p["voucher_type"] == "payment", p
        dr = [l for l in p["lines"] if l["debit"] > 0]
        cr = [l for l in p["lines"] if l["credit"] > 0]
        assert dr and "rent" in dr[0]["ledger"].lower() or "kiraya" in dr[0]["ledger"].lower(), p["lines"]
        assert cr and cr[0]["ledger"].lower() == "cash" and cr[0]["credit"] == 5000, p["lines"]
        assert p["balanced"] and p["total_debit"] == 5000
        assert d["balance"] == 39
        log = s.get(f"{API}/voice/status").json()["log"]
        assert any(x["kind"] == "usage" and x["credits"] == -1 and x["ref"] == d["id"] for x in log)
        ST["rent"] = d

    def test_approve_rent_posts(self, biz):
        s, d = biz["s"], ST["rent"]
        r = s.post(f"{API}/voice/sessions/{d['id']}/approve", json={"entry": d["proposal"]}, timeout=60)
        assert r.status_code == 200, r.text
        a = r.json()
        assert a["status"] == "posted" and a["voucher_no"], a
        v = s.get(f"{API}/vouchers/{a['voucher_id']}").json()
        assert v["voucher_type"] == "payment"
        ents = v["entries"]
        assert round(sum(e["debit"] for e in ents), 2) == 5000 == round(sum(e["credit"] for e in ents), 2)
        sess = [x for x in s.get(f"{API}/voice/sessions").json() if x["id"] == d["id"]][0]
        assert sess["status"] == "posted" and sess["voucher_no"] == a["voucher_no"] and sess["approved_by"] and sess.get("edited")
        r2 = s.post(f"{API}/voice/sessions/{d['id']}/approve", json={"entry": d["proposal"]}, timeout=60)
        assert r2.status_code == 400
        logs = s.get(f"{API}/audit-logs", params={"entity": "voice"}).json()
        rows = logs if isinstance(logs, list) else logs.get("rows") or logs.get("items") or []
        assert any(x.get("entity") == "voice" and x.get("entity_id") == d["id"] for x in rows), str(rows)[:300]

    def test_sales_new_party_gst(self, biz):
        s = biz["s"]
        r = _ask(s, "Sold 10 shirts at 500 each with 5% GST to TEST_Sharma Garments on credit")
        assert r.status_code == 200, r.text
        d = r.json()
        p = d["proposal"]
        assert p["voucher_type"] == "sales", p
        assert p["party"]["new"] is True, p["party"]
        ln = {l["ledger"].lower(): l for l in p["lines"]}
        party = [l for l in p["lines"] if l.get("new")][0]
        assert party["debit"] == 5250, p["lines"]
        assert ln["sales"]["credit"] == 5000
        assert ln["cgst"]["credit"] == 125 and ln["sgst"]["credit"] == 125, p["lines"]
        assert p["balanced"]
        assert any("New ledger" in i for i in p["issues"])
        ST["sales"] = d

    def test_preview_unbalanced_and_missing_group_block(self, biz):
        s, d = biz["s"], ST["sales"]
        p = d["proposal"]
        # Round 50 fix: the group on the preview line wins over the party copy, so blank both
        bad = {**p, "party": {**p["party"], "group": ""}, "lines": [{**l, "group": ""} if l.get("new") else l for l in p["lines"]]}
        r = s.post(f"{API}/voice/sessions/{d['id']}/preview", json={"entry": bad}, timeout=30)
        assert r.status_code == 200
        assert any("choose its group" in i for i in r.json()["issues"]), r.json()["issues"]
        r = s.post(f"{API}/voice/sessions/{d['id']}/approve", json={"entry": bad}, timeout=30)
        assert r.status_code == 400 and "group" in r.json()["detail"].lower(), r.text
        assert "test_sharma garments" not in _leds(s)

    def test_approve_sales_creates_ledger(self, biz):
        s, d = biz["s"], ST["sales"]
        p = d["proposal"]
        if not p["party"]["group"]:
            p["party"]["group"] = "sundry_debtors"
        assert "test_sharma garments" not in _leds(s)
        r = s.post(f"{API}/voice/sessions/{d['id']}/approve", json={"entry": p}, timeout=60)
        assert r.status_code == 200, r.text
        a = r.json()
        assert a["status"] == "posted" and a["new_ledgers"], a
        L = _leds(s)
        assert "test_sharma garments" in L
        v = s.get(f"{API}/vouchers/{a['voucher_id']}").json()
        assert abs(v.get("amount", v.get("total", 5250)) - 5250) < 0.01 or any(e["debit"] == 5250 for e in v["entries"])

    def test_receipt_journal_contra(self, biz):
        s = biz["s"]
        for text, vt in (("Received 2000 cash from TEST_Sharma Garments", "receipt"),
                         ("Journal entry: depreciation 1500 on furniture", "journal"),
                         ("Deposited 3000 cash into bank", "contra")):
            r = _ask(s, text)
            assert r.status_code == 200, r.text
            d = r.json()
            assert d["intent"] == "entry", d
            p = d["proposal"]
            assert p["voucher_type"] == vt, (text, p)
            assert p["total_debit"] == p["total_credit"] > 0, (text, p["lines"])
            ST[vt] = d

    def test_edit_preview_recomputes(self, biz):
        s, d = biz["s"], ST["receipt"]
        p = d["proposal"]
        p["lines"][0]["debit"] = p["lines"][0]["debit"] + 100 if p["lines"][0]["debit"] else 0
        r = s.post(f"{API}/voice/sessions/{d['id']}/preview", json={"entry": p}, timeout=30)
        q = r.json()
        assert r.status_code == 200 and q["balanced"] is False and any("do not match" in i for i in q["issues"]), q
        r = s.post(f"{API}/voice/sessions/{d['id']}/approve", json={"entry": p}, timeout=30)
        assert r.status_code == 400 and "Fix these first" in r.json()["detail"]

    def test_cancel(self, biz):
        s, d = biz["s"], ST["journal"]
        assert s.post(f"{API}/voice/sessions/{d['id']}/cancel").status_code == 200
        assert s.post(f"{API}/voice/sessions/{d['id']}/cancel").status_code == 400

    def test_ledger_intent(self, biz):
        s = biz["s"]
        r = _ask(s, "create ledger TEST_ABC Traders under sundry creditors")
        d = r.json()
        assert r.status_code == 200 and d["intent"] == "ledger", d
        assert d["ledger"]["group"] == "sundry_creditors"
        ST["ledger"] = d


# ---------- questions ----------
class TestQuestions:
    def test_cash_balance(self, biz):
        s = biz["s"]
        r = _ask(s, "What is my cash balance?")
        d = r.json()
        assert r.status_code == 200 and d["intent"] == "question", d
        tb = s.get(f"{API}/reports/trial-balance").json()
        cash = [x for x in tb["rows"] if x["ledger"].lower() == "cash"][0]
        val = cash["debit"] - cash["credit"]
        assert abs(d["answer"]["figures"]["Cash"] - val) < 0.01, (d["answer"], cash)
        assert d["answer"]["link"]

    def test_receivables_hindi(self, biz):
        s = biz["s"]
        r = _ask(s, "kitna paisa lena baaki hai customers se", "hi")
        d = r.json()
        assert r.status_code == 200 and d["intent"] in ("question", "report"), d
        o = s.get(f"{API}/reports/outstanding", params={"kind": "receivables"}).json()
        assert abs(d["answer"]["figures"]["Total"] - o["total"]) < 0.01, (d["answer"], o["total"])
        assert re.search(r"[\u0900-\u097F]", d["reply"]), d["reply"]
        ST["q"] = d

    def test_profit_loss_report(self, biz):
        s = biz["s"]
        d = _ask(s, "Show me profit and loss").json()
        assert d["intent"] in ("report", "question"), d
        pl = s.get(f"{API}/reports/profit-loss").json()
        assert abs(d["answer"]["figures"]["Net profit"] - pl["net_profit"]) < 0.01, (d["answer"], pl["net_profit"])
        assert d["answer"]["link"] == "/reports/profit-loss"

    def test_balance_sheet_report(self, biz):
        s = biz["s"]
        d = _ask(s, "balance sheet dikhao").json()
        assert d["intent"] == "report", d
        bs = s.get(f"{API}/reports/balance-sheet").json()
        assert abs(d["answer"]["figures"]["Total assets"] - bs["total_assets"]) < 0.01


# ---------- speech ----------
class TestSpeech:
    def test_speak_and_stt(self, biz):
        s = biz["s"]
        sid = ST["rent"]["id"]
        r = s.post(f"{API}/voice/speak", json={"session_id": sid}, timeout=T)
        assert r.status_code == 200, r.text
        assert r.headers["content-type"].startswith("audio/mpeg") and len(r.content) > 2000
        ST["mp3"] = r.content
        bal = s.get(f"{API}/voice/status").json()["balance"]
        r = s.post(f"{API}/voice/stt", files={"audio": ("clip.mp3", ST["mp3"], "audio/mpeg")}, data={"language": ""}, timeout=T)
        assert r.status_code == 200, r.text
        t = r.json()["text"].lower()
        # reply is the fixed text; a Hinglish session replies in Hindi (Devanagari) - only check something came back
        assert t and (re.search(r"[\u0900-\u097F]", t) or "ready" in t or "approve" in t or "rent" in t or "payment" in t or "5000" in t or "5,000" in t or "check" in t), t
        assert s.get(f"{API}/voice/status").json()["balance"] == bal  # stt itself not charged

    def test_tiny_stt(self, biz):
        r = biz["s"].post(f"{API}/voice/stt", files={"audio": ("a.webm", b"x" * 100, "audio/webm")}, timeout=30)
        assert r.status_code == 200 and r.json()["text"] == ""

    def test_speak_max_3(self, biz):
        s = biz["s"]
        sid = ST["rent"]["id"]
        codes = [s.post(f"{API}/voice/speak", json={"session_id": sid}, timeout=T).status_code for _ in range(3)]
        assert codes == [200, 200, 429], codes

    def test_speak_other_business_404(self):
        r = ST["s2"].post(f"{API}/voice/speak", json={"session_id": ST["sales"]["id"]}, timeout=30)
        assert r.status_code == 404


# ---------- roles ----------
class TestRoles:
    def test_viewer_and_data_entry(self, biz, sup):
        s = biz["s"]
        em = f"test_r50u_{uuid.uuid4().hex[:6]}@example.com"
        r = s.post(f"{API}/users", json={"name": "TEST R50 User", "email": em, "password": "Test@1234", "role": "viewer"})
        assert r.status_code == 200, r.text
        uid = r.json()["id"]
        v = _login(em, "Test@1234")
        st = v.get(f"{API}/voice/status").json()
        assert st["can_prepare"] is False and st["can_post"] is False
        d = _ask(v, "aaj 1200 rupaye bijli bill cash se diya").json()
        assert d["status"] == "refused", d
        # viewer cannot approve the ledger session or any session
        r = v.post(f"{API}/voice/sessions/{ST['ledger']['id']}/approve", json={"entry": ST["ledger"]["ledger"]})
        assert r.status_code in (403, 404), r.text
        # data_entry
        assert s.put(f"{API}/users/{uid}", json={"role": "data_entry"}).status_code == 200
        d = _ask(v, "aaj 800 rupaye ka stationery cash se kharida").json()
        assert d["status"] == "draft", d
        p = d["proposal"]
        for l in p["lines"]:
            if l.get("new") and not l.get("group"):
                l["group"] = "indirect_expenses"
        r = v.post(f"{API}/voice/sessions/{d['id']}/approve", json={"entry": p})
        assert r.status_code == 200 and r.json()["status"] == "awaiting_review", r.text
        r = v.post(f"{API}/voice/sessions/{ST['ledger']['id']}/approve", json={"entry": ST["ledger"]["ledger"]})
        assert r.status_code == 403, r.text
        sess = [x for x in s.get(f"{API}/voice/sessions", params={"status": "awaiting_review"}).json() if x["id"] == d["id"]]
        assert sess, "admin should see awaiting_review"
        r = s.post(f"{API}/voice/sessions/{d['id']}/approve", json={"entry": sess[0]["edited"]})
        assert r.status_code == 200 and r.json()["status"] == "posted", r.text
        ST["uid"] = uid
        ST["vsess"] = v

    def test_accountant_with_approvals_pending(self, biz):
        s = biz["s"]
        assert s.put(f"{API}/users/{ST['uid']}", json={"role": "accountant"}).status_code == 200
        assert s.put(f"{API}/approval-settings", json={"enabled": True, "min_amount": 0}).status_code == 200
        try:
            a = ST["vsess"]
            d = _ask(a, "Paid 700 cash for office tea and snacks").json()
            p = d["proposal"]
            for l in p["lines"]:
                if l.get("new") and not l.get("group"):
                    l["group"] = "indirect_expenses"
            r = a.post(f"{API}/voice/sessions/{d['id']}/approve", json={"entry": p}, timeout=60)
            assert r.status_code == 200 and r.json()["status"] == "pending_approval", r.text
            q = s.get(f"{API}/approvals").json()
            rows = q if isinstance(q, list) else q.get("rows") or q.get("items") or q.get("pending") or []
            assert any(x.get("amount") == 700 for x in rows), str(q)[:300]
        finally:
            s.put(f"{API}/approval-settings", json={"enabled": False})

    def test_approve_ledger_admin(self, biz):
        s = biz["s"]
        r = s.post(f"{API}/voice/sessions/{ST['ledger']['id']}/approve", json={"entry": ST["ledger"]["ledger"]})
        assert r.status_code == 200 and r.json()["status"] == "posted", r.text
        assert "test_abc traders" in _leds(s)


# ---------- purchase + module ----------
class TestPurchaseModule:
    def test_quote(self):
        q = requests.get(f"{API}/public/quote", params={"kind": "ai_credits", "plan": "ai500"}).json()
        assert q["base"] == 499 and q["gst"] == 90 and q["total"] == 589 and q["credits"] == 500

    def test_manual_purchase_approve(self, biz, sup):
        s = biz["s"]
        before = s.get(f"{API}/voice/status").json()["balance"]
        utr = "TESTR50" + uuid.uuid4().hex[:10].upper()
        r = s.post(f"{API}/payments/manual", json={"kind": "ai_credits", "plan": "ai500", "method": "UPI", "utr": utr})
        assert r.status_code == 200 and r.json()["status"] == "pending", r.text
        pid = r.json()["id"]
        r = sup.post(f"{API}/platform/manual-payments/{pid}/approve", json={}, timeout=60)
        assert r.status_code == 200, r.text
        st = s.get(f"{API}/voice/status").json()
        assert st["balance"] == before + 500
        assert any(x["kind"] == "topup" and x["credits"] == 500 for x in st["log"]), st["log"][:3]

    def test_super_settings(self, sup):
        g = sup.get(f"{API}/platform/voice-ai").json()
        assert g["per_command"] == 1 and g["free_credits"] == 10
        r = sup.put(f"{API}/platform/voice-ai", json={"per_command": g["per_command"], "free_credits": g["free_credits"], "packs": g["packs"]})
        assert r.status_code == 200
        r = sup.put(f"{API}/platform/voice-ai", json={"per_command": 0, "free_credits": 10, "packs": g["packs"]})
        assert r.status_code == 422

    def test_module_off(self, biz):
        s = biz["s"]
        assert s.put(f"{API}/modules", json={"modules": {"voice": False}}).status_code == 200
        try:
            assert s.get(f"{API}/voice/status").status_code == 403
            assert _ask(s, "cash balance").status_code == 403
        finally:
            assert s.put(f"{API}/modules", json={"modules": {"voice": True}}).status_code == 200
        assert s.get(f"{API}/voice/status").status_code == 200


# ---------- edge cases (run after the main flow, same business) ----------
class TestEdge:
    def test_post_fail_removes_new_ledgers(self, biz):
        s = biz["s"]
        d = _ask(s, "Sold 2 bags at 300 each with 0% GST to TEST_Rollback Party on credit").json()
        p = d["proposal"]
        assert p["party"]["new"], p["party"]
        p["party"]["group"] = "sundry_debtors"
        p["date"] = "2001-04-01"  # outside any financial year
        r = s.post(f"{API}/voice/sessions/{d['id']}/approve", json={"entry": p}, timeout=60)
        assert r.status_code >= 400, r.text
        assert "test_rollback party" not in _leds(s), "new ledger must be removed when posting fails"
        sess = [x for x in s.get(f"{API}/voice/sessions").json() if x["id"] == d["id"]][0]
        assert sess["status"] == "draft", sess["status"]
        ST["rb"] = (d, r.status_code, r.text[:200])

    def test_sales_with_wrong_account_group_blocked(self, biz):
        s, d = biz["s"], ST["rb"][0]
        p = d["proposal"]
        p["party"]["group"] = "sundry_debtors"
        p["account"] = {"ledger": "Cash", "ledger_id": None, "new": False}
        q = s.post(f"{API}/voice/sessions/{d['id']}/preview", json={"entry": p}).json()
        assert any("must be a" in i for i in q["issues"]), q["issues"]
        r = s.post(f"{API}/voice/sessions/{d['id']}/approve", json={"entry": {**q, "date": TODAY}}, timeout=60)
        ST["wrong_acct"] = (r.status_code, r.text[:300])
        assert r.status_code == 400, f"approve with Cash as sales ledger should be blocked: {r.status_code} {r.text[:300]}"

    def test_module_off_speak_cancel(self, biz):
        s = biz["s"]
        assert s.put(f"{API}/modules", json={"modules": {"voice": False}}).status_code == 200
        try:
            codes = {"speak": s.post(f"{API}/voice/speak", json={"session_id": ST["sales"]["id"]}, timeout=60).status_code,
                     "sessions": s.get(f"{API}/voice/sessions").status_code,
                     "cancel": s.post(f"{API}/voice/sessions/{ST['rb'][0]['id']}/cancel").status_code}
            nav = s.get(f"{API}/modules").json()["modules"]["voice"]["on"]
        finally:
            s.put(f"{API}/modules", json={"modules": {"voice": True}})
        assert nav is False
        assert all(c == 403 for c in codes.values()), codes
