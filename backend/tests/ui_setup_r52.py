# UI setup for round 52: two TEST businesses with voucher credit/debit notes, a sales invoice and ERP credit/debit notes
import json
import os
import sys
import uuid
sys.path.insert(0, os.path.dirname(__file__))
os.environ.setdefault("REACT_APP_BACKEND_URL", open("/app/frontend/.env").read().split("REACT_APP_BACKEND_URL=")[1].split()[0])
from test_round52_debitnote_ownbank import API, TODAY, _signup, line  # noqa: E402

out = []
for ind, state, gstin in [("wholesale", "27-Maharashtra", "27AAPFU0939F1ZV"), ("services", "29-Karnataka", "29AAACR5055K1Z3")]:
    s, u = _signup(ind, state, gstin)
    me = s.get(f"{API}/auth/me").json()
    reg = s.post(f"{API}/ledgers", json={"name": "TEST_Reg Party", "group": "sundry_debtors", "gstin": "29AAACR5055K1Z3", "state": "29-Karnataka",
                                       "address": "5 Brigade Rd, Bengaluru"}).json()
    L = {l["name"]: l for l in s.get(f"{API}/ledgers").json()}
    gt = "inter" if state != "29-Karnataka" else "intra"
    nos = {}
    for vt, acct in [("sales", "Sales"), ("credit_note", "Sales"), ("debit_note", "Purchase")]:
        r = s.post(f"{API}/vouchers", json={"voucher_type": vt, "date": TODAY, "narration": f"TEST_{vt}", "party_ledger_id": reg["id"], "account_ledger_id": L[acct]["id"],
                                           "gst_type": gt, "items": [{"description": "TEST item", "hsn": "8471", "qty": 2, "rate": 500, "gst_rate": 18}]})
        assert r.status_code == 200, r.text
        nos[vt] = r.json()["voucher_no"]
    c = s.post(f"{API}/erp/parties", json={"kind": "client", "company_name": f"TEST_cl_{uuid.uuid4().hex[:5]}", "state": "29-Karnataka", "gstin": "29AAACR5055K1Z3",
                                            "address": "5 Brigade Rd, Bengaluru", "email": "test_cl_r52@example.com"}).json()
    inv = s.post(f"{API}/erp/invoices", json={"date": TODAY, "client_id": c["id"], "items": [line()]}).json()
    assert s.post(f"{API}/erp/invoices/{inv['id']}/finalize").status_code == 200
    for k in ("credit", "debit"):
        n = s.post(f"{API}/erp/invoices/{inv['id']}/notes", json={"kind": k, "date": TODAY, "reason": f"TEST {k}", "items": [line(1000)]})
        assert n.status_code == 200, n.text
        nos[f"erp_{k}"] = n.json()["voucher_no"]
        nos[f"erp_{k}_number"] = n.json()["number"]
    out.append({"industry": ind, "email": me["email"], "password": "Test@1234", "bid": u["business_id"], "nos": nos, "erp_inv": inv["id"]})
print(json.dumps(out, indent=1))
json.dump(out, open("/tmp/r52_ui.json", "w"))
