"""Round 42 extended (testing agent): invoice no edge cases, purchase edit dup, GSTR-1 uses invoice_no, quick client APIs, hotel menu code/name uniqueness, project list."""
import os
import uuid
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
    DB.businesses.delete_many({"id": {"$in": C["bids"]}})
    DB.users.delete_many({"email": {"$in": C["emails"]}})


def signup(ind, tag):
    em = f"r42x{tag}{U}@test.in"
    r = requests.post(f"{API}auth/signup", json={"business_name": f"TEST_R42X {tag} {U}", "name": "Owner", "email": em, "password": "Test@1234",
                                                 "state": "27-Maharashtra", "industry_type": ind})
    assert r.status_code == 200, r.text
    C["emails"].append(em); C["bids"].append(r.json()["user"]["business_id"])
    x = requests.Session()
    x.headers.update({"Authorization": f"Bearer {r.json()['token']}"})
    return x


@pytest.fixture(scope="module")
def s():
    return signup("services", "sv")


def led(s, name, group, **kw):
    r = s.post(f"{API}ledgers", json={"name": name, "group": group, **kw})
    assert r.status_code == 200, r.text
    return r.json()


def acct(s, group):
    return next(l["id"] for l in s.get(f"{API}ledgers").json() if l["group"] == group)


def sale(s, party, inv=""):
    return s.post(f"{API}vouchers", json={"voucher_type": "sales", "date": T, "party_ledger_id": party, "account_ledger_id": acct(s, "sales"),
                                          "gst_type": "intra", "invoice_no": inv, "items": ITEMS})


def test_auto_number_after_custom_collision(s):
    """Custom invoice no equal to the NEXT auto voucher no -> next blank sale would duplicate."""
    c = led(s, "Client Z", "sundry_debtors")["id"]
    v1 = sale(s, c).json()
    prefix, seq = v1["voucher_no"].rsplit("/", 1)
    nxt2 = f"{prefix}/{int(seq) + 2:04d}"
    v2 = sale(s, c, nxt2)
    assert v2.status_code == 200, v2.text
    v3 = sale(s, c)
    assert v3.status_code == 200
    v3 = v3.json()
    same = [x for x in s.get(f"{API}vouchers", params={"voucher_type": "sales"}).json() if (x.get("invoice_no") or x["voucher_no"]) == nxt2]
    print("auto voucher", v3["voucher_no"], v3["invoice_no"], "dups:", len(same))
    assert len(same) <= 1, f"Duplicate invoice number {nxt2} created by auto numbering"


def test_cancelled_and_whitespace(s):
    c = led(s, "Client W", "sundry_debtors")["id"]
    v = sale(s, c, "  WS-1  ").json()
    assert v["invoice_no"] == "WS-1"
    r = sale(s, c, "ws-1")
    assert r.status_code == 400 and "already used" in r.json()["detail"]
    assert sale(s, c, "X" * 41).status_code == 422


def test_get_voucher_returns_invoice_no(s):
    c = led(s, "Client G", "sundry_debtors")["id"]
    v = sale(s, c, "GET-9").json()
    g = s.get(f"{API}vouchers/{v['id']}").json()
    assert g["invoice_no"] == "GET-9" and g["voucher_no"] != "GET-9"


def test_gstr1_uses_invoice_no(s):
    c = led(s, "GST Client", "sundry_debtors", gstin="27AAPFU0939F1ZV")["id"]
    v = sale(s, c, "GSTR-77")
    assert v.status_code == 200, v.text
    r = s.get(f"{API}reports/gstr1", params={"month": T[:7]})
    assert r.status_code == 200, r.text
    assert "GSTR-77" in r.text, r.text[:500]


def test_purchase_edit_duplicate_blocked(s):
    sup = led(s, "Supp E", "sundry_creditors")["id"]
    body = lambda ref: {"voucher_type": "purchase", "date": T, "party_ledger_id": sup, "account_ledger_id": acct(s, "purchase"), "gst_type": "intra",
                        "reference_no": ref, "items": [{"description": "Goods", "hsn": "8471", "qty": 1, "rate": 500, "gst_rate": 18}]}
    a = s.post(f"{API}vouchers", json=body("PB-1")).json()
    b = s.post(f"{API}vouchers", json=body("PB-2")).json()
    r = s.put(f"{API}vouchers/{b['id']}", json=body("pb-1"))
    assert r.status_code == 400 and "already entered" in r.json()["detail"]
    # editing a bill keeping its own number is allowed
    assert s.put(f"{API}vouchers/{a['id']}", json=body("PB-1")).status_code == 200
    # blank supplier no is never blocked
    assert s.post(f"{API}vouchers", json=body("")).status_code == 200
    assert s.post(f"{API}vouchers", json=body("")).status_code == 200


def test_quick_client_ledger_with_phone(s):
    l = led(s, "TEST_Quick Debtor", "sundry_debtors", gstin="", phone="9876543210")
    g = [x for x in s.get(f"{API}ledgers").json() if x["id"] == l["id"]][0]
    assert g["group"] == "sundry_debtors" and g.get("phone") == "9876543210"


def test_no_projects_for_new_business(s):
    r = s.get(f"{API}erp/projects")
    print("projects status", r.status_code, r.text[:200])
    assert r.status_code in (200, 403)
    if r.status_code == 200:
        assert [p for p in r.json() if p.get("kind") != "event"] == []


def test_erp_quick_client():
    x = signup("construction", "co")
    r = x.post(f"{API}erp/parties", json={"kind": "client", "company_name": "TEST_ERP Quick", "gstin": "", "mobile": "9876543211"})
    assert r.status_code == 200, r.text
    assert r.json()["company_name"] == "TEST_ERP Quick"
    ids = [p["id"] for p in x.get(f"{API}erp/parties", params={"kind": "client"}).json()]
    assert r.json()["id"] in ids


def test_hotel_menu_code_unique():
    h = signup("hotel", "ht")
    m1 = h.post(f"{API}hotel/menu", json={"name": "Masala dosa", "price": 120, "code": "8901"})
    assert m1.status_code == 200, m1.text
    r = h.post(f"{API}hotel/menu", json={"name": "Plain dosa", "price": 90, "code": "8901"})
    assert r.status_code == 400 and "already used by another dish" in r.json()["detail"]
    r = h.post(f"{API}hotel/menu", json={"name": "masala DOSA", "price": 90})
    assert r.status_code == 400 and "already on the menu" in r.json()["detail"]
    m2 = h.post(f"{API}hotel/menu", json={"name": "Plain dosa", "price": 90, "code": "8902"}).json()
    r = h.put(f"{API}hotel/menu/{m2['id']}", json={"name": "Plain dosa", "price": 90, "code": "8901"})
    assert r.status_code == 400 and "already used" in r.json()["detail"]
    assert h.put(f"{API}hotel/menu/{m2['id']}", json={"name": "Plain dosa", "price": 95, "code": "8902"}).status_code == 200
    # blank codes may repeat
    assert h.post(f"{API}hotel/menu", json={"name": "Idli", "price": 40}).status_code == 200
    assert h.post(f"{API}hotel/menu", json={"name": "Vada", "price": 40}).status_code == 200


def test_public_share_link_shows_invoice_no(s):
    """Shared invoice link / WhatsApp message should carry the custom invoice number."""
    c = led(s, "Share Client", "sundry_debtors", phone="9876543299")["id"]
    v = sale(s, c, "SHARE-5").json()
    r = s.post(f"{API}vouchers/{v['id']}/share", json={})
    print("share", r.status_code, r.text[:300])
    assert r.status_code == 200, r.text
    d = r.json()
    tok = d.get("token") or (d.get("url") or d.get("link") or "").rstrip("/").split("/")[-1]
    p = requests.get(f"{API}public/invoice/{tok}")
    print("public", p.status_code, str(p.json().get("voucher", {}))[:200])
    assert "SHARE-5" in r.text, "share message uses internal voucher no"
    assert p.json()["voucher"].get("invoice_no") == "SHARE-5", "public invoice payload lacks invoice_no"


def test_sales_register_uses_invoice_no(s):
    c = led(s, "Reg Client", "sundry_debtors")["id"]
    v = sale(s, c, "REG-11").json()
    r = s.get(f"{API}reports/register", params={"voucher_type": "sales", "from_date": T, "to_date": T})
    assert r.status_code == 200, r.text
    row = next(x for x in r.json()["rows"] if x["voucher_id"] == v["id"])
    assert row["invoice_no"] == "REG-11", row
