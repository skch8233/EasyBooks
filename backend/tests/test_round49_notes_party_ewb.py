# Round 49: credit/debit note party GSTIN/address on share + public link (2 industries), and E-way bill official schema build/validate/save
import os
import random
import uuid
from datetime import date, timedelta

import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
API = f"{BASE_URL}/api"
TODAY = date.today().isoformat()


def _signup(industry, state, gstin):
    u = uuid.uuid4().hex[:8]
    r = requests.post(f"{API}/auth/signup", json={"business_name": f"TEST_R49 {industry} {u}", "name": "TEST R49", "email": f"test_r49_{u}@example.com",
                                                 "password": "Test@1234", "phone": f"9{random.randint(100000000, 999999999)}", "state": state, "gstin": gstin,
                                                 "industry_type": industry, "industry_mode": "complete"})
    assert r.status_code == 200, r.text
    s = requests.Session()
    s.headers.update({"Authorization": f"Bearer {r.json()['token']}"})
    st = s.get(f"{API}/settings").json()
    if not st.get("gstin"):
        s.put(f"{API}/settings", json={**{k: v for k, v in st.items() if k not in ("id", "business_id")}, "gstin": gstin, "state": state, "address": "1 Test Road"})
    return s


def _ledgers(s):
    return {l["name"]: l for l in s.get(f"{API}/ledgers").json()}


def _setup(s):
    reg = s.post(f"{API}/ledgers", json={"name": "TEST_Reg Party", "group": "sundry_debtors", "gstin": "29AAACR5055K1Z3", "state": "29-Karnataka",
                                       "address": "5 Brigade Rd, Bengaluru", "phone": "9876543210", "email": "TEST_party@example.com"})
    assert reg.status_code == 200, reg.text
    unreg = s.post(f"{API}/ledgers", json={"name": "TEST_Unreg Party", "group": "sundry_creditors", "address": "Shop 2, Pune", "state": "27-Maharashtra"})
    assert unreg.status_code == 200, unreg.text
    L = _ledgers(s)
    return reg.json(), unreg.json(), L


@pytest.fixture(scope="module", params=[("wholesale", "27-Maharashtra", "27AAPFU0939F1ZV"), ("services", "29-Karnataka", "29AAACR5055K1Z3")], ids=["wholesale", "services"])
def biz(request):
    s = _signup(*request.param)
    reg, unreg, L = _setup(s)
    return {"s": s, "reg": reg, "unreg": unreg, "L": L, "state": request.param[1]}


def _note(b, vtype, party):
    acct = b["L"]["Sales"]["id"] if vtype == "credit_note" else b["L"]["Purchase"]["id"]
    r = b["s"].post(f"{API}/vouchers", json={"voucher_type": vtype, "date": TODAY, "narration": f"TEST_{vtype}", "party_ledger_id": party["id"],
                                            "account_ledger_id": acct, "gst_type": "inter" if party.get("state") != b["state"] else "intra",
                                            "items": [{"description": "TEST item", "hsn": "8471", "qty": 2, "rate": 500, "gst_rate": 18}]})
    assert r.status_code == 200, r.text
    return r.json()


# --- Share + public link for credit/debit notes (party GSTIN/address) ---
class TestNoteShare:
    @pytest.mark.parametrize("vtype,word", [("credit_note", "credit note"), ("debit_note", "debit note")])
    def test_share_and_public(self, biz, vtype, word):
        v = _note(biz, vtype, biz["reg"])
        r = biz["s"].post(f"{API}/vouchers/{v['id']}/share", json={"channel": "whatsapp"})
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["token"]
        print("share resp", {k: (str(x)[:200]) for k, x in d.items()})
        assert word in str(d).lower(), d
        p = requests.get(f"{API}/public/invoice/{d['token']}")
        assert p.status_code == 200, p.text
        j = p.json()
        assert j["voucher"]["voucher_type"] == vtype
        assert j["party"]["gstin"] == "29AAACR5055K1Z3"
        assert j["party"]["address"] == "5 Brigade Rd, Bengaluru"
        assert j["party"]["state"] == "29-Karnataka"
        assert "email" not in j["party"] and "phone" in j["party"]

    def test_unregistered_party_note(self, biz):
        v = _note(biz, "debit_note", biz["unreg"])
        d = biz["s"].post(f"{API}/vouchers/{v['id']}/share", json={"channel": "whatsapp"}).json()
        j = requests.get(f"{API}/public/invoice/{d['token']}").json()
        assert j["party"]["gstin"] == "" and j["party"]["address"] == "Shop 2, Pune"

    def test_payment_voucher_not_shareable(self, biz):
        L = biz["L"]
        cash = next((l for l in L.values() if l.get("system_key") == "cash" or l["name"].lower().startswith("cash")), None)
        if not cash:
            pytest.skip("no cash ledger")
        r = biz["s"].post(f"{API}/vouchers", json={"voucher_type": "receipt", "date": TODAY, "narration": "TEST_rcpt",
                                                  "entries": [{"ledger_id": cash["id"], "debit": 100}, {"ledger_id": biz["reg"]["id"], "credit": 100}]})
        if r.status_code != 200:
            pytest.skip(r.text)
        s = biz["s"].post(f"{API}/vouchers/{r.json()['id']}/share", json={"channel": "whatsapp"})
        assert s.status_code == 400


# --- E-way bill masters/build/validate/save ---
def _form(**kw):
    f = {"supplyType": "O", "subSupplyType": 1, "subSupplyDesc": "", "docType": "INV", "docNo": "TEST/49/1", "docDate": TODAY, "fromPincode": "411001",
         "fromPlace": "Pune", "toName": "TEST_Reg Party", "toGstin": "29AAACR5055K1Z3", "toAddr": "5 Brigade Rd", "toPlace": "Bengaluru", "toPincode": "560001",
         "toState": "29-Karnataka", "shipState": "29-Karnataka", "transMode": "1", "transDistance": "850", "transporterId": "", "transporterName": "TEST T",
         "vehicleNo": "MH12AB1234", "vehicleType": "R", "transDocNo": "", "transDocDate": "",
         "items": [{"description": "Steel rod", "hsn": "7214", "qty": 10, "unit": "kg", "taxable": 1000, "gst_rate": 18},
                   {"description": "Bolt", "hsn": "7318", "qty": 5, "unit": "nos", "taxable": 500, "gst_rate": 18},
                   {"description": "Misc", "hsn": "7326", "qty": 1, "unit": "weird", "taxable": 100, "gst_rate": 18}],
         "totals": {"taxable": 1600, "cgst": 0, "sgst": 0, "igst": 288, "total": 1888}}
    f.update(kw)
    return f


@pytest.fixture(scope="module")
def ewb():
    return _signup("wholesale", "27-Maharashtra", "27AAPFU0939F1ZV")


def _b(s, **kw):
    r = s.post(f"{API}/eway-bills/build", json={"form": _form(**kw)})
    assert r.status_code == 200, r.text
    return r.json()


class TestEwbMasters:
    def test_masters(self, ewb):
        m = ewb.get(f"{API}/eway-bills/masters").json()
        assert set(m["doc"]) == {"INV", "BIL", "BOE", "CHL", "CNT", "OTH"}
        assert set(map(str, m["mode"])) == {"1", "2", "3", "4"} and set(m["vehicle"]) == {"R", "O"}
        assert "O" in m["sub_for"] and "I" in m["sub_for"] and 3 in m["sub_for"]["O"] and 2 in m["sub_for"]["I"]
        assert m["units"]["KGS"] and m["units"]["NOS"] and m["units"]["OTH"]


class TestEwbBuild:
    def test_valid_inter_state(self, ewb):
        d = _b(ewb)
        assert d["errors"] == [], d["errors"]
        assert d["json"]["version"]
        b = d["json"]["billLists"][0]
        assert b["transMode"] == 1 and b["transDistance"] == 850 and b["fromPincode"] == 411001 and b["toPincode"] == 560001
        assert b["fromStateCode"] == 27 and b["toStateCode"] == 29 and b["actualToStateCode"] == 29
        assert [i["qtyUnit"] for i in b["itemList"]] == ["KGS", "NOS", "OTH"]
        assert b["itemList"][0]["hsnCode"] == 7214 and b["itemList"][0]["igstRate"] == 18 and b["itemList"][0]["cgstRate"] == 0
        assert b["mainHsnCode"] == 7214

    def test_intra_state_cgst_sgst(self, ewb):
        d = _b(ewb, toGstin="", toState="27-Maharashtra", shipState="27-Maharashtra", toPincode="400001", transDistance="150",
               totals={"taxable": 1600, "cgst": 144, "sgst": 144, "igst": 0, "total": 1888})
        assert d["errors"] == [], d["errors"]
        b = d["json"]["billLists"][0]
        assert b["toGstin"] == "URP"
        assert b["itemList"][0]["cgstRate"] == 9 and b["itemList"][0]["sgstRate"] == 9 and b["itemList"][0]["igstRate"] == 0

    def test_same_state_with_igst_mismatch(self, ewb):
        d = _b(ewb, toState="27-Maharashtra", shipState="27-Maharashtra", toGstin="27AAACR5055K1ZQ")
        assert any("same state" in e for e in d["errors"]), d["errors"]

    @pytest.mark.parametrize("kw,needle", [
        ({"docDate": (date.today() + timedelta(days=3)).isoformat()}, "future"),
        ({"transMode": "2"}, "transport document number and date"),
        ({"transMode": "3"}, "transport document number and date"),
        ({"vehicleNo": "XYZ1"}, "Vehicle number"),
        ({"transDistance": "4500"}, "4000"),
        ({"subSupplyType": 3}, "Other Countr"),
        ({"subSupplyType": 2}, "not allowed"),
        ({"subSupplyType": 8}, "Others"),
    ])
    def test_validation_messages(self, ewb, kw, needle):
        d = _b(ewb, **kw)
        print(kw, d["errors"])
        assert any(needle.lower() in e.lower() for e in d["errors"]), d["errors"]

    def test_hsn_short(self, ewb):
        f = _form()
        f["items"][0]["hsn"] = "72"
        d = ewb.post(f"{API}/eway-bills/build", json={"form": f}).json()
        assert any("Item 1" in e and "HSN" in e for e in d["errors"]), d["errors"]

    def test_export_ok_with_99(self, ewb):
        d = _b(ewb, subSupplyType=3, toGstin="", toState="99-Other Countries", shipState="27-Maharashtra", toPincode="999999")
        print(d["errors"])
        assert not any("Other Countr" in e for e in d["errors"]), d["errors"]

    def test_inward_swaps_parties(self, ewb):
        d = _b(ewb, supplyType="I", toGstin="24ABCDE1234F1Z5", toState="24-Gujarat", shipState="24-Gujarat")
        b = d["json"]["billLists"][0]
        assert b["supplyType"] == "I" and b["toGstin"] == "27AAPFU0939F1ZV" and b["fromGstin"] == "24ABCDE1234F1Z5" and b["fromStateCode"] == 24

    def test_missing_company_gstin(self):
        s = _signup("retail", "27-Maharashtra", "")
        st = s.get(f"{API}/settings").json()
        if st.get("gstin"):
            pytest.skip("signup kept a gstin")
        d = s.post(f"{API}/eway-bills/build", json={"form": _form()}).json()
        gst_msgs = [e for e in d["errors"] if "GSTIN" in e]
        print(d["errors"])
        assert "Add a valid company GSTIN in Settings" in d["errors"]
        assert gst_msgs == ["Add a valid company GSTIN in Settings"], gst_msgs


class TestEwbRound49Followups:
    def test_distance_zero_allowed(self, ewb):
        d = _b(ewb, transDistance="0")
        assert not any("distance" in m.lower() for m in d["errors"]), d["errors"]

    def test_single_pincode_message(self, ewb):
        d = _b(ewb, toPincode="12")
        pin = [m for m in d["errors"] if "pincode" in m.lower()]
        assert pin == ["To pincode must be 6 digits"], pin


class TestEwbSave:
    def test_save_invalid_rejected(self, ewb):
        bad = _b(ewb, transDistance="5000")["json"]
        r = ewb.post(f"{API}/eway-bills", json={"source": "manual", "data": bad["billLists"][0], "ewb_json": bad})
        assert r.status_code == 400 and "not valid" in r.json()["detail"]

    def test_save_valid_and_list_and_number(self, ewb):
        j = _b(ewb)["json"]
        r = ewb.post(f"{API}/eway-bills", json={"source": "manual", "data": j["billLists"][0], "ewb_json": j})
        assert r.status_code == 200, r.text
        eid = r.json()["id"]
        rows = ewb.get(f"{API}/eway-bills").json()
        assert any(x["id"] == eid and x["doc_no"] == "TEST/49/1" for x in rows)
        assert ewb.put(f"{API}/eway-bills/{eid}/number", json={"ewb_no": "12345"}).status_code == 400
        assert ewb.put(f"{API}/eway-bills/{eid}/number", json={"ewb_no": "123456789012"}).status_code == 200
        assert ewb.delete(f"{API}/eway-bills/{eid}").status_code == 200
        assert not any(x["id"] == eid for x in ewb.get(f"{API}/eway-bills").json())
