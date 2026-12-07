"""UI seed for Round 29: one business with books + an uploaded GSTR-2B, and a CA client with a pending 2B ITC hold. Prints JSON; writes /tmp/r29/gstr2b.json."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
os.environ.setdefault("REACT_APP_BACKEND_URL", "")
import test_round29_gst_recon as t  # noqa: E402

os.makedirs("/tmp/r29", exist_ok=True)
s = t._signup("ui")
m, d, pur, vs = t._setup(s, t.API)
open("/tmp/r29/gstr2b.json", "wb").write(t._json(m))
run = s.post(f"{t.API}/gst-recon/own/upload", data={"kind": "2B", "from_month": m, "to_month": m}, files={"file": ("gstr2b.json", t._json(m))}).json()
c = s.post(f"{t.API}/ca/clients", json={"business_name": f"TEST_29 Client {t.U}", "state": "Maharashtra", "business_type": "proprietorship"}).json()
t.CREATED["bids"].append(c["id"])
cs = t.requests.Session()
cs.headers.update({"Authorization": f"Bearer {s.post(f'{t.API}/ca/switch', json={'business_id': c['id']}).json()['token']}"})
_, _, _, cvs = t._setup(cs, t.API)
crun = s.post(f"{t.API}/gst-recon/{c['id']}/upload", data={"kind": "2B", "from_month": m, "to_month": m}, files={"file": ("gstr2b.json", t._json(m))}).json()
key = next(r["key"] for r in crun["rows"] if r["books"] and r["books"]["voucher_id"] == cvs["c1"]["id"])
s.post(f"{t.API}/gst-recon/{c['id']}/runs/{crun['id']}/propose", json={"key": key, "action": "hold"})
print(json.dumps({"email": t.CREATED["emails"][0], "password": "Test@1234", "month": m, "own_bid": t.CREATED["bids"][0], "client_bid": c["id"], "run": run["id"],
                  "bids": t.CREATED["bids"]}))
