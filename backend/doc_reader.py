"""Free document reader (no AI / LLM): PDF text layer, local OCR (RapidOCR, same as the bank-statement module) and rule-based
extraction of GSTIN, invoice no., date, taxable value, CGST/SGST/IGST and total. Multi-bill PDFs are split page-wise.
Anything unclear (handwritten, blurred, missing total or date) goes to the review queue for manual entry - never auto-posted."""
import csv
import io
import re

from bank_parse import _ocr_lines, parse_amt, parse_date

GSTIN = re.compile(r"\b(\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z])\b")
INV = re.compile(r"(?:invoice|inv|bill|receipt|voucher)[ \t]*(?:(?:no|number|#|num)\.?[ \t]*[:\-]?|[:\-])[ \t]*([A-Z0-9][A-Z0-9/\-]{1,24})", re.I)
DATE = re.compile(r"(?:date|dated|dt)\.?[ \t]*[:\-]?[ \t]*(\d{1,2}[\-/. ](?:\d{1,2}|[A-Za-z]{3,9})[\-/. ]\d{2,4})", re.I)
ANYDATE = re.compile(r"\b(\d{1,2}[\-/.](?:\d{1,2}|[A-Za-z]{3})[\-/.]\d{2,4})\b")
AMT = r"(?:rs\.?|inr|₹)?\s*([\d,]+\.\d{1,2}|[\d,]{2,})"
TOTAL = re.compile(r"(?:grand\s*total|total\s*amount|invoice\s*total|net\s*amount|amount\s*payable|total\s*payable|bill\s*amount|total)\b[^\d\n]{0,25}" + AMT, re.I)
TAXABLE = re.compile(r"(?:taxable\s*(?:value|amount)?|sub\s*-?\s*total|assessable\s*value)\b[^\d\n]{0,20}" + AMT, re.I)
TAX = {k: re.compile(rf"\b{k}\b[^\d\n]{{0,12}}(?:@?\s*\d{{1,2}}(?:\.\d+)?\s*%)?[^\d\n]{{0,10}}" + AMT, re.I) for k in ("cgst", "sgst", "utgst", "igst")}
RATE = re.compile(r"(\d{1,2}(?:\.\d+)?)\s*%")
HSN = re.compile(r"\b(?:hsn|sac)(?:\s*/\s*sac)?\s*(?:code)?\s*[:\-]?\s*(\d{4,8})\b", re.I)
SKIP_NAME = re.compile(r"tax invoice|invoice|bill of supply|gstin|original|duplicate|receipt|cash memo|estimate|page \d|^\W*$", re.I)
CASH = re.compile(r"\b(cash|paid in cash|cash memo)\b", re.I)
REVIEW_Q = "Could not read this bill clearly (handwritten, blurred or missing amount/date). Please enter it manually."


def _amt(m):
    v = parse_amt(m.group(1)) if m else None
    return abs(v) if v else 0.0


def _last(rx, text):
    ms = list(rx.finditer(text))
    return max((_amt(m) for m in ms), default=0.0)


def _name_near(lines, gstin):
    for i, l in enumerate(lines):
        if gstin and gstin in l.replace(" ", ""):
            for j in range(i - 1, max(i - 4, -1), -1):
                c = re.sub(r"\s{2,}", " ", lines[j]).strip(" :-")
                if 3 <= len(c) <= 80 and not SKIP_NAME.search(c) and not re.search(r"\d{6}|phone|mobile|email|@", c, re.I):
                    return c
    for l in lines[:6]:
        c = l.strip(" :-")
        if 3 <= len(c) <= 80 and not SKIP_NAME.search(c) and not re.search(r"\d{5,}", c):
            return c
    return ""


def extract(text: str, owner: dict, ocr: bool = False) -> dict:
    """One bill from one page / file of text. Returns a transaction dict for ai_acct._propose."""
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    flat = "\n".join(lines)
    mine = (owner.get("gstin") or "").upper()
    gst = []
    for g in GSTIN.findall(flat.upper().replace(" ", "")):
        if g not in gst:
            gst.append(g)
    other = next((g for g in gst if g != mine), "")
    inv = INV.search(flat)
    dm = DATE.search(flat) or ANYDATE.search(flat)
    total, taxable = _last(TOTAL, flat), _last(TAXABLE, flat)
    tax = {k: _last(rx, flat) for k, rx in TAX.items()}
    cg, sg, ig = tax["cgst"], tax["sgst"] or tax["utgst"], tax["igst"]
    if total and not taxable and (cg or sg or ig):
        taxable = round(total - cg - sg - ig, 2)
    if taxable and not total:
        total = round(taxable + cg + sg + ig, 2)
    mismatch = bool(total and taxable and abs(taxable + cg + sg + ig - total) > max(2, total * 0.02))
    seller_is_me = bool(mine) and gst and gst[0] == mine
    typ = "sales" if seller_is_me else "purchase"
    party = _name_near(lines, other) if other or not seller_is_me else _name_near(lines[3:], "")
    date = parse_date(dm.group(1)) if dm else None
    conf = 0.35 + 0.2 * bool(total) + 0.15 * bool(date) + 0.15 * bool(inv) + 0.1 * bool(party) + 0.05 * bool(gst)
    if ocr:
        conf -= 0.1
    hsn = HSN.search(flat)
    t = {"type": typ, "date": date or "", "party": party[:80], "party_gstin": other, "invoice_no": inv.group(1)[:40] if inv else "", "taxable": taxable,
         "cgst": cg, "sgst": sg, "igst": ig, "total": total, "paid_by": "cash" if CASH.search(flat) else "credit",
         "narration": f"{'Sales to' if typ == 'sales' else 'Purchase from'} {party or 'party'}{' inv ' + inv.group(1) if inv else ''}"[:240],
         "confidence": round(min(conf, 0.95), 2), "seller_gstin": gst[0] if gst else "", "gst": {"hsn": hsn.group(1) if hsn else ""}, "read_by": "ocr" if ocr else "text"}
    if mismatch:
        t["question"] = f"Taxable {taxable:,.2f} + GST does not add up to the total {total:,.2f} - please check"
    rate = RATE.search(flat)
    if rate and taxable and not (cg or sg or ig) and float(rate.group(1)) in (5, 12, 18, 28):
        t["question"] = f"A GST rate of {rate.group(1)}% is printed but the tax amounts could not be read - check the GST"
    if not total or not date or conf < 0.6:
        t["question"] = REVIEW_Q
        t["confidence"] = min(t["confidence"], 0.4)
        t["needs_manual"] = True
    return t


def _is_new_bill(text: str) -> bool:
    return bool(INV.search(text) or re.search(r"tax invoice|bill of supply|cash memo", text, re.I))


def read_pdf(data: bytes, owner: dict) -> list:
    import numpy as np
    import pymupdf
    from PIL import Image
    pages = []
    with pymupdf.open(stream=data, filetype="pdf") as d:
        for pg in list(d)[:50]:
            txt, ocr = pg.get_text(), False
            if len(re.sub(r"\s", "", txt)) < 40:
                pix = pg.get_pixmap(dpi=200)
                img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
                txt, ocr = "\n".join(_ocr_lines([np.array(img)])), True
            pages.append((txt, ocr))
    bills = []
    for txt, ocr in pages:
        if bills and not _is_new_bill(txt):
            bills[-1] = (bills[-1][0] + "\n" + txt, bills[-1][1] or ocr)
        else:
            bills.append((txt, ocr))
    return [extract(t, owner, o) for t, o in bills]


def read_image(data: bytes, owner: dict) -> list:
    import numpy as np
    from PIL import Image, ImageOps
    img = ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert("RGB")
    if max(img.size) < 1400:
        img = img.resize((img.width * 2, img.height * 2))
    return [extract("\n".join(_ocr_lines([np.array(img)])), owner, True)]


COLS = {"date": ("date", "invoice date", "bill date", "inv date"), "invoice_no": ("invoice no", "invoice number", "bill no", "inv no", "voucher no", "invoice"),
        "party": ("party", "party name", "supplier", "vendor", "customer", "name", "ledger", "particulars"), "party_gstin": ("gstin", "gst no", "gstin/uin", "party gstin"),
        "taxable": ("taxable", "taxable value", "taxable amount", "basic", "amount before tax"), "cgst": ("cgst",), "sgst": ("sgst", "utgst"), "igst": ("igst",),
        "total": ("total", "invoice value", "invoice amount", "bill amount", "net amount", "grand total", "amount"), "type": ("type", "voucher type"),
        "narration": ("narration", "description", "remarks")}


def read_sheet(text: str, owner: dict) -> list:
    rows = list(csv.reader(io.StringIO(text)))
    hi, cmap = None, {}
    for i, r in enumerate(rows[:15]):
        norm = [re.sub(r"[^a-z/ ]", "", (c or "").lower()).strip() for c in r]
        m = {}
        for k, names in COLS.items():
            idx = next((j for j, c in enumerate(norm) if c in names), None)
            if idx is None:
                idx = next((j for j, c in enumerate(norm) if any(c.startswith(n) for n in names) and j not in m.values()), None)
            if idx is not None:
                m[k] = idx
        if "total" in m or "taxable" in m:
            hi, cmap = i, m
            break
    if hi is None:
        return [{"question": "Could not find the columns (Date, Invoice No, Party, Taxable, CGST, SGST, IGST, Total) in this sheet. Please enter manually.",
                 "confidence": 0.3, "needs_manual": True, "type": "purchase", "total": 0}]
    out = []
    for r in rows[hi + 1:]:
        g = lambda k: (r[cmap[k]] if k in cmap and cmap[k] < len(r) else "").strip()
        num = lambda k: abs(parse_amt(g(k)) or 0)
        if not any(c.strip() for c in r) or re.match(r"total", g("party") or g("invoice_no") or "", re.I):
            continue
        t = {"date": parse_date(g("date")) or "", "invoice_no": g("invoice_no")[:40], "party": g("party")[:80], "party_gstin": g("party_gstin").upper(),
             "taxable": num("taxable"), "cgst": num("cgst"), "sgst": num("sgst"), "igst": num("igst"), "total": num("total"), "narration": g("narration")[:240], "read_by": "sheet"}
        ty = g("type").lower()
        t["type"] = "sales" if ty.startswith("sale") else "expense" if ty.startswith("exp") else "purchase"
        if not t["total"] and not t["taxable"]:
            continue
        t["confidence"] = 0.9 if t["date"] and (t["total"] or t["taxable"]) else 0.4
        if t["confidence"] < 0.6:
            t["question"], t["needs_manual"] = REVIEW_Q, True
        out.append(t)
    return out[:500]


def read(data: bytes, kind: str, text: str, owner: dict) -> dict:
    txns = read_sheet(text, owner) if kind == "sheet" else read_pdf(data, owner) if kind == "pdf" else read_image(data, owner)
    manual = sum(1 for t in txns if t.get("needs_manual"))
    return {"doc_type": "bills", "summary": f"{len(txns)} bill(s) read" + (f", {manual} need manual entry" if manual else ""), "transactions": txns}
