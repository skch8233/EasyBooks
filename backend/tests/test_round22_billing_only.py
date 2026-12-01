# Round 22: Billing Only workspace (wholesale/services billing mode) + password reset for superadmin/CA-type throwaway users + public industries
import hashlib
import os
import secrets
import uuid
from datetime import date, datetime, timedelta, timezone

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


def _db():
    env = dict(l.strip().split("=", 1) for l in open("/app/backend/.env") if "=" in l)
    return MongoClient(env["MONGO_URL"].strip('"'))[env["DB_NAME"].strip('"')]


def sess(token):
    s = requests.Session()
    s.headers.update({"Authorization": f"Bearer {token}"})
    return s


def login(email, pw):
    r = requests.post(f"{API}/auth/login", json={"email": email, "password": pw})
    assert r.status_code == 200, r.text
    return sess(r.json()["token"])


def signup(ind, mode, tag=""):
    r = requests.post(f"{API}/auth/signup", json={"name": "TEST Owner", "email": f"test_r22_{ind}{tag}_{U}@example.com", "password": "secret1",
                                                 "business_name": f"TEST_R22 {ind} {U}", "industry_type": ind, "industry_mode": mode})
    assert r.status_code == 200, r.text
    CREATED_BIDS.append(r.json()["user"]["business_id"])
    return sess(r.json()["token"]), r.json()["user"]


@pytest.fixture(scope="module", autouse=True)
def cleanup():
    yield
    if not CREATED_BIDS:
        return
    db = _db()
    for name in db.list_collection_names():
        if name == "businesses":
            db[name].delete_many({"id": {"$in": CREATED_BIDS}})
        else:
            db[name].delete_many({"business_id": {"$in": CREATED_BIDS}})


@pytest.fixture(scope="module")
def wholesale():
    s, u = signup("wholesale", "billing")
    return {"s": s, "u": u, "st": {}}


def dash(s):
    r = s.get(f"{API}/reports/dashboard", params={"from_date": FY_FROM, "to_date": FY_TO})
    assert r.status_code == 200, r.text
    return r.json()


# Billing Only: guard + allowed endpoints
class TestBillingOnlyEndpoints:
    @pytest.mark.parametrize("path", ["/reports/trial-balance", "/reports/profit-loss", "/reports/balance-sheet", "/reports/day-book", "/audit-logs"])
    def test_accounting_blocked(self, wholesale, path):
        r = wholesale["s"].get(f"{API}{path}", params={"from_date": FY_FROM, "to_date": FY_TO, "as_on": TODAY})
        assert r.status_code == 403, f"{path} {r.status_code}"

    def test_purchase_register_blocked(self, wholesale):
        r = wholesale["s"].get(f"{API}/reports/register", params={"voucher_type": "purchase", "from_date": FY_FROM, "to_date": FY_TO})
        assert r.status_code == 403

    def test_allowed(self, wholesale):
        s = wholesale["s"]
        d = dash(s)
        assert d["invoices"]["source"] == "erp"
        assert s.get(f"{API}/erp/invoices").status_code == 200
        assert s.get(f"{API}/erp/parties", params={"kind": "client"}).status_code == 200
        r = s.get(f"{API}/reports/register", params={"voucher_type": "sales", "from_date": FY_FROM, "to_date": FY_TO})
        assert r.status_code == 200, r.text
        led = s.get(f"{API}/ledgers").json()
        assert any(l["group"] in ("cash", "bank") for l in led), "no cash/bank ledger -> Mark paid buttons hidden"


# Billing Only: invoice lifecycle with all templates, payments, dashboard totals
class TestBillingOnlyInvoices:
    def test_client_and_templates(self, wholesale):
        s = wholesale["s"]
        c = s.post(f"{API}/erp/parties", json={"kind": "client", "company_name": f"TEST_R22 Client {U}", "state": "", "email": f"test_cl_{U}@example.com"})
        assert c.status_code == 200, c.text
        wholesale["st"]["client"] = c.json()
        ids = {}
        for t in ("classic", "modern", "detailed", "gst_goods", "gst_service"):
            r = s.post(f"{API}/erp/invoices", json={"date": TODAY, "client_id": c.json()["id"], "template": t,
                                                     "items": [{"description": f"TEST_{t}", "hsn": "9954", "unit": "nos", "qty": 1, "rate": 1000, "discount": 0, "gst_rate": 18}]})
            assert r.status_code == 200, f"{t}: {r.text}"
            assert r.json()["template"] == t
            ids[t] = r.json()["id"]
        wholesale["st"]["ids"] = ids
        pl = s.get(f"{API}/erp/parties", params={"kind": "client"}).json()
        assert any(p["id"] == c.json()["id"] for p in pl)

    def test_finalize_and_dashboard(self, wholesale):
        s = wholesale["s"]
        for t in ("gst_goods", "gst_service"):
            r = s.post(f"{API}/erp/invoices/{wholesale['st']['ids'][t]}/finalize")
            assert r.status_code == 200, f"{t}: {r.text}"
        inv = dash(s)["invoices"]
        assert inv["count"] == 2 and abs(inv["total"] - 2360) < 0.01
        assert abs(inv["pending"] - 2360) < 0.01 and inv["drafts"] == 3
        assert len(inv["recent"]) >= 2
        reg = s.get(f"{API}/reports/register", params={"voucher_type": "sales", "from_date": FY_FROM, "to_date": FY_TO}).json()
        rows = reg.get("rows", reg) if isinstance(reg, dict) else reg
        assert len(rows) >= 2, reg

    def test_mark_paid_and_part_paid(self, wholesale):
        s = wholesale["s"]
        led = next(l["id"] for l in s.get(f"{API}/ledgers").json() if l["group"] in ("bank", "cash"))
        g, sv = wholesale["st"]["ids"]["gst_goods"], wholesale["st"]["ids"]["gst_service"]
        r = s.post(f"{API}/erp/invoices/{g}/payments", json={"date": TODAY, "amount": 1180, "ledger_id": led, "reference": "Marked paid"})
        assert r.status_code == 200, r.text
        assert r.json()["balance"] == 0 and r.json()["pay_status"] == "paid"
        r = s.post(f"{API}/erp/invoices/{sv}/payments", json={"date": TODAY, "amount": 500, "ledger_id": led, "reference": "Part payment"})
        assert r.status_code == 200, r.text
        assert abs(r.json()["balance"] - 680) < 0.01 and r.json()["pay_status"] == "partial"
        inv = dash(s)["invoices"]
        assert abs(inv["pending"] - 680) < 0.01 and inv["pending_count"] == 1


# Billing Only accounts from credentials file log in and dashboard works
class TestBillingCredAccounts:
    @pytest.mark.parametrize("email,pw", [("r22services1796081839@test.in", "Test@1234"), ("delivered@resend.dev", "Test@1234")])
    def test_login_dashboard(self, email, pw):
        s = login(email, pw)
        me = s.get(f"{API}/auth/me")
        assert me.status_code == 200
        d = dash(s)
        assert d["invoices"]["source"] == "erp"
        assert s.get(f"{API}/reports/trial-balance", params={"as_on": TODAY}).status_code == 403


# Complete-plan users unaffected
class TestCompleteUnchanged:
    def test_admin(self):
        s = login("admin@easybooks.in", "Admin@123")
        assert "net_profit" in dash(s)
        assert s.get(f"{API}/reports/trial-balance", params={"as_on": TODAY, "from_date": FY_FROM, "to_date": FY_TO}).status_code == 200
        assert s.get(f"{API}/stock-items").status_code == 200 and s.get(f"{API}/reminders/overdue").status_code == 200


# Password reset for superadmin-type and CA-type throwaway users
class TestResetRoles:
    @pytest.mark.parametrize("role", ["superadmin", "ca"])
    def test_reset_role(self, role, wholesale):
        s, u = signup("services", "complete", role)
        db = _db()
        if role == "superadmin":
            db.users.update_one({"id": u["id"]}, {"$set": {"is_superadmin": True, "superadmin": True}})
        else:
            # CA-style: user currently switched into another (client) business, home business kept
            db.users.update_one({"id": u["id"]}, {"$set": {"home_business_id": u["business_id"], "home_role": "admin", "business_id": wholesale["u"]["business_id"]}})
        tok = secrets.token_urlsafe(32)
        now = datetime.now(timezone.utc)
        db.password_reset_tokens.insert_one({"token_hash": hashlib.sha256(tok.encode()).hexdigest(), "user_id": u["id"], "used": False,
                                             "created_at": now, "expires_at": now + timedelta(minutes=60), "business_id": u["business_id"]})
        r = requests.post(f"{API}/auth/reset-password", json={"token": tok, "new_password": "NewPw@22"})
        assert r.status_code == 200, r.text
        assert requests.post(f"{API}/auth/login", json={"email": u["email"], "password": "NewPw@22"}).status_code == 200
        assert requests.post(f"{API}/auth/login", json={"email": u["email"], "password": "secret1"}).status_code == 401
        assert requests.post(f"{API}/auth/reset-password", json={"token": tok, "new_password": "Again@22"}).status_code == 400


# Public industries hides inactive plans
class TestPublicIndustries:
    def test_inactive_hidden(self):
        r = requests.get(f"{API}/public/industries")
        assert r.status_code == 200
        txt = r.text
        assert '"active":false' not in txt.replace(" ", "")
