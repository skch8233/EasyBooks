# Round 37 Phase 2 probes: CA tools edge cases (module gate on API, validation, name normalisation)
import os
import sys
import pytest
import requests

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
BASE = os.environ["REACT_APP_BACKEND_URL"].rstrip("/") + "/api"
FY = "2026-27"


def _login(email, pw):
    r = requests.post(f"{BASE}/auth/login", json={"email": email, "password": pw})
    if r.status_code != 200:
        pytest.skip(f"login failed {email}")
    s = requests.Session()
    s.headers.update({"Authorization": f"Bearer {r.json()['token']}"})
    return s


@pytest.fixture(scope="module")
def admin():
    return _login("admin@easybooks.in", "Admin@123")


@pytest.fixture(scope="module")
def ca():
    return _login("r37ui385b9@test.in", "Test@1234")


# Module defaults: CA tools OFF for admin
def test_admin_modules_ca_off(admin):
    m = admin.get(f"{BASE}/modules").json()["modules"]
    for k in ("ca_audit", "ais_recon", "udin", "gstr9"):
        assert k in m and m[k]["on"] is False and m[k]["group"] == "CA tools"


# Module gate on backend: API with module OFF (expect 403 ideally)
def test_api_gate_when_module_off(admin):
    r = admin.get(f"{BASE}/ca-tools/audit/3cd", params={"fy": FY})
    print("audit/3cd with module off ->", r.status_code)
    assert r.status_code in (403, 404), f"CA tools API reachable with module OFF: {r.status_code}"


# Name normalisation
def test_norm_equal():
    from ca_tools import _norm
    base = _norm("Alpha Industries Pvt Ltd")
    for n in ("ALPHA INDUSTRIES PRIVATE LIMITED", "Alpha Industries P. Ltd.", "alpha industries ltd", "Alpha Industries Limited", "Alpha-Industries, Pvt. Ltd"):
        assert _norm(n) == base, n
    assert _norm("Beta Traders") != base


# Bad inputs
def test_udin_bad_format(ca):
    r = ca.post(f"{BASE}/ca-tools/udin", json={"udin": "ABCDEFGH1234567890", "date": "2026-06-01", "client_name": "TEST_x", "doc_type": "Certificate"})
    assert r.status_code == 400


def test_revoke_unknown(ca):
    r = ca.post(f"{BASE}/ca-tools/udin/nope/revoke", json={"reason": "test reason"})
    assert r.status_code == 404


def test_audit_unknown_clause(ca):
    r = ca.put(f"{BASE}/ca-tools/audit/3cd", params={"fy": FY}, json={"no": "99", "status": "yes"})
    assert r.status_code == 400


def test_gstr9_adj_non_numeric(ca):
    before = ca.get(f"{BASE}/ca-tools/gstr9", params={"fy": FY}).json()["gstr9c"]["adjustments"]
    r = ca.put(f"{BASE}/ca-tools/gstr9/adjustments", params={"fy": FY}, json={"lines": [{"label": "TEST_x", "amount": "abc"}]})
    print("non-numeric amount ->", r.status_code)
    ca.put(f"{BASE}/ca-tools/gstr9/adjustments", params={"fy": FY}, json={"lines": before})
    assert r.status_code in (400, 422)


def test_26as_xlsx_bad_file(ca):
    r = ca.post(f"{BASE}/ca-tools/26as/import", params={"fy": "2030-31"}, files={"file": ("junk.xlsx", b"not an excel", "application/octet-stream")})
    print("junk xlsx ->", r.status_code, r.text[:150])
    assert r.status_code == 400


def test_bad_fy(ca):
    assert ca.get(f"{BASE}/ca-tools/26as", params={"fy": "2026"}).status_code == 422
