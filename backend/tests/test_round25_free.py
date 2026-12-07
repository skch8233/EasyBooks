"""Smart Accounting Assistant (free engine) in CA client profiles: read -> review -> approve posts -> duplicate flag -> rule instruction -> no credits."""
import io
import os
import time
import uuid

import pytest
import requests

from test_round28_p3 import _bill_lines, _pdf

API = os.environ["REACT_APP_BACKEND_URL"].rstrip("/") + "/api"
X = uuid.uuid4().hex[:6]


@pytest.fixture(scope="module")
def C():
    em = f"t25free{X}@test.in"
    r = requests.post(f"{API}/auth/signup", json={"business_name": "TEST_R25F CA", "name": "CA", "email": em, "password": "Test@1234", "state": "27-Maharashtra",
                                                  "industry_type": "services"}).json()
    H = {"Authorization": f"Bearer {r['token']}"}
    c = requests.post(f"{API}/ca/clients", headers=H, json={"business_name": f"TEST_R25F Client {X}", "business_type": "proprietorship", "state": "27-Maharashtra"}).json()
    return {"H": H, "B": f"{API}/ca/clients/{c['id']}/ai"}


def _up(C, name, data):
    r = requests.post(f"{C['B']}/docs", headers=C["H"], files={"files": (name, data, "application/pdf")})
    assert r.status_code == 200 and r.json()["credits_used"] == 0, r.text
    did = r.json()["docs"][0]["id"]
    for _ in range(40):
        d = [x for x in requests.get(f"{C['B']}/docs", headers=C["H"]).json() if x["id"] == did][0]
        if d["status"] not in ("processing", "queued"):
            break
        time.sleep(1.5)
    return d, [e for e in requests.get(f"{C['B']}/entries", headers=C["H"]).json() if e["doc_id"] == did]


def test_read_approve_post_duplicate_and_rules(C):
    pdf = _pdf([_bill_lines(f"K-{X}", "Kiran Hardware", "27AAACK9876K1Z2", 4000)])
    d, es = _up(C, "k.pdf", pdf)
    assert d["status"] == "done" and len(es) == 1 and abs(es[0]["plan"]["amount"] - 4720) < 0.01
    e = es[0]
    if e["status"] != "ready":
        r = requests.put(f"{C['B']}/entries/{e['id']}/gst", headers=C["H"], json={"supply": "intra", "itc": "eligible", "hsn": "4802"})
        assert r.status_code == 200
    r = requests.post(f"{C['B']}/instruct", headers=C["H"], json={"text": "Kiran = Repairs and Maintenance (expense)"})
    assert r.status_code == 200 and r.json()["credits"] == 0
    e = [x for x in requests.get(f"{C['B']}/entries", headers=C["H"]).json() if x["id"] == e["id"]][0]
    ap = requests.post(f"{C['B']}/entries/{e['id']}/approve", headers=C["H"])
    assert ap.status_code == 200, ap.text
    assert [x for x in requests.get(f"{C['B']}/entries", headers=C["H"]).json() if x["id"] == e["id"]][0]["status"] in ("approved", "posted")
    d2, es2 = _up(C, "k2.pdf", pdf)
    assert es2 and any("uplicate" in str(i) for i in es2[0]["issues"]), es2[0]["issues"]


def test_no_llm_anywhere():
    src = "".join(open(f"/app/backend/{f}").read() for f in ("ai_acct.py", "ai_chat.py", "doc_reader.py", "ai_gst.py"))
    assert "LlmChat" not in src and "emergentintegrations" not in src
