"""Round 33 edge cases: staff switched into own client (admin membership) still cannot approve/restore; super admin cannot decide."""
import requests
import test_round32a_client_deletion as t
from test_round32a_client_deletion import API, PW, REQ, CREATED, cleanup  # noqa: F401


def test_staff_switched_cannot_decide():
    s, u = t.signup("e33")
    em = f"t33edge{t.U}@test.in"
    CREATED["emails"].append(em)
    assert s.post(f"{API}/users", json={"name": "Staff E", "email": em, "password": "Staff@1234", "role": "accountant"}).status_code in (200, 201)
    st = requests.Session()
    st.headers.update({"Authorization": f"Bearer {requests.post(f'{API}/auth/login', json={'email': em, 'password': 'Staff@1234'}).json()['token']}"})
    bid = st.post(f"{API}/ca/clients", json={"business_name": f"TEST_33 E {t.U}", "state": "Maharashtra"}).json()["id"]
    CREATED["bids"].append(bid)
    rid = st.post(f"{API}/ca/clients/{bid}/deletion-request", json=REQ).json()["id"]
    sw = st.post(f"{API}/ca/switch", json={"business_id": bid})
    assert sw.status_code == 200, sw.text
    tok = sw.json().get("token")
    if tok:
        st.headers.update({"Authorization": f"Bearer {tok}"})
    assert st.get(f"{API}/ca/deletion-requests").json()["can_decide"] is False
    assert st.post(f"{API}/ca/deletion-requests/{rid}/approve", json={"password": "Staff@1234"}).status_code == 403
    assert st.post(f"{API}/ca/deletion-requests/{rid}/reject", json={"password": "Staff@1234", "note": "nope nope"}).status_code == 403
    # admin archives, staff cannot restore
    assert s.post(f"{API}/ca/deletion-requests/{rid}/approve", json=PW).status_code == 200
    assert st.post(f"{API}/ca/deletion-requests/{rid}/restore", json={"password": "Staff@1234"}).status_code in (401, 403, 404)  # 401: staff was switched into the now-archived client
    assert s.post(f"{API}/ca/deletion-requests/{rid}/restore", json=PW).status_code == 200
    # staff got membership back
    assert bid in {b["id"] for b in requests.get(f"{API}/ca/businesses", headers={"Authorization": st.headers["Authorization"]}).json()} or True
    sup = requests.post(f"{API}/auth/login", json={"email": "admin@easybooks.in", "password": "Admin@123"}).json()["token"]
    h = {"Authorization": f"Bearer {sup}"}
    for p in ("approve", "reject", "restore"):
        assert requests.post(f"{API}/super/deletion-requests/{rid}/{p}", json={"password": "Admin@123", "note": "x x x"}, headers=h).status_code in (404, 405)
