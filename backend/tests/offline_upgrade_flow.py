"""Offline upgrade regression (v1.0.29 -> v1.0.30 -> current) against servers started with /tmp/runver.sh.
Usage: python offline_upgrade_flow.py seed|check <port>   (state in /tmp/t1_upg_state.json)"""
import json
import sys

import requests

mode, port = sys.argv[1], sys.argv[2]
API = f"http://127.0.0.1:{port}/api"
STATE = "/tmp/t1_upg_state.json"
FAIL = []


def ok(cond, msg):
    print(("PASS " if cond else "FAIL ") + msg)
    if not cond:
        FAIL.append(msg)


def session():
    r = requests.post(f"{API}/offline/session", json={})
    assert r.status_code == 200, r.text
    s = requests.Session()
    s.headers.update({"Authorization": f"Bearer {r.json()['token']}"})
    return s, r.json()["user"]


if mode == "seed":
    s, u = session()
    st = {"bid": u["business_id"], "uid": u["id"]}
    r = s.put(f"{API}/settings", json={"company_name": "TEST_UPG Traders", "address": "12 MG Road, Pune", "state": "27-Maharashtra",
                                        "gstin": "27AAPFU0939F1ZV", "phone": "9000000000", "email": "test_upg@example.com"})
    ok(r.status_code == 200, f"settings saved {r.status_code} {r.text[:150]}")
    cust = s.post(f"{API}/ledgers", json={"name": "TEST_UPG Customer", "group": "sundry_debtors", "opening_balance": 5000,
                                          "gstin": "29AAGCB7383J1Z4", "state": "29-Karnataka", "address": "Bangalore"}).json()
    ok("id" in cust, f"customer ledger {str(cust)[:120]}")
    leds = s.get(f"{API}/ledgers").json()
    sales = next(l for l in leds if l["name"].lower().startswith("sales"))
    cash = next(l for l in leds if l["name"].lower() == "cash" or l["name"].lower().startswith("cash"))
    item = s.post(f"{API}/stock-items", json={"name": "TEST_UPG Widget", "hsn": "84713010", "unit": "Nos", "gst_rate": 18,
                                              "sale_rate": 1000, "opening_qty": 50, "opening_rate": 600}).json()
    ok("id" in item, f"stock item {str(item)[:120]}")
    fy = s.get(f"{API}/financial-years").json()
    d = fy[0]["start_date"] if isinstance(fy, list) and fy else "2026-04-01"
    j = s.post(f"{API}/vouchers", json={"voucher_type": "journal", "date": d, "narration": "TEST_UPG journal", "entries": [
        {"ledger_id": cust["id"], "debit": 1180, "credit": 0}, {"ledger_id": sales["id"], "debit": 0, "credit": 1180}]})
    ok(j.status_code == 200, f"journal {j.status_code} {j.text[:150]}")
    sv = s.post(f"{API}/vouchers", json={"voucher_type": "sales", "date": d, "narration": "TEST_UPG sale", "party_ledger_id": cust["id"],
                                         "account_ledger_id": sales["id"], "gst_type": "inter",
                                         "items": [{"item_id": item.get("id"), "description": "TEST_UPG Widget", "hsn": "84713010",
                                                    "unit": "Nos", "qty": 2, "rate": 1000, "gst_rate": 18}]})
    ok(sv.status_code == 200, f"sales voucher {sv.status_code} {sv.text[:200]}")
    rc = s.post(f"{API}/vouchers", json={"voucher_type": "receipt", "date": d, "narration": "TEST_UPG receipt", "entries": [
        {"ledger_id": cash["id"], "debit": 500, "credit": 0}, {"ledger_id": cust["id"], "debit": 0, "credit": 500}]})
    ok(rc.status_code == 200, f"receipt {rc.status_code} {rc.text[:150]}")
    tb = s.get(f"{API}/reports/trial-balance").json()
    st.update({"cust": cust["id"], "item": item.get("id"), "date": d, "vouchers": [x.json().get("id") for x in (j, sv, rc)],
               "sales_total": sv.json().get("total") or sv.json().get("amount"), "tb": tb,
               "licence": requests.get(f"{API}/offline/status").json()})
    json.dump(st, open(STATE, "w"))
    print("seeded", st["bid"], "licence", st["licence"])
else:
    st = json.load(open(STATE))
    s, u = session()
    ok(u["business_id"] == st["bid"], "same business after upgrade")
    sett = s.get(f"{API}/settings").json()
    ok(sett.get("company_name") == "TEST_UPG Traders" and sett.get("gstin") == "27AAPFU0939F1ZV", f"settings kept {sett.get('company_name')}")
    vs = s.get(f"{API}/vouchers").json()
    vs = vs.get("items", vs) if isinstance(vs, dict) else vs
    ids = {x["id"] for x in vs}
    ok(all(v in ids for v in st["vouchers"]), f"all 3 old vouchers present ({len(vs)} listed)")
    for vid in st["vouchers"]:
        r = s.get(f"{API}/vouchers/{vid}")
        ok(r.status_code == 200, f"GET voucher {vid[:8]} {r.status_code}")
    sale = s.get(f"{API}/vouchers/{st['vouchers'][1]}").json()
    ok(len(sale.get("items") or []) == 1 and sale["items"][0].get("hsn") == "84713010", "sales voucher items intact")
    led = next((l for l in s.get(f"{API}/ledgers").json() if l["id"] == st["cust"]), None)
    ok(led is not None and led["opening_balance"] == 5000, "customer ledger + opening balance intact")
    si = s.get(f"{API}/stock-items").json()
    ok(any(i["id"] == st["item"] for i in si.get("items", [])), "stock item intact")
    tb = s.get(f"{API}/reports/trial-balance")
    ok(tb.status_code == 200, f"trial balance {tb.status_code}")
    tbj = tb.json()
    ok(tbj.get("total_debit") == st["tb"]["total_debit"] and tbj.get("total_credit") == st["tb"]["total_credit"] and tbj.get("balanced"),
       f"trial balance totals unchanged: Dr {tbj.get('total_debit')} Cr {tbj.get('total_credit')} balanced={tbj.get('balanced')}")
    db_ = s.get(f"{API}/vouchers", params={"from_date": st["date"], "to_date": st["date"]})
    ok(db_.status_code == 200 and len(db_.json()) >= 3, f"day book {db_.status_code} count={len(db_.json()) if db_.status_code == 200 else '-'}")
    for p in ("/reports/profit-loss", "/reports/balance-sheet", f"/reports/dashboard?from_date={st['date']}&to_date=2027-03-31", f"/reports/ledger-statement?ledger_id={st['cust']}"):
        r = s.get(f"{API}{p}")
        ok(r.status_code == 200, f"{p} {r.status_code}")
    lic = requests.get(f"{API}/offline/status").json()
    print("licence before:", st["licence"], "\nlicence after :", lic)
    ok(all(lic.get(k) == st["licence"].get(k) for k in ("status", "ends_at", "machine_id", "trial_ends", "days_left") if k in st["licence"]),
       "licence/trial state unchanged")
    h = requests.get(f"{API}/health").json()
    print("health:", h)
    if mode == "check_new":
        ok(h == {"status": "ok"}, "new: health ok and no disabled_features")
        m = s.get(f"{API}/eway-bills/masters")
        ok(m.status_code == 200 and "units" in m.json(), f"new: eway masters {m.status_code}")
        form = {"supplyType": "O", "subSupplyType": 1, "docType": "INV", "docNo": "INV-1", "docDate": st["date"], "toGstin": "29AAGCB7383J1Z4",
                "toName": "TEST_UPG Customer", "toAddr": "Bangalore", "toPlace": "Bangalore", "toPincode": "560001", "toState": "29",
                "fromPlace": "Pune", "fromPincode": "411001", "transMode": 1, "transDistance": "840", "vehicleNo": "MH12AB1234",
                "items": [{"description": "TEST_UPG Widget", "hsn": "84713010", "qty": 2, "unit": "Nos", "taxable": 2000, "gst_rate": 18}],
                "totals": {"taxable": 2000, "igst": 360, "total": 2360}}
        b = s.post(f"{API}/eway-bills/build", json={"form": form})
        ok(b.status_code == 200 and "billLists" in b.json().get("json", {}), f"new: eway build {b.status_code} errors={b.json().get('errors') if b.status_code == 200 else b.text[:150]}")
        for p in ("/voice/status", "/platform/play-store", "/payments/manual/mine", "/public/payment-details"):
            r = s.get(f"{API}{p}")
            ok(r.status_code == 404, f"new: online-only GET {p} -> {r.status_code}")
        r = s.post(f"{API}/payments/manual", json={})
        print(f"INFO POST /payments/manual offline -> {r.status_code}")
    print("RESULT:", "ALL PASSED" if not FAIL else f"{len(FAIL)} FAILED: {FAIL}")
