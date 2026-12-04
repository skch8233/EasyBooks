# Verify accounting state of the Round 24 UI TEST business after the UI flow (read only)
import json, requests
API = open("/app/frontend/.env").read().split("REACT_APP_BACKEND_URL=")[1].split()[0].rstrip("/") + "/api"
d = json.load(open("/tmp/r24ui.json"))
s = requests.Session(); s.headers.update({"Authorization": f"Bearer {d['mfg_token']}"})
tb = s.get(f"{API}/reports/trial-balance", params={"to_date": "2027-03-31"}).json()
print("TB balanced", tb.get("balanced"))
st = {i["name"]: (i["on_hand"], i["avg_cost"], i["value"], i.get("item_type")) for i in s.get(f"{API}/stock-items").json()["items"]}
print("STOCK", st)
dash = s.get(f"{API}/mfg/dashboard", params={"from_date": "2026-04-01", "to_date": "2027-03-31"}).json()
print("DASH stock", dash["stock"], "period", dash["period"], "by_product", dash["by_product"], "counts", dash["counts"])
vs = s.get(f"{API}/vouchers").json()
vs = vs if isinstance(vs, list) else vs.get("vouchers", vs.get("items", []))
for v in vs:
    print("V", v.get("voucher_type"), v.get("voucher_no"), v.get("reference_no"), v.get("total_amount", v.get("amount")), [(e.get("ledger_name"), e["debit"], e["credit"]) for e in v.get("entries", [])])
fa = s.get(f"{API}/reports/final-accounts", params={"from_date": "2026-04-01", "to_date": "2027-03-31"})
t = fa.text
i = t.lower().find("closing")
print("FA status", fa.status_code, t[i-100:i+250] if i >= 0 else t[:300])
mv = s.get(f"{API}/stock-items/{d['paint']}/movements").json()
print("PAINT MOVES", [(r["voucher_type"], r["in_qty"], r["out_qty"], r["balance"]) for r in mv["rows"]])
