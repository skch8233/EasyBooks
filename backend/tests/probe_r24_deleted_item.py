# Probe: raw material deleted while used in a BOM -> issue / jobwork behaviour. run: python tests/probe_r24_deleted_item.py
from test_round24b_mfg_extra import _signup, _cleanup, API, TODAY

s, bid = _signup("manufacturing")
try:
    mk = lambda **k: s.post(f"{API}/stock-items", json=k).json()
    rm = mk(name="RM", unit="Kg", item_type="raw")
    fg = mk(name="FG", unit="Nos", item_type="finished")
    bom = s.post(f"{API}/mfg/boms", json={"product_id": fg["id"], "output_qty": 1, "components": [{"item_id": rm["id"], "qty": 1}]}).json()
    print("delete RM used in BOM:", s.delete(f"{API}/stock-items/{rm['id']}").status_code)
    print("list boms:", s.get(f"{API}/mfg/boms").status_code)
    o = s.post(f"{API}/mfg/orders", json={"bom_id": bom["id"], "qty": 1, "start_date": TODAY, "due_date": TODAY})
    print("order:", o.status_code)
    if o.status_code == 200:
        r = s.post(f"{API}/mfg/orders/{o.json()['id']}/issue", json={"date": TODAY, "lines": [{"item_id": rm["id"], "qty": 1}]})
        print("issue deleted item:", r.status_code, r.text[:120])
    print("delete FG product with BOM:", s.delete(f"{API}/stock-items/{fg['id']}").status_code)
    print("dashboard:", s.get(f"{API}/mfg/dashboard", params={"from_date": "2026-04-01", "to_date": "2027-03-31"}).status_code)
finally:
    _cleanup(bid)
