# Round 18 Phase 1 (Round 20 tests): dashboard invoice summary, optional project on ERP invoices, ERP-off fallback to sales vouchers
import os
import uuid
from datetime import date

import pytest
import requests
from pymongo import MongoClient

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
API = f"{BASE_URL}/api"
TODAY = date.today().isoformat()
FY_FROM = f"{date.today().year if date.today().month >= 4 else date.today().year - 1}-04-01"
FY_TO = f"{int(FY_FROM[:4]) + 1}-03-31"
U = uuid.uuid4().hex[:6]
CREATED_BIDS = []


def sess(token):
    s = requests.Session()
    s.headers.update({"Authorization": f"Bearer {token}"})
    return s


def login(email, pw):
    r = requests.post(f"{API}/auth/login", json={"email": email, "password": pw})
    assert r.status_code == 200, r.text
    return sess(r.json()["token"])


def line(desc="TEST_work", qty=1, rate=10000, gst=18):
    return {"description": desc, "hsn": "9954", "unit": "nos", "qty": qty, "rate": rate, "discount": 0, "gst_rate": gst}


def dash(s):
    r = s.get(f"{API}/reports/dashboard", params={"from_date": FY_FROM, "to_date": FY_TO})
    assert r.status_code == 200, r.text
    return r.json()


@pytest.fixture(scope="module")
def admin():
    return login("admin@easybooks.in", "Admin@123")


@pytest.fixture(scope="module")
def biz():
    """New trial business (ERP active on trial), zero projects. Cleaned up by id at end."""
    r = requests.post(f"{API}/auth/signup", json={"name": "TEST Owner", "email": f"test_r20_{U}@example.com", "password": "secret1",
                                                 "business_name": f"TEST_R20 Biz {U}", "industry_type": "services", "industry_mode": "complete"})
    assert r.status_code == 200, r.text
    bid = r.json()["user"]["business_id"]
    CREATED_BIDS.append(bid)
    yield {"s": sess(r.json()["token"]), "bid": bid, "state": {}}
    mc = MongoClient(os.environ["MONGO_URL"])
    db = mc[os.environ["DB_NAME"]]
    for name in db.list_collection_names():
        if name == "businesses":
            db[name].delete_many({"id": {"$in": CREATED_BIDS}})
        else:
            db[name].delete_many({"business_id": {"$in": CREATED_BIDS}})


def client(s, **kw):
    r = s.post(f"{API}/erp/parties", json={"kind": "client", "company_name": f"TEST_cl_{uuid.uuid4().hex[:5]}", "state": "", "email": f"test_cl_{U}@example.com", **kw})
    assert r.status_code == 200, r.text
    return r.json()


class TestAdminDashboard:
    def test_dashboard_invoices_shape(self, admin):
        inv = dash(admin)["invoices"]
        for k in ("source", "count", "total", "pending", "pending_count", "drafts", "recent"):
            assert k in inv, k
        assert inv["source"] in ("erp", "vouchers")
        assert isinstance(inv["recent"], list) and len(inv["recent"]) <= 6
        for r in inv["recent"]:
            assert r["link"].startswith("/erp/invoices/" if inv["source"] == "erp" else "/voucher/edit/")


class TestNoProjectInvoice:
    def test_trial_erp_active_no_projects(self, biz):
        s = biz["s"]
        assert s.get(f"{API}/erp/status").json()["active"] is True
        assert s.get(f"{API}/erp/projects").json() == []
        d = dash(s)["invoices"]
        assert d["source"] == "erp" and d["count"] == 0 and d["recent"] == []

    def test_create_invoice_without_project(self, biz):
        s = biz["s"]
        c = client(s)
        biz["state"]["client"] = c
        r = s.post(f"{API}/erp/invoices", json={"date": TODAY, "client_id": c["id"], "items": [line()]})
        assert r.status_code == 200, r.text
        inv = r.json()
        assert inv["project_id"] is None and inv["project_code"] == "" and inv["status"] == "draft"
        assert inv["billing"]["previous"] == 0 and inv["billing"]["contract_value"] == 0
        # empty string project also accepted -> normalised to None
        r2 = s.post(f"{API}/erp/invoices", json={"date": TODAY, "client_id": c["id"], "project_id": "", "items": [line(rate=500)]})
        assert r2.status_code == 200 and r2.json()["project_id"] is None
        biz["state"]["inv"] = inv["id"]
        biz["state"]["draft2"] = r2.json()["id"]

    def test_finalize_posts_general_voucher(self, biz):
        s = biz["s"]
        r = s.post(f"{API}/erp/invoices/{biz['state']['inv']}/finalize")
        assert r.status_code == 200, r.text
        inv = s.get(f"{API}/erp/invoices/{biz['state']['inv']}").json()
        assert inv["status"] == "finalized" and inv["balance"] == 11800
        v = s.get(f"{API}/vouchers/{inv['voucher_id']}").json()
        assert v["voucher_type"] == "sales" and v.get("project_id") in (None, "")
        assert "General (unallocated)" in v["narration"]
        biz["state"]["number"] = inv["number"]

    def test_payment_without_project(self, biz):
        s = biz["s"]
        cash = next(l["id"] for l in s.get(f"{API}/ledgers").json() if l["group"] == "cash")
        r = s.post(f"{API}/erp/invoices/{biz['state']['inv']}/payments", json={"date": TODAY, "amount": 1800, "ledger_id": cash, "reference": ""})
        assert r.status_code == 200, r.text
        assert r.json()["balance"] == 10000 and r.json()["pay_status"] == "partial"
        pv = s.get(f"{API}/vouchers/{r.json()['payments'][0]['voucher_id']}").json()
        assert pv["voucher_type"] == "receipt" and "General" in pv["narration"]

    def test_register_report_general(self, biz):
        s = biz["s"]
        r = s.get(f"{API}/erp/reports/invoices")
        assert r.status_code == 200, r.text
        row = next(x for x in r.json()["rows"] if x["number"] == biz["state"]["number"])
        assert row["project"] == "General (unallocated)"
        o = s.get(f"{API}/erp/reports/outstanding_invoices")
        assert o.status_code == 200, o.text

    def test_accounting_reports_without_project(self, biz):
        s = biz["s"]
        for path in ("/reports/trial-balance", "/reports/profit-loss", "/reports/day-book"):
            r = s.get(f"{API}{path}", params={"from_date": FY_FROM, "to_date": FY_TO, "as_on": TODAY})
            assert r.status_code in (200, 404, 422), f"{path} {r.status_code}"

    def test_email_without_project(self, biz):
        r = biz["s"].post(f"{API}/erp/invoices/{biz['state']['inv']}/email")
        # 200 when email provider configured; 503/502 only if not configured
        assert r.status_code == 200, r.text
        assert r.json()["to"].endswith("@example.com")

    def test_dashboard_erp_summary(self, biz):
        d = dash(biz["s"])["invoices"]
        assert d["source"] == "erp"
        assert d["count"] == 1 and d["total"] == 11800
        assert d["pending"] == 10000 and d["pending_count"] == 1 and d["drafts"] == 1
        ids = [r["id"] for r in d["recent"]]
        assert biz["state"]["inv"] in ids and biz["state"]["draft2"] in ids
        r = next(x for x in d["recent"] if x["id"] == biz["state"]["inv"])
        assert r["link"] == f"/erp/invoices/{biz['state']['inv']}" and r["balance"] == 10000
        dr = next(x for x in d["recent"] if x["id"] == biz["state"]["draft2"])
        assert dr["number"] == "Draft" and dr["balance"] is None


class TestProjectInvoiceStillWorks:
    def test_project_billing_and_mismatch(self, biz):
        s = biz["s"]
        c = biz["state"]["client"]
        p = s.post(f"{API}/erp/projects", json={"name": "TEST_proj", "client_id": c["id"], "contract_value": 100000})
        assert p.status_code == 200, p.text
        pid = p.json()["id"]
        a = s.post(f"{API}/erp/invoices", json={"date": TODAY, "client_id": c["id"], "project_id": pid, "items": [line()]}).json()
        assert s.post(f"{API}/erp/invoices/{a['id']}/finalize").status_code == 200
        b = s.post(f"{API}/erp/invoices", json={"date": TODAY, "client_id": c["id"], "project_id": pid, "items": [line(rate=5000)]})
        assert b.status_code == 200
        bj = b.json()
        assert bj["billing"]["previous"] == 11800 and bj["billing"]["cumulative"] == 17700 and bj["billing"]["contract_value"] == 100000
        # no-project invoice must not be counted in project's previous billing
        other = client(s)
        m = s.post(f"{API}/erp/invoices", json={"date": TODAY, "client_id": other["id"], "project_id": pid, "items": [line()]})
        assert m.status_code == 400 and "different client" in m.json()["detail"]
        fin = s.get(f"{API}/erp/invoices/{a['id']}").json()
        v = s.get(f"{API}/vouchers/{fin['voucher_id']}").json()
        assert v["project_id"] == pid and "General" not in v["narration"]


class TestErpOffFallback:
    def test_erp_off_dashboard_uses_vouchers(self, admin, biz):
        r = admin.put(f"{API}/super/orgs/{biz['bid']}/config", json={"industry_type": "services", "industry_mode": "complete", "erp": False})
        assert r.status_code == 200, r.text
        s = biz["s"]
        assert s.get(f"{API}/erp/status").json()["active"] is False
        d = dash(s)
        inv = d["invoices"]
        assert inv["source"] == "vouchers" and inv["drafts"] == 0 and inv["pending_count"] is None
        assert inv["count"] >= 2  # two finalized ERP invoices posted sales vouchers
        assert all(x["link"].startswith("/voucher/edit/") and x["status"] == "posted" for x in inv["recent"])
        assert inv["pending"] == d["receivables"]
        # restore default
        r = admin.put(f"{API}/super/orgs/{biz['bid']}/config", json={"industry_type": "services", "industry_mode": "complete", "erp": None})
        assert r.status_code == 200
        assert dash(s)["invoices"]["source"] == "erp"
