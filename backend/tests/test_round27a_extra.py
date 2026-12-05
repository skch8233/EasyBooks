"""Round 27A extra (testing agent): expiry multi-item refusal, block edge cases + ERP refusal, TDS sections/edge cases, bulk GSTIN kinds."""
import os
import uuid
from datetime import date, timedelta

import pytest
import requests
from pymongo import MongoClient

API = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/") + "/api"
_env = dict(l.strip().split("=", 1) for l in open("/app/backend/.env") if "=" in l)
DB = MongoClient(_env["MONGO_URL"].strip('"'))[_env["DB_NAME"].strip('"')]
TODAY = date.today().isoformat()
D = lambda n: (date.today() + timedelta(days=n)).isoformat()
CREATED = {"bids": [], "emails": []}


def signup(ind):
    em = f"t1r27{uuid.uuid4().hex[:6]}@test.in"
    r = requests.post(f"{API}/auth/signup", json={"business_name": f"TEST_T1 {ind}", "name": "Owner", "email": em, "password": "Test@1234", "state": "27-Maharashtra", "industry_type": ind}).json()
    CREATED["bids"].append(r["user"]["business_id"]); CREATED["emails"].append(em)
    H = {"Authorization": f"Bearer {r['token']}"}
    return {"H": H, "bid": r["user"]["business_id"], "L": {l["group"]: l["id"] for l in requests.get(f"{API}/ledgers", headers=H).json()}}


@pytest.fixture(scope="module", autouse=True)
def cleanup():
    yield
    for col in DB.list_collection_names():
        DB[col].delete_many({"business_id": {"$in": CREATED["bids"]}})
    DB.businesses.delete_many({"id": {"$in": CREATED["bids"]}})
    DB.users.delete_many({"email": {"$in": CREATED["emails"]}})


@pytest.fixture(scope="module")
def svc():
    c = signup("services")
    em = f"t1acc{uuid.uuid4().hex[:6]}@test.in"
    CREATED["emails"].append(em)
    assert requests.post(f"{API}/users", headers=c["H"], json={"name": "Acc", "email": em, "password": "Test@1234", "role": "accountant"}).status_code in (200, 201)
    c["A"] = {"Authorization": "Bearer " + requests.post(f"{API}/auth/login", json={"email": em, "password": "Test@1234"}).json()["token"]}
    return c


def led(c, name, group="sundry_creditors", **kw):
    r = requests.post(f"{API}/ledgers", headers=c["H"], json={"name": name, "group": group, **kw})
    assert r.status_code == 200, r.text
    return r.json()["id"]


def chk(c, entries):
    return requests.post(f"{API}/tds/check", headers=c["H"], json={"date": TODAY, "entries": entries}).json()


# ---- Round 26 follow-up: retail multi-item expiry refusal ----
def test_retail_multi_expired_refusal():
    c = signup("retail")
    ids = []
    for n, e in (("TEST Milk", D(5)), ("TEST Bread", D(5)), ("TEST Jam", D(60))):
        r = requests.post(f"{API}/stock-items", headers=c["H"], json={"name": n, "sale_rate": 100, "gst_rate": 0, "opening_qty": 10, "opening_rate": 50, "expiry_date": e})
        assert r.status_code == 200, r.text
        ids.append(r.json()["id"])
    for i in ids[:2]:
        p = requests.put(f"{API}/stock-items/{i}/expiry", headers=c["H"], json={"expiry_date": D(-3)})
        assert p.status_code == 200 and p.json()["expired"] is True, p.text
    r = requests.post(f"{API}/vouchers", headers=c["H"], json={"voucher_type": "sales", "date": TODAY, "party_ledger_id": c["L"]["cash"], "account_ledger_id": c["L"]["sales"], "gst_type": "intra",
                                                               "items": [{"item_id": i, "description": "x", "qty": 1, "rate": 100, "gst_rate": 0} for i in ids]})
    assert r.status_code == 400
    d = r.json()["detail"]
    assert "TEST Bread expired on" in d and "TEST Milk expired on" in d and "TEST Jam" not in d and "remove them" in d


# ---- Party block edge cases ----
def test_block_edges(svc):
    p = led(svc, "TEST Edge Party", "sundry_debtors")
    v = requests.post(f"{API}/vouchers", headers=svc["H"], json={"voucher_type": "receipt", "date": TODAY, "entries": [{"ledger_id": svc["L"]["bank"], "debit": 500}, {"ledger_id": p, "credit": 500}]})
    assert v.status_code == 200
    assert requests.post(f"{API}/ledgers/{p}/block", headers=svc["A"], json={"reason": "ab"}).status_code == 422
    assert requests.post(f"{API}/ledgers/{p}/block", headers=svc["A"], json={"reason": "Bad debts"}).status_code == 200
    assert requests.post(f"{API}/ledgers/{p}/block", headers=svc["H"], json={"reason": "Again block"}).status_code == 400
    assert requests.post(f"{API}/ledgers/{p}/unblock", headers=svc["H"], json={"reason": ""}).status_code == 422
    # editing an old voucher of the now-blocked party still allowed (narration change)
    vid = v.json()["id"]
    e = requests.put(f"{API}/vouchers/{vid}", headers=svc["H"], json={"voucher_type": "receipt", "date": TODAY, "narration": "edit", "entries": [{"ledger_id": svc["L"]["bank"], "debit": 500}, {"ledger_id": p, "credit": 500}]})
    print("edit old voucher of blocked party:", e.status_code, e.text[:200])
    assert e.status_code == 200
    r = requests.post(f"{API}/vouchers", headers=svc["H"], json={"voucher_type": "journal", "date": TODAY, "entries": [{"ledger_id": svc["L"]["bank"], "debit": 5}, {"ledger_id": p, "credit": 5}]})
    assert r.status_code == 400 and r.json()["detail"].startswith("Blocked party: TEST Edge Party (Bad debts)")


# ---- ERP client/vendor blocked ----
def test_erp_blocked(svc):
    H = svc["H"]
    cl = requests.post(f"{API}/erp/parties", headers=H, json={"kind": "client", "company_name": "TEST ERP Client"})
    if cl.status_code != 200:
        pytest.skip(f"ERP not available: {cl.status_code} {cl.text[:100]}")
    cl = cl.json()
    vn = requests.post(f"{API}/erp/parties", headers=H, json={"kind": "vendor", "company_name": "TEST ERP Vendor"}).json()
    line = [{"description": "Work", "qty": 1, "rate": 1000, "gst_rate": 18}]
    q_ok = requests.post(f"{API}/erp/quotations", headers=H, json={"date": TODAY, "client_id": cl["id"], "items": line})
    assert q_ok.status_code == 200, q_ok.text
    for x in (cl, vn):
        assert requests.post(f"{API}/ledgers/{x['ledger_id']}/block", headers=H, json={"reason": "Fraud check"}).status_code == 200
    plist = {p["id"]: p for p in requests.get(f"{API}/erp/parties", headers=H).json()}
    assert plist[cl["id"]].get("blocked") is True and plist[vn["id"]].get("blocked") is True
    q = requests.post(f"{API}/erp/quotations", headers=H, json={"date": TODAY, "client_id": cl["id"], "items": line})
    assert q.status_code == 400 and "Blocked party" in q.json()["detail"]
    i = requests.post(f"{API}/erp/invoices", headers=H, json={"date": TODAY, "client_id": cl["id"], "items": line})
    assert i.status_code == 400 and "Blocked party" in i.json()["detail"]
    po = requests.post(f"{API}/erp/pos", headers=H, json={"date": TODAY, "project_id": "x", "vendor_id": vn["id"], "items": line})
    print("PO for blocked vendor:", po.status_code, po.text[:150])
    assert po.status_code == 400 and "Blocked party" in po.json()["detail"]
    conv = requests.post(f"{API}/erp/quotations/{q_ok.json()['id']}/convert", headers=H, json={})
    print("convert old quotation of blocked client:", conv.status_code, conv.text[:150])
    # editing party keeps blocked flag
    up = requests.put(f"{API}/erp/parties/{cl['id']}", headers=H, json={"kind": "client", "company_name": "TEST ERP Client", "mobile": "9999999999"})
    print("update party:", up.status_code)
    plist = {p["id"]: p for p in requests.get(f"{API}/erp/parties", headers=H).json()}
    assert plist[cl["id"]].get("blocked") is True


# ---- TDS edge cases ----
def test_tds_194i_monthly_and_gstin_pan(svc):
    p = led(svc, "TEST Landlord", "indirect_expenses" if "indirect_expenses" in svc["L"] else "sundry_creditors", tds_section="194I(b)", deductee_type="individual", gstin="27AAPFU0939F1ZV")
    assert chk(svc, [{"ledger_id": p, "debit": 50000}])["applicable"] is False
    x = chk(svc, [{"ledger_id": p, "debit": 50001}])
    assert x["applicable"] and x["rate"] == 10 and x["pan"] == "AAPFU0939F" and x["pan_missing"] is False


def test_tds_194q_on_excess(svc):
    p = led(svc, "TEST Big Supplier", tds_section="194Q", deductee_type="company", pan="AAACB2894G")
    assert chk(svc, [{"ledger_id": p, "debit": 5000000}])["applicable"] is False
    x = chk(svc, [{"ledger_id": p, "debit": 6000000}])
    assert x["applicable"] and x["base"] == 1000000 and x["tds"] == 1000


def test_tds_194c_company_rate_and_admin_skip(svc):
    p = led(svc, "TEST Co Contractor", tds_section="194C", deductee_type="company", pan="AAACB2894G")
    x = chk(svc, [{"ledger_id": p, "debit": 35000}, {"ledger_id": svc["L"]["bank"], "credit": 35000}])
    assert x["rate"] == 2 and x["tds"] == 700
    v = requests.post(f"{API}/vouchers", headers=svc["H"], json={"voucher_type": "payment", "date": TODAY, "entries": [{"ledger_id": p, "debit": 35000}, {"ledger_id": svc["L"]["bank"], "credit": 35000}],
                                                                 "tds": {"action": "skip", "section": "194C", "rate": 2, "tds": 700, "reason": "Exempt certificate"}})
    assert v.status_code == 200
    d = [y for y in requests.get(f"{API}/tds/decisions", headers=svc["H"]).json() if y["voucher_id"] == v.json()["id"]]
    assert d and d[0]["status"] == "approved"


def test_tds_two_party_lines(svc):
    a = led(svc, "TEST Small Pro", tds_section="194J(b)", deductee_type="individual", pan="ABCPE1234F")
    b = led(svc, "TEST Big Pro", tds_section="194J(b)", deductee_type="individual", pan="ABCPE1235F")
    x = chk(svc, [{"ledger_id": a, "debit": 1000}, {"ledger_id": b, "debit": 60000}, {"ledger_id": svc["L"]["bank"], "credit": 61000}])
    print("two-line check:", x)
    assert x["applicable"] is True and x["ledger_id"] == b


def test_tds_deduct_without_tds_ledger_entry(svc):
    p = led(svc, "TEST Loose Contractor", tds_section="194C", deductee_type="individual", pan="ABCPE1236F")
    v = requests.post(f"{API}/vouchers", headers=svc["H"], json={"voucher_type": "payment", "date": TODAY, "entries": [{"ledger_id": p, "debit": 40000}, {"ledger_id": svc["L"]["bank"], "credit": 40000}],
                                                                 "tds": {"action": "deduct", "section": "194C", "rate": 1, "tds": 400}})
    print("deduct flagged but no TDS line:", v.status_code, v.text[:150])
    assert v.status_code == 400


# ---- Bulk GSTIN ----
def test_bulk_gstin_kinds(svc):
    H = svc["H"]
    from gstin import check_digit
    g = "24AABCT1332L1Z"; g += check_digit(g)
    p = requests.post(f"{API}/gstin/bulk-preview", headers=H, json={"text": f"{g} 27AAPFU0939F1ZV\nXX12"}).json()
    print("preview:", [(r["gstin"], r["valid"], r["status"], r.get("state"), r.get("name")) for r in p["rows"]])
    s = requests.post(f"{API}/gstin/bulk-save", headers=H, json={"rows": [{"gstin": g, "name": "TEST Edited Name", "kind": "client"}]}).json()
    assert s["saved"] == 1
    l = [x for x in requests.get(f"{API}/ledgers", headers=H).json() if x.get("gstin") == g]
    assert len(l) == 1 and l[0]["name"] == "TEST Edited Name" and l[0]["group"] == "sundry_debtors" and l[0].get("pan") == "AABCT1332L" and l[0].get("state") == "Gujarat"
    s2 = requests.post(f"{API}/gstin/bulk-save", headers=H, json={"rows": [{"gstin": g, "name": "TEST Edited Name", "kind": "both"}]}).json()
    print("both after client exists:", s2)
    l = [x for x in requests.get(f"{API}/ledgers", headers=H).json() if x.get("gstin") == g]
    print([x["name"] for x in l])
    assert sorted(x["group"] for x in l) == ["sundry_creditors", "sundry_debtors"]
    bad = requests.post(f"{API}/gstin/bulk-save", headers=H, json={"rows": [{"gstin": "27AAPFU0939F1ZX", "name": "TEST Bad", "kind": "client"}]})
    print("bad gstin save:", bad.status_code, bad.text[:150])
    assert bad.status_code == 400 or bad.json().get("saved") == 0
