# Probe: parallel issue with distinct req_ids can overdraw stock (race) - run manually: python tests/probe_r24_mfg_race.py
import uuid
import concurrent.futures as cf
from test_round24b_mfg_extra import _signup, _cleanup, API, TODAY

s, bid = _signup("manufacturing")
try:
    mk = lambda **k: s.post(f"{API}/stock-items", json=k).json()
    rm = mk(name="RM", unit="Kg", item_type="raw", opening_qty=10, opening_rate=100)
    fg = mk(name="FG", unit="Nos", item_type="finished")
    bom = s.post(f"{API}/mfg/boms", json={"product_id": fg["id"], "output_qty": 1, "components": [{"item_id": rm["id"], "qty": 1}]}).json()
    oid = s.post(f"{API}/mfg/orders", json={"bom_id": bom["id"], "qty": 20, "start_date": TODAY, "due_date": TODAY}).json()["id"]
    with cf.ThreadPoolExecutor(4) as ex:
        codes = list(ex.map(lambda _: s.post(f"{API}/mfg/orders/{oid}/issue", json={"date": TODAY, "lines": [{"item_id": rm["id"], "qty": 8}], "req_id": uuid.uuid4().hex}).status_code, range(4)))
    oh = {i["name"]: i["on_hand"] for i in s.get(f"{API}/stock-items").json()["items"]}["RM"]
    print("issue codes", codes, "RM on hand", oh)
    # parallel produce without req_id
    with cf.ThreadPoolExecutor(4) as ex:
        codes = list(ex.map(lambda _: s.post(f"{API}/mfg/orders/{oid}/produce", json={"date": TODAY, "good_qty": 8}).status_code, range(4)))
    o = s.get(f"{API}/mfg/orders/{oid}").json()
    print("produce codes", codes, "good", o["good_qty"], "mats", [(m["issued"], m["consumed"], m["in_wip"]) for m in o["materials"]])
finally:
    _cleanup(bid)
