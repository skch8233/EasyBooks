# Round 49 follow-up (ERP debit notes saved as DEBIT NOTE doc_kind + migration) and Round 52 (own-books bank statement upload for every industry)
import asyncio
import os
import random
import subprocess
import sys
import uuid
from datetime import date

import pytest
import requests
from pymongo import MongoClient

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
API = f"{BASE_URL}/api"
TODAY = date.today().isoformat()
HERE = os.path.dirname(__file__)
SAMPLES = os.path.join(HERE, "bank_samples")


def _env():
    env = {}
    for ln in open("/app/backend/.env"):
        if "=" in ln and not ln.strip().startswith("#"):
            k, v = ln.strip().split("=", 1)
            env[k] = v.strip('"')
    return env


ENV = _env()
DB = MongoClient(ENV["MONGO_URL"])[ENV["DB_NAME"]]


def _signup(industry, state="27-Maharashtra", gstin="27AAPFU0939F1ZV"):
    u = uuid.uuid4().hex[:8]
    r = requests.post(f"{API}/auth/signup", json={"business_name": f"TEST_R52 {industry} {u}", "name": "TEST R52", "email": f"test_r52_{u}@example.com",
                                                 "password": "Test@1234", "phone": f"9{random.randint(100000000, 999999999)}", "state": state, "gstin": gstin,
                                                 "industry_type": industry, "industry_mode": "complete"})
    assert r.status_code == 200, r.text
    s = requests.Session()
    s.headers.update({"Authorization": f"Bearer {r.json()['token']}"})
    st = s.get(f"{API}/settings").json()
    if not st.get("gstin"):
        s.put(f"{API}/settings", json={**{k: v for k, v in st.items() if k not in ("id", "business_id")}, "gstin": gstin, "state": state, "address": "1 Test Road"})
    return s, r.json()["user"]


def line(rate=10000):
    return {"description": "TEST_work", "hsn": "9954", "unit": "nos", "qty": 1, "rate": rate, "discount": 0, "gst_rate": 18}


# --- A2: ERP debit note -> sales voucher with doc_kind debit_note + EDN invoice_no ---
@pytest.fixture(scope="module")
def erp():
    s, u = _signup("services")
    c = s.post(f"{API}/erp/parties", json={"kind": "client", "company_name": f"TEST_cl_{uuid.uuid4().hex[:5]}", "state": "29-Karnataka",
                                            "gstin": "29AAACR5055K1Z3", "address": "5 Brigade Rd, Bengaluru", "email": "test_cl_r52@example.com"})
    assert c.status_code == 200, c.text
    inv = s.post(f"{API}/erp/invoices", json={"date": TODAY, "client_id": c.json()["id"], "items": [line()]})
    assert inv.status_code == 200, inv.text
    iid = inv.json()["id"]
    f = s.post(f"{API}/erp/invoices/{iid}/finalize")
    assert f.status_code == 200, f.text
    return {"s": s, "iid": iid, "bid": u["business_id"]}


def _gstr1_total(s):
    r = s.get(f"{API}/reports/gstr1", params={"month": TODAY[:7]})
    assert r.status_code == 200, r.text
    return r.json()


class TestErpDebitNote:
    def test_debit_note_doc_kind_and_share(self, erp):
        s = erp["s"]
        tb0 = s.get(f"{API}/reports/trial-balance").json()
        g0 = _gstr1_total(s)
        n = s.post(f"{API}/erp/invoices/{erp['iid']}/notes", json={"kind": "debit", "date": TODAY, "reason": "TEST extra work", "items": [line(1000)]})
        assert n.status_code == 200, n.text
        note = n.json()
        assert note["number"].startswith("EDN/")
        v = s.get(f"{API}/vouchers/{note['voucher_id']}").json()
        assert v["voucher_type"] == "sales" and v["doc_kind"] == "debit_note" and v["invoice_no"] == note["number"], v
        assert v["totals"]["total"] == 1180
        erp["dn"] = note
        # posting same as sales: party Dr 1180, credits 1000 + 180 GST
        dr = sum(e["debit"] for e in v["entries"])
        cr = sum(e["credit"] for e in v["entries"])
        assert round(dr, 2) == round(cr, 2) == 1180
        sh = s.post(f"{API}/vouchers/{v['id']}/share", json={"channel": "whatsapp"})
        assert sh.status_code == 200, sh.text
        assert "debit note" in str(sh.json()).lower() and "invoice" not in sh.json().get("message", "").lower().replace("against", ""), sh.json()
        p = requests.get(f"{API}/public/invoice/{sh.json()['token']}").json()
        assert p["voucher"]["doc_kind"] == "debit_note" and p["voucher"]["invoice_no"] == note["number"]
        assert p["party"]["gstin"] == "29AAACR5055K1Z3"
        tb1 = s.get(f"{API}/reports/trial-balance").json()
        print("TB keys", list(tb1.keys())[:10])
        g1 = _gstr1_total(s)
        print("gstr1 keys", list(g1.keys()), g1.get("summary") or g1.get("totals"))
        erp["tb"] = (tb0, tb1)
        erp["g"] = (g0, g1)

    def test_sales_invoice_still_tax_invoice(self, erp):
        inv = erp["s"].get(f"{API}/erp/invoices/{erp['iid']}").json()
        vid = inv.get("voucher_id")
        if not vid:
            pytest.skip("no voucher id on invoice")
        v = erp["s"].get(f"{API}/vouchers/{vid}").json()
        assert v["voucher_type"] == "sales" and not v.get("doc_kind")


# --- A3: startup migration for legacy ERP debit notes ---
def _run_migration():
    code = ("import asyncio,sys;sys.path.insert(0,'/app/backend');from dotenv import load_dotenv;load_dotenv('/app/backend/.env');"
            "import erp_sales;print('MIGRATED',asyncio.run(erp_sales.migrate_debit_notes()))")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=60, cwd="/app/backend")
    assert out.returncode == 0, out.stderr[-2000:]
    return int(out.stdout.strip().split("MIGRATED")[-1])


class TestMigration:
    def test_legacy_debit_note_migrated_once(self, erp):
        s = erp["s"]
        n = s.post(f"{API}/erp/invoices/{erp['iid']}/notes", json={"kind": "debit", "date": TODAY, "reason": "TEST legacy", "items": [line(500)]}).json()
        vid = n["voucher_id"]
        before = DB.vouchers.find_one({"id": vid}, {"_id": 0})
        DB.vouchers.update_one({"id": vid}, {"$unset": {"doc_kind": ""}, "$set": {"invoice_no": before["voucher_no"]}})
        legacy = DB.vouchers.find_one({"id": vid}, {"_id": 0})
        assert "doc_kind" not in legacy
        m1 = _run_migration()
        assert m1 >= 1
        after = DB.vouchers.find_one({"id": vid}, {"_id": 0})
        assert after["doc_kind"] == "debit_note" and after["invoice_no"] == n["number"] and after["migrated_from"] == "sales_r49"
        assert after["entries"] == legacy["entries"] and after["totals"] == legacy["totals"] and after["amount"] == legacy["amount"]
        assert after["voucher_type"] == "sales"
        m2 = _run_migration()
        again = DB.vouchers.find_one({"id": vid}, {"_id": 0})
        assert again == after
        print("second run modified", m2)
        assert m2 == 0


# --- C3 / C1: own-business bank statement (Smart Accounting) for every industry ---
def _upload(s, bid, name="sbi_statement.csv", bank="sbi"):
    with open(os.path.join(SAMPLES, name), "rb") as fh:
        return s.post(f"{API}/ca/clients/{bid}/bank/statements", files={"file": (name, fh.read())}, data={"bank_key": bank})


@pytest.fixture(scope="module", params=["retail", "manufacturing"])
def own(request):
    s, u = _signup(request.param)
    return {"s": s, "bid": u["business_id"], "ind": request.param}


class TestOwnBank:
    def test_profile_and_statements_own(self, own):
        s, bid = own["s"], own["bid"]
        p = s.get(f"{API}/ca/clients/{bid}/profile")
        assert p.status_code == 200, p.text
        assert "bank_ledgers" in p.json()
        st = s.get(f"{API}/ca/clients/{bid}/bank/statements")
        assert st.status_code == 200 and st.json() == [] or isinstance(st.json(), (list, dict)), st.text

    def test_upload_review_approve_reverse_reject_reconcile(self, own):
        s, bid = own["s"], own["bid"]
        b = f"{API}/ca/clients/{bid}"
        r = _upload(s, bid)
        assert r.status_code == 200, r.text
        st = r.json()
        assert st["count"] == 6
        tx = s.get(f"{b}/bank/statements/{st['id']}").json()["txns"]
        assert all(t.get("suggestion") for t in tx)
        name = f"TEST Party {uuid.uuid4().hex[:5]}"
        t = next(x for x in tx if x["credit"])
        assert s.put(f"{b}/bank/txns/{t['id']}", json={"splits": [{"new_ledger": {"name": name, "group": "sundry_debtors"}, "amount": t["credit"]}],
                                                     "notes": "", "reason": "TEST"}).status_code == 200
        # ledger NOT created before approval
        assert not any(x["name"] == name for x in s.get(f"{API}/ledgers").json())
        a = s.post(f"{b}/bank/txns/{t['id']}/approve")
        assert a.status_code == 200 and a.json()["status"] == "posted", a.text
        assert any(x["name"] == name for x in s.get(f"{API}/ledgers").json())
        v = s.get(f"{API}/vouchers/{a.json()['voucher_id']}")
        assert v.status_code == 200 and v.json()["status"] == "active"
        rv = s.post(f"{b}/bank/txns/{t['id']}/reverse", json={"reason": "TEST undo"})
        assert rv.status_code == 200 and rv.json()["status"] == "pending", rv.text
        p = next(x for x in tx if x["id"] != t["id"])
        rj = s.post(f"{b}/bank/txns/{p['id']}/reject", json={"reason": "TEST not needed"})
        assert rj.status_code == 200, rj.text
        rec = s.get(f"{b}/bank/reconcile/{st['id']}")
        assert rec.status_code == 200 and "summary" in rec.json(), rec.text
        dup = _upload(s, bid).json()
        assert dup["duplicates"] == 5  # rejected rows are not treated as duplicates (by design)

    def test_viewer_read_only(self, own):
        s, bid = own["s"], own["bid"]
        em = f"test_r52v_{uuid.uuid4().hex[:6]}@example.com"
        r = s.post(f"{API}/users", json={"name": "TEST Viewer", "email": em, "password": "Test@1234", "role": "viewer"})
        assert r.status_code == 200, r.text
        lg = requests.post(f"{API}/auth/login", json={"email": em, "password": "Test@1234"})
        assert lg.status_code == 200, lg.text
        v = requests.Session()
        v.headers.update({"Authorization": f"Bearer {lg.json()['token']}"})
        assert v.get(f"{API}/ca/clients/{bid}/bank/statements").status_code == 200
        up = _upload(v, bid)
        assert up.status_code == 403 and "Viewers can only look" in up.json()["detail"], up.text

    def test_other_business_forbidden(self, own):
        other = DB.businesses.find_one({"name": {"$not": {"$regex": "^TEST_"}}}, {"_id": 0, "id": 1})
        if not other:
            pytest.skip("no other business")
        r = own["s"].get(f"{API}/ca/clients/{other['id']}/bank/statements")
        assert r.status_code == 403
