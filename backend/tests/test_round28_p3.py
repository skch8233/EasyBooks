"""Round 28 Phase 3 (free engine): own-books document reading with real sample bills, Quick Answers vs reports, Phase 2 control fixes."""
import io
import os
import time
import uuid
from datetime import date

import pytest
import requests
from pymongo import MongoClient

_env = dict(l.strip().split("=", 1) for l in open("/app/backend/.env") if "=" in l)
DB = MongoClient(_env["MONGO_URL"].strip('"'))[_env["DB_NAME"].strip('"')]

API = os.environ["REACT_APP_BACKEND_URL"].rstrip("/") + "/api"
U = uuid.uuid4().hex[:6]
B = f"{API}/ca/clients/own/ai"


def _signup(tag):
    em = f"t28p3{tag}{U}@test.in"
    r = requests.post(f"{API}/auth/signup", json={"business_name": f"TEST_28P3 {tag}", "name": "Owner", "email": em, "password": "Test@1234",
                                                  "state": "27-Maharashtra", "industry_type": "services"}).json()
    s = requests.Session()
    s.headers.update({"Authorization": f"Bearer {r['token']}"})
    return s, em


def _bill_lines(no, party, gstin, taxable, rate=18, inter=False, d="05-12-2026"):
    tax = round(taxable * rate / 100, 2)
    lines = ["TAX INVOICE", party, f"GSTIN: {gstin}", f"Invoice No: {no}", f"Date: {d}", "Description: Office supplies   HSN: 4802",
             f"Taxable Value: {taxable:,.2f}"]
    lines += [f"IGST @{rate}%: {tax:,.2f}"] if inter else [f"CGST @{rate / 2:g}%: {tax / 2:,.2f}", f"SGST @{rate / 2:g}%: {tax / 2:,.2f}"]
    return lines + [f"Grand Total: {taxable + tax:,.2f}"]


def _pdf(pages):
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    for lines in pages:
        for i, l in enumerate(lines):
            c.drawString(60, 780 - i * 22, l)
        c.showPage()
    c.save()
    return buf.getvalue()


def _png(lines, scribble=False):
    from PIL import Image, ImageDraw, ImageFont
    img = Image.new("RGB", (1400, 1000), "white")
    d = ImageDraw.Draw(img)
    try:
        f = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 34)
    except OSError:
        f = ImageFont.load_default()
    if scribble:
        import random
        random.seed(3)
        for _ in range(60):
            x, y = random.randint(50, 1300), random.randint(50, 900)
            d.line([(x, y), (x + random.randint(-120, 120), y + random.randint(-40, 40))], fill="black", width=4)
    else:
        for i, l in enumerate(lines):
            d.text((60, 60 + i * 60), l, fill="black", font=f)
    b = io.BytesIO()
    img.save(b, "PNG")
    return b.getvalue()


def _upload(s, name, data, mime):
    r = s.post(f"{B}/docs", files={"files": (name, data, mime)})
    assert r.status_code == 200, r.text
    did = r.json()["docs"][0]["id"]
    for _ in range(60):
        d = [x for x in s.get(f"{B}/docs").json() if x["id"] == did][0]
        if d["status"] not in ("processing", "queued"):
            break
        time.sleep(2)
    es = s.get(f"{B}/entries").json()
    es = es.get("entries", es) if isinstance(es, dict) else es
    src = {x["id"]: x.get("source", {}) for x in DB.ai_entries.find({"doc_id": did}, {"_id": 0, "id": 1, "source": 1})}
    return d, [{**e, "source": src.get(e["id"], {})} for e in es if e["doc_id"] == did]


@pytest.fixture(scope="module")
def S():
    return _signup("a")[0]


def test_no_signup_credits_and_free(S):
    assert S.get(f"{API}/ai/wallet").json()["balance"] == 0
    r = S.post(f"{B}/docs", files={"files": ("x.pdf", _pdf([_bill_lines("A-1", "Alpha Traders", "29AAACA1111A1Z5", 1000)]), "application/pdf")})
    assert r.status_code == 200 and r.json()["credits_used"] == 0


def test_printed_pdf(S):
    d, es = _upload(S, "bill.pdf", _pdf([_bill_lines("SS/118", "Sharma Stationers", "27AAACS1234F1Z5", 5000)]), "application/pdf")
    assert d["status"] == "done", d
    p = es[0]["plan"]
    assert p["voucher_type"] in ("purchase", "expense") and abs(p["amount"] - 5900) < 0.01, p
    assert es[0]["source"]["party_gstin"] == "27AAACS1234F1Z5" and es[0]["source"]["invoice_no"] == "SS/118"
    assert es[0]["gst"]["supply"] == "intra" or es[0]["gst"] is None


def test_multi_bill_pdf(S):
    pages = [_bill_lines("MB-1", "Metro Paper Co", "24AAACM2222B1Z3", 2000, inter=True), _bill_lines("MB-2", "Kumar Electricals", "27AAACK3333C1Z1", 3000),
             ["Terms and conditions", "Goods once sold will not be taken back", "Continued from previous page"]]
    d, es = _upload(S, "multi.pdf", _pdf(pages), "application/pdf")
    tot = sorted(round(e["plan"]["amount"], 2) for e in es)
    assert tot == [2360.0, 3540.0], [e["plan"] for e in es]
    inter = [e for e in es if e["source"]["invoice_no"] == "MB-1"][0]
    assert inter["source"]["igst"] == 360 and (inter.get("gst") or {}).get("supply") in ("inter", None)


def test_csv_and_xlsx(S):
    csv = "Date,Invoice No,Party,GSTIN,Taxable,CGST,SGST,IGST,Total\n01-12-2026,C-1,Ravi Supplies,27AAACR4444D1Z9,1000,90,90,0,1180\n02-12-2026,C-2,Ravi Supplies,27AAACR4444D1Z9,500,45,45,0,590\n"
    d, es = _upload(S, "bills.csv", csv.encode(), "text/csv")
    assert sorted(e["plan"]["amount"] for e in es) == [590, 1180]
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    ws.append(["Bill Date", "Bill No", "Supplier", "Taxable Value", "IGST", "Invoice Value"])
    ws.append(["03-12-2026", "X-9", "Delta Corp", 2000, 360, 2360])
    b = io.BytesIO()
    wb.save(b)
    d, es = _upload(S, "bills.xlsx", b.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    assert [e["plan"]["amount"] for e in es] == [2360]


def test_photo_ocr_and_handwritten_review(S):
    d, es = _upload(S, "photo.png", _png(_bill_lines("PH-7", "Photo Mart", "27AAACP5555E1Z7", 1000)), "image/png")
    assert es and abs(es[0]["plan"]["amount"] - 1180) < 1, [e["source"] for e in es]
    d, es = _upload(S, "hand.png", _png([], scribble=True), "image/png")
    assert es and es[0]["status"] == "review", es
    assert es[0]["source"].get("needs_manual") and "manually" in es[0]["source"].get("question", "")


def test_rule_instructions(S):
    pv = S.post(f"{B}/instruct/preview", json={"text": "Sharma = Printing & Stationery (expense)\nblah"}).json()
    assert len(pv["rules"]) == 1 and pv["not_understood"] == ["blah"]
    r = S.post(f"{B}/instruct", json={"text": "Sharma = Printing & Stationery (expense)", "remember": True})
    assert r.status_code == 200, r.text
    assert r.json()["credits"] == 0 and "matched" in r.json()["explanation"]


def test_quick_answers_match_reports(S):
    keys = [q["key"] for q in S.get(f"{API}/quick-answers").json()]
    assert {"monthly_profit", "overdue_customers", "gst_liability", "stock_value", "loss_making", "project_profit", "monthly_report"} <= set(keys)
    for k in keys:
        r = S.post(f"{API}/quick-answers/{k}", json={})
        assert r.status_code == 200 and r.json()["answer"], (k, r.text)
    sv = S.post(f"{API}/quick-answers/stock_value", json={}).json()["data"]
    assert sv["total_value"] == S.get(f"{API}/stock-items").json()["total_value"]
    m = date.today().strftime("%Y-%m")
    g = S.post(f"{API}/quick-answers/gst_liability", json={"month": m}).json()["data"]["gstr3b"]
    assert g["total_cash_payable"] == S.get(f"{API}/reports/gstr3b", params={"month": m}).json()["total_cash_payable"]


def test_phase2_controls():
    s, _ = _signup("c")
    L = {l["system_key"] or l["name"]: l for l in s.get(f"{API}/ledgers").json()}
    fy = [f for f in s.get(f"{API}/financial-years").json() if f.get("is_active")][0]
    d = fy["start_date"][:8] + "10"
    exp = s.post(f"{API}/ledgers", json={"name": f"Rent {U}", "group": "indirect_expense"}).json()
    v = s.post(f"{API}/vouchers", json={"voucher_type": "payment", "date": d, "entries": [{"ledger_id": exp["id"], "debit": 500}, {"ledger_id": L["cash"]["id"], "credit": 500}]}).json()
    rv = s.post(f"{API}/vouchers/{v['id']}/reverse", json={"date": d, "reason": "wrong"}).json()
    assert s.post(f"{API}/vouchers/{rv['id']}/reverse", json={"date": d, "reason": "again"}).status_code == 400
    em = f"t28p3acc{U}@test.in"
    s.post(f"{API}/users", json={"name": "Acc", "email": em, "password": "Test@1234", "role": "accountant"})
    acc = requests.Session()
    acc.headers.update({"Authorization": f"Bearer {requests.post(f'{API}/auth/login', json={'email': em, 'password': 'Test@1234'}).json()['token']}"})
    s.put(f"{API}/approval-settings", json={"enabled": True, "types": ["payment"], "min_amount": 100000})
    v2 = s.post(f"{API}/vouchers", json={"voucher_type": "payment", "date": d, "entries": [{"ledger_id": exp["id"], "debit": 50}, {"ledger_id": L["cash"]["id"], "credit": 50}]}).json()
    pr = acc.post(f"{API}/vouchers/{v2['id']}/reverse", json={"date": d, "reason": "dup"}).json()
    assert pr["pending_approval"], pr
    assert acc.post(f"{API}/vouchers/{v2['id']}/reverse", json={"date": d, "reason": "dup"}).status_code == 400
    ok = s.post(f"{API}/approvals/{pr['draft']['id']}/approve")
    assert ok.status_code == 200 and ok.json()["reverses"] == v2["id"], ok.text
    s.put(f"{API}/approval-settings", json={"enabled": False})
    cap = s.post(f"{API}/ledgers", json={"name": f"Cap {U}", "group": "capital"}).json()
    s.post(f"{API}/vouchers", json={"voucher_type": "receipt", "date": d, "entries": [{"ledger_id": L["cash"]["id"], "debit": 900}, {"ledger_id": L["sales"]["id"], "credit": 900}]})
    s.put(f"{API}/financial-years/{fy['id']}", json={"locked": True})
    assert s.post(f"{API}/year-end/{fy['id']}/close", json={"transfer_ledger_id": cap["id"]}).status_code == 200
    s.post(f"{API}/year-end/{fy['id']}/reopen", json={"reason": "audit"})
    f2 = [f for f in s.get(f"{API}/financial-years").json() if f["id"] == fy["id"]][0]
    assert f2["locked"] is True and not f2.get("closed")
    s.put(f"{API}/financial-years/{fy['id']}", json={"locked": False})
    s.post(f"{API}/year-end/{fy['id']}/close", json={"transfer_ledger_id": cap["id"]})
    nos = [x["voucher_no"] for x in DB.vouchers.find({"fy_id": fy["id"], "closing": True}, {"voucher_no": 1})]
    assert len(set(nos)) == len(nos) == 2, nos
