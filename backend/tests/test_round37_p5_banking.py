"""Round 37 Phase 5 Part 4: banking - loans & EMI, bulk NEFT/RTGS file, UPI reference matching. Plus ROC follow-ups."""
import csv
import io
import os
import random
import sys
import uuid
from datetime import date

import requests

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
API = os.environ["REACT_APP_BACKEND_URL"].rstrip("/") + "/api"


def signup():
    r = requests.post(f"{API}/auth/signup", json={"industry_type": "services", "business_name": f"TEST_BNK {uuid.uuid4().hex[:5]}", "name": "TEST BNK", "email": f"test_bnk_{uuid.uuid4().hex[:8]}@ex.in",
                                                   "password": "Test@1234", "state": "27-Maharashtra", "phone": f"9{random.randint(100000000, 999999999)}"})
    assert r.status_code == 200, r.text
    s = requests.Session()
    s.headers["Authorization"] = f"Bearer {r.json()['token']}"
    return s


def test_emi_maths():
    from banking import emi_of, schedule
    emi = emi_of(1000000, 9, 60)
    assert emi == 20758.36
    rows = schedule(1000000, 9, 60, date(2026, 1, 31), emi)
    assert rows[0]["interest"] == 7500 and rows[-1]["balance"] == 0 and rows[1]["due"] == "2026-02-28"
    assert abs(sum(r["principal"] for r in rows) - 1000000) < 0.01


def test_loan_flow_and_bulk_file():
    s = signup()
    assert s.get(f"{API}/banking/loans").status_code == 403
    s.put(f"{API}/modules", json={"modules": {"banking": True}})
    l = s.post(f"{API}/banking/loans", json={"lender": "TEST Bank", "principal": 120000, "rate": 12, "months": 12, "first_emi": date.today().replace(day=1).isoformat()})
    assert l.status_code == 200, l.text
    l = l.json()
    bank = next(x["id"] for x in s.get(f"{API}/ledgers").json() if x["group"] == "bank")
    assert s.post(f"{API}/banking/loans/{l['id']}/emis/2/pay", json={"date": date.today().isoformat(), "bank_ledger_id": bank}).status_code == 400  # EMI 1 first
    p = s.post(f"{API}/banking/loans/{l['id']}/emis/1/pay", json={"date": date.today().isoformat(), "bank_ledger_id": bank})
    assert p.status_code == 200, p.text
    assert p.json()["paid_count"] == 1 and p.json()["outstanding"] == l["schedule"][0]["balance"]
    assert s.post(f"{API}/banking/loans/{l['id']}/emis/1/pay", json={"date": date.today().isoformat(), "bank_ledger_id": bank}).status_code == 400
    assert s.delete(f"{API}/banking/loans/{l['id']}").status_code == 400
    sup = s.post(f"{API}/ledgers", json={"name": "TEST Supplier", "group": "sundry_creditors"}).json()["id"]
    body = {"debit_account": "50100012345678", "value_date": date.today().isoformat(), "layout": "hdfc", "lines": [{"ledger_id": sup, "amount": 250000}]}
    assert s.post(f"{API}/banking/bulk-file", json=body).status_code == 400  # no bank details yet
    assert s.put(f"{API}/banking/payees", json={"ledger_id": sup, "beneficiary": "TEST Supplier", "account_no": "1234567890", "ifsc": "HDFC1001234"}).status_code == 400
    assert s.put(f"{API}/banking/payees", json={"ledger_id": sup, "beneficiary": "TEST Supplier", "account_no": "1234567890", "ifsc": "HDFC0001234"}).status_code == 200
    f = s.post(f"{API}/banking/bulk-file", json=body)
    assert f.status_code == 200
    rows = list(csv.reader(io.StringIO(f.text)))
    assert rows[1][0] == "R" and rows[1][2] == "1234567890" and rows[1][7] == "HDFC0001234"  # >= 2 lakh goes as RTGS
    bno = f.headers["X-Batch-Id"]
    assert s.post(f"{API}/banking/batches/{bno}/post", json={"bank_ledger_id": bank, "date": date.today().isoformat()}).status_code == 200
    assert s.post(f"{API}/banking/batches/{bno}/post", json={"bank_ledger_id": bank, "date": date.today().isoformat()}).status_code == 400


def test_upi_reference_match():
    from bank_stmt import _ref_hit
    docs = [{"type": "sales_voucher", "id": "v1", "number": "INV-2026-0042", "party": "A", "ledger_id": "l1", "balance": 5900}]
    assert _ref_hit("UPI/634512/Invoice INV20260042/okaxis", docs, 5900)["id"] == "v1"
    assert _ref_hit("UPI/634512/Invoice INV20260042/okaxis", docs, 9000) is None  # more than the open balance
    assert _ref_hit("NEFT ABC TRADERS", docs, 5900) is None


def test_roc_errors_together():
    s = signup()
    s.put(f"{API}/modules", json={"modules": {"roc": True}})
    r = s.put(f"{API}/roc/profile", params={"fy": "2025-26"}, json={"entity": "company", "cin": "BAD", "directors": [{"name": "", "din": "12"}], "agm_date": "2026-02-01"})
    d = r.json()["detail"]
    assert r.status_code == 400 and "CIN" in d and "director 1" in d and "DIN" in d and "AGM" in d
