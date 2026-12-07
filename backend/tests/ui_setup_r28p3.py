"""UI setup for Round 28 P3: reuses r28p2 setup, adds a reversing journal, enables approvals, writes sample bill files to /tmp/r28p3/. Prints JSON."""
import csv
import io
import json
import os
import random
import subprocess
import sys

import requests

API = os.environ["REACT_APP_BACKEND_URL"].rstrip("/") + "/api"
out = subprocess.check_output([sys.executable, os.path.join(os.path.dirname(__file__), "ui_setup_r28p2.py")], env=os.environ).decode().strip().splitlines()[-1]
D = json.loads(out)
H = {"X-Test-Run": os.environ.get("PYTEST_RUN_TAG", "ui-r28p3")}
s = requests.Session()
s.headers.update(H)
tok = s.post(f"{API}/auth/login", json={"email": D["admin"], "password": "Test@1234"}).json()["token"]
s.headers["Authorization"] = f"Bearer {tok}"
# reversing journal of bills[0]
vs = s.get(f"{API}/vouchers").json()
vs = vs.get("items", vs) if isinstance(vs, dict) else vs
v0 = [v for v in vs if v["voucher_no"] == D["bills"][0]][0]
rv = s.post(f"{API}/vouchers/{v0['id']}/reverse", json={"date": v0["date"], "reason": "wrong"}).json()
D["rev_no"], D["rev_id"], D["orig_no"] = rv.get("voucher_no"), rv.get("id"), v0["voucher_no"]
s.put(f"{API}/approval-settings", json={"enabled": True})
# files
os.makedirs("/tmp/r28p3", exist_ok=True)
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
c = canvas.Canvas("/tmp/r28p3/bill.pdf", pagesize=A4)
for i, l in enumerate(["TAX INVOICE", "Shree Stationers", "GSTIN: 27AAACS1234F1Z5", "Invoice No: SS/118", "Date: 05-12-2026",
                       "Taxable Value: 5,000.00", "CGST @9%: 450.00", "SGST @9%: 450.00", "Grand Total: 5,900.00"]):
    c.drawString(60, 780 - i * 22, l)
c.showPage(); c.save()
from PIL import Image, ImageDraw
img = Image.new("RGB", (1400, 1000), "white"); d = ImageDraw.Draw(img); random.seed(3)
for _ in range(60):
    x, y = random.randint(50, 1300), random.randint(50, 900)
    d.line([(x, y), (x + random.randint(-120, 120), y + random.randint(-40, 40))], fill="black", width=4)
img.save("/tmp/r28p3/scribble.png")
with open("/tmp/r28p3/bills.csv", "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["Date", "Invoice No", "Party", "GSTIN", "Taxable", "CGST", "SGST", "IGST", "Total"])
    w.writerow(["01-12-2026", "CSV/1", "Alpha Traders", "27AAACA1111A1Z1", "1000", "90", "90", "0", "1180"])
    w.writerow(["02-12-2026", "CSV/2", "Beta Supplies", "29AAACB2222B1Z2", "2000", "0", "0", "360", "2360"])
    w.writerow(["03-12-2026", "CSV/3", "Gamma Co", "27AAACG3333C1Z3", "500", "45", "45", "0", "590"])
print(json.dumps(D))
