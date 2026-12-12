"""Round 29: GSTR-2A / GSTR-2B reconciliation against purchase bills in the books. Free, rule-based. Anything that would post
(book a missing bill, hold ITC) is sent to the approval queue - nothing reaches the books without approval."""
import io
import json
import re
from collections import defaultdict
from datetime import date, datetime
from typing import Literal, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field

from auth import ANY
from db import NO_ID, audit, clean, db, new_id, now_iso

router = APIRouter(prefix="/api/gst-recon", dependencies=[Depends(__import__("modules").module_gate)])
TOL = 1.0
HEADS = ("igst", "cgst", "sgst")
RATES = (0, 0.1, 0.25, 1, 1.5, 3, 5, 6, 7.5, 12, 18, 28, 40)
GSTIN_RE = re.compile(r"^\d{2}[A-Z0-9]{13}$")
MONTH_RE = r"^\d{4}-(0[1-9]|1[0-2])$"
STATUSES = ("matched", "mismatch", "missing_in_books", "missing_in_portal", "duplicate")


async def rctx(bid: str, user=Depends(ANY)) -> dict:
    if bid == "own":
        b = await db.businesses.find_one({"id": user["business_id"]}, {"_id": 0, "industry_mode": 1}) or {}
        if b.get("industry_mode") == "billing":
            raise HTTPException(403, "2A/2B reconciliation is available with full accounting. Billing Only businesses can switch in Settings > Business type.")
        return {**user}
    from bank_stmt import client_ctx
    return await client_ctx(bid, user)


def _w(ctx):
    if ctx["role"] == "viewer":
        raise HTTPException(403, "Viewers can only look at the reconciliation")


r2 = lambda x: round(float(x or 0) + 0.0, 2)
norm_num = lambda s: re.sub(r"^0+(?=.)", "", re.sub(r"[^A-Z0-9]", "", str(s or "").upper()))


def _num(x) -> float:
    if x is None or x == "":
        return 0.0
    if isinstance(x, (int, float)):
        return float(x)
    s = re.sub(r"[^\d.\-]", "", str(x))
    try:
        return float(s) if s not in ("", "-", ".") else 0.0
    except ValueError:
        return 0.0


def _date(x) -> str:
    if isinstance(x, datetime):
        return x.date().isoformat()
    if isinstance(x, date):
        return x.isoformat()
    s = str(x or "").strip()
    for f in ("%d-%m-%Y", "%d/%m/%Y", "%Y-%m-%d", "%d-%b-%Y", "%d-%b-%y", "%d/%m/%y", "%d.%m.%Y", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime(s, f).date().isoformat()
        except ValueError:
            pass
    return ""


def _doc(gstin, name, typ, num, dt, value, taxable, igst, cgst, sgst, cess=0, rcm=False, itc=True, rates=None, period=""):
    d = {"gstin": str(gstin or "").strip().upper(), "name": str(name or "").strip()[:120], "type": typ, "num": str(num or "").strip()[:40],
         "date": _date(dt), "value": r2(_num(value)), "taxable": r2(_num(taxable)), "igst": r2(_num(igst)), "cgst": r2(_num(cgst)), "sgst": r2(_num(sgst)),
         "cess": r2(_num(cess)), "rcm": bool(rcm), "itc": bool(itc), "period": str(period or "")}
    d["tax"] = r2(d["igst"] + d["cgst"] + d["sgst"])
    d["rates"] = rates or [{"rt": _rate(d["taxable"], d["tax"]), "txval": d["taxable"], "tax": d["tax"]}]
    if not d["value"]:
        d["value"] = r2(d["taxable"] + d["tax"] + d["cess"])
    return d


def _rate(taxable, tax):
    if not taxable:
        return 0
    raw = tax * 100 / taxable
    return min(RATES, key=lambda r: abs(r - raw))


def _yes(x) -> bool:
    return str(x or "").strip().upper() in ("Y", "YES", "TRUE", "1")


def _items_sum(items, rk="rt"):
    t = {"taxable": 0.0, "igst": 0.0, "cgst": 0.0, "sgst": 0.0, "cess": 0.0}
    rates = []
    for it in items or []:
        d = it.get("itm_det") or it
        tx = _num(d.get("txval"))
        tax = {"igst": _num(d.get("igst", d.get("iamt"))), "cgst": _num(d.get("cgst", d.get("camt"))), "sgst": _num(d.get("sgst", d.get("samt")))}
        t["taxable"] += tx
        t["cess"] += _num(d.get("cess", d.get("csamt")))
        for h in HEADS:
            t[h] += tax[h]
        rates.append({"rt": _num(d.get(rk)), "txval": r2(tx), "tax": r2(sum(tax.values()))})
    return t, rates


def parse_json(raw: bytes) -> tuple[list, str]:
    try:
        j = json.loads(raw.decode("utf-8-sig"))
    except Exception:
        raise HTTPException(400, "This file is not valid JSON. Download the GSTR-2A/2B JSON again from the GST portal.")
    root = j.get("data", j) if isinstance(j, dict) else {}
    gstin = root.get("gstin", "")
    dd = root.get("docdata", root)
    docs = []
    for sup in dd.get("b2b", []) or []:
        for inv in sup.get("inv", []) or []:
            t, rates = _items_sum(inv.get("items") or inv.get("itms"))
            if "txval" in inv:
                t = {"taxable": inv.get("txval"), **{h: inv.get(h) for h in HEADS}, "cess": inv.get("cess")}
            docs.append(_doc(sup.get("ctin"), sup.get("trdnm", ""), "inv", inv.get("inum"), inv.get("dt") or inv.get("idt"), inv.get("val"), t["taxable"],
                             t["igst"], t["cgst"], t["sgst"], t["cess"], _yes(inv.get("rev") or inv.get("rchrg")), inv.get("itcavl", "Y") != "N", rates or None,
                             sup.get("supprd") or sup.get("fldtr1") or ""))
    for key in ("cdnr", "cdn"):
        for sup in dd.get(key, []) or []:
            for nt in sup.get("nt", []) or []:
                t, rates = _items_sum(nt.get("items") or nt.get("itms"))
                if "txval" in nt:
                    t = {"taxable": nt.get("txval"), **{h: nt.get(h) for h in HEADS}, "cess": nt.get("cess")}
                typ = "dn" if str(nt.get("typ") or nt.get("ntty") or "C").upper().startswith("D") else "cn"
                docs.append(_doc(sup.get("ctin"), sup.get("trdnm", ""), typ, nt.get("ntnum") or nt.get("nt_num"), nt.get("dt") or nt.get("nt_dt"), nt.get("val"),
                                 t["taxable"], t["igst"], t["cgst"], t["sgst"], t["cess"], _yes(nt.get("rev") or nt.get("rchrg")), nt.get("itcavl", "Y") != "N",
                                 rates or None, sup.get("supprd") or ""))
    return docs, gstin


COLS = [("gstin", ("gstin",)), ("name", ("trade", "legal name", "supplier name", "party")), ("ntype", ("note type",)),
        ("num", ("invoice number", "note number", "invoice no", "note no", "bill no", "document number")), ("date", ("invoice date", "note date", "bill date", "document date")),
        ("value", ("invoice value", "note value", "total value", "bill value")), ("taxable", ("taxable",)), ("igst", ("integrated", "igst")), ("cgst", ("central", "cgst")),
        ("sgst", ("state/ut", "state tax", "sgst", "ut tax")), ("cess", ("cess",)), ("rcm", ("reverse charge",)), ("itc", ("itc avail", "eligib")), ("period", ("period",))]


def _map(head):
    m = {}
    for i, h in enumerate(head):
        for key, words in COLS:
            if key not in m and any(w in h for w in words) and not (key == "date" and ("filing" in h or "irn" in h)) and not (key == "gstin" and "name" in h):
                m[key] = i
                break
    if "num" not in m:
        m.update({"num": i for i, h in enumerate(head) if "number" in h and "gstin" not in h and "num" not in m})
    if "date" not in m:
        m.update({"date": i for i, h in enumerate(head) if h.endswith("date") and "filing" not in h and "irn" not in h and "date" not in m})
    return m


def _sheet_docs(rows, sheet):
    rows = [[("" if c is None else c) for c in r] for r in rows]
    for i, r in enumerate(rows[:30]):
        if any("gstin" in str(c).lower() for c in r):
            sub = rows[i + 1] if i + 1 < len(rows) else []
            two = sub and not any(GSTIN_RE.match(str(c).strip().upper()) for c in sub)
            head, last = [], ""
            for j in range(max(len(r), len(sub) if two else 0)):
                top = str(r[j]).strip() if j < len(r) else ""
                last = top or last
                low = str(sub[j]).strip() if two and j < len(sub) else ""
                head.append(f"{(top or last) if low else top} {low}".strip().lower())
            m = _map(head)
            if "gstin" not in m or "num" not in m:
                return []
            docs = []
            for r2_ in rows[i + (2 if two else 1):]:
                g = str(r2_[m["gstin"]]).strip().upper() if m["gstin"] < len(r2_) else ""
                if not GSTIN_RE.match(g):
                    continue
                get = lambda k: r2_[m[k]] if k in m and m[k] < len(r2_) else ""
                nt = str(get("ntype")).lower()
                typ = ("dn" if "debit" in nt else "cn") if ("cdn" in sheet.lower() or nt) else "inv"
                docs.append(_doc(g, get("name"), typ, get("num"), get("date"), get("value"), get("taxable"), get("igst"), get("cgst"), get("sgst"),
                                 get("cess"), _yes(get("rcm")), str(get("itc")).strip().upper() not in ("N", "NO", "INELIGIBLE"), None, get("period")))
            return docs
    return []


def parse_table(raw: bytes, fname: str) -> list:
    low = fname.lower()
    if low.endswith(".csv"):
        import csv
        rows = list(csv.reader(io.StringIO(raw.decode("utf-8-sig", errors="ignore"))))
        return _sheet_docs(rows, "B2B")
    try:
        import openpyxl
        wb = openpyxl.load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
    except Exception:
        raise HTTPException(400, "Could not open this Excel file. Use the .xlsx downloaded from the GST portal, or a CSV.")
    docs = []
    for ws in wb.worksheets:
        name = ws.title.upper()
        if any(x in name for x in ("SUMMARY", "READ ME", "README", "ISD", "IMPG", "ECO", "TDS", "TCS")) and "B2B" not in name:
            continue
        if "(A)" in name or "AMEND" in name or name.endswith("A"):
            continue
        docs += _sheet_docs(list(ws.iter_rows(values_only=True)), ws.title)
    return docs


def months(f: str, t: str) -> list:
    y, m = map(int, f.split("-"))
    out = []
    while f"{y:04d}-{m:02d}" <= t and len(out) < 12:
        out.append(f"{y:04d}-{m:02d}")
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


async def _books(bid, gstins, f, t):
    """Purchase bills (inv) and debit notes (supplier credit notes, cn) from the books."""
    vs = await db.vouchers.find({"business_id": bid, "status": "active", "voucher_type": {"$in": ["purchase", "debit_note"]}}, NO_ID).to_list(50000)
    led = {l["id"]: l for l in await db.ledgers.find({"business_id": bid, "id": {"$in": list({v.get("party_ledger_id") for v in vs})}}, NO_ID).to_list(10000)}
    out = []
    for v in vs:
        p = led.get(v.get("party_ledger_id")) or {}
        g = (p.get("gstin") or "").upper()
        inside = f"{f}-01" <= v["date"] <= f"{t}-31"
        if not inside and g not in gstins:
            continue
        items = v.get("items") or []
        d = {"voucher_id": v["id"], "voucher_no": v["voucher_no"], "gstin": g, "name": p.get("name", v.get("party_name", "")), "type": "inv" if v["voucher_type"] == "purchase" else "cn",
             "num": v.get("reference_no") or "", "date": v["date"], "value": r2(v.get("amount")), "taxable": r2(sum(i.get("amount", 0) for i in items)),
             **{h: r2(sum(i.get(h, 0) for i in items)) for h in HEADS}, "in_period": inside}
        d["tax"] = r2(sum(d[h] for h in HEADS))
        if d["tax"] > 0 or g:
            out.append(d)
    return out


def _cmp(p, b):
    why = []
    if abs(p["taxable"] - b["taxable"]) > TOL:
        why.append(f"Taxable value differs by {r2(b['taxable'] - p['taxable']):,.2f}")
    if abs(p["tax"] - b["tax"]) > TOL:
        why.append(f"Tax differs by {r2(b['tax'] - p['tax']):,.2f}")
    if p["date"] and b["date"] and p["date"] != b["date"]:
        why.append(f"Date differs ({p['date']} in portal, {b['date']} in books)")
    if norm_num(p["num"]) != norm_num(b["num"]):
        why.append(f"Invoice number differs ({p['num']} in portal, {b['num'] or 'blank'} in books)")
    return why


def _target(p=None, b=None) -> str:
    return f"v:{b['voucher_id']}" if b else f"p:{p['gstin']}|{p['type']}|{norm_num(p['num'])}"


def reconcile(run: dict, books: list, flags: dict, ext: dict = None) -> dict:
    """ext: pending/approved 2A/2B drafts of this business keyed by target, so a re-uploaded period cannot hold or book twice."""
    portal = run["portal_docs"]
    links, acc, drafts, ext = run.get("links", {}), run.get("accepted", {}), run.get("drafts", {}), ext or {}
    bmap = {b["voucher_id"]: b for b in books}
    pk = defaultdict(list)
    for p in portal:
        pk[(p["gstin"], p["type"], norm_num(p["num"]))].append(p)
    bk = defaultdict(list)
    for b in books:
        if b["gstin"] and b["num"]:
            bk[(b["gstin"], b["type"], norm_num(b["num"]))].append(b)
    used, rows = set(), []

    def row(key, status, p=None, b=None, why=None, manual=False):
        rows.append({"key": key, "status": status, "portal": p, "books": b, "reasons": why or [], "manual": manual,
                     "diff": {"taxable": r2((b or {}).get("taxable", 0) - (p or {}).get("taxable", 0)), "tax": r2((b or {}).get("tax", 0) - (p or {}).get("tax", 0))},
                     "accepted": acc.get(key), "draft": drafts.get(key) if (drafts.get(key) or {}).get("status") in ("pending", "approved") else ext.get(_target(p, b)) or drafts.get(key), "flagged": bool(flags.get((p or b or {}).get("gstin")))})

    pending = []
    for p in portal:
        k = (p["gstin"], p["type"], norm_num(p["num"]))
        if len(pk[k]) > 1 and p is not pk[k][0]:
            row(p["key"], "duplicate", p, None, [f"Appears {len(pk[k])} times in the {run['kind']} file"])
            continue
        if p["key"] in links and links[p["key"]] in bmap and links[p["key"]] not in used:
            b = bmap[links[p["key"]]]
            used.add(b["voucher_id"])
            why = _cmp(p, b)
            row(p["key"], "mismatch" if why else "matched", p, b, why, True)
            continue
        cands = [b for b in bk.get(k, []) if b["voucher_id"] not in used]
        if cands:
            b = cands[0]
            used.add(b["voucher_id"])
            why = _cmp(p, b)
            row(p["key"], "mismatch" if why else "matched", p, b, why)
        else:
            pending.append(p)
    for p in pending:
        cand = [b for b in books if b["voucher_id"] not in used and b["gstin"] == p["gstin"] and b["type"] == p["type"]
                and abs(b["value"] - p["value"]) <= TOL and abs(b["taxable"] - p["taxable"]) <= TOL and b["voucher_id"] not in links.values()]
        if cand:
            b = cand[0]
            used.add(b["voucher_id"])
            row(p["key"], "mismatch", p, b, _cmp(p, b))
        else:
            row(p["key"], "missing_in_books", p, None, ["In the portal but no matching bill in the books"])
    for b in books:
        if b["voucher_id"] in used or not b["in_period"]:
            continue
        k = (b["gstin"], b["type"], norm_num(b["num"]))
        dup = len(bk.get(k, [])) > 1 and b["gstin"] and b["num"]
        why = [f"Entered {len(bk[k])} times in the books"] if dup else ["Supplier has no GSTIN in the ledger"] if not b["gstin"] else ["Not in the portal - supplier may not have filed GSTR-1"]
        row(f"b:{b['voucher_id']}", "duplicate" if dup else "missing_in_portal", None, b, why)
    return _summary(run, rows)


def _summary(run, rows):
    sgn = lambda d: -1 if d and d["type"] == "cn" else 1
    tax = lambda d: sgn(d) * d["tax"] if d else 0
    s = defaultdict(float)
    for r in rows:
        p, b = r["portal"], r["books"]
        if p and r["status"] != "duplicate":
            s["portal_itc" if p["itc"] else "portal_ineligible"] += tax(p)
        if b and b.get("in_period", True):
            s["books_itc"] += tax(b)
        held = (r.get("draft") or {}).get("action") == "hold" and (r.get("draft") or {}).get("status") == "approved"
        if r["status"] == "matched" or r["accepted"]:
            s["matched_itc"] += tax(b or p)
        elif r["status"] == "mismatch" and b:
            s["matched_itc"] += min(tax(b), tax(p))
            s["to_hold"] += max(0, tax(b) - tax(p))
        elif r["status"] == "missing_in_portal" and b:
            s["held_itc" if held else "to_hold"] += tax(b)
        elif r["status"] == "missing_in_books" and p and p["itc"]:
            s["claimable_not_booked"] += tax(p)
    counts = {k: sum(1 for r in rows if r["status"] == k) for k in STATUSES}
    sup = {}
    for r in rows:
        d = r["portal"] or r["books"]
        x = sup.setdefault(d["gstin"] or "-", {"gstin": d["gstin"], "name": d["name"], "flagged": r["flagged"], "portal_tax": 0.0, "books_tax": 0.0, **{k: 0 for k in STATUSES}})
        x[r["status"]] += 1
        x["portal_tax"] = r2(x["portal_tax"] + (tax(r["portal"]) if r["status"] != "duplicate" else 0))
        x["books_tax"] = r2(x["books_tax"] + (tax(r["books"]) if r["books"] and r["books"].get("in_period", True) else 0))
        x["name"] = x["name"] or d["name"]
    suppliers = sorted(sup.values(), key=lambda x: (-(x["mismatch"] + x["missing_in_books"] + x["missing_in_portal"] + x["duplicate"]), x["name"]))
    for x in suppliers:
        x["difference"] = r2(x["books_tax"] - x["portal_tax"])
    order = {k: i for i, k in enumerate(("mismatch", "missing_in_books", "missing_in_portal", "duplicate", "matched"))}
    rows.sort(key=lambda r: (order[r["status"]], (r["portal"] or r["books"])["name"].lower(), (r["portal"] or r["books"])["date"]))
    return {**{k: v for k, v in run.items() if k not in ("portal_docs", "_id")}, "rows": rows, "counts": counts, "suppliers": suppliers,
            "itc": {k: r2(s[k]) for k in ("portal_itc", "books_itc", "matched_itc", "to_hold", "held_itc", "claimable_not_booked", "portal_ineligible")}}


async def _flags(bid):
    return {f["gstin"]: f for f in await db.gst_recon_flags.find({"business_id": bid, "flagged": True}, NO_ID).to_list(5000)}


async def _run(rid, ctx):
    r = await db.gst_recon_runs.find_one({"id": rid, "business_id": ctx["business_id"]}, NO_ID)
    if not r:
        raise HTTPException(404, "Reconciliation not found")
    return clean(r)


async def _ext(bid) -> dict:
    ds = await db.voucher_drafts.find({"business_id": bid, "source": "gst_recon", "status": {"$in": ["pending", "approved"]}, "recon_target": {"$exists": True}},
                                      {"_id": 0, "id": 1, "status": 1, "recon_action": 1, "recon_target": 1, "voucher_no": 1, "recon_label": 1}).to_list(5000)
    return {d["recon_target"]: {"draft_id": d["id"], "action": d["recon_action"], "status": d["status"], "voucher_no": d.get("voucher_no", ""), "label": d["recon_label"]} for d in ds}


async def _view(run, bid):
    gst = {p["gstin"] for p in run["portal_docs"]}
    return reconcile(run, await _books(bid, gst, run["from_month"], run["to_month"]), await _flags(bid), await _ext(bid))


@router.post("/{bid}/upload")
async def upload(bid: str, kind: Literal["2A", "2B"] = Form(...), from_month: str = Form(..., pattern=MONTH_RE), to_month: str = Form(..., pattern=MONTH_RE),
                 file: UploadFile = File(...), ctx=Depends(rctx)):
    _w(ctx)
    if to_month < from_month or len(months(from_month, to_month)) > 3:
        raise HTTPException(400, "Choose one month or a quarter (up to 3 months), with the end month after the start month")
    raw = await file.read()
    if not raw or len(raw) > 15 * 1024 * 1024:
        raise HTTPException(400, "The file is empty or larger than 15 MB")
    name = file.filename or "file"
    rgstin = ""
    if name.lower().endswith(".json"):
        docs, rgstin = parse_json(raw)
    elif name.lower().endswith((".xlsx", ".xlsm", ".csv")):
        docs = parse_table(raw, name)
    else:
        raise HTTPException(400, "Upload the GSTR-2A/2B JSON or Excel (.xlsx) downloaded from the GST portal, or a CSV")
    if not docs:
        raise HTTPException(400, "No supplier invoices found in this file. Check that it is the GSTR-2A/2B download with the B2B sheet.")
    s = await db.settings.find_one({"business_id": ctx["business_id"]}, {"_id": 0, "gstin": 1}) or {}
    own = (s.get("gstin") or "").upper()
    if rgstin and own and rgstin.upper() != own:
        raise HTTPException(400, f"This return is for GSTIN {rgstin}, but this business's GSTIN is {own}")
    seen = defaultdict(int)
    for d in docs:
        base = f"{d['gstin']}|{d['type']}|{norm_num(d['num'])}"
        seen[base] += 1
        d["key"] = f"p:{base}|{seen[base]}"
    label = from_month if from_month == to_month else f"{from_month} to {to_month}"
    run = {"id": new_id(), "business_id": ctx["business_id"], "kind": kind, "from_month": from_month, "to_month": to_month, "period": label, "file_name": name[:120],
           "return_gstin": rgstin, "docs": len(docs), "portal_docs": docs, "links": {}, "accepted": {}, "drafts": {}, "uploaded_by": ctx["name"], "uploaded_at": now_iso()}
    await db.gst_recon_runs.insert_one({**run})
    await audit("gst_recon", run["id"], "upload", ctx, note=f"GSTR-{kind} {label}: {len(docs)} documents from {name}")
    return await _view(run, ctx["business_id"])


@router.get("/{bid}/runs")
async def runs(bid: str, ctx=Depends(rctx)):
    return clean(await db.gst_recon_runs.find({"business_id": ctx["business_id"]}, {"_id": 0, "portal_docs": 0}).sort("uploaded_at", -1).to_list(200))


@router.get("/{bid}/runs/{rid}")
async def get_run(bid: str, rid: str, ctx=Depends(rctx)):
    return await _view(await _run(rid, ctx), ctx["business_id"])


@router.delete("/{bid}/runs/{rid}")
async def del_run(bid: str, rid: str, ctx=Depends(rctx)):
    _w(ctx)
    r = await _run(rid, ctx)
    if any(d.get("status") == "pending" for d in r.get("drafts", {}).values()):
        raise HTTPException(400, "This reconciliation has entries waiting for approval. Approve or reject them first.")
    await db.gst_recon_runs.delete_one({"id": rid})
    await audit("gst_recon", rid, "delete", ctx, note=f"GSTR-{r['kind']} {r['period']}")
    return {"ok": True}


class LinkIn(BaseModel):
    key: str
    voucher_id: Optional[str] = None


@router.get("/{bid}/runs/{rid}/candidates")
async def candidates(bid: str, rid: str, key: str, ctx=Depends(rctx)):
    r = await _run(rid, ctx)
    p = next((d for d in r["portal_docs"] if d["key"] == key), None)
    if not p:
        raise HTTPException(404, "Row not found")
    view = await _view(r, ctx["business_id"])
    taken = {x["books"]["voucher_id"] for x in view["rows"] if x["books"] and x["portal"] and x["key"] != key}
    bs = [b for b in await _books(ctx["business_id"], {p["gstin"]}, r["from_month"], r["to_month"]) if b["voucher_id"] not in taken and b["type"] == p["type"]]
    bs.sort(key=lambda b: (b["gstin"] != p["gstin"], abs(b["value"] - p["value"])))
    return bs[:30]


@router.post("/{bid}/runs/{rid}/link")
async def link(bid: str, rid: str, body: LinkIn, ctx=Depends(rctx)):
    _w(ctx)
    r = await _run(rid, ctx)
    if not any(d["key"] == body.key for d in r["portal_docs"]):
        raise HTTPException(404, "Row not found")
    if body.voucher_id:
        v = await db.vouchers.find_one({"id": body.voucher_id, "business_id": ctx["business_id"], "status": "active", "voucher_type": {"$in": ["purchase", "debit_note"]}}, NO_ID)
        if not v:
            raise HTTPException(400, "Pick an active purchase bill or debit note")
        if body.voucher_id in {x for k, x in r.get("links", {}).items() if k != body.key}:
            raise HTTPException(400, f"{v['voucher_no']} is already linked to another portal document")
        await db.gst_recon_runs.update_one({"id": rid}, {"$set": {f"links.{_k(body.key)}": body.voucher_id}})
        await audit("gst_recon", rid, "link", ctx, note=f"{body.key} -> {v['voucher_no']}")
    else:
        await db.gst_recon_runs.update_one({"id": rid}, {"$unset": {f"links.{_k(body.key)}": ""}})
        await audit("gst_recon", rid, "unlink", ctx, note=body.key)
    return await _view(await _run(rid, ctx), ctx["business_id"])


def _k(key: str) -> str:
    if "." in key or key.startswith("$"):
        raise HTTPException(400, "Bad row key")
    return key


class AcceptIn(BaseModel):
    key: str
    accept: bool = True
    note: str = Field("", max_length=300)


@router.post("/{bid}/runs/{rid}/accept")
async def accept(bid: str, rid: str, body: AcceptIn, ctx=Depends(rctx)):
    _w(ctx)
    await _run(rid, ctx)
    if body.accept:
        await db.gst_recon_runs.update_one({"id": rid}, {"$set": {f"accepted.{_k(body.key)}": {"note": body.note.strip(), "by": ctx["name"], "at": now_iso()}}})
    else:
        await db.gst_recon_runs.update_one({"id": rid}, {"$unset": {f"accepted.{_k(body.key)}": ""}})
    await audit("gst_recon", rid, "accept" if body.accept else "unaccept", ctx, note=f"{body.key} {body.note}".strip())
    return await _view(await _run(rid, ctx), ctx["business_id"])


class FlagIn(BaseModel):
    gstin: str = Field(pattern=r"^\d{2}[A-Z0-9]{13}$")
    flagged: bool = True
    note: str = Field("", max_length=300)


@router.post("/{bid}/flags")
async def flag(bid: str, body: FlagIn, ctx=Depends(rctx)):
    _w(ctx)
    await db.gst_recon_flags.update_one({"business_id": ctx["business_id"], "gstin": body.gstin},
                                        {"$set": {"flagged": body.flagged, "note": body.note.strip(), "by": ctx["name"], "at": now_iso()}}, upsert=True)
    await audit("gst_recon", body.gstin, "flag" if body.flagged else "unflag", ctx, note=body.note)
    return {"ok": True}


@router.get("/{bid}/flags")
async def flags(bid: str, ctx=Depends(rctx)):
    return list((await _flags(ctx["business_id"])).values())


@router.get("/{bid}/ledgers")
async def ledgers(bid: str, ctx=Depends(rctx)):
    ls = await db.ledgers.find({"business_id": ctx["business_id"], "active": True, "group": {"$in": ["sundry_creditors", "purchase", "direct_expense", "indirect_expense", "fixed_assets"]}},
                               {"_id": 0, "id": 1, "name": 1, "group": 1, "gstin": 1}).sort("name", 1).to_list(5000)
    return ls


class ProposeIn(BaseModel):
    key: str
    action: Literal["book", "hold"]
    party_ledger_id: Optional[str] = None
    account_ledger_id: Optional[str] = None
    date: Optional[str] = None


async def _supplier(bid, p, ctx):
    led = await db.ledgers.find_one({"business_id": bid, "active": True, "gstin": p["gstin"], "group": "sundry_creditors"}, NO_ID)
    if led:
        return led
    name = (p["name"] or p["gstin"])[:80]
    for n in range(20):
        nm = name if n == 0 else f"{name} ({p['gstin'][-4:]}{'' if n == 1 else n})"
        if not await db.ledgers.find_one({"business_id": bid, "name_lower": nm.lower()}):
            break
    led = {"id": new_id(), "business_id": bid, "name": nm, "name_lower": nm.lower(), "group": "sundry_creditors", "opening_balance": 0, "opening_type": "Cr",
           "system_key": None, "gstin": p["gstin"], "state": "", "phone": "", "email": "", "address": "", "active": True, "created_at": now_iso()}
    await db.ledgers.insert_one({**led})
    await audit("ledger", led["id"], "create", ctx, note=f"Supplier created from GSTR reconciliation ({p['gstin']})")
    return led


@router.post("/{bid}/runs/{rid}/propose")
async def propose(bid: str, rid: str, body: ProposeIn, ctx=Depends(rctx)):
    """Prepare a voucher and send it to the approval queue - it posts only after an admin approves."""
    _w(ctx)
    from accounting import Entry, Item, VoucherIn
    from routes_vouchers import _fy_for, _prepare
    import approvals
    bid_ = ctx["business_id"]
    run = await _run(rid, ctx)
    row = next((r for r in (await _view(run, bid_))["rows"] if r["key"] == body.key), None)
    if not row:
        raise HTTPException(404, "Row not found")
    if (row.get("draft") or {}).get("status") in ("pending", "approved"):
        raise HTTPException(400, f"An entry for this document is already waiting for approval or posted{' (' + row['draft']['label'] + ')' if row['draft'].get('label') else ''}")
    if body.action == "book":
        p = row["portal"]
        if row["status"] != "missing_in_books" or not p:
            raise HTTPException(400, "Only documents missing in the books can be booked from here")
        if not body.account_ledger_id:
            raise HTTPException(400, "Choose the purchase or expense ledger")
        acc = await db.ledgers.find_one({"id": body.account_ledger_id, "business_id": bid_, "active": True}, NO_ID)
        if not acc or acc["group"] not in ("purchase", "direct_expense", "indirect_expense", "fixed_assets"):
            raise HTTPException(400, "Choose a purchase, expense or fixed asset ledger")
        party = await db.ledgers.find_one({"id": body.party_ledger_id, "business_id": bid_, "active": True}, NO_ID) if body.party_ledger_id else await _supplier(bid_, p, ctx)
        if not party:
            raise HTTPException(400, "Supplier ledger not found")
        dt = body.date or p["date"]
        items = [Item(description=f"As per GSTR-{run['kind']} {p['num']}", qty=1, rate=r_["txval"], gst_rate=r_["rt"]) for r_ in p["rates"] if r_["txval"] > 0] or \
                [Item(description=f"As per GSTR-{run['kind']} {p['num']}", qty=1, rate=p["taxable"], gst_rate=_rate(p["taxable"], p["tax"]))]
        v = VoucherIn(voucher_type="purchase" if p["type"] == "inv" else "debit_note", date=dt, reference_no=p["num"], party_ledger_id=party["id"], account_ledger_id=acc["id"],
                      gst_type="inter" if p["igst"] > 0 else "intra" if p["tax"] > 0 else "none", items=items,
                      narration=f"{p['name']} {p['num']} booked from GSTR-{run['kind']} {run['period']}")
    else:
        b = row["books"]
        if row["status"] not in ("missing_in_portal", "mismatch") or not b or b["tax"] <= 0:
            raise HTTPException(400, "ITC can be held only for bills missing in the portal or with a tax difference")
        amt = b["tax"] if row["status"] == "missing_in_portal" else r2(row["diff"]["tax"])
        if amt <= 0:
            raise HTTPException(400, "Nothing to hold - the books do not claim more tax than the portal shows")
        from fa_tax import ensure_ledger
        hold = await ensure_ledger(bid_, "itc_hold")
        gl = {l["system_key"]: l["id"] for l in await db.ledgers.find({"business_id": bid_, "system_key": {"$in": list(HEADS)}}, NO_ID).to_list(10)}
        split = {h: b[h] for h in HEADS if b[h] > 0}
        tot = sum(split.values()) or 1
        cr, left = [], amt
        for i, (h, x) in enumerate(split.items()):
            part = left if i == len(split) - 1 else r2(amt * x / tot)
            left = r2(left - part)
            if h not in gl:
                raise HTTPException(400, f"{h.upper()} ledger not found")
            cr.append(Entry(ledger_id=gl[h], credit=part))
        import calendar
        y, m = map(int, run["to_month"].split("-"))
        dt = body.date or (f"{run['to_month']}-{calendar.monthrange(y, m)[1]:02d}" if run["to_month"] < now_iso()[:7] else now_iso()[:10])
        v = VoucherIn(voucher_type="journal", date=dt, entries=[Entry(ledger_id=hold["id"], debit=amt)] + cr,
                      narration=f"ITC on hold - {b['name']} {b['num'] or b['voucher_no']} ({b['voucher_no']}) not matched in GSTR-{run['kind']} {run['period']}")
    await _fy_for(v.date, bid_)
    data = await _prepare(v, bid_)
    res = await approvals.submit(ctx, v, data, extra={"source": "gst_recon", "recon_run_id": rid, "recon_key": body.key, "recon_action": body.action,
                                                     "recon_target": _target(row["portal"] if body.action == "book" else None, row["books"] if body.action == "hold" else None), "recon_label": f"GSTR-{run['kind']} {run['period']}"})
    await db.gst_recon_runs.update_one({"id": rid}, {"$set": {f"drafts.{_k(body.key)}": {"draft_id": res["draft"]["id"], "action": body.action, "status": "pending", "at": now_iso()}}})
    await audit("gst_recon", rid, f"propose_{body.action}", ctx, note=f"{body.key} sent for approval")
    return res


async def on_decided(d: dict, status: str, voucher_no: str = ""):
    await db.gst_recon_runs.update_one({"id": d["recon_run_id"], f"drafts.{d['recon_key']}.draft_id": d["id"]},
                                       {"$set": {f"drafts.{d['recon_key']}.status": status, f"drafts.{d['recon_key']}.voucher_no": voucher_no}})
