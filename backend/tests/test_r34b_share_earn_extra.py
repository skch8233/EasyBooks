# Round 34 Part 2 extra checks: Share & Earn access control, filters, validation (read-only / non-destructive)
import os
import pytest
import requests

BASE = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/") + "/api"
H = {"X-Raw": "1"}


def _login(email, pw):
    r = requests.post(f"{BASE}/auth/login", json={"email": email, "password": pw}, headers=H, timeout=20)
    if r.status_code != 200:
        pytest.skip(f"login failed {email}: {r.status_code}")
    return {"Authorization": f"Bearer {r.json()['token']}"}


@pytest.fixture(scope="module")
def sa():
    return _login("admin@easybooks.in", "Admin@123")


@pytest.fixture(scope="module")
def ref():
    return _login("r34uirefb9248@test.in", "Test@1234")


@pytest.fixture(scope="module")
def trial():
    return _login("r34uitrialb9248@test.in", "Test@1234")


# access control
def test_member_cannot_call_super_endpoints(ref):
    assert requests.get(f"{BASE}/super/share-earn/claims", headers=ref).status_code == 403
    assert requests.put(f"{BASE}/super/share-earn/config", json={"min_redeem_credits": 1}, headers=ref).status_code == 403


def test_trial_blocked(trial):
    d = requests.get(f"{BASE}/share-earn", headers=trial).json()
    assert d["eligible"] is False and "code" not in d
    assert requests.put(f"{BASE}/share-earn/bank", json={"holder": "TEST X", "bank_name": "HDFC", "account_no": "123456789", "ifsc": "HDFC0000123"}, headers=trial).status_code == 403
    assert requests.post(f"{BASE}/share-earn/redeem", json={"credits": 100}, headers=trial).status_code == 403


def test_member_view_masks_bank(ref):
    d = requests.get(f"{BASE}/share-earn", headers=ref).json()
    assert d["bank"]["account_masked"].startswith("XXXX")
    blob = str(d)
    assert "50100123456789" not in blob and "enc" not in d["bank"]
    for c in d["claims"]:
        assert "account_no" not in c["bank"]


def test_member_cannot_redeem_more_than_available(ref):
    r = requests.post(f"{BASE}/share-earn/redeem", json={"credits": 100000}, headers=ref)
    assert r.status_code == 400


def test_super_list_no_full_account(sa):
    d = requests.get(f"{BASE}/super/share-earn/claims", headers=sa).json()
    assert "50100123456789" not in str(d)


# filters
@pytest.mark.parametrize("params,expect", [
    ({"q": "r34uirefb9248"}, True), ({"q": "nomatchzzz"}, False), ({"member": "ACC-91CBAD7B"}, True),
    ({"min_amount": 999, "max_amount": 1001}, True), ({"min_amount": 1001}, False), ({"status": "rejected", "q": "RDM/00007"}, False),
    ({"date_from": "2099-01-01"}, False), ({"status": "overdue", "q": "RDM/00007"}, False),
])
def test_filters(sa, params, expect):
    d = requests.get(f"{BASE}/super/share-earn/claims", params=params, headers=sa).json()
    nums = [c["number"] for c in d["claims"]]
    assert ("RDM/00007" in nums) == expect, (params, nums)


def test_invalid_action_and_404(sa):
    assert requests.post(f"{BASE}/super/share-earn/claims/nope/action", json={"action": "approve"}, headers=sa).status_code == 404
    assert requests.post(f"{BASE}/super/share-earn/claims/nope/action", json={"action": "hack"}, headers=sa).status_code == 422


def test_config_validation(sa):
    assert requests.put(f"{BASE}/super/share-earn/config", json={"min_redeem_credits": 0}, headers=sa).status_code == 422


def test_reverse_requires_reason(sa):
    assert requests.post(f"{BASE}/super/share-earn/referrals/nope/reverse", json={"reason": "x"}, headers=sa).status_code == 422
    assert requests.post(f"{BASE}/super/share-earn/referrals/nope/reverse", json={"reason": "refund test"}, headers=sa).status_code == 400
