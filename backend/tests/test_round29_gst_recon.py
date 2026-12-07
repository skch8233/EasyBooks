"""Round 29: GSTR-2A/2B reconciliation - parsing (portal JSON + Excel), matching statuses, ITC summary, actions, approval queue (own + CA client-wise)."""
import io
import json
import os
import uuid

import pytest
import requests
from pymongo import MongoClient

_env = dict(l.strip().split("=", 1) for l in open("/app/backend/.env") if "=" in l)
DB = MongoClient(_env["MONGO_URL"].strip('"'))[_env["DB_NAME"].strip('"')]
API = os.environ["REACT_APP_BACKEND_URL"].rstrip("/") + "/api"
U = uuid.uuid4().hex[:6]
CREATED = {"bids": [], "emails": []}
GA, GB, GC, GD = "27AAACA1111A1Z1", "29BBBCB2222B1Z2", "27CCCCC3333C1Z3", "27DDDDD4444D1Z4"


@pytest.fixture(scope="module", autouse=True)
def cleanup():
    yield
    for col in DB.list_collection_names():
        DB[col].delete_many({"business_id": {"$in": CREATED["bids"]}})
    DB.businesses.delete_many({"id": {"$in": CREATED["bids"]}})
    DB.users.delete_many({"email": {"$in": CREATED["emails"]}})
    DB.memberships.delete_many({"business_id": {"$in": CREATED["bids"]}})


def _signup(tag):
    em = f"t29{tag}{U}@test.in"
    r = requests.post(f"{API}/auth/signup", json={"business_name": f"TEST_29 {tag}", "name": "Owner", "email": em, "password": "Test@1234",
                                                  "state": "27-Maharashtra", "industry_type": "services"}).json()
    CREATED["bids"].append(r["user"]["business_id"]); CREATED["emails"].append(em)
    s = requests.Session()
    s.headers.update({"Authorization": f"Bearer {r['token']}"})
    return s


def _setup(s, base):
    """Books: A/101 (match), A/102 (amount differs), B-77 (number differs), C1 (not in portal)."""
    fy = [f for f in s.get(f"{API}/financial-years").json() if f.get("is_active")][0]
    m = fy["start_date"][:7]
    d = f"{m}-10"
    led = lambda n, g, gstin="": s.post(f"{base}/ledgers" if base != API else f"{API}/ledgers", json={"name": f"{n} {U}", "group": g, "gstin": gstin}).json()
    pur = led("Purchase GST", "purchase")
    A, B, C = led("Alpha Traders", "sundry_creditors", GA), led("Beta Inc", "sundry_creditors", GB), led("Gamma Co", "sundry_creditors", GC)
    vs = {}
    for k, p, no, amt, gt in (("a101", A, "A/101", 10000, "intra"), ("a102", B and A, "A/102", 5000, "intra"), ("b77", B, "B-77", 2000, "inter"), ("c1", C, "C1", 3000, "intra")):
        r = s.post(f"{API}/vouchers", json={"voucher_type": "purchase", "date": d, "party_ledger_id": p["id"], "account_ledger_id": pur["id"], "reference_no": no,
                                            "gst_type": gt, "items": [{"description": "x", "qty": 1, "rate": amt, "gst_rate": 18}]})
        assert r.status_code == 200, r.text
        vs[k] = r.json()
    return m, d, pur, vs


def _inv(num, dt, tx, inter=False):
    t = round(tx * 0.18, 2)
    return {"inum": num, "dt": dt, "val": tx + t, "typ": "R", "rev": "N", "itcavl": "Y",
            "items": [{"num": 1, "rt": 18, "txval": tx, "igst": t if inter else 0, "cgst": 0 if inter else t / 2, "sgst": 0 if inter else t / 2, "cess": 0}]}


def _json(m):
    dmy = lambda d: f"{d[8:10]}-{d[5:7]}-{d[:4]}"
    d = f"{m}-10"
    b2b = [{"ctin": GA, "trdnm": "Alpha Traders", "supprd": m, "inv": [_inv("A/101", dmy(d), 10000), _inv("A/101", dmy(d), 10000), _inv("A/102", dmy(d), 5500)]},
           {"ctin": GB, "trdnm": "Beta Inc", "inv": [_inv("B/0077", dmy(d), 2000, True)]},
           {"ctin": GD, "trdnm": "Delta Supplies", "inv": [_inv("D9", dmy(d), 4000)]}]
    return json.dumps({"data": {"gstin": "", "rtnprd": m.replace("-", ""), "docdata": {"b2b": b2b}}}).encode()


@pytest.fixture(scope="module")
def own():
    s = _signup("own")
    m, d, pur, vs = _setup(s, API)
    r = s.post(f"{API}/gst-recon/own/upload", data={"kind": "2B", "from_month": m, "to_month": m}, files={"file": ("gstr2b.json", _json(m), "application/json")})
    assert r.status_code == 200, r.text
    return {"s": s, "m": m, "pur": pur, "vs": vs, "run": r.json()}


def _row(run, num=None, vid=None):
    for r in run["rows"]:
        if num and r["portal"] and r["portal"]["num"] == num and r["status"] != "duplicate":
            return r
        if vid and r["books"] and r["books"]["voucher_id"] == vid:
            return r


def test_statuses_and_itc(own):
    run, vs = own["run"], own["vs"]
    assert run["counts"] == {"matched": 1, "mismatch": 2, "missing_in_books": 1, "missing_in_portal": 1, "duplicate": 1}
    assert _row(run, "A/101")["status"] == "matched"
    a102 = _row(run, "A/102")
    assert a102["status"] == "mismatch" and any("Taxable" in w for w in a102["reasons"]) and a102["diff"]["tax"] == -90
    b = _row(run, "B/0077")
    assert b["status"] == "mismatch" and b["books"]["voucher_id"] == vs["b77"]["id"] and any("Invoice number" in w for w in b["reasons"])
    assert _row(run, "D9")["status"] == "missing_in_books"
    assert _row(run, vid=vs["c1"]["id"])["status"] == "missing_in_portal"
    itc = run["itc"]
    assert itc["portal_itc"] == round((10000 + 5500 + 2000 + 4000) * 0.18, 2)
    assert itc["books_itc"] == round((10000 + 5000 + 2000 + 3000) * 0.18, 2)
    assert itc["to_hold"] == 540 and itc["claimable_not_booked"] == 720
    sup = {x["gstin"]: x for x in run["suppliers"]}
    assert sup[GA]["duplicate"] == 1 and sup[GD]["missing_in_books"] == 1


def test_link_accept_flag_history(own):
    s, run = own["s"], own["run"]
    base = f"{API}/gst-recon/own/runs/{run['id']}"
    b = _row(run, "B/0077")
    cands = s.get(f"{base}/candidates", params={"key": b["key"]}).json()
    assert cands and cands[0]["gstin"] == GB
    r = s.post(f"{base}/link", json={"key": b["key"], "voucher_id": own["vs"]["b77"]["id"]}).json()
    assert _row(r, "B/0077")["manual"] is True
    r = s.post(f"{base}/accept", json={"key": _row(r, "A/102")["key"], "note": "Supplier will amend"}).json()
    assert _row(r, "A/102")["accepted"]["note"] == "Supplier will amend"
    assert s.post(f"{API}/gst-recon/own/flags", json={"gstin": GC, "note": "Not filing"}).status_code == 200
    r = s.get(base).json()
    assert {x["gstin"]: x for x in r["suppliers"]}[GC]["flagged"] is True
    hist = s.get(f"{API}/gst-recon/own/runs").json()
    assert hist[0]["id"] == run["id"] and hist[0]["kind"] == "2B" and "portal_docs" not in hist[0]
    logs = DB.audit_logs.count_documents({"entity": "gst_recon", "entity_id": run["id"]})
    assert logs >= 3


def test_hold_and_book_go_through_approval(own):
    s, run = own["s"], own["run"]
    base = f"{API}/gst-recon/own/runs/{run['id']}"
    before = DB.vouchers.count_documents({"business_id": CREATED["bids"][0]})
    c1 = _row(run, vid=own["vs"]["c1"]["id"])
    h = s.post(f"{base}/propose", json={"key": c1["key"], "action": "hold"})
    assert h.status_code == 200, h.text
    assert h.json()["pending_approval"] is True
    assert s.post(f"{base}/propose", json={"key": c1["key"], "action": "hold"}).status_code == 400
    d9 = _row(run, "D9")
    assert s.post(f"{base}/propose", json={"key": d9["key"], "action": "book"}).status_code == 400
    bk = s.post(f"{base}/propose", json={"key": d9["key"], "action": "book", "account_ledger_id": own["pur"]["id"]})
    assert bk.status_code == 200, bk.text
    assert DB.vouchers.count_documents({"business_id": CREATED["bids"][0]}) == before
    groups = s.get(f"{API}/approvals/clients").json()
    g = [x for x in groups if x["own"]][0]
    assert g["gst_recon"] == 2
    for did in (h.json()["draft"]["id"], bk.json()["draft"]["id"]):
        r = s.post(f"{API}/approvals/{did}/approve")
        assert r.status_code == 200, r.text
    r = s.get(base).json()
    assert _row(r, "D9")["status"] == "matched"
    c = _row(r, vid=own["vs"]["c1"]["id"])
    assert c["draft"]["status"] == "approved" and c["draft"]["voucher_no"].startswith("JRN")
    assert r["itc"]["held_itc"] == 540
    hold = DB.ledgers.find_one({"business_id": CREATED["bids"][0], "system_key": "itc_hold"})
    assert hold and hold["group"] == "current_assets"


def test_no_double_hold_across_runs(own):
    s, m = own["s"], own["m"]
    r2 = s.post(f"{API}/gst-recon/own/upload", data={"kind": "2B", "from_month": m, "to_month": m}, files={"file": ("again.json", _json(m))}).json()
    c = _row(r2, vid=own["vs"]["c1"]["id"])
    assert c["draft"]["status"] == "approved" and r2["itc"]["held_itc"] == 540
    x = s.post(f"{API}/gst-recon/own/runs/{r2['id']}/propose", json={"key": c["key"], "action": "hold"})
    assert x.status_code == 400 and "already" in x.text


def test_excel_portal_layout(own):
    import openpyxl
    s, m = own["s"], own["m"]
    d = f"{m[5:7]}/{m[:4]}"
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "B2B"
    ws.append(["Goods and Services Tax - GSTR 2B"]); ws.append([]); ws.append(["Taxable inward supplies received from registered persons"]); ws.append([])
    ws.append(["GSTIN of supplier", "Trade/Legal name", "Invoice Details", None, None, None, "Place of supply", "Supply Attract Reverse Charge", "Taxable Value (₹)",
               "Tax Amount", None, None, None, "GSTR-1/IFF/GSTR-5 Period", "GSTR-1/IFF/GSTR-5 Filing Date", "ITC Availability"])
    ws.append([None, None, "Invoice number", "Invoice type", "Invoice Date", "Invoice Value(₹)", None, None, None, "Integrated Tax(₹)", "Central Tax(₹)", "State/UT Tax(₹)",
               "Cess(₹)", None, None, None])
    ws.append([GA, "Alpha Traders", "A/101", "Regular", f"10/{d}", 11800, "Maharashtra", "No", 10000, 0, 900, 900, 0, "Apr", f"11/{d}", "Yes"])
    ws.append([GD, "Delta Supplies", "D9", "Regular", f"10/{d}", 4720, "Maharashtra", "No", 4000, 0, 360, 360, 0, "Apr", f"11/{d}", "Yes"])
    cd = wb.create_sheet("B2B-CDNR")
    cd.append(["GSTIN of supplier", "Trade/Legal name", "Credit note/Debit note details", None, None, None, None, "Place of supply", "Supply Attract Reverse Charge",
               "Taxable Value (₹)", "Tax Amount", None, None, None])
    cd.append([None, None, "Note number", "Note type", "Note Supply type", "Note date", "Note Value (₹)", None, None, None, "Integrated Tax(₹)", "Central Tax(₹)",
               "State/UT Tax(₹)", "Cess(₹)"])
    cd.append([GA, "Alpha Traders", "CN-5", "Credit Note", "Regular", f"12/{d}", 1180, "Maharashtra", "No", 1000, 0, 90, 90, 0])
    buf = io.BytesIO(); wb.save(buf)
    r = s.post(f"{API}/gst-recon/own/upload", data={"kind": "2A", "from_month": m, "to_month": m}, files={"file": ("2a.xlsx", buf.getvalue())})
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["docs"] == 3 and j["kind"] == "2A"
    assert _row(j, "A/101")["status"] == "matched" and _row(j, "D9")["status"] == "matched"
    cn = _row(j, "CN-5")
    assert cn["portal"]["type"] == "cn" and cn["status"] == "missing_in_books" and cn["portal"]["tax"] == 180


def test_bad_inputs(own):
    s, m = own["s"], own["m"]
    assert s.post(f"{API}/gst-recon/own/upload", data={"kind": "2B", "from_month": m, "to_month": m}, files={"file": ("x.json", b"{bad")}).status_code == 400
    assert s.post(f"{API}/gst-recon/own/upload", data={"kind": "2B", "from_month": m, "to_month": m}, files={"file": ("x.pdf", b"%PDF")}).status_code == 400
    assert s.post(f"{API}/gst-recon/own/upload", data={"kind": "2B", "from_month": "2026-01", "to_month": "2026-06"}, files={"file": ("x.json", _json(m))}).status_code == 400


def test_ca_client_wise_approval():
    s = _signup("ca")
    c = s.post(f"{API}/ca/clients", json={"business_name": f"TEST_29 Client {U}", "state": "Maharashtra", "business_type": "proprietorship"})
    assert c.status_code == 200, c.text
    bid = c.json()["id"]
    CREATED["bids"].append(bid)
    sw = s.post(f"{API}/ca/switch", json={"business_id": bid})
    assert sw.status_code == 200, sw.text
    cs = requests.Session()
    cs.headers.update({"Authorization": f"Bearer {sw.json()['token']}"})
    m, d, pur, vs = _setup(cs, API)
    r = s.post(f"{API}/gst-recon/{bid}/upload", data={"kind": "2B", "from_month": m, "to_month": m}, files={"file": ("2b.json", _json(m))})
    assert r.status_code == 200, r.text
    run = r.json()
    c1 = _row(run, vid=vs["c1"]["id"])
    h = s.post(f"{API}/gst-recon/{bid}/runs/{run['id']}/propose", json={"key": c1["key"], "action": "hold"})
    assert h.status_code == 200, h.text
    g = [x for x in s.get(f"{API}/approvals/clients").json() if x["business_id"] == bid][0]
    assert g["gst_recon"] == 1 and g["drafts"][0]["recon_label"].startswith("GSTR-2B") and not g["own"]
    a = s.post(f"{API}/approvals/clients/{bid}/{h.json()['draft']['id']}/approve")
    assert a.status_code == 200, a.text
    assert DB.vouchers.find_one({"business_id": bid, "id": a.json()["id"]})
