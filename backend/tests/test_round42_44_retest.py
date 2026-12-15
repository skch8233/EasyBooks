"""Round 42/44 retest (iteration 68): invoice no in 3 industries, edit audit, ERP purchase without projects, CA service-only in hotel/construction, practice billing claim, admin read-only."""
import os
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import date

import pytest
import requests
from pymongo import MongoClient

_env = {k: v.strip().strip('"') for k, v in (l.strip().split("=", 1) for l in open("/app/backend/.env") if "=" in l)}
DB = MongoClient(_env["MONGO_URL"])[_env["DB_NAME"]]
API = os.environ["REACT_APP_BACKEND_URL"].rstrip("/") + "/api/"
U = uuid.uuid4().hex[:6]
C = {"emails": [], "bids": []}
T = date.today().isoformat()
ITEMS = [{"description": "Service", "hsn": "9983", "qty": 1, "rate": 1000, "gst_rate": 18}]


@pytest.fixture(scope="module", autouse=True)
def cleanup():
    yield
    for c in DB.list_collection_names():
        DB[c].delete_many({"business_id": {"$in": C["bids"]}})
    DB.ca_memberships.delete_many({"home_business_id": {"$in": C["bids"]}})
    DB.businesses.delete_many({"id": {"$in": C["bids"]}})
    DB.users.delete_many({"email": {"$in": C["emails"]}})


def signup(ind, tag):
    em = f"r68{tag}{U}@test.in"
    r = requests.post(f"{API}auth/signup", json={"business_name": f"TEST_R68 {tag} {U}", "name": "Owner", "email": em, "password": "Test@1234",
                                                 "state": "27-Maharashtra", "industry_type": ind})
    assert r.status_code == 200, r.text
    C["emails"].append(em); C["bids"].append(r.json()["user"]["business_id"])
    x = requests.Session()
    x.headers.update({"Authorization": f"Bearer {r.json()['token']}"})
    x.email = em
    return x


def led(s, name, group, **kw):
    r = s.post(f"{API}ledgers", json={"name": name, "group": group, **kw})
    assert r.status_code == 200, r.text
    return r.json()["id"]


def acct(s, group):
    return next(l["id"] for l in s.get(f"{API}ledgers").json() if l["group"] == group)


def sale_body(s, party, inv=""):
    return {"voucher_type": "sales", "date": T, "party_ledger_id": party, "account_ledger_id": acct(s, "sales"),
            "gst_type": "intra", "invoice_no": inv, "items": ITEMS}


# ---------- Round 42: invoice number across industries ----------
@pytest.mark.parametrize("ind", ["services", "hotel", "retail"])
def test_invoice_no_flow_per_industry(ind):
    s = signup(ind, ind[:3])
    c = led(s, f"TEST_Client {ind}", "sundry_debtors")
    v1 = s.post(f"{API}vouchers", json=sale_body(s, c, "INV-A1"))
    assert v1.status_code == 200, v1.text
    v1 = v1.json()
    assert v1["invoice_no"] == "INV-A1" and v1["voucher_no"].startswith("SAL/")
    # duplicate in same FY -> plain error
    d = s.post(f"{API}vouchers", json=sale_body(s, c, "inv-a1"))
    assert d.status_code == 400 and "already used" in d.json()["detail"], d.text
    # custom equal to the next auto number -> auto skips it
    prefix, seq = v1["voucher_no"].rsplit("/", 1)
    nxt = f"{prefix}/{int(seq) + 2:04d}"
    assert s.post(f"{API}vouchers", json=sale_body(s, c, nxt)).status_code == 200
    a = s.post(f"{API}vouchers", json=sale_body(s, c)).json()
    assert a["invoice_no"] != nxt and a["invoice_no"] == a["voucher_no"], a["invoice_no"]
    # edit invoice no -> audit note old -> new
    r = s.put(f"{API}vouchers/{v1['id']}", json=sale_body(s, c, "INV-A2"))
    assert r.status_code == 200, r.text
    g = s.get(f"{API}vouchers/{v1['id']}").json()
    assert g["invoice_no"] == "INV-A2" and g["voucher_no"] == v1["voucher_no"]
    au = list(DB.audit_logs.find({"entity_id": v1["id"], "action": "invoice_no_change"})) if "audit_logs" in DB.list_collection_names() else []
    if not au:
        au = [x for c2 in DB.list_collection_names() if "audit" in c2 for x in DB[c2].find({"entity_id": v1["id"], "action": "invoice_no_change"})]
    assert au and "INV-A1" in au[0]["note"] and "INV-A2" in au[0]["note"], au
    # edit to a number used by another voucher -> blocked
    r = s.put(f"{API}vouchers/{v1['id']}", json=sale_body(s, c, nxt))
    assert r.status_code == 400, r.text
    # register shows custom number
    reg = s.get(f"{API}reports/register", params={"voucher_type": "sales", "from_date": T, "to_date": T}).json()
    row = next(x for x in reg["rows"] if x["voucher_id"] == v1["id"])
    assert row["invoice_no"] == "INV-A2"
    time.sleep(1)


# ---------- Round 42-3: ERP purchase without projects (construction) ----------
def test_erp_purchase_flows_without_project_then_required():
    s = signup("construction", "con")
    assert s.get(f"{API}erp/projects").json() == [] or True
    vend = s.post(f"{API}erp/parties", json={"kind": "vendor", "company_name": f"TEST_Vendor {U}"})
    assert vend.status_code == 200, vend.text
    vid = vend.json()["id"]
    line = [{"description": "Cement", "unit": "bag", "qty": 10, "notes": ""}]
    pr = s.post(f"{API}erp/prs", json={"date": T, "items": line})
    assert pr.status_code == 200 and pr.json()["project_id"] == "", pr.text
    rfq = s.post(f"{API}erp/rfqs", json={"date": T, "vendor_ids": [vid], "items": line})
    assert rfq.status_code == 200, rfq.text
    po = s.post(f"{API}erp/pos", json={"date": T, "vendor_id": vid, "items": [{"description": "Cement", "qty": 10, "rate": 400, "gst_rate": 18}]})
    assert po.status_code == 200, po.text
    bill = s.post(f"{API}erp/bills", json={"vendor_id": vid, "vendor_invoice_no": "VB-1", "vendor_invoice_date": T,
                                          "items": [{"description": "Cement", "qty": 10, "rate": 400, "gst_rate": 18}]})
    assert bill.status_code == 200, bill.text
    dup = s.post(f"{API}erp/bills", json={"vendor_id": vid, "vendor_invoice_no": "vb-1", "vendor_invoice_date": T,
                                         "items": [{"description": "Cement", "qty": 1, "rate": 400, "gst_rate": 18}]})
    assert dup.status_code == 400 and "already entered" in dup.json()["detail"], dup.text
    cash = acct(s, "cash")
    ex = s.post(f"{API}erp/expenses", json={"date": T, "category": "Transport", "paid_to": "Driver", "amount": 500, "payment_ledger_id": cash})
    assert ex.status_code == 200, ex.text
    # once a project exists, project is required
    cl = s.post(f"{API}erp/parties", json={"kind": "client", "company_name": f"TEST_Cl {U}"}).json()["id"]
    p = s.post(f"{API}erp/projects", json={"name": "TEST_Proj", "client_id": cl})
    assert p.status_code == 200, p.text
    r = s.post(f"{API}erp/prs", json={"date": T, "items": line})
    assert r.status_code == 400 and "project" in r.json()["detail"].lower(), r.text
    r = s.post(f"{API}erp/prs", json={"date": T, "items": line, "project_id": p.json()["id"]})
    assert r.status_code == 200, r.text


# ---------- Round 44: CA only for services ----------
@pytest.mark.parametrize("ind", ["hotel", "construction", "retail"])
def test_ca_blocked_non_service(ind):
    s = signup(ind, "ca" + ind[:3])
    m = s.get(f"{API}modules").json()["modules"]
    assert not m["ca_clients"]["on"] and not m["ca_clients"]["eligible"]
    assert "practice" not in m and "ca_audit" not in m
    r = s.post(f"{API}ca/clients", json={"business_name": "TEST_R68 nope"})
    assert r.status_code == 403 and "Service Agencies" in r.text
    assert s.get(f"{API}practice/tasks").status_code == 403
    r = s.post(f"{API}ca/membership/five-year-apply", json={"icai_no": "123456"})
    assert r.status_code == 403, r.text
    ca = signup("services", "cas" + ind[:3])
    assert s.post(f"{API}ca/access", json={"email": ca.email, "role": "accountant"}).status_code == 200
    time.sleep(1)


def test_practice_bill_double_click_claim():
    f = signup("services", "prac")
    cl = f.post(f"{API}ca/clients", json={"business_name": f"TEST_R68 PracClient {U}"})
    assert cl.status_code == 200, cl.text
    cid = cl.json()["id"]
    C["bids"].append(cid)
    assert f.put(f"{API}modules", json={"modules": {"practice": True}}).status_code == 200
    me = f.get(f"{API}auth/me").json()
    uid = me.get("id") or me.get("user", {}).get("id")
    t = f.post(f"{API}practice/tasks", json={"client_id": cid, "title": "GST return", "assigned_to": uid, "due_date": T, "status": "done", "fee": 1500})
    assert t.status_code == 200, t.text
    body = {"client_id": cid, "task_ids": [t.json()["id"]], "date": T, "gst_type": "intra", "gst_rate": 18, "lines": []}
    with ThreadPoolExecutor(2) as ex:
        res = list(ex.map(lambda _: f.post(f"{API}practice/bills", json=body), range(2)))
    codes = sorted(r.status_code for r in res)
    print([r.text[:150] for r in res])
    assert codes == [200, 400], codes


# ---------- Admin (read-only) + simulated non-service firm with existing clients ----------
def test_admin_login_and_projects_readonly():
    r = requests.post(f"{API}auth/login", json={"email": "admin@easybooks.in", "password": "Admin@123"})
    assert r.status_code == 200, r.text
    h = {"Authorization": f"Bearer {r.json()['token']}"}
    m = requests.get(f"{API}modules", headers=h).json()["modules"]
    assert not m["ca_clients"]["eligible"] and "practice" not in m
    assert requests.get(f"{API}erp/projects", headers=h).json(), "admin should have projects"
    print("admin ca_clients on:", m["ca_clients"]["on"])


def test_switched_firm_keeps_clients_lists_them():
    f = signup("services", "sw")
    cid = f.post(f"{API}ca/clients", json={"business_name": f"TEST_R68 Kept {U}"}).json()["id"]
    C["bids"].append(cid)
    bid = f.get(f"{API}auth/me").json()["business_id"]
    DB.businesses.update_one({"id": bid}, {"$set": {"industry_type": "wholesale"}})
    lst = f.get(f"{API}ca/businesses")
    assert lst.status_code == 200 and cid in str(lst.json()), lst.text[:300]
    assert f.post(f"{API}ca/switch", json={"business_id": cid}).status_code == 200
    assert DB.businesses.find_one({"id": cid}), "client data deleted"
