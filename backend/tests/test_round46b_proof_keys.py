"""Round 46 follow-up: payment screenshot upload/view, submit-time licence key checks for offline renewal/update requests."""
import io
import os
import sys
import uuid

import pytest
import requests

sys.path.insert(0, os.path.dirname(__file__))
from conftest import _db  # noqa: E402

API = os.environ["REACT_APP_BACKEND_URL"].rstrip("/") + "/api"
LIFE_KEY = "EB-P6FF-4Z9C-QEHA-5LZP"
MADE_PAY, MADE_KEYS = [], []
PNG = bytes.fromhex("89504E470D0A1A0A0000000D49484452000000010000000108060000001F15C4890000000D4944415478DA63F8FFFF3F0005FE02FEA7D6A4D50000000049454E44AE426082")


def utr():
    return "T" + uuid.uuid4().hex[:13].upper()


def login(email, pw):
    r = requests.post(f"{API}/auth/login", json={"email": email, "password": pw})
    assert r.status_code == 200, r.text
    s = requests.Session()
    s.headers["Authorization"] = f"Bearer {r.json()['token']}"
    return s


@pytest.fixture(scope="module")
def sa():
    return login("admin@easybooks.in", "Admin@123")


@pytest.fixture(scope="module")
def ravi():
    return login("ravi@gupta.in", "secret1")


@pytest.fixture(scope="module", autouse=True)
def keys():
    """TEST annual keys: single with tier, multi with tier, legacy single without tier field."""
    db = _db()
    k = {n: "EB-TEST-" + uuid.uuid4().hex[:9].upper() for n in ("single", "multi", "legacy")}
    base = {"email": "test_r46b@ex.in", "name": "TEST_R46B", "expires": "2027-06-30", "created_at": "2026-01-01"}
    db.offline_licences.insert_one({**base, "key": k["single"], "plan": "offline_first", "tier": "single"})
    db.offline_licences.insert_one({**base, "key": k["multi"], "plan": "offline_multi_first", "tier": "multi"})
    db.offline_licences.insert_one({**base, "key": k["legacy"]})
    MADE_KEYS.extend(k.values())
    yield k
    if MADE_PAY:
        db.manual_payments.delete_many({"id": {"$in": MADE_PAY}})
    db.offline_licences.delete_many({"key": {"$in": MADE_KEYS}})


def pub(plan, key, **kw):
    body = {"kind": "offline", "plan": plan, "utr": utr(), "name": "TEST_R46B", "email": "test_r46b@ex.in", "phone": "9000000000", "licence_key": key, **kw}
    r = requests.post(f"{API}/public/payments/manual", json=body)
    if r.status_code == 200:
        MADE_PAY.append(r.json()["id"])
    return r


# --- submit-time licence key checks
class TestKeyChecks:
    def test_updates_unknown_key_404(self):
        r = pub("offline_updates", "EB-NOPE-NOPE-NOPE-NOPE")
        assert r.status_code == 404 and "not found" in r.json()["detail"].lower()

    def test_updates_annual_key_400(self, keys):
        assert pub("offline_updates", keys["single"]).status_code == 400

    def test_renewal_lifetime_400(self):
        assert pub("offline_renewal", LIFE_KEY).status_code == 400
        assert pub("offline_multi_renewal", LIFE_KEY).status_code == 400

    def test_renewal_wrong_tier_400(self, keys):
        assert pub("offline_multi_renewal", keys["single"]).status_code == 400
        assert pub("offline_renewal", keys["multi"]).status_code == 400

    def test_no_key_400(self):
        for p in ("offline_renewal", "offline_multi_renewal", "offline_updates"):
            assert pub(p, "").status_code == 400, p

    def test_valid_combos(self, keys):
        for p, k in (("offline_renewal", keys["single"]), ("offline_multi_renewal", keys["multi"]), ("offline_updates", LIFE_KEY)):
            r = pub(p, k)
            assert r.status_code == 200, (p, r.text)
            d = r.json()
            assert d["status"] == "pending" and isinstance(d["proof_token"], str) and len(d["proof_token"]) > 10

    def test_legacy_key_without_tier_renewal(self, keys):
        """Legacy keys (no 'tier' field, e.g. early real customers) should renew with the single-PC renewal."""
        r = pub("offline_renewal", keys["legacy"])
        assert r.status_code == 200, r.text

    def test_first_year_needs_no_key(self):
        assert pub("offline_first", "").status_code == 200


# --- screenshot upload + super admin view
class TestProof:
    def test_logged_in_returns_token_and_upload(self, ravi, sa):
        r = ravi.post(f"{API}/payments/manual", json={"kind": "online", "plan": "retail_complete", "years": 1, "utr": utr()})
        assert r.status_code == 200, r.text
        d = r.json()
        MADE_PAY.append(d["id"])
        assert d["proof_token"]
        # wrong token
        bad = requests.post(f"{API}/public/payments/manual/{d['id']}/proof", data={"token": "x"}, files={"file": ("p.png", PNG, "image/png")})
        assert bad.status_code == 404
        # wrong type
        txt = requests.post(f"{API}/public/payments/manual/{d['id']}/proof", data={"token": d["proof_token"]}, files={"file": ("p.txt", b"hi", "text/plain")})
        assert txt.status_code == 400
        # too big
        big = requests.post(f"{API}/public/payments/manual/{d['id']}/proof", data={"token": d["proof_token"]}, files={"file": ("p.png", b"0" * (5 * 1024 * 1024 + 10), "image/png")})
        assert big.status_code == 400
        ok = requests.post(f"{API}/public/payments/manual/{d['id']}/proof", data={"token": d["proof_token"]}, files={"file": ("p.png", PNG, "image/png")})
        assert ok.status_code == 200, ok.text
        # super admin can view
        g = sa.get(f"{API}/platform/manual-payments/{d['id']}/proof")
        assert g.status_code == 200 and g.headers["content-type"].startswith("image/png") and g.content == PNG
        # non super 403
        assert ravi.get(f"{API}/platform/manual-payments/{d['id']}/proof").status_code == 403
        # token hidden from lists
        mine = ravi.get(f"{API}/payments/manual/mine").json()
        row = next(x for x in mine if x["id"] == d["id"])
        assert "proof_token" not in row and row["proof"]["type"] == "image/png"
        lst = sa.get(f"{API}/platform/manual-payments", params={"status": "pending"}).json()
        row = next(x for x in lst if x["id"] == d["id"])
        assert "proof_token" not in row and row.get("proof")

    def test_public_pdf_upload_and_not_pending(self, sa):
        r = pub("offline_first", "")
        d = r.json()
        ok = requests.post(f"{API}/public/payments/manual/{d['id']}/proof", data={"token": d["proof_token"]}, files={"file": ("p.pdf", b"%PDF-1.4 test", "application/pdf")})
        assert ok.status_code == 200
        assert sa.get(f"{API}/platform/manual-payments/{d['id']}/proof").headers["content-type"].startswith("application/pdf")
        assert sa.post(f"{API}/platform/manual-payments/{d['id']}/reject", json={"note": "TEST reject"}).status_code == 200
        again = requests.post(f"{API}/public/payments/manual/{d['id']}/proof", data={"token": d["proof_token"]}, files={"file": ("p.png", PNG, "image/png")})
        assert again.status_code == 404

    def test_no_proof_404(self, sa):
        d = pub("offline_first", "").json()
        assert sa.get(f"{API}/platform/manual-payments/{d['id']}/proof").status_code == 404
        assert requests.get(f"{API}/platform/manual-payments/{d['id']}/proof").status_code in (401, 403)
