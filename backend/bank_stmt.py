"""CA Clients -> Client Profile -> Bank Statement Upload, review, auto ledgers, posting and reconciliation."""
import difflib
import hashlib
import re
from datetime import date, timedelta
from typing import List, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field

from accounting import CASH_BANK, GROUP_MAP, BillRef, VoucherIn, Entry
from auth import ANY
from bank_parse import BANKS, bank_list, read_statement
import bank_instr
from db import db, NO_ID, new_id, now_iso, audit, clean

router = APIRouter(prefix="/api/ca")
AUTO_OK = 0.75
STOP = {"upi", "neft", "imps", "rtgs", "trf", "to", "by", "cr", "dr", "transfer", "inb", "ib", "mob", "ach", "nach", "payment", "from", "ref", "the",
        "pvt", "ltd", "bank", "india", "sbin", "hdfc", "icic", "utib", "kkbk", "paytm", "ybl", "okaxis", "oksbi", "okicici", "okhdfcbank", "apl", "ibl"}
RULES = [  # (regex, side, category, ledger name, group, confidence)
    (r"\b(sms|chrg|charges?|chgs|fee|annual fee|amc|min bal|non maint|gst on|service charge|debit card|atm fee|commission)\b", "out", "bank_charges", "Bank Charges", "indirect_expense", 0.9),
    (r"\b(int\.?\s?pd|interest paid|int pd|interest credit|int\.?\s?cr|sb int|interest)\b", "in", "interest", "Interest Received", "indirect_income", 0.9),
    (r"\b(int\.?\s?coll|interest on (od|cc|loan)|loan int|od int)\b", "out", "interest", "Interest Paid", "indirect_expense", 0.85),
    (r"\b(atm wdl|atm|cash wdl|cash withdrawal|self chq|cash paid)\b", "out", "cash_withdrawal", "Cash", "cash", 0.9),
    (r"\b(cash dep|cash deposit|by cash|cdm)\b", "in", "cash_deposit", "Cash", "cash", 0.9),
    (r"\b(salary|sal for|wages|payroll)\b", "out", "salary", "Salary", "indirect_expense", 0.8),
    (r"\b(rent)\b", "out", "rent", "Rent", "indirect_expense", 0.75),
    (r"\b(gst|cbdt|tds|tax payment|challan|itns|cbic)\b", "out", "tax_payment", "Taxes Paid", "duties_taxes", 0.7),
    (r"\b(electricity|power bill|bescom|mseb|tneb|telephone|airtel|jio|broadband)\b", "out", "utilities", "Electricity & Telephone", "indirect_expense", 0.75),
    (r"\b(self|own a/?c|own account|sweep)\b", "both", "transfer", None, "bank", 0.6),
]


class EditIn(BaseModel):
    date: Optional[str] = None
    description: Optional[str] = None
    debit: Optional[float] = Field(None, ge=0)
    credit: Optional[float] = Field(None, ge=0)
    category: Optional[str] = None
    ledger_id: Optional[str] = None
    new_ledger: Optional[dict] = None
    splits: Optional[List[dict]] = None
    match: Optional[dict] = None
    notes: Optional[str] = None
    reason: str = ""


class IdsIn(BaseModel):
    ids: List[str] = []


class ReasonIn(BaseModel):
    reason: str = Field(min_length=3, max_length=300)


class MatchIn(BaseModel):
    txn_id: str
    voucher_id: Optional[str] = None


async def client_ctx(bid: str, user=Depends(ANY)) -> dict:
    home = user.get("home_business_id") or user["business_id"]
    if bid == user["business_id"]:
        # own books (Smart Accounting page) or the client the CA is working in: the signed-in role applies
        return {**user, "business_id": bid, "home_business_id": home, "own_books": True}
    m = await db.memberships.find_one({"user_id": user["id"], "business_id": bid}, NO_ID)
    if not m:
        raise HTTPException(403, "You do not have access to this client")
    return {**user, "business_id": bid, "role": m["role"], "home_business_id": home}


def _w(ctx):
    if ctx["role"] == "viewer":
        raise HTTPException(403, "Viewers can only look at bank statements")


def party_name(desc: str) -> str:
    parts = [p.strip() for p in re.split(r"[/\-|:*]|\s{2,}", desc or "") if p.strip()]
    best = ""
    for p in parts:
        if "@" in p or sum(c.isdigit() for c in p) > 0.6 * max(1, len(p.replace(" ", ""))):
            continue
        w = [x for x in re.findall(r"[A-Za-z][A-Za-z0-9&.]*", p) if x.lower() not in STOP and len(x) > 1 and not re.fullmatch(r"[A-Z]{4}0[A-Z0-9]{6}", x.upper())]
        cand = " ".join(w)
        if len(cand) > len(best):
            best = cand
    return best.title()[:60]


GENERIC_PATTERNS = {"pay", "payment", "inv", "invoice", "transfer", "trf", "neft", "upi", "imps", "rtgs", "cr", "dr", "by", "to", "misc", "others", "deposit", "withdrawal"}


def useful_pattern(pat: str) -> bool:
    words = [w for w in pat.split() if w not in GENERIC_PATTERNS]
    return len("".join(words)) >= 4


def pattern_of(desc: str) -> str:
    n = party_name(desc)
    return (n or " ".join(re.sub(r"[^a-z ]", " ", (desc or "").lower()).split()[:4])).lower().strip()


def _utr(desc: str, ref: str):
    t = f"{desc} {ref}".upper()
    cands = [m for m in re.findall(r"\b([A-Z]{4}[RNH0-9][0-9A-Z]{8,18})\b", t) if sum(c.isdigit() for c in m) >= 6]
    utr = cands[0] if cands else (re.search(r"(?:UPI|IMPS|UTR)\D{0,6}(\d{12})\b", t) or [None, ""])[1]
    chq = (re.search(r"\b(?:CHQ|CHEQUE|CLG)\D{0,6}(\d{6})\b", t) or [None, ""])[1] or (ref if re.fullmatch(r"\d{6}", ref or "") else "")
    return utr, chq


def _hash(bid, r) -> str:
    key = f"{bid}|{r['date']}|{r['debit']:.2f}|{r['credit']:.2f}|{re.sub(r'[^a-z0-9]', '', r['description'].lower())[:40]}|{r.get('ref', '')}|{r.get('balance')}"
    return hashlib.sha1(key.encode()).hexdigest()


async def _ledgers(bid):
    return await db.ledgers.find({"business_id": bid, "active": True}, NO_ID).to_list(10000)


def _find(ledgers, name, groups=None):
    nl = (name or "").lower().strip()
    pool = [x for x in ledgers if not groups or x["group"] in groups]
    exact = next((x for x in pool if x["name"].lower() == nl), None)
    if exact or not nl:
        return exact, 1.0 if exact else 0
    best = max(pool, key=lambda x: difflib.SequenceMatcher(None, nl, x["name"].lower()).ratio(), default=None)
    r = difflib.SequenceMatcher(None, nl, best["name"].lower()).ratio() if best else 0
    return (best, r) if r >= 0.82 else (None, r)


def _compact_rx(rx: str) -> str:
    return rx.replace(r"\b", "").replace(r"\s?", "").replace(r"\s", "").replace(r"\.?", "").replace(r"\.", "").replace(" ", "").replace("/?", "").replace("-", "")


async def _suggest(bid, t, ledgers, maps, open_inv, open_bills, bank_ledger_id):
    inflow, amt, desc = t["credit"] > 0, t["credit"] or t["debit"], t["description"]
    low, pname, pat = desc.lower(), party_name(desc), pattern_of(desc)
    s = {"ledger_id": None, "new_ledger": None, "confidence": 0.2, "reason": "", "category": "other_income" if inflow else "other_expense", "match": None}
    merged = " " not in desc.strip() or len(desc) / max(1, desc.count(" ")) > 15
    compact = re.sub(r"[^a-z]", "", low)
    hit_rule = lambda rx: re.search(rx, low) or (merged and re.search(_compact_rx(rx), compact))
    mapped = next((x for x in ledgers if useful_pattern(pat) and pat in maps and x["id"] == maps[pat]), None)
    for rx, side, cat, lname, grp, conf in RULES:
        if (side == "both" or (side == "in") == inflow) and hit_rule(rx):
            if grp == "bank":
                other = next((x for x in ledgers if x["group"] == "bank" and x["id"] != bank_ledger_id), None)
                if other:
                    s.update(ledger_id=other["id"], confidence=conf, category=cat, reason="Looks like a transfer between own bank accounts")
                break
            led = next((x for x in ledgers if x["group"] == "cash"), None) if grp == "cash" else _find(ledgers, lname, [grp])[0]
            s.update(category=cat, confidence=conf, reason=f"Recognised as {cat.replace('_', ' ')}",
                     ledger_id=led["id"] if led else None, new_ledger=None if led else {"name": lname, "group": grp})
            break
    if mapped:
        s.update(ledger_id=mapped["id"], new_ledger=None, confidence=0.95, reason=f"Remembered from an earlier approval ({pat})",
                 category="customer_receipt" if mapped["group"] == "sundry_debtors" else "supplier_payment" if mapped["group"] == "sundry_creditors" else s["category"])
    ref = _ref_hit(desc, open_inv if inflow else open_bills, amt)
    if ref:
        s.update(ledger_id=ref["ledger_id"], new_ledger=None, confidence=0.97, category="customer_receipt" if inflow else "supplier_payment",
                 match={"type": ref["type"], "id": ref["id"], "number": ref["number"], "ledger_id": ref["ledger_id"]},
                 reason=f"{'Invoice' if inflow else 'Bill'} {ref['number']} of {ref['party']} is quoted in the bank narration (UPI / reference)")
        return s
    if True:
        pool = [x for x in (open_inv if inflow else open_bills) if not mapped or x["ledger_id"] == mapped["id"]]
        hit = next((x for x in pool if abs(x["balance"] - amt) < 0.01 and (not pname or difflib.SequenceMatcher(None, pname.lower(), x["party"].lower()).ratio() > 0.5)), None) \
            or next((x for x in pool if abs(x["balance"] - amt) < 0.01), None)
        if hit:
            named = pname and difflib.SequenceMatcher(None, pname.lower(), hit["party"].lower()).ratio() > 0.5
            s.update(ledger_id=hit["ledger_id"], new_ledger=None, confidence=0.95 if mapped else 0.9 if named else 0.7, category="customer_receipt" if inflow else "supplier_payment",
                     match={"type": hit["type"], "id": hit["id"], "number": hit["number"], "ledger_id": hit["ledger_id"]}, reason=f"Amount matches {'invoice' if inflow else 'bill'} {hit['number']} of {hit['party']}")
    if s["confidence"] < 0.8 and pname:
        led, r = _find(ledgers, pname, ["sundry_debtors"] if inflow else ["sundry_creditors"])
        led, r = (led, r) if led else _find(ledgers, pname)
        if led:
            s.update(ledger_id=led["id"], new_ledger=None, confidence=round(0.6 + 0.3 * r, 2), reason=f"Name matches ledger {led['name']}",
                     category="customer_receipt" if led["group"] == "sundry_debtors" else "supplier_payment" if led["group"] == "sundry_creditors" else s["category"])
        elif not s["ledger_id"] and not s["new_ledger"]:
            s.update(new_ledger={"name": pname, "group": "sundry_debtors" if inflow else "sundry_creditors"}, confidence=0.45,
                     category="customer_receipt" if inflow else "supplier_payment", reason="New party - a ledger will be created on approval")
    if not s["ledger_id"] and not s["new_ledger"]:
        sus = _find(ledgers, "Suspense")[0]
        s.update(ledger_id=sus["id"] if sus else None, new_ledger=None if sus else {"name": "Suspense", "group": "current_liabilities"}, confidence=0.2,
                 reason="Could not classify - please choose a ledger")
    return s


async def _open_docs(bid):
    inv = [{"type": "erp_invoice", "id": i["id"], "number": i["number"], "party": i["client_name"], "ledger_id": i["client_ledger_id"], "balance": i.get("balance", 0)}
           for i in await db.erp_invoices.find({"business_id": bid, "status": "finalized", "balance": {"$gt": 0.005}}, NO_ID).to_list(5000)]
    bills = []
    for b in await db.erp_bills.find({"business_id": bid, "status": "posted"}, NO_ID).to_list(5000):
        bal = round(b["totals"]["total"] - b.get("paid", 0), 2)
        if bal > 0.005:
            bills.append({"type": "erp_bill", "id": b["id"], "number": b.get("vendor_invoice_no") or b.get("number", ""), "party": b.get("vendor_name", ""),
                          "ledger_id": b.get("vendor_ledger_id"), "balance": bal})
    # Round 37 P5 Part 4: open sales invoices from the books, so a UPI QR payment (note = invoice no.) can be matched
    from reminders import outstanding_bills
    nos = {}
    async for v in db.vouchers.find({"business_id": bid, "voucher_type": "sales", "status": "active"}, {"_id": 0, "id": 1, "invoice_no": 1, "voucher_no": 1}):
        nos[v["id"]] = v.get("invoice_no") or v["voucher_no"]
    for p in await outstanding_bills(bid, "9999-12-31"):
        for b in p["bills"]:
            if b.get("voucher_id") in nos and b["pending"] > 0.005:
                inv.append({"type": "sales_voucher", "id": b["voucher_id"], "number": nos[b["voucher_id"]], "party": p["name"], "ledger_id": p["ledger_id"], "balance": b["pending"]})
    return inv, [b for b in bills if b["ledger_id"]]


def _ref_hit(desc: str, docs: list, amt: float):
    """Invoice number quoted in the bank narration (UPI QR note / reference), with an amount up to the open balance."""
    toks = [t for t in re.split(r"[^A-Z0-9]+", desc.upper()) if t]
    # whole-token match only: the key must equal one token or a run of adjacent tokens (INV-2026-0042), never part of a UPI RRN
    runs = {"".join(toks[i:j]) for i in range(len(toks)) for j in range(i + 1, min(i + 5, len(toks)) + 1)}
    best = None
    for d in docs:
        key = re.sub(r"[^A-Z0-9]", "", str(d["number"]).upper())
        if len(key) >= 4 and key in runs and amt <= d["balance"] + 0.01 and (not best or len(key) > len(best[1])):
            best = (d, key)
    if best:
        best[0]["balance"] = round(best[0]["balance"] - amt, 2)  # later credits in the same upload see what is still open
    return best[0] if best else None


def _validate(rows, meta):
    issues = []
    for i in range(1, len(rows)):
        a, b = rows[i - 1], rows[i]
        if a["balance"] is not None and b["balance"] is not None and abs(round(a["balance"] + b["credit"] - b["debit"], 2) - b["balance"]) > 0.05:
            issues.append(f"Row {i + 1} ({b['date']}): balance {b['balance']:,.2f} does not follow from the previous balance {a['balance']:,.2f}")
    first = rows[0] if rows else None
    opening = round(first["balance"] - first["credit"] + first["debit"], 2) if first and first["balance"] is not None else meta.get("opening")
    closing = next((r["balance"] for r in reversed(rows) if r["balance"] is not None), meta.get("closing"))
    tdr, tcr = round(sum(r["debit"] for r in rows), 2), round(sum(r["credit"] for r in rows), 2)
    if opening is not None and closing is not None and abs(opening + tcr - tdr - closing) > 0.05:
        issues.append(f"Opening {opening:,.2f} + credits {tcr:,.2f} - debits {tdr:,.2f} does not equal closing {closing:,.2f}")
    if meta.get("opening") is not None and opening is not None and abs(meta["opening"] - opening) > 0.05:
        issues.append(f"Opening balance printed on the statement ({meta['opening']:,.2f}) differs from the first row ({opening:,.2f})")
    return {"ok": not issues, "issues": issues[:50], "opening": opening, "closing": closing, "total_debit": tdr, "total_credit": tcr}


@router.get("/banks")
async def banks(user=Depends(ANY)):
    return bank_list()


@router.get("/clients/{bid}/profile")
async def profile(ctx=Depends(client_ctx)):
    from ca import _summary
    bid = ctx["business_id"]
    s = await _summary(bid, ctx["role"], ctx["business_id"])
    led = await _ledgers(bid)
    st = await db.bank_statements.count_documents({"business_id": bid})
    pend = await db.bank_txns.count_documents({"business_id": bid, "status": "pending"})
    return {**s, "bank_ledgers": [{"id": x["id"], "name": x["name"]} for x in led if x["group"] == "bank"], "statements": st, "pending_review": pend,
            "auto_ledgers": [clean(x) for x in led if x.get("auto_from_bank")]}


@router.get("/clients/{bid}/bank/instructions")
async def saved_instructions(ctx=Depends(client_ctx)):
    s = await db.bank_instructions.find_one({"business_id": ctx["business_id"]}, NO_ID) or {}
    return {"text": s.get("text", ""), "examples": bank_instr.EXAMPLES}


@router.delete("/clients/{bid}/bank/instructions")
async def clear_instructions(ctx=Depends(client_ctx)):
    _w(ctx)
    await db.bank_instructions.delete_one({"business_id": ctx["business_id"]})
    await audit("bank_instructions", ctx["business_id"], "clear", ctx)
    return {"ok": True}


@router.post("/clients/{bid}/bank/instructions/preview")
async def preview_instructions(body: dict, ctx=Depends(client_ctx)):
    p = bank_instr.parse(str(body.get("text", ""))[:4000])
    return {"rules": [{k: r.get(k) for k in ("line", "action", "keyword", "side", "ledger", "group")} for r in p["rules"]], "match_days": p["date_days"],
            "not_understood": p["not_understood"]}


@router.get("/clients/{bid}/bank/ledgers")
async def client_ledgers(ctx=Depends(client_ctx)):
    return [{"id": x["id"], "name": x["name"], "group": x["group"], "group_name": GROUP_MAP.get(x["group"], {}).get("name", x["group"]), "auto": bool(x.get("auto_from_bank"))}
            for x in sorted(await _ledgers(ctx["business_id"]), key=lambda x: x["name"].lower())]


@router.post("/clients/{bid}/bank/statements")
async def upload(file: UploadFile = File(...), bank_key: str = Form(...), bank_ledger_id: str = Form(""), instructions: str = Form(""), save_instructions: bool = Form(False),
                 ctx=Depends(client_ctx)):
    _w(ctx)
    bid = ctx["business_id"]
    if bank_key not in BANKS:
        raise HTTPException(400, "Select the bank first")
    if len(instructions) > 4000:
        raise HTTPException(400, "Keep the instructions under 4000 characters")
    ins = bank_instr.parse(instructions)
    tol = 3 if ins["date_days"] is None else ins["date_days"]
    data = await file.read()
    if len(data) > 15 * 1024 * 1024:
        raise HTTPException(400, "Statement file must be under 15 MB")
    try:
        res = read_statement(data, file.filename or "", bank_key)
    except ValueError as e:
        raise HTTPException(400, str(e))
    except Exception as e:
        raise HTTPException(400, f"Could not read this file ({type(e).__name__}). Check it is a real {BANKS[bank_key][0]} statement.")
    rows = res["rows"]
    if not rows:
        raise HTTPException(400, "No transactions found in this file. Try the Excel/CSV download from net banking, or a clearer scan.")
    if len(rows) > 1 and rows[0]["date"] > rows[-1]["date"]:
        rows.reverse()
    ledgers = await _ledgers(bid)
    bank_led = next((x for x in ledgers if x["id"] == bank_ledger_id and x["group"] == "bank"), None)
    if not bank_led:
        bname = f"{BANKS[bank_key][0] if bank_key != 'other' else 'Bank'}{' A/c ' + res['meta']['account_no'][-4:] if res['meta'].get('account_no') else ''}"
        bank_led = _find(ledgers, bname, ["bank"])[0] or await _mk_ledger(ctx, bname, "bank", ledgers)
    val = _validate(rows, res["meta"])
    # own books: never change opening balances just by uploading (it would unbalance the trial balance); CA client books keep the old behaviour
    if not ctx.get("own_books") and bank_led.get("auto_from_bank") and val["opening"] is not None \
            and not await db.vouchers.count_documents({"business_id": bid, "entries.ledger_id": bank_led["id"]}) and not bank_led.get("opening_balance"):
        ob = val["opening"]
        await db.ledgers.update_one({"id": bank_led["id"]}, {"$set": {"opening_balance": abs(ob), "opening_type": "Dr" if ob >= 0 else "Cr"}})
    sid = new_id()
    maps = {m["pattern"]: m["ledger_id"] for m in await db.bank_mappings.find({"business_id": bid}, NO_ID).to_list(20000)}
    inv, bills = await _open_docs(bid)
    seen = {}
    book = await db.vouchers.find({"business_id": bid, "status": "active", "entries.ledger_id": bank_led["id"],
                                   "date": {"$gte": (date.fromisoformat(rows[0]["date"]) - timedelta(days=tol)).isoformat(),
                                            "$lte": (date.fromisoformat(rows[-1]["date"]) + timedelta(days=tol)).isoformat()}}, NO_ID).to_list(20000)
    docs = []
    for i, r in enumerate(rows):
        h = _hash(bid, r)
        prev = seen.get(h) or await db.bank_txns.find_one({"business_id": bid, "hash": h, "status": {"$nin": ["rejected"]}}, {"_id": 0, "id": 1})
        utr, chq = _utr(r["description"], r.get("ref", ""))
        amt, inflow = r["credit"] or r["debit"], r["credit"] > 0
        bm = next((v for v in book if not v.get("bank_txn_id") and any(e["ledger_id"] == bank_led["id"] and abs((e["debit"] if inflow else e["credit"]) - amt) < 0.01 for e in v["entries"])
                   and abs((date.fromisoformat(v["date"]) - date.fromisoformat(r["date"])).days) <= tol), None)
        t = {"id": new_id(), "business_id": bid, "statement_id": sid, "seq": i + 1, **r, "ref": r.get("ref", ""), "utr": utr, "cheque": chq,
             "direction": "in" if inflow else "out", "hash": h, "duplicate_of": (prev or {}).get("id") if isinstance(prev, dict) else prev,
             "book_match_voucher_id": bm["id"] if bm else None, "book_match_no": bm["voucher_no"] if bm else "", "status": "pending", "notes": "", "docs": [],
             "confirmed": False, "history": [], "voucher_id": None, "created_at": now_iso()}
        t["suggestion"] = await _suggest(bid, t, ledgers, maps, inv, bills, bank_led["id"])
        rule = bank_instr.apply(t, ins["rules"], ledgers, _find)
        if rule:
            t["instruction"] = rule["line"]
        t["original"] = {k: r[k] for k in ("date", "description", "debit", "credit", "balance")}
        seen[h] = t["id"]
        docs.append(t)
    st = {"id": sid, "business_id": bid, "bank_key": bank_key, "bank_name": BANKS[bank_key][0], "bank_ledger_id": bank_led["id"], "bank_ledger_name": bank_led["name"],
          "file_name": file.filename, "layout": res["layout"], "method": res["method"], **{k: res["meta"].get(k, "") for k in ("account_no", "ifsc", "holder")},
          "period_from": rows[0]["date"], "period_to": rows[-1]["date"], "count": len(rows), "validation": val,
          "duplicates": sum(bool(d["duplicate_of"]) for d in docs), "uploaded_by": ctx["name"], "created_at": now_iso(),
          "instructions": {"text": instructions.strip(), "rules": [{k: r[k] for k in ("line", "action", "count")} for r in ins["rules"]],
                           "not_understood": ins["not_understood"], "match_days": tol}}
    await db.bank_statements.insert_one({**st})
    if docs:
        await db.bank_txns.insert_many([{**d} for d in docs])
    if save_instructions and instructions.strip():
        await db.bank_instructions.update_one({"business_id": bid}, {"$set": {"business_id": bid, "text": instructions.strip(), "by": ctx["name"], "at": now_iso()}}, upsert=True)
    await audit("bank_statement", sid, "upload", ctx, note=f"{st['bank_name']} {file.filename}: {len(rows)} rows via {res['method']} ({res['layout']})"
                + (f"; {len(ins['rules'])} instruction(s)" if ins["rules"] else ""))
    return clean(st)


async def _mk_ledger(ctx, name, group, ledgers=None):
    if group not in GROUP_MAP:
        raise HTTPException(400, "Choose a valid ledger group")
    name = re.sub(r"\s+", " ", name or "").strip()[:120]
    if not name:
        raise HTTPException(400, "Enter a ledger name")
    ex = await db.ledgers.find_one({"business_id": ctx["business_id"], "name_lower": name.lower(), "active": True}, NO_ID)
    if ex:
        return ex
    from routes_ledgers import LedgerIn, create_ledger
    led = await create_ledger(LedgerIn(name=name, group=group), user=ctx)
    await db.ledgers.update_one({"id": led["id"]}, {"$set": {"auto_from_bank": True}})
    return {**led, "auto_from_bank": True}


@router.get("/clients/{bid}/bank/statements")
async def statements(ctx=Depends(client_ctx)):
    rows = await db.bank_statements.find({"business_id": ctx["business_id"]}, NO_ID).sort("created_at", -1).to_list(500)
    for r in rows:
        r["by_status"] = {s: await db.bank_txns.count_documents({"statement_id": r["id"], "status": s}) for s in ("pending", "posted", "rejected")}
    return [clean(r) for r in rows]


@router.get("/clients/{bid}/bank/statements/{sid}")
async def statement(sid: str, ctx=Depends(client_ctx)):
    st = await db.bank_statements.find_one({"id": sid, "business_id": ctx["business_id"]}, NO_ID)
    if not st:
        raise HTTPException(404, "Statement not found")
    return {**clean(st), "txns": await db.bank_txns.find({"statement_id": sid, "business_id": ctx["business_id"]}, NO_ID).sort("seq", 1).to_list(20000)}


@router.delete("/clients/{bid}/bank/statements/{sid}")
async def delete_statement(sid: str, ctx=Depends(client_ctx)):
    _w(ctx)
    if await db.bank_txns.count_documents({"statement_id": sid, "business_id": ctx["business_id"], "status": "posted"}):
        raise HTTPException(400, "Some entries of this statement are posted. Reverse them first.")
    r = await db.bank_statements.delete_one({"id": sid, "business_id": ctx["business_id"]})
    if not r.deleted_count:
        raise HTTPException(404, "Statement not found")
    await db.bank_txns.delete_many({"statement_id": sid, "business_id": ctx["business_id"]})
    await audit("bank_statement", sid, "delete", ctx)
    return {"ok": True}


async def _txn(tid, ctx):
    t = await db.bank_txns.find_one({"id": tid, "business_id": ctx["business_id"]}, NO_ID)
    if not t:
        raise HTTPException(404, "Transaction not found")
    return clean(t)


@router.put("/clients/{bid}/bank/txns/{tid}")
async def edit_txn(tid: str, body: EditIn, ctx=Depends(client_ctx)):
    _w(ctx)
    t = await _txn(tid, ctx)
    if t["status"] != "pending":
        raise HTTPException(400, "Posted or rejected entries cannot be edited here. Reverse the posted entry first (with a reason).")
    upd, sug = {}, dict(t["suggestion"])
    if body.date is not None:
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", body.date):
            raise HTTPException(400, "Invalid date")
        upd["date"] = body.date
    if body.description is not None:
        upd["description"] = body.description.strip()[:300]
    if body.debit is not None or body.credit is not None:
        dr, cr = body.debit if body.debit is not None else t["debit"], body.credit if body.credit is not None else t["credit"]
        if (dr > 0) == (cr > 0):
            raise HTTPException(400, "Enter either a withdrawal or a deposit amount")
        upd.update(debit=round(dr, 2), credit=round(cr, 2), direction="in" if cr > 0 else "out")
    if body.ledger_id is not None or body.new_ledger is not None:
        sug.update(ledger_id=body.ledger_id or None, new_ledger=body.new_ledger if not body.ledger_id else None, confidence=1.0, reason="Chosen by CA")
        if sug.get("match") and sug["match"].get("ledger_id") != sug["ledger_id"]:
            sug["match"] = None
    if body.splits:
        sug["match"] = None
    if body.category is not None:
        sug["category"] = body.category
    if body.match is not None:
        sug["match"] = body.match or None
    if body.splits is not None:
        upd["splits"] = [{"ledger_id": s.get("ledger_id"), "new_ledger": s.get("new_ledger"), "amount": round(float(s.get("amount") or 0), 2), "note": s.get("note", "")[:100]}
                         for s in body.splits if float(s.get("amount") or 0) > 0]
    if body.notes is not None:
        upd["notes"] = body.notes[:500]
    upd["suggestion"], upd["confirmed"] = sug, True
    hist = {"at": now_iso(), "by": ctx["name"], "action": "edit", "reason": body.reason, "before": {k: t.get(k) for k in upd if k != "confirmed"}}
    await db.bank_txns.update_one({"id": tid}, {"$set": upd, "$push": {"history": hist}})
    return await _txn(tid, ctx)


async def _post(t, ctx, st):
    bid, amt, inflow = ctx["business_id"], t["credit"] or t["debit"], t["credit"] > 0
    sug, bank = t["suggestion"], st["bank_ledger_id"]
    if t.get("book_match_voucher_id") and sug.get("link_existing"):
        await db.vouchers.update_one({"id": t["book_match_voucher_id"]}, {"$set": {"bank_txn_id": t["id"]}})
        return t["book_match_voucher_id"], "linked"
    ledgers = await _ledgers(bid)
    resolve = lambda lid, nl: (lid, None) if lid else (None, nl)
    lines = t.get("splits") or [{"ledger_id": sug.get("ledger_id"), "new_ledger": sug.get("new_ledger"), "amount": amt}]
    if abs(sum(x["amount"] for x in lines) - amt) > 0.009:
        raise HTTPException(400, f"Split amounts ({sum(x['amount'] for x in lines):,.2f}) must add up to {amt:,.2f}")
    ids = []
    for x in lines:
        lid, nl = resolve(x.get("ledger_id"), x.get("new_ledger"))
        if not lid:
            if not nl:
                raise HTTPException(400, f"Choose a ledger for '{t['description'][:40]}'")
            lid = (await _mk_ledger(ctx, nl.get("name"), nl.get("group"), ledgers))["id"]
        if lid == bank:
            raise HTTPException(400, "The other side cannot be the same bank ledger")
        ids.append((lid, x["amount"]))
    groups = {x["id"]: x["group"] for x in await _ledgers(bid)}
    m = sug.get("match") or {}
    ref = (t.get("utr") or t.get("cheque") or t.get("ref") or "")[:60]
    if m.get("type") in ("erp_invoice", "erp_bill") and len(ids) == 1 and m.get("ledger_id") in (None, ids[0][0]):
        from erp_sales import PaymentIn, add_payment
        from erp_purchase import PayIn, pay_bill
        try:
            if m["type"] == "erp_invoice":
                r = await add_payment(m["id"], PaymentIn(date=t["date"], amount=amt, ledger_id=bank, reference=ref), user=ctx)
            else:
                r = await pay_bill(m["id"], PayIn(date=t["date"], amount=amt, ledger_id=bank, reference=ref), user=ctx)
            vid = (r.get("payments") or [{}])[-1].get("voucher_id") or r.get("voucher_id")
            if vid:
                await db.vouchers.update_one({"id": vid}, {"$set": {"bank_txn_id": t["id"], "source": "bank_statement"}})
                return vid, "posted"
        except HTTPException:
            raise
    all_cash = all(groups.get(lid) in CASH_BANK for lid, _ in ids)
    vtype = "contra" if all_cash else ("receipt" if inflow else "payment")
    ents = [Entry(ledger_id=bank, debit=amt if inflow else 0, credit=0 if inflow else amt)]
    ents += [Entry(ledger_id=lid, debit=0 if inflow else a, credit=a if inflow else 0,
                   bill_refs=[BillRef(type="against", ref_id=m["id"], ref_no=str(m.get("number", ""))[:60], amount=a)] if m.get("type") == "sales_voucher" and lid == m.get("ledger_id") else [])
             for lid, a in ids]
    from routes_vouchers import create_voucher
    v = await create_voucher(VoucherIn(voucher_type=vtype, date=t["date"], reference_no=ref, entries=ents,
                                       narration=f"{t['description'][:200]} [bank statement {st['bank_name']}]"), user=ctx)
    await db.vouchers.update_one({"id": v["id"]}, {"$set": {"bank_txn_id": t["id"], "source": "bank_statement"}})
    return v["id"], "posted"


async def _approve(t, ctx, force=False):
    if t["status"] != "pending":
        raise HTTPException(400, "This entry is not pending")
    if t.get("recon_voucher_id"):
        raise HTTPException(400, "This entry is already matched to a book entry in reconciliation")
    if t.get("duplicate_of") and not t.get("confirmed"):
        raise HTTPException(400, "Possible duplicate of an earlier uploaded entry - edit/confirm it or reject it")
    if not force and t["suggestion"]["confidence"] < AUTO_OK and not t.get("confirmed"):
        raise HTTPException(400, "Low-confidence suggestion - review and choose the ledger before approving")
    st = await db.bank_statements.find_one({"id": t["statement_id"]}, NO_ID)
    vid, how = await _post(t, ctx, st)
    v = await db.vouchers.find_one({"id": vid}, NO_ID)
    await db.bank_txns.update_one({"id": t["id"]}, {"$set": {"status": "posted", "voucher_id": vid, "voucher_no": (v or {}).get("voucher_no", ""), "posted_at": now_iso(),
                                                             "posted_by": ctx["name"], "post_mode": how},
                                                    "$push": {"history": {"at": now_iso(), "by": ctx["name"], "action": how, "voucher_id": vid}}})
    others = [e["ledger_id"] for e in (v or {}).get("entries", []) if e["ledger_id"] != st["bank_ledger_id"]]
    led = others[0] if len(others) == 1 else t["suggestion"].get("ledger_id")
    if how == "posted" and len(others) == 1:
        await db.bank_txns.update_one({"id": t["id"]}, {"$set": {"suggestion.ledger_id": led, "suggestion.new_ledger": None}})
    names = {x["id"]: x["name"] for x in await _ledgers(ctx["business_id"])}
    amt_of = {e["ledger_id"]: e["debit"] + e["credit"] for e in (v or {}).get("entries", [])}
    await db.bank_txns.update_one({"id": t["id"]}, {"$set": {"posted_ledgers": [{"ledger_id": x, "name": names.get(x, "?"), "amount": round(amt_of.get(x, 0), 2)} for x in others],
                                                             "suggestion.reason": "Linked to an existing book entry" if how == "linked" else "Posted"}})
    if led and not t.get("splits") and how == "posted" and useful_pattern(pattern_of(t["description"])):
        await db.bank_mappings.update_one({"business_id": ctx["business_id"], "pattern": pattern_of(t["description"])},
                                          {"$set": {"ledger_id": led, "updated_at": now_iso()}, "$inc": {"count": 1}}, upsert=True)
    await audit("bank_txn", t["id"], how, ctx, after={"voucher_id": vid, "amount": t["credit"] or t["debit"], "description": t["description"]})
    return vid


@router.post("/clients/{bid}/bank/txns/{tid}/approve")
async def approve(tid: str, link: bool = False, ctx=Depends(client_ctx)):
    _w(ctx)
    t = await _txn(tid, ctx)
    if link:
        if not t.get("book_match_voucher_id"):
            raise HTTPException(400, "No matching entry in the books to link")
        t["suggestion"]["link_existing"] = True
        t["confirmed"] = True
    await _approve(t, ctx, force=link)
    return await _txn(tid, ctx)


@router.post("/clients/{bid}/bank/approve")
async def approve_many(body: IdsIn, ctx=Depends(client_ctx)):
    _w(ctx)
    done, skipped = [], []
    for tid in body.ids[:1000]:
        t = await db.bank_txns.find_one({"id": tid, "business_id": ctx["business_id"]}, NO_ID)
        if not t:
            continue
        try:
            await _approve(t, ctx)
            done.append(tid)
        except HTTPException as e:
            skipped.append({"id": tid, "seq": t["seq"], "reason": e.detail})
    return {"posted": len(done), "skipped": skipped}


@router.post("/clients/{bid}/bank/txns/{tid}/reject")
async def reject(tid: str, body: ReasonIn, ctx=Depends(client_ctx)):
    _w(ctx)
    t = await _txn(tid, ctx)
    if t["status"] != "pending":
        raise HTTPException(400, "Only pending entries can be rejected")
    await db.bank_txns.update_one({"id": tid}, {"$set": {"status": "rejected", "reject_reason": body.reason},
                                                "$push": {"history": {"at": now_iso(), "by": ctx["name"], "action": "reject", "reason": body.reason}}})
    await audit("bank_txn", tid, "reject", ctx, note=body.reason)
    return await _txn(tid, ctx)


@router.post("/clients/{bid}/bank/txns/{tid}/reverse")
async def reverse(tid: str, body: ReasonIn, ctx=Depends(client_ctx)):
    _w(ctx)
    t = await _txn(tid, ctx)
    if t["status"] == "rejected":
        await db.bank_txns.update_one({"id": tid}, {"$set": {"status": "pending"}, "$push": {"history": {"at": now_iso(), "by": ctx["name"], "action": "restore", "reason": body.reason}}})
        return await _txn(tid, ctx)
    if t["status"] != "posted":
        raise HTTPException(400, "Only posted entries can be reversed")
    v = await db.vouchers.find_one({"id": t["voucher_id"], "business_id": ctx["business_id"]}, NO_ID)
    if t.get("post_mode") == "linked":
        await db.vouchers.update_one({"id": t["voucher_id"]}, {"$unset": {"bank_txn_id": ""}})
        await db.bank_txns.update_one({"id": tid}, {"$set": {"recon_voucher_id": None}})
    elif v and v["status"] == "active":
        if v.get("system_tag") or await db.erp_invoices.find_one({"business_id": ctx["business_id"], "payments.voucher_id": v["id"]}) \
                or await db.erp_bills.find_one({"business_id": ctx["business_id"], "payments.voucher_id": v["id"]}):
            raise HTTPException(400, f"Voucher {v['voucher_no']} is an invoice/bill payment. Reverse that payment from the invoice or bill screen.")
        from routes_vouchers import CancelIn, cancel_voucher
        await cancel_voucher(v["id"], CancelIn(reason=f"Bank statement entry reversed: {body.reason}"), user=ctx)
    await db.bank_txns.update_one({"id": tid}, {"$set": {"status": "pending", "voucher_id": None, "voucher_no": "", "confirmed": False, "posted_ledgers": [], "post_mode": None,
                                                         "suggestion.reason": "Reversed - review again"},
                                                "$push": {"history": {"at": now_iso(), "by": ctx["name"], "action": "reverse", "reason": body.reason,
                                                                      "voucher_id": t["voucher_id"], "voucher_no": t.get("voucher_no", "")}}})
    mq = {"business_id": ctx["business_id"], "pattern": pattern_of(t["description"]), "ledger_id": t["suggestion"].get("ledger_id")}
    if t.get("post_mode") == "posted" and not t.get("splits"):
        await db.bank_mappings.delete_one({**mq, "count": {"$lte": 1}})
        await db.bank_mappings.update_one(mq, {"$inc": {"count": -1}})
    await audit("bank_txn", tid, "reverse", ctx, note=body.reason, before={"voucher_id": t["voucher_id"]})
    return await _txn(tid, ctx)


@router.post("/clients/{bid}/bank/txns/{tid}/docs")
async def add_doc(tid: str, file: UploadFile = File(...), ctx=Depends(client_ctx)):
    _w(ctx)
    await _txn(tid, ctx)
    data = await file.read()
    if len(data) > 10 * 1024 * 1024:
        raise HTTPException(400, "Document must be under 10 MB")
    from routes_admin import APP_NAME, _storage
    try:
        res = _storage("PUT", f"{APP_NAME}/bank-docs/{ctx['business_id']}/{new_id()}-{(file.filename or 'doc')[-60:]}", data=data,
                       headers={"Content-Type": file.content_type or "application/octet-stream"}).json()
    except Exception as exc:
        raise HTTPException(502, f"Document upload failed: {exc}")
    doc = {"id": new_id(), "name": file.filename, "path": res["path"], "type": file.content_type, "by": ctx["name"], "at": now_iso()}
    await db.bank_txns.update_one({"id": tid}, {"$push": {"docs": doc}})
    return doc


@router.get("/clients/{bid}/bank/mappings")
async def mappings(ctx=Depends(client_ctx)):
    led = {x["id"]: x["name"] for x in await _ledgers(ctx["business_id"])}
    return [{**m, "ledger_name": led.get(m["ledger_id"], "?")} for m in await db.bank_mappings.find({"business_id": ctx["business_id"]}, NO_ID).sort("pattern", 1).to_list(5000)]


@router.delete("/clients/{bid}/bank/mappings")
async def delete_mapping(pattern: str, ctx=Depends(client_ctx)):
    _w(ctx)
    await db.bank_mappings.delete_one({"business_id": ctx["business_id"], "pattern": pattern})
    return {"ok": True}


async def _ledger_balance(bid, lid, upto):
    from routes_ledgers import opening_signed
    led = await db.ledgers.find_one({"id": lid, "business_id": bid}, NO_ID)
    bal = opening_signed(led) if led else 0
    async for v in db.vouchers.find({"business_id": bid, "status": "active", "entries.ledger_id": lid, "date": {"$lte": upto}}, {"_id": 0, "entries": 1}):
        bal += sum(e["debit"] - e["credit"] for e in v["entries"] if e["ledger_id"] == lid)
    return round(bal, 2)


@router.get("/clients/{bid}/bank/reconcile/{sid}")
async def reconcile(sid: str, ctx=Depends(client_ctx)):
    bid = ctx["business_id"]
    st = await db.bank_statements.find_one({"id": sid, "business_id": bid}, NO_ID)
    if not st:
        raise HTTPException(404, "Statement not found")
    txns = await db.bank_txns.find({"statement_id": sid, "business_id": bid}, NO_ID).sort("seq", 1).to_list(20000)
    lid = st["bank_ledger_id"]
    book = await db.vouchers.find({"business_id": bid, "status": "active", "entries.ledger_id": lid, "date": {"$gte": st["period_from"], "$lte": st["period_to"]}},
                                  NO_ID).sort("date", 1).to_list(20000)
    by_id = {v["id"]: v for v in book}
    used, matched, unmatched_stmt = set(), [], []
    for t in txns:
        vid = t.get("recon_voucher_id") or t.get("voucher_id")
        if vid and vid in by_id:
            used.add(vid)
            matched.append({"txn": t, "voucher_no": by_id[vid]["voucher_no"], "voucher_id": vid, "manual": bool(t.get("recon_voucher_id"))})
        else:
            unmatched_stmt.append(t)
    amt_of = lambda v: sum(e["debit"] - e["credit"] for e in v["entries"] if e["ledger_id"] == lid)
    unmatched_book = [{"id": v["id"], "voucher_no": v["voucher_no"], "date": v["date"], "party": v.get("party_name", ""), "narration": v.get("narration", ""), "amount": round(amt_of(v), 2)}
                      for v in book if v["id"] not in used]
    seen, book_dups = {}, []
    for v in book:
        if not (v.get("reference_no") or "").strip():
            continue
        k = (v["date"], round(amt_of(v), 2), v["reference_no"].strip().lower())
        if k in seen:
            book_dups.append({"voucher_no": v["voucher_no"], "other": seen[k], "date": v["date"], "amount": k[1]})
        seen[k] = v["voucher_no"]
    closing_stmt = st["validation"].get("closing")
    closing_book = await _ledger_balance(bid, lid, st["period_to"])
    open_stmt = st["validation"].get("opening")
    open_book = await _ledger_balance(bid, lid, (date.fromisoformat(st["period_from"]) - timedelta(days=1)).isoformat())
    open_diff = round((open_stmt or 0) - open_book, 2) if open_stmt is not None else 0
    diff = round((closing_stmt or 0) - closing_book, 2) if closing_stmt is not None else None
    not_in_books = round(sum(t["credit"] - t["debit"] for t in unmatched_stmt), 2)
    not_in_stmt = round(sum(x["amount"] for x in unmatched_book), 2)
    return {"statement": clean(st), "matched": matched, "unmatched_statement": unmatched_stmt, "unmatched_books": unmatched_book,
            "duplicates": [t for t in txns if t.get("duplicate_of")], "book_duplicates": book_dups,
            "summary": {"closing_statement": closing_stmt, "closing_books": closing_book, "difference": diff, "missing_in_books": not_in_books,
                        "missing_in_statement": not_in_stmt, "opening_statement": open_stmt, "opening_books": open_book, "opening_difference": open_diff,
                        "unexplained": round((diff or 0) - open_diff - not_in_books + not_in_stmt, 2) if diff is not None else None,
                        "matched": len(matched), "unmatched_statement": len(unmatched_stmt), "unmatched_books": len(unmatched_book),
                        "reconciled": diff is not None and abs(diff) < 0.01 and not unmatched_stmt}}


@router.post("/clients/{bid}/bank/reconcile/{sid}/match")
async def manual_match(sid: str, body: MatchIn, ctx=Depends(client_ctx)):
    _w(ctx)
    t = await _txn(body.txn_id, ctx)
    if t["statement_id"] != sid:
        raise HTTPException(400, "Entry is not part of this statement")
    if body.voucher_id:
        v = await db.vouchers.find_one({"id": body.voucher_id, "business_id": ctx["business_id"], "status": "active"}, NO_ID)
        if not v:
            raise HTTPException(404, "Voucher not found")
        st = await db.bank_statements.find_one({"id": sid}, NO_ID)
        if not any(e["ledger_id"] == st["bank_ledger_id"] for e in v["entries"]):
            raise HTTPException(400, "That voucher does not use this bank ledger")
        if t["status"] == "posted":
            raise HTTPException(400, "This entry is already posted")
        amt = sum((e["debit"] - e["credit"]) for e in v["entries"] if e["ledger_id"] == st["bank_ledger_id"])
        if abs(amt - (t["credit"] - t["debit"])) > 0.01:
            raise HTTPException(400, f"Amounts differ: statement {t['credit'] - t['debit']:,.2f} vs book {amt:,.2f}")
        if (v.get("bank_txn_id") and v["bank_txn_id"] != t["id"]) or await db.bank_txns.find_one({"recon_voucher_id": v["id"], "id": {"$ne": t["id"]}}):
            raise HTTPException(400, f"{v['voucher_no']} is already matched to another statement entry")
        await db.vouchers.update_one({"id": v["id"]}, {"$set": {"bank_txn_id": t["id"]}})
        names = {x["id"]: x["name"] for x in await _ledgers(ctx["business_id"])}
        pl = [{"ledger_id": e["ledger_id"], "name": names.get(e["ledger_id"], "?"), "amount": round(e["debit"] + e["credit"], 2)} for e in v["entries"] if e["ledger_id"] != st["bank_ledger_id"]]
        await db.bank_txns.update_one({"id": t["id"]}, {"$set": {"status": "posted", "post_mode": "linked", "voucher_id": v["id"], "voucher_no": v["voucher_no"],
                                                                 "posted_ledgers": pl, "suggestion.reason": "Linked to an existing book entry"}})
    elif t.get("recon_voucher_id"):
        await db.vouchers.update_one({"id": t["recon_voucher_id"]}, {"$unset": {"bank_txn_id": ""}})
        await db.bank_txns.update_one({"id": t["id"]}, {"$set": {"status": "pending", "post_mode": None, "voucher_id": None, "voucher_no": "", "posted_ledgers": [],
                                                                 "suggestion.reason": "Unmatched - review again"}})
    await db.bank_txns.update_one({"id": t["id"]}, {"$set": {"recon_voucher_id": body.voucher_id},
                                                    "$push": {"history": {"at": now_iso(), "by": ctx["name"], "action": "recon_match" if body.voucher_id else "recon_unmatch",
                                                                          "voucher_id": body.voucher_id}}})
    await audit("bank_txn", t["id"], "recon_match" if body.voucher_id else "recon_unmatch", ctx, after={"voucher_id": body.voucher_id})
    return {"ok": True}


@router.get("/clients/{bid}/bank/txns/{tid}/docs/{did}")
async def get_doc(tid: str, did: str, ctx=Depends(client_ctx)):
    from fastapi.responses import Response
    from routes_admin import _storage
    t = await _txn(tid, ctx)
    d = next((x for x in t.get("docs", []) if x["id"] == did), None)
    if not d:
        raise HTTPException(404, "Document not found")
    r = _storage("GET", d["path"])
    return Response(r.content, media_type=d.get("type") or "application/octet-stream", headers={"Content-Disposition": f'inline; filename="{d["name"]}"'})
