# Probe: product (FG) deleted after order issued -> produce leaves partial writes? run: python tests/probe_r24_deleted_fg.py
from test_round24b_mfg_extra import _signup, _cleanup, API, TODAY, DB

s, bid = _signup("manufacturing")
try:
    mk = lambda **k: s.post(f"{API}/stock-items", json=k).json()
    rm = mk(name="RM", unit="Kg", item_type="raw", opening_qty=10, opening_rate=100)
    fg = mk(name="FG", unit="Nos", item_type="finished")
    bom = s.post(f"{API}/mfg/boms", json={"product_id": fg["id"], "output_qty": 1, "components": [{"item_id": rm["id"], "qty": 1}]}).json()
    oid = s.post(f"{API}/mfg/orders", json={"bom_id": bom["id"], "qty": 2, "start_date": TODAY, "due_date": TODAY}).json()["id"]
    print("issue:", s.post(f"{API}/mfg/orders/{oid}/issue", json={"date": TODAY, "lines": [{"item_id": rm["id"], "qty": 2}]}).status_code)
    print("delete FG:", s.delete(f"{API}/stock-items/{fg['id']}").status_code)
    r = s.post(f"{API}/mfg/orders/{oid}/produce", json={"date": TODAY, "good_qty": 1, "labour": 100})
    print("produce:", r.status_code, r.text[:100])
    print("vouchers posted:", DB.vouchers.count_documents({"business_id": bid}), "mfg_costs:", DB.mfg_costs.count_documents({"business_id": bid}), "entries:", DB.mfg_entries.count_documents({"business_id": bid}))
finally:
    _cleanup(bid)
