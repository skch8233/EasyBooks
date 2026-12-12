"""Round 37 Phase 2: CA tools — Form 3CD and CARO 2020 schedules, 26AS/AIS reconciliation (portal file import), UDIN register, GSTR-9 / 9C working.
All figures come from the books; CA remarks are saved per business and financial year. Nothing is filed online (no government API)."""
import io
import re
from collections import defaultdict
from typing import Literal

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from accounting import GROUP_MAP
from modules import module_gate
from auth import ANY, require_roles
from db import NO_ID, audit, clean, db, new_id, now_iso
from routes_reports import _ledgers, _moves, _pl, closing_signed

router = APIRouter(prefix="/api/ca-tools", dependencies=[Depends(module_gate)])
WRITE = require_roles("admin", "accountant", write=True)
FY = Query(pattern=r"^\d{4}-\d{2}$")
TAN_RE = re.compile(r"^[A-Z]{4}\d{5}[A-Z]$")
UDIN_RE = re.compile(r"^\d{8}[A-Z0-9]{10}$")


def fy_range(fy: str):
    y = int(fy[:4])
    return f"{y}-04-01", f"{y + 1}-03-31"


def r2(x):
    return round(float(x or 0), 2)


async def _vouchers(bid, fy, types=None):
    f, t = fy_range(fy)
    q = {"business_id": bid, "status": "active", "date": {"$gte": f, "$lte": t}}
    if types:
        q["voucher_type"] = {"$in": types}
    return await db.vouchers.find(q, NO_ID).to_list(100000)


# ---------------- Form 3CD / CARO ----------------
CARO = [("i", "Property, plant & equipment and intangible assets"), ("ii", "Inventory and working capital limits"), ("iii", "Investments, guarantees, loans and advances"),
        ("iv", "Loans to directors / investments (sections 185 & 186)"), ("v", "Deposits accepted"), ("vi", "Cost records"), ("vii", "Statutory dues"),
        ("viii", "Unrecorded income surrendered in tax assessments"), ("ix", "Default in repayment of loans / borrowings"), ("x", "Money raised by IPO / preferential allotment"),
        ("xi", "Fraud and whistle-blower complaints"), ("xii", "Nidhi company"), ("xiii", "Related party transactions (sections 177 & 188)"), ("xiv", "Internal audit system"),
        ("xv", "Non-cash transactions with directors"), ("xvi", "Registration under section 45-IA of RBI Act"), ("xvii", "Cash losses"), ("xviii", "Resignation of statutory auditors"),
        ("xix", "Material uncertainty about meeting liabilities"), ("xx", "Unspent CSR amount"), ("xxi", "Qualifications in group companies' CARO reports")]
TCD = [("8", "Clause of section 44AB under which audit is conducted"), ("13", "Method of accounting"), ("14", "Method of valuation of closing stock"),
       ("18", "Depreciation as per Income-tax Act"), ("21b", "Payments in cash over ₹10,000 a day (section 40A(3))"), ("26", "Sums covered by section 43B (unpaid at year end)"),
       ("31", "Loans / deposits taken or repaid in cash over ₹20,000 (sections 269SS / 269T)"), ("34", "TDS / TCS deducted and paid"),
       ("40", "Turnover, gross profit and net profit ratios"), ("44", "GST break-up of total expenditure")]


async def _auto(bid: str, fy: str) -> dict:
    f, t = fy_range(fy)
    led = await _ledgers(bid)
    grp = lambda lid: (led.get(lid) or {}).get("group", "")
    vs = await _vouchers(bid, fy)
    pl = await _pl(bid, f, t)
    _, bal = await closing_signed(bid, t)
    sales = pl["totals"].get("sales", 0)
    cash40a, cash269 = [], []
    per_day = defaultdict(lambda: {"amount": 0.0, "vouchers": []})
    for v in vs:
        cash = sum(e.get("credit", 0) - e.get("debit", 0) for e in v["entries"] if grp(e["ledger_id"]) == "cash")
        for e in v["entries"]:
            g, amt = grp(e["ledger_id"]), max(e.get("debit", 0), e.get("credit", 0))
            if cash > 0 and e.get("debit", 0) > 0 and g in ("purchase", "direct_expense", "indirect_expense", "sundry_creditors"):
                payee = v.get("party_ledger_id") if v.get("party_ledger_id") in led else e["ledger_id"]
                k = per_day[(v["date"], payee)]
                k["amount"] += e["debit"]
                k["vouchers"].append(v.get("voucher_no") or "")
            if g == "loans" and amt > 20000 and any(grp(x["ledger_id"]) == "cash" for x in v["entries"]):
                cash269.append({"date": v["date"], "voucher_no": v.get("voucher_no"), "ledger": led[e["ledger_id"]]["name"], "amount": r2(amt),
                                "type": "taken (269SS)" if e.get("credit", 0) else "repaid (269T)"})
    cash40a = [{"date": d, "payee": led[p]["name"], "voucher_no": ", ".join(sorted(set(x["vouchers"]))), "ledger": led[p]["name"], "amount": r2(x["amount"])}
               for (d, p), x in sorted(per_day.items()) if x["amount"] > 10000]
    bal_rows = lambda pred: [{"ledger": l["name"], "balance": r2(abs(bal.get(lid, 0)))} for lid, l in led.items() if pred(l) and abs(bal.get(lid, 0)) >= 1]
    statutory = bal_rows(lambda l: l["group"] in ("duties_taxes",) or re.search(r"tds|tcs|pf|esi|professional tax|gst", l["name"], re.I) and l["group"] in ("current_liabilities", "duties_taxes"))
    fixed = bal_rows(lambda l: l["group"] == "fixed_assets")
    loans_given = bal_rows(lambda l: l["group"] == "current_assets" and re.search(r"loan|advance", l["name"], re.I))
    loans_taken = bal_rows(lambda l: l["group"] == "loans")
    tds = defaultdict(lambda: [0.0, 0.0])
    for v in vs:
        for e in v["entries"]:
            n = (led.get(e["ledger_id"]) or {}).get("name", "")
            if re.search(r"tds payable", n, re.I):
                tds[n][0] += e.get("credit", 0)
                tds[n][1] += e.get("debit", 0)
    pur = await _vouchers(bid, fy, ["purchase", "debit_note"])
    pids = {v.get("party_ledger_id") for v in pur}
    reg = {lid for lid in pids if (led.get(lid) or {}).get("gstin")}
    gst_split = defaultdict(float)
    for v in pur:
        amt = (v.get("totals") or {}).get("taxable", 0) * (-1 if v["voucher_type"] == "debit_note" else 1)
        gst_split["registered" if v.get("party_ledger_id") in reg else "unregistered"] += amt
    cur_a = sum(bal.get(lid, 0) for lid, l in led.items() if GROUP_MAP.get(l["group"], {}).get("nature") == "asset" and l["group"] not in ("fixed_assets",))
    cur_l = -sum(bal.get(lid, 0) for lid, l in led.items() if l["group"] in ("sundry_creditors", "current_liabilities", "duties_taxes"))
    return {"turnover": r2(sales), "gross_profit": pl["gross_profit"], "net_profit": pl["net_profit"],
            "gp_pct": r2(pl["gross_profit"] * 100 / sales) if sales else 0, "np_pct": r2(pl["net_profit"] * 100 / sales) if sales else 0,
            "cash_40a3": cash40a, "cash_269": cash269, "statutory_dues": statutory, "fixed_assets": fixed, "loans_given": loans_given, "loans_taken": loans_taken,
            "tds": [{"ledger": k, "deducted": r2(a), "paid": r2(b), "unpaid": r2(a - b)} for k, (a, b) in tds.items()],
            "gst_expenditure": {k: r2(x) for k, x in gst_split.items()}, "current_ratio": r2(cur_a / cur_l) if cur_l > 0 else None,
            "audit_44ab": "44AB(a) - turnover above the limit" if sales > 10_000_000 else "Turnover within the 44AB(a) limit - check 44AB(b)/(e) or presumptive cases"}


def _hints(kind, a):
    if kind == "3cd":
        return {"8": a["audit_44ab"], "13": "Mercantile system (as kept in EASYTALLY BOOKS)", "14": "Lower of cost or net realisable value (confirm)",
                "18": f"{len(a['fixed_assets'])} fixed asset ledger(s); see Depreciation & Tax for the IT Act block-wise working",
                "21b": f"{len(a['cash_40a3'])} payee-day(s) with cash payments above ₹10,000 in total", "26": f"{len(a['statutory_dues'])} statutory liability balance(s) open at year end",
                "31": f"{len(a['cash_269'])} cash loan transaction(s) above ₹20,000", "34": f"{len(a['tds'])} TDS ledger(s)",
                "40": f"Turnover ₹{a['turnover']:,.2f} · GP {a['gp_pct']}% · NP {a['np_pct']}%",
                "44": f"Registered ₹{a['gst_expenditure'].get('registered', 0):,.2f} · Unregistered ₹{a['gst_expenditure'].get('unregistered', 0):,.2f}"}
    return {"i": f"{len(a['fixed_assets'])} fixed asset ledger(s) in the books", "iii": f"{len(a['loans_given'])} loan / advance ledger(s) given",
            "vii": f"{len(a['statutory_dues'])} statutory due balance(s) at year end", "ix": f"{len(a['loans_taken'])} borrowing ledger(s)",
            "xvii": "Cash loss this year" if a["net_profit"] < 0 else "No cash loss as per books (net profit ₹{:,.2f})".format(a["net_profit"]),
            "xix": f"Current ratio {a['current_ratio']}" if a["current_ratio"] is not None else "Current ratio not available"}


@router.get("/audit/{kind}")
async def audit_schedule(kind: Literal["3cd", "caro"], fy: str = FY, user=Depends(ANY)):
    bid = user["business_id"]
    a = await _auto(bid, fy)
    saved = (await db.audit_schedules.find_one({"business_id": bid, "fy": fy, "kind": kind}, NO_ID) or {}).get("clauses", {})
    hints = _hints(kind, a)
    b = await db.settings.find_one({"business_id": bid}, {"_id": 0, "business_type": 1}) or {}
    clauses = [{"no": no, "title": t, "auto": hints.get(no, ""), **{"status": "", "remark": ""}, **saved.get(no, {})} for no, t in (TCD if kind == "3cd" else CARO)]
    return {"kind": kind, "fy": fy, "data": a, "clauses": clauses, "business_type": b.get("business_type", ""),
            "note": "CARO 2020 applies to companies only." if kind == "caro" and b.get("business_type") not in (None, "", "company") else ""}


class ClauseIn(BaseModel):
    no: str = Field(max_length=6)
    status: Literal["", "yes", "no", "na", "qualified"] = ""
    remark: str = Field("", max_length=4000)


@router.put("/audit/{kind}")
async def save_clause(kind: Literal["3cd", "caro"], body: ClauseIn, fy: str = FY, user=Depends(WRITE)):
    if body.no not in {n for n, _ in (TCD if kind == "3cd" else CARO)}:
        raise HTTPException(400, "Unknown clause")
    await db.audit_schedules.update_one({"business_id": user["business_id"], "fy": fy, "kind": kind},
                                        {"$set": {f"clauses.{body.no}": {"status": body.status, "remark": body.remark.strip(), "by": user["email"], "at": now_iso()}}}, upsert=True)
    return {"ok": True}


def _xlsx(title: str, head: list, rows: list) -> StreamingResponse:
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    ws.title = title[:30]
    ws.append(head)
    for r in rows:
        ws.append(r)
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return StreamingResponse(buf, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                             headers={"Content-Disposition": f'attachment; filename="{title.replace(" ", "_")}.xlsx"'})


@router.get("/audit/{kind}/xlsx")
async def audit_xlsx(kind: Literal["3cd", "caro"], fy: str = FY, user=Depends(ANY)):
    d = await audit_schedule(kind, fy, user)
    return _xlsx(f"{'Form 3CD' if kind == '3cd' else 'CARO 2020'} {fy}", ["Clause", "Particulars", "From the books", "Status", "Auditor remark"],
                 [[c["no"], c["title"], c["auto"], c["status"], c["remark"]] for c in d["clauses"]])


# ---------------- 26AS / AIS ----------------
def _num(s):
    try:
        return float(str(s).replace(",", "").strip() or 0)
    except ValueError:
        return 0.0


def parse_26as(name: str, raw: bytes) -> list:
    rows = []
    if name.lower().endswith(".xls"):
        raise HTTPException(400, "Old .xls files can't be read. Open it in Excel and save as .xlsx or CSV, or upload the 26AS text file.")
    if name.lower().endswith(".xlsx"):
        from openpyxl import load_workbook
        try:
            ws = load_workbook(io.BytesIO(raw), read_only=True, data_only=True).active
            lines = [[("" if c is None else str(c)) for c in r] for r in ws.iter_rows(values_only=True)]
        except Exception:  # noqa: BLE001 - damaged / not really an Excel file
            raise HTTPException(400, "This Excel file is damaged or not a real .xlsx. Download it again from the portal, or upload the 26AS text / CSV file.") from None
    else:
        text = raw.decode("utf-8", "ignore")
        sep = "^" if text.count("^") > text.count(",") else ","
        import csv
        lines = list(csv.reader(io.StringIO(text), delimiter=sep))
    head = None
    for ln in lines:
        cells = [c.strip() for c in ln]
        tan_i = next((i for i, c in enumerate(cells) if TAN_RE.match(c.upper())), None)
        if tan_i is None:
            low = [c.lower() for c in cells]
            if any("tan" in c for c in low) and any("deduct" in c or "tds" in c for c in low):
                head = low
            continue
        nums = [_num(c) for c in cells[tan_i + 1:] if re.match(r"^-?[\d,]+(\.\d+)?$", c.replace(" ", ""))]
        if head:
            gi = next((i for i, c in enumerate(head) if "paid" in c or "credited" in c or "amount" in c), None)
            ti = next((i for i, c in enumerate(head) if "deducted" in c or c.startswith("tds")), None)
            gross, tds = (_num(cells[gi]) if gi is not None and gi < len(cells) else 0), (_num(cells[ti]) if ti is not None and ti < len(cells) else 0)
        else:
            gross, tds = (nums[0] if nums else 0), (nums[1] if len(nums) > 1 else 0)
        name_c = next((c for c in reversed(cells[:tan_i]) if c and not c.isdigit()), "")
        rows.append({"deductor": name_c, "tan": cells[tan_i].upper(), "amount": r2(gross), "tds": r2(tds)})
    agg = {}
    for r in rows:
        a = agg.setdefault(r["tan"], {"deductor": r["deductor"], "tan": r["tan"], "amount": 0, "tds": 0})
        a["amount"] = r2(a["amount"] + r["amount"])
        a["tds"] = r2(a["tds"] + r["tds"])
    return list(agg.values())


def _norm(n: str) -> str:
    """'Pvt Ltd', 'Private Limited', 'P. Ltd', 'Ltd', 'Limited', punctuation and case all compare equal."""
    n = re.sub(r"[^a-z0-9 ]", " ", (n or "").lower())
    n = re.sub(r"\b(m s|ms|p|pvt|private|ltd|limited|llp|the|co|company)\b", " ", n)
    return re.sub(r"[^a-z0-9]", "", n)


async def _books_tds(bid: str, fy: str) -> dict:
    led = await _ledgers(bid)
    out = defaultdict(lambda: {"amount": 0.0, "tds": 0.0})
    for v in await _vouchers(bid, fy):
        tds = sum(e.get("debit", 0) for e in v["entries"] if re.search(r"tds receivable", (led.get(e["ledger_id"]) or {}).get("name", ""), re.I))
        debtor = lambda lid: (led.get(lid) or {}).get("group") == "sundry_debtors"
        party = v.get("party_ledger_id") if debtor(v.get("party_ledger_id")) else next((e["ledger_id"] for e in v["entries"] if debtor(e["ledger_id"])), None)
        if not party or party not in led:
            continue
        if v["voucher_type"] == "sales":
            out[party]["amount"] += (v.get("totals") or {}).get("taxable", 0)
        if tds:
            out[party]["tds"] += tds
    return {lid: {"ledger": led[lid]["name"], "tan": (led[lid].get("tan") or "").upper(), **{k: r2(x) for k, x in d.items()}} for lid, d in out.items()}


@router.post("/26as/import")
async def import_26as(fy: str = FY, file: UploadFile = File(...), user=Depends(WRITE)):
    raw = await file.read()
    if len(raw) > 10 * 1024 * 1024:
        raise HTTPException(400, "File too large (10 MB max)")
    rows = parse_26as(file.filename or "", raw)
    if not rows:
        raise HTTPException(400, "No deductor rows with a TAN were found. Upload the 26AS text file (TRACES → View Form 26AS → Export as Text) or the AIS/26AS Excel/CSV.")
    await db.ais_imports.update_one({"business_id": user["business_id"], "fy": fy}, {"$set": {"rows": rows, "file": file.filename, "at": now_iso(), "by": user["email"]}}, upsert=True)
    await audit("ca_tools", user["business_id"], "26as_import", user, note=f"{fy} {file.filename} {len(rows)} deductors")
    return await recon_26as(fy, user)


@router.get("/26as")
async def recon_26as(fy: str = FY, user=Depends(ANY)):
    imp = await db.ais_imports.find_one({"business_id": user["business_id"], "fy": fy}, NO_ID)
    books = await _books_tds(user["business_id"], fy)
    if not imp:
        return {"fy": fy, "imported": None, "rows": [], "books_only": list(books.values())}
    used, out = set(), []
    for r in imp["rows"]:
        hit = next((lid for lid, b in books.items() if lid not in used and b["tan"] and b["tan"] == r["tan"]), None) \
            or next((lid for lid, b in books.items() if lid not in used and not b["tan"] and _norm(b["ledger"]) and _norm(b["ledger"]) == _norm(r["deductor"])), None)
        b = books.get(hit) if hit else None
        if hit:
            used.add(hit)
        d_tds = r2(r["tds"] - (b["tds"] if b else 0))
        status = "only_26as" if not b else "matched" if abs(d_tds) <= 1 else "mismatch"
        out.append({**r, "books_ledger": b["ledger"] if b else "", "books_amount": b["amount"] if b else 0, "books_tds": b["tds"] if b else 0,
                    "diff_amount": r2(r["amount"] - (b["amount"] if b else 0)), "diff_tds": d_tds, "status": status})
    only_books = [b for lid, b in books.items() if lid not in used and b["tds"]]
    tot = lambda k: r2(sum(x[k] for x in out))
    return {"fy": fy, "imported": {"file": imp.get("file"), "at": imp.get("at")}, "rows": out, "books_only": only_books,
            "summary": {"tds_26as": tot("tds"), "tds_books": r2(tot("books_tds") + sum(b["tds"] for b in only_books)),
                        "matched": sum(x["status"] == "matched" for x in out), "mismatch": sum(x["status"] == "mismatch" for x in out),
                        "only_26as": sum(x["status"] == "only_26as" for x in out), "only_books": len(only_books)}}


# ---------------- UDIN register (firm level) ----------------
DOCS = ("Tax audit report (3CA/3CB-3CD)", "Statutory / company audit report", "GST audit / reconciliation (9C)", "Certificate", "Other attest report")


class UdinIn(BaseModel):
    udin: str = Field(min_length=18, max_length=18)
    date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    client_name: str = Field(min_length=2, max_length=150)
    client_id: str = ""
    doc_type: str = Field(max_length=60)
    fy: str = Field("", max_length=7)
    fees: float = Field(0, ge=0, le=1e9)
    notes: str = Field("", max_length=500)


def _firm(user):
    return user.get("home_business_id") or user["business_id"]


@router.get("/udin")
async def list_udin(q: str = "", user=Depends(ANY)):
    rows = await db.udin_register.find({"firm_id": _firm(user)}, NO_ID).sort("date", -1).to_list(5000)
    if q:
        rows = [r for r in rows if q.lower() in f"{r['udin']} {r['client_name']} {r['doc_type']} {r.get('fy', '')}".lower()]
    return {"rows": clean(rows), "doc_types": DOCS}


@router.post("/udin")
async def add_udin(body: UdinIn, user=Depends(WRITE)):
    u = body.udin.upper().strip()
    if not UDIN_RE.match(u):
        raise HTTPException(400, "UDIN must be 18 characters: 8 digits (year + membership no.) followed by 10 letters/digits")
    if body.doc_type not in DOCS:
        raise HTTPException(400, "Choose a document type")
    firm = _firm(user)
    if await db.udin_register.find_one({"firm_id": firm, "udin": u}):
        raise HTTPException(400, "This UDIN is already in the register")
    doc = {"id": new_id(), "firm_id": firm, **body.model_dump(), "udin": u, "status": "active", "created_by": user["email"], "created_at": now_iso()}
    await db.udin_register.insert_one({**doc})
    await audit("ca_tools", firm, "udin_add", {**user, "business_id": firm}, note=f"{u} {body.client_name}")
    return doc


class RevokeIn(BaseModel):
    reason: str = Field(min_length=3, max_length=300)


@router.post("/udin/{uid}/revoke")
async def revoke_udin(uid: str, body: RevokeIn, user=Depends(WRITE)):
    r = await db.udin_register.update_one({"id": uid, "firm_id": _firm(user), "status": "active"}, {"$set": {"status": "revoked", "revoked": {"by": user["email"], "at": now_iso(), "reason": body.reason}}})
    if not r.modified_count:
        raise HTTPException(404, "Active UDIN not found")
    return {"ok": True}


@router.get("/udin/xlsx")
async def udin_xlsx(user=Depends(ANY)):
    rows = (await list_udin("", user))["rows"]
    return _xlsx("UDIN register", ["UDIN", "Date", "Client", "Document", "FY", "Fees", "Status", "Notes"],
                 [[r["udin"], r["date"], r["client_name"], r["doc_type"], r.get("fy", ""), r.get("fees", 0), r["status"], r.get("notes", "")] for r in rows])


# ---------------- GSTR-9 / 9C ----------------
async def _gstr9(user, fy: str) -> dict:
    from gst import gstr1, gstr3b
    y = int(fy[:4])
    months = [f"{y}-{m:02d}" for m in range(4, 13)] + [f"{y + 1}-{m:02d}" for m in range(1, 4)]
    keys = ("taxable", "igst", "cgst", "sgst")
    acc = defaultdict(lambda: defaultdict(float))
    hsn = defaultdict(lambda: defaultdict(float))
    for m in months:
        g1, g3 = await gstr1(month=m, user=user), await gstr3b(month=m, user=user)
        for part in ("b2b", "b2c", "cdn"):
            for k in keys:
                acc[part][k] += g1["summary"][part][k]
        for h in g1["hsn"]:
            a = hsn[(h["hsn"], h["rate"])]
            for k in ("qty",) + keys:
                a[k] += h.get(k, 0)
        for k in keys:
            acc["nil"][k] += g3["outward_nil"].get(k, 0)
            acc["itc"][k] += g3["itc"].get(k, 0)
        for k in ("igst", "cgst", "sgst"):
            acc["paid_cash"][k] += g3["cash_payable"].get(k, 0)
            acc["paid_itc"][k] += g3["itc_utilised"].get(k, 0)
    t = {p: {k: r2(v) for k, v in d.items()} for p, d in acc.items()}
    z = {k: 0 for k in keys}
    net = {k: r2(t.get("b2b", z).get(k, 0) + t.get("b2c", z).get(k, 0) - t.get("cdn", z).get(k, 0)) for k in keys}
    return {"fy": fy, "table4": {"4A_b2c": t.get("b2c", z), "4B_b2b": t.get("b2b", z), "4I_credit_notes": t.get("cdn", z), "4N_net": net},
            "table5": {"5D_nil_exempt": t.get("nil", z)}, "table6": {"6B_itc_availed": t.get("itc", z)},
            "table9": {"tax_payable": {k: net[k] for k in ("igst", "cgst", "sgst")}, "paid_cash": t.get("paid_cash", {}), "paid_itc": t.get("paid_itc", {})},
            "table17_hsn": [{"hsn": h, "rate": rate, **{k: r2(v) for k, v in a.items()}} for (h, rate), a in sorted(hsn.items())]}


@router.get("/gstr9")
async def gstr9(fy: str = FY, user=Depends(ANY)):
    g9 = await _gstr9(user, fy)
    f, t = fy_range(fy)
    pl = await _pl(user["business_id"], f, t)
    led = await _ledgers(user["business_id"])
    moves = await _moves(user["business_id"], from_date=f, to_date=t)
    itc_books = r2(sum(dr for lid, (dr, cr) in moves.items() if re.search(r"input", (led.get(lid) or {}).get("name", ""), re.I) and led[lid]["group"] in ("duties_taxes", "current_assets")))
    adj = (await db.gstr9c_adjust.find_one({"business_id": user["business_id"], "fy": fy}, NO_ID) or {}).get("lines", [])
    books_turn = r2(pl["totals"].get("sales", 0))
    adj_total = r2(sum(a["amount"] for a in adj))
    decl = r2(g9["table4"]["4N_net"]["taxable"] + g9["table5"]["5D_nil_exempt"]["taxable"])
    itc9 = r2(sum(g9["table6"]["6B_itc_availed"].get(k, 0) for k in ("igst", "cgst", "sgst")))
    return {**g9, "gstr9c": {"turnover_books": books_turn, "adjustments": adj, "adjusted_turnover": r2(books_turn + adj_total), "turnover_gstr9": decl,
                             "unreconciled_turnover": r2(books_turn + adj_total - decl), "itc_books": itc_books, "itc_gstr9": itc9, "unreconciled_itc": r2(itc_books - itc9)}}


class AdjLine(BaseModel):
    label: str = Field("", max_length=120)
    amount: float = Field(0, ge=-1e12, le=1e12)


class AdjIn(BaseModel):
    lines: list[AdjLine] = Field(max_length=30)


@router.put("/gstr9/adjustments")
async def gstr9_adjust(body: AdjIn, fy: str = FY, user=Depends(WRITE)):
    lines = [{"label": x.label.strip(), "amount": r2(x.amount)} for x in body.lines if x.label.strip()]
    await db.gstr9c_adjust.update_one({"business_id": user["business_id"], "fy": fy}, {"$set": {"lines": lines, "by": user["email"], "at": now_iso()}}, upsert=True)
    return {"ok": True}


@router.get("/gstr9/xlsx")
async def gstr9_xlsx(fy: str = FY, user=Depends(ANY)):
    d = await gstr9(fy, user)
    rows = [[tb, k, *[v.get(x, 0) for x in ("taxable", "igst", "cgst", "sgst")]] for tb in ("table4", "table5", "table6") for k, v in d[tb].items()]
    rows += [["table17", f"HSN {h['hsn']} @{h['rate']}%", h.get("taxable", 0), h.get("igst", 0), h.get("cgst", 0), h.get("sgst", 0)] for h in d["table17_hsn"]]
    rows += [["9C", k, v if not isinstance(v, list) else "", "", "", ""] for k, v in d["gstr9c"].items() if k != "adjustments"]
    return _xlsx(f"GSTR-9 working {fy}", ["Table", "Row", "Taxable", "IGST", "CGST", "SGST"], rows)
