"""Bank statement reading: CSV / Excel / PDF tables / PDF text / scanned PDF and images (free RapidOCR)."""
import csv
import io
import re
from datetime import datetime

BANKS = {
    "sbi": ("State Bank of India", {"date": ["txn date"], "desc": ["description"], "ref": ["ref no./cheque no.", "ref no./cheque no"], "debit": ["debit"], "credit": ["credit"], "balance": ["balance"]}),
    "hdfc": ("HDFC Bank", {"date": ["date"], "desc": ["narration"], "ref": ["chq./ref.no.", "chq/ref number"], "debit": ["withdrawal amt.", "withdrawal amt"], "credit": ["deposit amt.", "deposit amt"], "balance": ["closing balance"]}),
    "icici": ("ICICI Bank", {"date": ["transaction date", "value date"], "desc": ["transaction remarks", "particulars"], "ref": ["cheque number", "chequeno."], "debit": ["withdrawal amount (inr )", "withdrawal amount(inr)", "withdrawals"], "credit": ["deposit amount (inr )", "deposit amount(inr)", "deposits"], "balance": ["balance (inr )", "balance(inr)", "balance"]}),
    "axis": ("Axis Bank", {"date": ["tran date"], "desc": ["particulars"], "ref": ["chqno", "chq no"], "debit": ["dr", "debit"], "credit": ["cr", "credit"], "balance": ["bal", "balance"]}),
    "kotak": ("Kotak Mahindra Bank", {"date": ["transaction date", "date"], "desc": ["description", "narration"], "ref": ["chq / ref no.", "chq/ref no"], "debit": ["withdrawal (dr)", "debit"], "credit": ["deposit (cr)", "credit"], "balance": ["balance"]}),
    "pnb": ("Punjab National Bank", {"date": ["transaction date", "txn date"], "desc": ["narration", "particulars"], "ref": ["cheque number", "instrument id"], "debit": ["withdrawal", "debit"], "credit": ["deposit", "credit"], "balance": ["balance"]}),
    "bob": ("Bank of Baroda", {"date": ["tran date", "date"], "desc": ["narration", "description"], "ref": ["chq.no.", "cheque no"], "debit": ["withdrawal (dr)", "debit"], "credit": ["deposit (cr)", "credit"], "balance": ["balance"]}),
    "canara": ("Canara Bank", {"date": ["trans date", "txn date"], "desc": ["particulars", "description"], "ref": ["chq no", "cheque no"], "debit": ["debit"], "credit": ["credit"], "balance": ["balance"]}),
    "union": ("Union Bank of India", {"date": ["tran date", "date"], "desc": ["remarks", "particulars"], "ref": ["tran id", "chq no"], "debit": ["withdrawal", "debit"], "credit": ["deposit", "credit"], "balance": ["balance"]}),
    "boi": ("Bank of India", {"date": ["txn date", "date"], "desc": ["description", "particulars"], "ref": ["cheque no"], "debit": ["withdrawal", "debit"], "credit": ["deposits", "credit"], "balance": ["balance"]}),
    "indian": ("Indian Bank", {"date": ["value date", "post date"], "desc": ["details", "narration"], "ref": ["ref no./cheque no."], "debit": ["debit"], "credit": ["credit"], "balance": ["balance"]}),
    "iob": ("Indian Overseas Bank", {"date": ["date"], "desc": ["particulars", "narration"], "ref": ["chq no"], "debit": ["withdrawals", "debit"], "credit": ["deposits", "credit"], "balance": ["balance"]}),
    "central": ("Central Bank of India", {"date": ["post date", "value date"], "desc": ["description", "branch"], "ref": ["cheque no."], "debit": ["debit"], "credit": ["credit"], "balance": ["balance"]}),
    "indusind": ("IndusInd Bank", {"date": ["date"], "desc": ["particulars", "description"], "ref": ["chq./ref. no", "chq no"], "debit": ["withdrawal", "debit"], "credit": ["deposit", "credit"], "balance": ["balance"]}),
    "yes": ("Yes Bank", {"date": ["transaction date", "value date"], "desc": ["description"], "ref": ["cheque no/reference no"], "debit": ["withdrawals", "debit"], "credit": ["deposits", "credit"], "balance": ["running balance", "balance"]}),
    "idfc": ("IDFC First Bank", {"date": ["transaction date", "date"], "desc": ["particulars", "narrative"], "ref": ["cheque no.", "ref no"], "debit": ["debit", "withdrawal"], "credit": ["credit", "deposit"], "balance": ["balance"]}),
    "federal": ("Federal Bank", {"date": ["date"], "desc": ["particulars"], "ref": ["cheque details", "tran id"], "debit": ["withdrawals", "debit"], "credit": ["deposits", "credit"], "balance": ["balance"]}),
    "idbi": ("IDBI Bank", {"date": ["txn date", "value date"], "desc": ["description"], "ref": ["cheque no"], "debit": ["debit", "withdrawal"], "credit": ["credit", "deposit"], "balance": ["balance"]}),
    "bandhan": ("Bandhan Bank", {"date": ["transaction date"], "desc": ["description"], "ref": ["cheque no"], "debit": ["withdrawal"], "credit": ["deposit"], "balance": ["balance"]}),
    "au": ("AU Small Finance Bank", {"date": ["transaction date"], "desc": ["description"], "ref": ["cheque/reference no"], "debit": ["debit"], "credit": ["credit"], "balance": ["balance"]}),
    "rbl": ("RBL Bank", {"date": ["transaction date"], "desc": ["transaction details", "description"], "ref": ["cheque id"], "debit": ["withdrawal amt", "debit"], "credit": ["deposit amt", "credit"], "balance": ["balance"]}),
    "other": ("Other bank", {}),
}
GENERIC = {
    "date": ["txn date", "transaction date", "tran date", "trans date", "value date", "post date", "date"],
    "desc": ["narration", "description", "particulars", "transaction remarks", "remarks", "details", "transaction details"],
    "ref": ["chq./ref.no.", "ref no./cheque no.", "cheque no", "chq no", "reference", "ref no", "utr", "instrument"],
    "debit": ["withdrawal", "withdrawals", "debit", "dr", "paid out", "debit amount"],
    "credit": ["deposit", "deposits", "credit", "cr", "paid in", "credit amount"],
    "balance": ["closing balance", "running balance", "balance", "bal"],
    "amount": ["amount", "txn amount", "transaction amount"],
    "drcr": ["dr/cr", "cr/dr", "type", "dr / cr"],
}
DATE_RX = r"(\d{1,2}[/\-.]\d{1,2}[/\-.]\d{2,4}|\d{1,2}[\s\-/](?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*[\s\-/,]*\d{2,4}|\d{4}-\d{2}-\d{2})"
AMT_RX = r"\(?-?(?:\d{1,3}(?:,\d{2,3})+|\d+)\.\d{1,2}\)?(?:\s?(?:cr|dr))?"
FORMATS = ["%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%d/%m/%y", "%d-%m-%y", "%d.%m.%y", "%Y-%m-%d", "%d %b %Y", "%d-%b-%Y", "%d %b %y", "%d-%b-%y",
           "%d %B %Y", "%d/%b/%Y", "%d %b, %Y", "%Y-%m-%d %H:%M:%S"]


def bank_list():
    return [{"key": k, "name": v[0]} for k, v in BANKS.items()]


def parse_date(v) -> str | None:
    if isinstance(v, datetime):
        return v.date().isoformat()
    s = re.sub(r"\s+", " ", str(v or "").strip().lower())[:30]
    m = re.search(DATE_RX, s)
    if not m:
        return None
    t = m.group(1).replace(",", ", ").replace("  ", " ")
    for f in FORMATS:
        try:
            return datetime.strptime(t.title() if "%b" in f or "%B" in f else t, f).date().isoformat()
        except ValueError:
            continue
    return None


def parse_amt(v) -> float | None:
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return round(float(v), 2)
    s = str(v).strip().lower().replace("₹", "").replace("inr", "").replace(",", "").replace(" ", "")
    if not s or s in ("-", "--", "nil", "0.00cr", "0.00dr"):
        return None if s != "0.00cr" else 0.0
    neg = s.startswith("(") or s.startswith("-") or s.endswith("dr")
    s = re.sub(r"[()a-z+\-]", "", s)
    try:
        n = float(s)
    except ValueError:
        return None
    return round(-n if neg else n, 2)


def _norm(c) -> str:
    return re.sub(r"\s+", " ", str(c or "").strip().lower())


def _map_header(row, bank: str):
    cells = [_norm(c) for c in row]
    prof = BANKS.get(bank, BANKS["other"])[1]
    out, used_profile = {}, False
    for key in ("date", "desc", "ref", "debit", "credit", "balance", "amount", "drcr"):
        for src, aliases in ((True, prof.get(key, [])), (False, GENERIC.get(key, []))):
            idx = next((i for a in aliases for i, c in enumerate(cells) if c == a and i not in out.values()), None)
            if idx is None and not src:
                idx = next((i for a in aliases for i, c in enumerate(cells) if a in c and len(a) > 2 and i not in out.values()), None)
            if idx is not None:
                out[key] = idx
                used_profile |= src
                break
    ok = "date" in out and "desc" in out and (("debit" in out and "credit" in out) or "amount" in out)
    return (out, used_profile) if ok else (None, False)


def _meta(text: str) -> dict:
    t = text or ""
    g = lambda rx: (re.search(rx, t, re.I) or [None, ""])[1]
    return {"account_no": g(r"(?:a/?c|account)\s*(?:no|number)?\.?\s*[:\-]?\s*([0-9X*]{6,20})"), "ifsc": g(r"\b([A-Z]{4}0[A-Z0-9]{6})\b"),
            "holder": g(r"(?:account name|name|customer name)\s*[:\-]\s*([A-Za-z .&]{3,60})").strip(),
            "opening": parse_amt(g(r"opening balance\s*[:\-]?\s*(?:inr|rs\.?|₹)?\s*([\d,]+\.\d{2}(?:\s?(?:cr|dr))?)")),
            "closing": parse_amt(g(r"closing balance\s*[:\-]?\s*(?:inr|rs\.?|₹)?\s*([\d,]+\.\d{2}(?:\s?(?:cr|dr))?)"))}


def _from_table(rows: list, bank: str):
    for hi, r in enumerate(rows[:80]):
        cols, prof = _map_header(r, bank)
        if not cols:
            continue
        out, cur = [], None
        for r2 in rows[hi + 1:]:
            cell = lambda k: r2[cols[k]] if k in cols and cols[k] < len(r2) else None
            d = parse_date(cell("date"))
            desc = re.sub(r"\s+", " ", str(cell("desc") or "")).strip()
            if not d:
                if cur and desc and not any(parse_amt(cell(k)) for k in ("debit", "credit", "amount")):
                    cur["description"] = f"{cur['description']} {desc}".strip()
                continue
            dr, cr = parse_amt(cell("debit")), parse_amt(cell("credit"))
            if "amount" in cols and dr is None and cr is None:
                a, ty = parse_amt(cell("amount")), _norm(cell("drcr"))
                if a is not None:
                    dr, cr = (abs(a), None) if (ty.startswith("d") or a < 0) else (None, abs(a))
            if not (dr or cr):
                continue
            cur = {"date": d, "description": desc, "ref": str(cell("ref") or "").strip(), "debit": abs(dr or 0), "credit": abs(cr or 0), "balance": parse_amt(cell("balance"))}
            out.append(cur)
        if out:
            meta = _meta("\n".join(" ".join(str(c or "") for c in x) for x in rows[:hi]))
            return out, meta, prof
    return [], {}, False


def _from_lines(lines: list, opening=None):
    out, prev_bal = [], opening
    for ln in lines:
        s = re.sub(r"\s+", " ", ln).strip()
        m = re.match(DATE_RX, s, re.I)
        if not m or not parse_date(m.group(1)):
            if out and s and not re.search(r"page \d|opening balance|closing balance|statement", s, re.I):
                out[-1]["description"] = f"{out[-1]['description']} {s}".strip()[:300]
            continue
        rest = s[m.end():].strip()
        rest = re.sub(r"^" + DATE_RX + r"\s*", "", rest, flags=re.I)
        amts = list(re.finditer(AMT_RX, rest, re.I))
        if not amts:
            continue
        vals = [parse_amt(a.group(0)) for a in amts]
        desc = rest[:amts[0].start()].strip(" -|")
        bal = vals[-1] if len(vals) >= 2 else None
        amt = abs(vals[-2] if len(vals) >= 2 else vals[0])
        low = (desc + " " + amts[-2 if len(vals) >= 2 else 0].group(0)).lower()
        if prev_bal is not None and bal is not None and abs(abs(bal - prev_bal) - amt) < 0.02:
            credit = bal > prev_bal
        else:
            credit = bool(re.search(r"\bcr\b|cr[-/]|deposit|\bby\s|credit|neftcr|impscr|upicr|rtgscr|interest|int\.?pd", low)) and not re.search(r"\bdr\b|dr[-/]|withdrawal|debit", low)
        if len(vals) >= 3 and bal is not None:
            d2, c2 = abs(vals[-3]) if vals[-3] else 0, abs(vals[-2]) if vals[-2] else 0
            if d2 and not c2:
                credit, amt = False, d2
        ref = (re.search(r"\b(\d{6,})\b", desc) or [None, ""])[1]
        out.append({"date": parse_date(m.group(1)), "description": desc[:300], "ref": ref, "debit": 0 if credit else amt, "credit": amt if credit else 0, "balance": bal})
        prev_bal = bal if bal is not None else prev_bal
    return out


def _ocr_lines(images) -> list:
    from rapidocr_onnxruntime import RapidOCR
    eng, lines = RapidOCR(), []
    for im in images:
        res, _ = eng(im)
        boxes = sorted((((b[0][0][1] + b[0][3][1]) / 2, b[0][0][0], b[1], max(8, b[0][3][1] - b[0][0][1])) for b in (res or [])), key=lambda x: (x[0], x[1]))
        row, y0, tol = [], None, 12
        for y, x, t, h in boxes:
            if row and abs(y - y0) > tol:
                lines.append(" ".join(t for _, t in sorted(row)))
                row = []
            if not row:
                y0, tol = y, h * 0.6
            t = re.sub(r"(?<=[\d,])[oO](?=[\d,.])", "0", re.sub(r"(?<=[\d,])[oO](?=[\d,.])", "0", t))
            row.append((x, re.sub(r"(?<=[A-Za-z])0(?=[A-Za-z])", "O", t)))
        if row:
            lines.append(" ".join(t for _, t in sorted(row)))
    return lines


def read_statement(data: bytes, filename: str, bank: str) -> dict:
    ext = filename.lower().rsplit(".", 1)[-1] if "." in filename else ""
    method, rows, meta, prof, text = "table", [], {}, False, ""
    if ext == "csv":
        txt = data.decode("utf-8-sig", errors="ignore")
        table = list(csv.reader(io.StringIO(txt)))
        rows, meta, prof = _from_table(table, bank)
        text = txt[:4000]
    elif ext in ("xlsx", "xls"):
        if ext == "xlsx":
            import openpyxl
            wb = openpyxl.load_workbook(io.BytesIO(data), data_only=True, read_only=True)
            table = [list(r) for ws in wb.worksheets for r in ws.iter_rows(values_only=True)]
        else:
            import xlrd
            wb = xlrd.open_workbook(file_contents=data)
            table = []
            for sh in wb.sheets():
                for i in range(sh.nrows):
                    row = []
                    for c in sh.row(i):
                        row.append(datetime(*xlrd.xldate_as_tuple(c.value, wb.datemode)) if c.ctype == 3 else c.value)
                    table.append(row)
        rows, meta, prof = _from_table(table, bank)
        text = "\n".join(" ".join(str(c or "") for c in r) for r in table[:30])
    elif ext == "pdf":
        import pdfplumber
        with pdfplumber.open(io.BytesIO(data)) as pdf:
            pages = pdf.pages[:60]
            text = "\n".join((p.extract_text() or "") for p in pages)
            table = [r for p in pages for t in (p.extract_tables() or []) for r in t]
        if table:
            rows, meta, prof = _from_table(table, bank)
        if not rows and text.strip():
            method, rows = "text", _from_lines(text.splitlines(), _meta(text).get("opening"))
        if not rows and not text.strip():
            import pypdfium2
            doc = pypdfium2.PdfDocument(data)
            imgs = [__import__("numpy").array(doc[i].render(scale=2.2).to_pil().convert("RGB")) for i in range(min(len(doc), 25))]
            lines = _ocr_lines(imgs)
            text = "\n".join(lines)
            method, rows = "ocr", _from_lines(lines, _meta(text).get("opening"))
    elif ext in ("jpg", "jpeg", "png"):
        from PIL import Image
        import numpy
        im = numpy.array(Image.open(io.BytesIO(data)).convert("RGB"))
        lines = _ocr_lines([im])
        text = "\n".join(lines)
        method, rows = "ocr", _from_lines(lines, _meta(text).get("opening"))
    else:
        raise ValueError("Upload an Excel (.xlsx/.xls), CSV, PDF, JPG or PNG bank statement")
    meta = {**_meta(text), **{k: v for k, v in meta.items() if v}}
    layout = BANKS.get(bank, BANKS["other"])[0] if prof else "Generic layout"
    if method in ("text", "ocr") and rows and bank != "other":
        layout = f"{BANKS[bank][0]} (line layout)"
    return {"rows": rows, "meta": meta, "method": method, "layout": layout}
