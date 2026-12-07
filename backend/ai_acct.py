import asyncio
import csv
import io
import json
import logging
import math
import os
import re
from typing import List, Literal, Optional

from dotenv import load_dotenv
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field

from accounting import CASH_BANK, D, GROUP_MAP, Entry, Item, VoucherIn
from auth import ANY, SUPER
from bank_stmt import client_ctx
from db import NO_ID, audit, clean, db, new_id, now_iso

load_dotenv()
log = logging.getLogger("ai_acct")
router = APIRouter(prefix="/api")
GST_RATE = 18
DEFAULTS = {"credits_per_page": 1, "instruction_credits": 3, "chat_credits": 1, "packs": [{"key": "p500", "credits": 500, "price": 499}, {"key": "p2000", "credits": 2000, "price": 1499}]}
SLABS = (0, 0.25, 3, 5, 12, 18, 28, 40)
MAX_PAGES = 50
JOURNAL_ACCOUNTS = {"purchase": ("direct_expense", "indirect_expense", "fixed_assets", "current_assets"), "sales": ("direct_income", "indirect_income", "fixed_assets", "current_assets")}
BILL_PARTY = ("sundry_debtors", "sundry_creditors", "cash", "bank", "current_liabilities", "current_assets", "loans", "capital")
IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp"}
_TASKS = set()
STOP = {"m", "s", "ms", "pvt", "private", "ltd", "limited", "llp", "the", "and", "co", "company", "india"}


# ---------- settings & wallet ----------
async def ai_settings() -> dict:
    s = await db.ai_settings.find_one({"id": "default"}, NO_ID) or {}
    out = {**DEFAULTS, **{k: v for k, v in s.items() if k in DEFAULTS}}
    out["packs"] = [{**p, "gst": round(p["price"] * GST_RATE / 100, 2), "total": round(p["price"] * (100 + GST_RATE) / 100, 2)} for p in out["packs"]]
    return out


def _home(user) -> str:
    return user.get("wallet") or user.get("home_business_id") or user["business_id"]


async def wallet_key(bid: str) -> str:
    """CA firms and standalone businesses use their own id; a CA client's own-books wallet is 'own:<id>' so it is never moved to the firm."""
    if any(f["id"] == bid for f in await ca_firms()):
        return bid
    return f"own:{bid}" if await firms_of(bid) else bid


async def ai_ctx(bid: str, user=Depends(ANY)) -> dict:
    """'own' = the business's own books (Round 28 Phase 3); anything else = a CA client profile."""
    if bid != "own":
        return await client_ctx(bid, user)
    b = await db.businesses.find_one({"id": user["business_id"]}, {"_id": 0, "industry_mode": 1}) or {}
    if b.get("industry_mode") == "billing":
        raise HTTPException(403, "AI accounting is available with full accounting. Billing Only businesses can switch in Settings > Business type.")
    return {**user, "home_business_id": user["business_id"], "wallet": await wallet_key(user["business_id"]), "own_books": True}


async def _balance(home: str) -> float:
    w = await db.ai_wallets.find_one({"business_id": home}, NO_ID)
    return round((w or {}).get("balance", 0), 2)


async def _credit(home: str, credits: float, kind: str, user: dict, note: str = "", client_bid: str = None, ref: str = ""):
    await db.ai_wallets.update_one({"business_id": home}, {"$inc": {"balance": credits}, "$setOnInsert": {"business_id": home, "created_at": now_iso()}}, upsert=True)
    await db.ai_credit_log.insert_one({"id": new_id(), "business_id": home, "client_bid": client_bid, "kind": kind, "credits": credits, "note": note, "ref": ref,
                                       "by": user.get("name"), "at": now_iso()})


async def _remember(bid: str, t: dict) -> dict:
    """Vendor -> ledger memory: reuse the account and GST treatment of this party's last approved bill."""
    if not t.get("party") or t.get("account_ledger"):
        return t
    q = {"business_id": bid, "status": "posted", "$or": [{"source.party": {"$regex": f"^{re.escape(t['party'])}$", "$options": "i"}}] +
         ([{"source.party_gstin": t["party_gstin"]}] if t.get("party_gstin") else [])}
    prev = await db.ai_entries.find_one(q, {"_id": 0, "plan": 1, "gst": 1}, sort=[("created_at", -1)])
    if prev and (prev["plan"].get("account") or {}).get("name"):
        t["account_ledger"], t["account_group"] = prev["plan"]["account"]["name"], prev["plan"]["account"].get("group")
        t["type"] = "expense" if t["account_group"] not in ("purchase", "sales") and t.get("type") == "purchase" else t.get("type")
        t["remembered"] = True
        if (prev.get("gst") or {}).get("confirmed"):
            t["gst"] = {**(t.get("gst") or {}), "hsn": (t.get("gst") or {}).get("hsn") or prev["gst"].get("hsn"), "prev_itc": prev["gst"].get("itc")}
    return t


async def _charge(ctx: dict, credits: float, note: str):
    """Free system: no credits are charged any more (past credit records are kept untouched)."""
    return


async def _old_charge(ctx: dict, credits: float, note: str):
    home = _home(ctx)
    w = await db.ai_wallets.find_one_and_update({"business_id": home, "balance": {"$gte": credits}}, {"$inc": {"balance": -credits}})
    if not w:
        bal = await _balance(home)
        raise HTTPException(402, f"Not enough AI credits: this needs {credits:g} credits and your balance is {bal:g}. Top up AI credits to continue.")
    await db.ai_credit_log.insert_one({"id": new_id(), "business_id": home, "client_bid": ctx["business_id"], "kind": "usage", "credits": -credits, "note": note,
                                       "by": ctx.get("name"), "at": now_iso()})


async def _refund(ctx: dict, credits: float, note: str):
    return


async def _old_refund(ctx: dict, credits: float, note: str):
    await _credit(_home(ctx), credits, "refund", ctx, note, ctx["business_id"])


def _w(ctx):
    if ctx["role"] == "viewer":
        raise HTTPException(403, "Viewers can only look at AI work")


# ---------- LLM ----------
def _json(text: str):
    t = (text or "").strip()
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", t)
    try:
        return json.loads(t)
    except Exception:
        m = re.search(r"\{.*\}", t, re.S)
        if not m:
            raise ValueError("AI reply was not JSON")
        return json.loads(m.group(0))


async def _ask(*_a, **_k) -> dict:
    raise HTTPException(410, "AI models are switched off - this system is fully free and rule-based")


GROUP_KEYS = ", ".join(f"{k} ({g['name']})" for k, g in GROUP_MAP.items())
READ_SYS = ("You are a senior Indian chartered accountant's data-entry assistant. Read the attached document (invoice, bill, receipt, voucher, handwritten note, "
            "bank or Excel data) and extract every accounting transaction exactly as written. Never invent amounts. Dates as YYYY-MM-DD (Indian documents use DD-MM-YYYY). "
            "Reply with JSON only.")
READ_PROMPT = """Return JSON: {"doc_type": "sales_invoice|purchase_invoice|expense_bill|receipt|payment_voucher|bank_statement|journal_note|ledger_export|other",
"summary": "one line", "transactions": [{"date": "YYYY-MM-DD", "type": "sales|purchase|expense|payment|receipt|journal|contra",
"party": "other party name", "party_gstin": "", "invoice_no": "", "narration": "short", "taxable": 0, "cgst": 0, "sgst": 0, "igst": 0, "total": 0,
"paid_by": "cash|bank|credit|unknown", "seller": "", "seller_gstin": "", "buyer": "", "buyer_gstin": "", "account_ledger": "sales/purchase/expense/income/asset ledger name e.g. Purchase, Rent, Electricity, Furniture",
"account_group": "one key from the list", "lines": [{"ledger": "", "group": "", "debit": 0, "credit": 0}], "confidence": 0.0, "question": "ask the CA only if something is unclear",
"gst": {"hsn": "HSN/SAC printed or most likely", "rcm": false, "rcm_reason": "only if the bill says reverse charge or it is GTA/legal/security"}}]}
Rules: 'type' is from the books' owner's view ({owner}{owner_gstin}). Always fill seller and buyer as printed. If the owner is neither the seller
nor the buyer, do not guess: put your best guess in 'type' but ask in 'question' whether this document belongs in the owner's books. Sales = owner sold; purchase = owner bought goods for resale/production; expense = bill for a service or
running cost; asset purchases are type purchase with account_group fixed_assets. Fill 'lines' only for journal/contra. Group keys: {groups}.
{rules}"""
THINK_SYS = ("You are a careful Indian chartered accountant reviewing AI-prepared draft entries for a client. Follow the CA's instruction exactly, using Indian "
             "accounting standards and double entry. Change only what the instruction needs. Reply with JSON only.")


# ---------- ledgers ----------
def _norm(s: str) -> str:
    w = re.findall(r"[a-z0-9]+", (s or "").lower())
    return " ".join(x for x in w if x not in STOP)


async def _ledger_list(bid):
    return await db.ledgers.find({"business_id": bid, "active": True}, NO_ID).to_list(10000)


def _find_ledger(ledgers, name, gstin="", groups=None):
    gstin = (gstin or "").strip().upper()
    pool = [l for l in ledgers if not groups or l["group"] in groups]
    if gstin:
        for l in pool:
            if (l.get("gstin") or "").upper() == gstin:
                return l
    n = _norm(name)
    if not n:
        return None
    for l in pool:
        if _norm(l["name"]) == n:
            return l
    return None


def _ref(ledgers, name, group, gstin=""):
    group = group if group in GROUP_MAP else None
    l = _find_ledger(ledgers, name, gstin, [group] if group else None) or (_find_ledger(ledgers, name, gstin) if name else None)
    if l:
        return {"ledger_id": l["id"], "name": l["name"], "group": l["group"]}
    return {"new": True, "name": (name or "").strip()[:120], "group": group or "", "gstin": gstin}


def _cash_bank(ledgers, how):
    want = "cash" if how == "cash" else "bank"
    l = next((x for x in ledgers if x["group"] == want), None)
    return {"ledger_id": l["id"], "name": l["name"], "group": l["group"]} if l else {"new": True, "name": "Cash" if want == "cash" else "Bank Account", "group": want}


def _slab(rate):
    return min(SLABS, key=lambda s: abs(s - rate))


def _num(x):
    try:
        return round(float(str(x).replace(",", "")), 2)
    except Exception:
        return 0.0


# ---------- proposal ----------
def _apply_rules(t, rules):
    p = _norm(t.get("party"))
    for r in rules:
        if r.get("party_contains") and _norm(r["party_contains"]) and _norm(r["party_contains"]) in p:
            for k in ("type", "account_ledger", "account_group"):
                if r.get(k):
                    t[k] = r[k]
    return t


def _propose(t: dict, ledgers: list) -> dict:
    typ = t.get("type") if t.get("type") in ("sales", "purchase", "expense", "payment", "receipt", "journal", "contra") else "journal"
    taxable, cgst, sgst, igst = (_num(t.get(k)) for k in ("taxable", "cgst", "sgst", "igst"))
    tax = cgst + sgst + igst
    total = _num(t.get("total")) or round(taxable + tax, 2)
    if not taxable and total:
        taxable = round(total - tax, 2)
    how = t.get("paid_by") if t.get("paid_by") in ("cash", "bank", "credit") else "credit"
    plan = {"voucher_type": typ, "date": (t.get("date") or "")[:10], "narration": (t.get("narration") or "")[:250], "reference_no": (t.get("invoice_no") or "")[:60],
            "amount": total, "taxable": taxable, "tax": round(tax, 2), "gst_type": "inter" if igst else ("intra" if tax else "none"),
            "gst_rate": _slab(tax / taxable * 100) if taxable and tax else 0}
    party_group = t.get("party_group") if t.get("party_group") in GROUP_MAP else "sundry_debtors" if typ in ("sales", "receipt") else "sundry_creditors"
    if typ in ("sales", "purchase", "expense"):
        acc_group = t.get("account_group") if t.get("account_group") in GROUP_MAP else {"sales": "sales", "purchase": "purchase", "expense": "indirect_expense"}[typ]
        acc_name = t.get("account_ledger") or {"sales": "Sales", "purchase": "Purchase", "expense": "General Expenses"}[typ]
        plan["account"] = _ref(ledgers, acc_name, acc_group)
        plan["party"] = _cash_bank(ledgers, how) if how in ("cash", "bank") else _ref(ledgers, t.get("party") or "", party_group, t.get("party_gstin"))
        plan["voucher_type"] = "sales" if typ == "sales" else "purchase"
    elif typ in ("payment", "receipt"):
        g = t.get("party_group") if t.get("party_group") in GROUP_MAP else t.get("account_group") if t.get("account_group") in GROUP_MAP else party_group
        plan["party"] = _ref(ledgers, t.get("party") or "", g, t.get("party_gstin"))
        plan["cash"] = _cash_bank(ledgers, how if how in ("cash", "bank") else "bank")
    else:
        plan["lines"] = [{**_ref(ledgers, x.get("ledger"), x.get("group")), "debit": _num(x.get("debit")), "credit": _num(x.get("credit"))} for x in (t.get("lines") or [])]
        plan["amount"] = round(sum(x["debit"] for x in plan["lines"]), 2)
    return plan


async def _issues(bid: str, plan: dict, t: dict, eid: str) -> list:
    out = []
    add = lambda level, msg: out.append({"level": level, "msg": msg})
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", plan.get("date") or ""):
        add("block", "Date is missing or unreadable")
    elif not await db.financial_years.find_one({"business_id": bid, "start_date": {"$lte": plan["date"]}, "end_date": {"$gte": plan["date"]}}):
        add("block", f"Date {plan['date']} is outside this client's financial years")
    if not plan.get("amount"):
        add("block", "Amount is missing")
    if plan["voucher_type"] in ("journal", "contra"):
        dr, cr = sum(x["debit"] for x in plan.get("lines", [])), sum(x["credit"] for x in plan.get("lines", []))
        if len(plan.get("lines", [])) < 2 or abs(dr - cr) > 0.009:
            add("block", f"Debit {dr:,.2f} and credit {cr:,.2f} do not balance")
    if plan["voucher_type"] in ("sales", "purchase"):
        acc, party = plan.get("account") or {}, plan.get("party") or {}
        ok = (plan["voucher_type"],) + JOURNAL_ACCOUNTS[plan["voucher_type"]]
        if acc.get("group") and acc["group"] not in ok:
            add("block", f"'{acc.get('name')}' is in {GROUP_MAP.get(acc['group'], {}).get('name', acc['group'])} - a {plan['voucher_type']} bill needs a "
                         f"{'sales or income' if plan['voucher_type'] == 'sales' else 'purchase, expense or asset'} ledger")
        if party.get("group") and party["group"] not in BILL_PARTY:
            add("block", f"'{party.get('name')}' cannot be the party of a bill - choose the customer/supplier or Cash/Bank")
    if plan["voucher_type"] in ("payment", "receipt") and (plan.get("cash") or {}).get("group") not in CASH_BANK:
        add("block", "Choose the cash or bank ledger")
    for k in ("party", "account", "cash"):
        r = plan.get(k)
        if r and r.get("new") and not r.get("name"):
            add("block", f"{'Party' if k == 'party' else 'Ledger'} name is missing")
    existing = None
    for r in [plan.get(k) for k in ("party", "account", "cash")] + plan.get("lines", []):
        if r and r.get("new") and r.get("name") and r.get("group") not in GROUP_MAP:
            add("block", f"Choose a group for new ledger '{r['name']}'")
        elif r and r.get("new") and r.get("name"):
            existing = existing if existing is not None else await _ledger_list(bid)
            clash = _find_ledger(existing, r["name"])
            if clash and clash["group"] != r["group"]:
                add("block", f"A ledger named '{clash['name']}' already exists under {GROUP_MAP.get(clash['group'], {}).get('name', clash['group'])} - pick it or use another name")
    if plan.get("taxable") and plan.get("tax") and abs(plan["taxable"] * plan["gst_rate"] / 100 - plan["tax"]) > max(1, plan["tax"] * 0.02):
        add("warn", f"GST {plan['tax']:,.2f} does not match {plan['gst_rate']}% of {plan['taxable']:,.2f} - check the bill")
    cash = (plan.get("party") or {}).get("group") == "cash" or (plan.get("cash") or {}).get("group") == "cash"
    if cash and plan.get("amount", 0) >= 200000:
        add("warn", "Cash of Rs 2 lakh or more (section 269ST) - confirm")
    elif cash and plan["voucher_type"] in ("purchase", "payment") and plan.get("amount", 0) > 10000:
        add("warn", "Cash payment above Rs 10,000 may be disallowed (section 40A(3))")
    if plan.get("amount"):
        party = plan.get("party") or {}
        pq = {"entries.ledger_id": party["ledger_id"]} if party.get("ledger_id") else {"party_name": {"$regex": f"^{re.escape(party.get('name') or '')}$", "$options": "i"}}
        ors = [{"date": plan.get("date"), **pq}]
        if plan.get("reference_no"):
            ors.append({"reference_no": plan["reference_no"]})
        dup = await db.vouchers.find_one({"business_id": bid, "status": "active", "amount": plan["amount"], "$or": ors}, {"_id": 0, "voucher_no": 1})
        if dup:
            add("block", f"Possible duplicate of {dup['voucher_no']} already in the books")
        twin = await db.ai_entries.find_one({"business_id": bid, "id": {"$ne": eid}, "status": {"$ne": "rejected"}, "plan.date": plan.get("date"), "plan.amount": plan["amount"],
                                             "plan.reference_no": plan.get("reference_no", ""), "plan.party.name": party.get("name")}, {"_id": 0, "id": 1})
        if twin:
            add("block", "Same date, amount and reference as another AI entry - possible duplicate")
    conf = _num(t.get("confidence")) if t.get("confidence") is not None else 0.8
    if conf < 0.7:
        add("warn", f"AI is not sure about this one ({int(conf * 100)}%)")
    if t.get("third_party") and not t.get("question"):
        add("ask", "Neither party on this document is the client - confirm it belongs in these books")
    if t.get("question"):
        add("ask", t["question"][:300])
    return out


def _status(issues, confirmed=False) -> str:
    if any(i["level"] == "block" for i in issues):
        return "review"
    if not confirmed and any(i["level"] in ("ask", "warn") for i in issues):
        return "review"
    return "ready"


async def _save_entry(bid, doc_id, t, ledgers, eid=None, by="AI", confirmed=False):
    eid = eid or new_id()
    plan = _propose(t, ledgers)
    issues = await _issues(bid, plan, t, eid)
    import ai_gst
    st = await db.settings.find_one({"business_id": bid}, {"_id": 0, "state": 1}) or {}
    gst = ai_gst.suggest(t, plan, await _owner(bid), st.get("state", "")) if plan["voucher_type"] in ("sales", "purchase") else None
    e = {"id": eid, "business_id": bid, "doc_id": doc_id, "source": t, "plan": plan, "issues": issues, "status": _status(issues, confirmed), "confirmed": confirmed, "gst": gst,
         "created_by": by, "created_at": now_iso(), "history": [{"at": now_iso(), "by": by, "action": "created"}]}
    await db.ai_entries.replace_one({"id": eid}, e, upsert=True)
    return e


# ---------- documents ----------
def _pages(data: bytes, name: str, ctype: str):
    ext = name.lower().rsplit(".", 1)[-1] if "." in name else ""
    if ext == "pdf" or ctype == "application/pdf":
        import pymupdf
        with pymupdf.open(stream=data, filetype="pdf") as d:
            return "pdf", d.page_count, None
    if ctype in IMAGE_TYPES or ext in ("jpg", "jpeg", "png", "webp"):
        return "image", 1, None
    if ext in ("xlsx", "xlsm"):
        import openpyxl
        wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        buf = io.StringIO()
        w = csv.writer(buf)
        n = 0
        for ws in wb.worksheets:
            for row in ws.iter_rows(values_only=True):
                if any(c not in (None, "") for c in row):
                    w.writerow(["" if c is None else c for c in row])
                    n += 1
        return "sheet", max(1, math.ceil(n / 50)), buf.getvalue()[:200000]
    if ext in ("csv", "txt") or ctype in ("text/csv", "text/plain"):
        text = data.decode("utf-8-sig", errors="replace")
        return "sheet", max(1, math.ceil(text.count("\n") / 50)), text[:200000]
    if ext in ("heic", "heif"):
        raise HTTPException(400, f"{name}: HEIC photos are not supported - save as JPG or PNG and upload again")
    raise HTTPException(400, f"{name}: use PDF, JPG, PNG, WEBP, Excel (.xlsx) or CSV")


async def _owner(bid):
    st = await db.settings.find_one({"business_id": bid}, {"_id": 0, "company_name": 1, "gstin": 1}) or {}
    b = await db.businesses.find_one({"id": bid}, {"_id": 0, "name": 1}) or {}
    return {"name": st.get("company_name") or b.get("name", ""), "gstin": (st.get("gstin") or "").upper()}


def _is_owner(name, gstin, owner) -> bool:
    if gstin and owner["gstin"]:
        return gstin.strip().upper() == owner["gstin"]
    a, b = _norm(name), _norm(owner["name"])
    return bool(a and b and (a == b or a in b or b in a))


def _party_check(t, owner):
    sides = [(t.get("seller"), t.get("seller_gstin")), (t.get("buyer"), t.get("buyer_gstin"))]
    named = [x for x in sides if (x[0] or x[1])]
    if len(named) == 2 and not any(_is_owner(n, g, owner) for n, g in named):
        t["third_party"] = True
        t["question"] = (f"Neither the seller ({t.get('seller') or '?'}) nor the buyer ({t.get('buyer') or '?'}) is {owner['name']}. "
                         f"Does this document belong in {owner['name']}'s books? Confirm the type and party before posting.")
    return t


async def _process(doc_id: str, ctx: dict, data: bytes, kind: str, text: Optional[str]):
    bid = ctx["business_id"]
    doc = await db.ai_docs.find_one({"id": doc_id}, NO_ID)
    biz = await _owner(bid)
    rules = await db.ai_rules.find({"business_id": bid}, NO_ID).to_list(200)
    rule_txt = ("Standing instructions from the CA: " + "; ".join(r["text"] for r in rules if r.get("text"))) if rules else ""
    prompt = READ_PROMPT.replace("{owner}", biz["name"] or "the client").replace("{owner_gstin}", f", GSTIN {biz['gstin']}" if biz["gstin"] else "").replace("{groups}", GROUP_KEYS).replace("{rules}", rule_txt)
    path = None
    try:
        import doc_reader
        res = await asyncio.to_thread(doc_reader.read, data, kind, text or "", biz)
        txns = [_party_check(await _remember(bid, _apply_rules(t, rules)), biz) for t in (res.get("transactions") or []) if isinstance(t, dict)][:500]
        ledgers = await _ledger_list(bid)
        n = 0
        for t in txns:
            await _save_entry(bid, doc_id, t, ledgers)
            n += 1
        await db.ai_docs.update_one({"id": doc_id}, {"$set": {"status": "done", "doc_type": res.get("doc_type", "other"), "summary": (res.get("summary") or "")[:300],
                                                              "entries": n, "done_at": now_iso()}})
        await audit("ai_doc", doc_id, "processed", ctx, after={"name": doc["name"], "entries": n})
    except Exception as exc:
        log.exception("AI read failed")
        await _refund(ctx, doc["credits"], f"Refund: could not read {doc['name']}")
        await db.ai_docs.update_one({"id": doc_id}, {"$set": {"status": "failed", "error": f"Could not read this document ({type(exc).__name__}). Credits refunded.", "done_at": now_iso()}})
    finally:
        if path and os.path.exists(path):
            os.remove(path)


@router.post("/ca/clients/{bid}/ai/docs")
async def upload_docs(files: List[UploadFile] = File(...), note: str = Form(""), ctx=Depends(ai_ctx)):
    _w(ctx)
    if not files or len(files) > 20:
        raise HTTPException(400, "Upload 1 to 20 files at a time")
    st = await ai_settings()
    prepared = []
    for f in files:
        data = await f.read()
        name = (f.filename or "document")[-120:]
        if not data:
            raise HTTPException(400, f"{name} is empty")
        if len(data) > 20 * 1024 * 1024:
            raise HTTPException(400, f"{name} must be under 20 MB")
        try:
            kind, pages, text = _pages(data, name, f.content_type or "")
        except HTTPException:
            raise
        except Exception:
            raise HTTPException(400, f"{name} could not be opened - is the file damaged or password-protected?")
        if pages > MAX_PAGES:
            raise HTTPException(400, f"{name} has {pages} pages - split it into files of up to {MAX_PAGES} pages")
        prepared.append((f, data, name, kind, pages, text))
    need = 0
    await _charge(ctx, need, f"Read {len(prepared)} document(s), {sum(p[4] for p in prepared)} page(s)")
    out = []
    from routes_admin import APP_NAME, _storage
    for f, data, name, kind, pages, text in prepared:
        did = new_id()
        try:
            stored = _storage("PUT", f"{APP_NAME}/ai-docs/{ctx['business_id']}/{did}-{name[-60:]}", data=data,
                              headers={"Content-Type": f.content_type or "application/octet-stream"}).json().get("path")
        except Exception:
            stored = None
        doc = {"id": did, "business_id": ctx["business_id"], "name": name, "type": f.content_type, "kind": kind, "pages": pages, "credits": 0,
               "note": note[:300], "path": stored, "status": "processing", "entries": 0, "by": ctx["name"], "at": now_iso()}
        await db.ai_docs.insert_one({**doc})
        task = asyncio.create_task(_process(did, ctx, data, kind, text))
        _TASKS.add(task)
        task.add_done_callback(_TASKS.discard)
        out.append(clean(doc))
    return {"docs": out, "credits_used": need, "balance": await _balance(_home(ctx))}


@router.get("/ca/clients/{bid}/ai/docs")
async def list_docs(ctx=Depends(ai_ctx)):
    return [clean(d) for d in await db.ai_docs.find({"business_id": ctx["business_id"]}, NO_ID).sort("at", -1).to_list(500)]


@router.delete("/ca/clients/{bid}/ai/docs/{did}")
async def delete_doc(did: str, ctx=Depends(ai_ctx)):
    _w(ctx)
    if await db.ai_entries.find_one({"business_id": ctx["business_id"], "doc_id": did, "status": "approved"}):
        raise HTTPException(400, "Entries from this document are already posted - reverse them first")
    await db.ai_entries.delete_many({"business_id": ctx["business_id"], "doc_id": did})
    r = await db.ai_docs.delete_one({"id": did, "business_id": ctx["business_id"]})
    if not r.deleted_count:
        raise HTTPException(404, "Document not found")
    await audit("ai_doc", did, "delete", ctx)
    return {"ok": True}


# ---------- entries ----------
@router.get("/ca/clients/{bid}/ai/entries")
async def list_entries(status: str = "", ctx=Depends(ai_ctx)):
    q = {"business_id": ctx["business_id"], **({"status": status} if status else {})}
    return [clean(d) for d in await db.ai_entries.find(q, {"_id": 0, "source": 0}).sort([("plan.date", 1), ("created_at", 1)]).to_list(3000)]


class RefIn(BaseModel):
    ledger_id: Optional[str] = None
    name: str = ""
    group: str = ""
    gstin: str = ""


class LineIn(RefIn):
    debit: float = Field(0, ge=0)
    credit: float = Field(0, ge=0)


class EntryEdit(BaseModel):
    voucher_type: Literal["sales", "purchase", "payment", "receipt", "journal", "contra"]
    date: str
    amount: float = Field(0, ge=0)
    taxable: float = Field(0, ge=0)
    gst_rate: float = Field(0, ge=0, le=40)
    gst_type: Literal["intra", "inter", "none"] = "none"
    narration: str = ""
    reference_no: str = ""
    party: Optional[RefIn] = None
    account: Optional[RefIn] = None
    cash: Optional[RefIn] = None
    lines: List[LineIn] = []
    confirmed: bool = True


def _ref_in(r: Optional[RefIn], ledgers_by_id):
    if not r:
        return None
    if r.ledger_id:
        l = ledgers_by_id.get(r.ledger_id)
        if not l:
            raise HTTPException(400, "A chosen ledger no longer exists")
        return {"ledger_id": l["id"], "name": l["name"], "group": l["group"]}
    return {"new": True, "name": r.name.strip()[:120], "group": r.group, "gstin": r.gstin.strip().upper()}


async def _entry(eid, ctx):
    e = await db.ai_entries.find_one({"id": eid, "business_id": ctx["business_id"]}, NO_ID)
    if not e:
        raise HTTPException(404, "Entry not found")
    return clean(e)


@router.put("/ca/clients/{bid}/ai/entries/{eid}")
async def edit_entry(eid: str, body: EntryEdit, ctx=Depends(ai_ctx)):
    _w(ctx)
    e = await _entry(eid, ctx)
    if e["status"] == "approved":
        raise HTTPException(400, "This entry is posted - reverse it first to change it")
    by_id = {l["id"]: l for l in await _ledger_list(ctx["business_id"])}
    tax = round(body.taxable * body.gst_rate / 100, 2) if body.gst_type != "none" else 0
    plan = {"voucher_type": body.voucher_type, "date": body.date, "narration": body.narration[:250], "reference_no": body.reference_no[:60], "gst_type": body.gst_type,
            "gst_rate": body.gst_rate if body.gst_type != "none" else 0, "taxable": body.taxable, "tax": tax,
            "amount": round(body.taxable + tax, 2) if body.voucher_type in ("sales", "purchase") else body.amount}
    for k in ("party", "account", "cash"):
        v = _ref_in(getattr(body, k), by_id)
        if v:
            plan[k] = v
    if body.voucher_type in ("journal", "contra"):
        plan["lines"] = [{**_ref_in(x, by_id), "debit": x.debit, "credit": x.credit} for x in body.lines]
        plan["amount"] = round(sum(x.debit for x in body.lines), 2)
    issues = await _issues(ctx["business_id"], plan, {"confidence": 1}, eid)
    st = _status(issues, body.confirmed)
    await db.ai_entries.update_one({"id": eid}, {"$set": {"plan": plan, "issues": issues, "status": st, "confirmed": body.confirmed, "edited_by": ctx["name"]},
                                                 "$push": {"history": {"at": now_iso(), "by": ctx["name"], "action": "edited"}}})
    await audit("ai_entry", eid, "edit", ctx, before=e["plan"], after=plan)
    return await _entry(eid, ctx)


async def _resolve(ref, ctx, ledgers, created):
    if ref.get("ledger_id"):
        return ref["ledger_id"]
    existed = _find_ledger(ledgers, ref["name"], groups=[ref["group"]])
    clash = _find_ledger(ledgers, ref["name"])
    if not existed and clash:
        raise HTTPException(400, f"A ledger named '{clash['name']}' already exists under {GROUP_MAP.get(clash['group'], {}).get('name', clash['group'])} - pick it or use another name")
    if existed:
        ref.update({"ledger_id": existed["id"], "name": existed["name"], "group": existed["group"], "new": False})
        return existed["id"]
    from bank_stmt import _mk_ledger
    led = await _mk_ledger(ctx, ref["name"], ref["group"], ledgers)
    created.append(led["id"])
    await db.ledgers.update_one({"id": led["id"]}, {"$set": {"ai_created": True, **({"gstin": ref["gstin"]} if ref.get("gstin") and not led.get("gstin") else {})}})
    ledgers.append({**led, "ai_created": True})
    ref.update({"ledger_id": led["id"], "new": False})
    return led["id"]


async def _gst_ids(bid):
    return {l["system_key"]: l["id"] for l in await db.ledgers.find({"business_id": bid, "active": True, "system_key": {"$in": ["cgst", "sgst", "igst"]}}, NO_ID).to_list(10)}


async def _bill_journal(p, ids, bid):
    """Expense / asset / other-income bills: party vs account plus GST, as a journal."""
    taxable = D(p["taxable"] or p["amount"])
    tax = (D(p["tax"]) if p.get("tax") else D(taxable * D(p.get("gst_rate") or 0) / 100)) if p.get("gst_type") in ("intra", "inter") else D(0)
    gst = await _gst_ids(bid)
    split = {"igst": tax} if p.get("gst_type") == "inter" else {"cgst": D(tax / 2), "sgst": tax - D(tax / 2)}
    buy = p["voucher_type"] == "purchase"
    if p.get("itc") == "blocked" and buy:
        lines, split = [(ids["account"], taxable + tax)], {}
    else:
        lines = [(ids["account"], taxable)]
    for k, v in split.items():
        if v > 0:
            if k not in gst:
                raise HTTPException(400, f"{k.upper()} ledger missing; create it under Duties & Taxes")
            lines.append((gst[k], v))
    total = taxable + tax
    ents = [Entry(ledger_id=lid, debit=float(v) if buy else 0, credit=0 if buy else float(v)) for lid, v in lines]
    ents.append(Entry(ledger_id=ids["party"], debit=0 if buy else float(total), credit=float(total) if buy else 0))
    return ents


async def _post(e, ctx):
    from routes_vouchers import create_voucher
    p, bid = e["plan"], ctx["business_id"]
    ledgers = await _ledger_list(bid)
    created, ids = [], {}
    try:
        for k in ("party", "account", "cash"):
            if p.get(k):
                ids[k] = await _resolve(p[k], ctx, ledgers, created)
        for x in p.get("lines", []):
            x["ledger_id"] = await _resolve(x, ctx, ledgers, created)
        nar = f"{p.get('narration') or ''} [AI entry]".strip()
        vt, ref = p["voucher_type"], p.get("reference_no", "")
        if vt in ("sales", "purchase") and p["account"]["group"] == vt:
            v = VoucherIn(voucher_type=vt, date=p["date"], narration=nar, reference_no=ref, party_ledger_id=ids["party"], account_ledger_id=ids["account"],
                          gst_type=p.get("gst_type") or "none", items=[Item(description=(p.get("narration") or "As per bill")[:120], qty=1, rate=p["taxable"] or p["amount"],
                                                                             gst_rate=p.get("gst_rate") or 0)])
        elif vt in ("sales", "purchase"):
            cashy = p["party"]["group"] in CASH_BANK
            v = VoucherIn(voucher_type=("payment" if vt == "purchase" else "receipt") if cashy else "journal", date=p["date"], narration=f"{nar} [{'bill' if vt == 'purchase' else 'income'} {ref}]".strip(), reference_no=ref,
                          entries=await _bill_journal(p, ids, bid))
        elif vt in ("payment", "receipt"):
            a, inflow = p["amount"], vt == "receipt"
            v = VoucherIn(voucher_type=vt, date=p["date"], narration=nar, reference_no=ref,
                          entries=[Entry(ledger_id=ids["cash"], debit=a if inflow else 0, credit=0 if inflow else a), Entry(ledger_id=ids["party"], debit=0 if inflow else a, credit=a if inflow else 0)])
        else:
            v = VoucherIn(voucher_type=vt, date=p["date"], narration=nar, reference_no=ref,
                          entries=[Entry(ledger_id=x["ledger_id"], debit=x["debit"], credit=x["credit"]) for x in p.get("lines", [])])
        doc = await create_voucher(v, user=ctx)
    except Exception:
        if created:
            await db.ledgers.delete_many({"id": {"$in": created}, "business_id": bid})
        raise
    await db.vouchers.update_one({"id": doc["id"]}, {"$set": {"source": "ai", "ai_entry_id": e["id"]}})
    await db.ai_entries.update_one({"id": e["id"]}, {"$set": {"plan": p}})
    return doc


async def _approve(eid, ctx):
    e = await _entry(eid, ctx)
    if e["status"] != "ready":
        raise HTTPException(400, "Clear the questions and warnings on this entry first (edit and confirm it)" if e["status"] == "review" else "This entry is not waiting for approval")
    lock = await db.ai_entries.update_one({"id": eid, "status": "ready"}, {"$set": {"status": "posting"}})
    if not lock.modified_count:
        raise HTTPException(409, "This entry is already being posted")
    try:
        v = await _post(e, ctx)
    except Exception:
        await db.ai_entries.update_one({"id": eid}, {"$set": {"status": "ready"}})
        raise
    await db.ai_entries.update_one({"id": eid}, {"$set": {"status": "approved", "voucher_id": v["id"], "voucher_no": v["voucher_no"], "approved_by": ctx["name"], "approved_at": now_iso()},
                                                 "$push": {"history": {"at": now_iso(), "by": ctx["name"], "action": "approved", "voucher_no": v["voucher_no"]}}})
    await audit("ai_entry", eid, "approve", ctx, after={"voucher_id": v["id"], "voucher_no": v["voucher_no"], "amount": v["amount"]})
    return v


class GstIn(BaseModel):
    supply: Literal["intra", "inter", "none"]
    itc: Literal["eligible", "blocked", "check", "not_applicable"] = "not_applicable"
    hsn: str = Field("", max_length=10)
    rcm: bool = False


@router.put("/ca/clients/{bid}/ai/entries/{eid}/gst")
async def confirm_gst(eid: str, body: GstIn, ctx=Depends(ai_ctx)):
    _w(ctx)
    e = await _entry(eid, ctx)
    if e["status"] in ("posted", "rejected"):
        raise HTTPException(400, "This entry is already " + e["status"])
    g = {**(e.get("gst") or {}), **body.model_dump(), "confirmed": True, "confirmed_by": ctx["name"], "confirmed_at": now_iso()}
    plan = {**e["plan"], "itc": body.itc, "hsn": body.hsn, "rcm": body.rcm}
    if (plan.get("tax") or 0) > 0 and body.supply in ("intra", "inter"):
        plan["gst_type"] = body.supply
    await db.ai_entries.update_one({"id": eid}, {"$set": {"gst": g, "plan": plan}, "$push": {"history": {"at": now_iso(), "by": ctx["name"], "action": "gst_confirmed",
                                                                                                         "note": f"{body.supply} ITC {body.itc}{' RCM' if body.rcm else ''} HSN {body.hsn}"}}})
    await audit("ai_entry", eid, "gst_confirm", ctx, after=g)
    return clean(await db.ai_entries.find_one({"id": eid}, NO_ID))


@router.post("/ca/clients/{bid}/ai/entries/{eid}/approve")
async def approve(eid: str, ctx=Depends(ai_ctx)):
    _w(ctx)
    v = await _approve(eid, ctx)
    return {"ok": True, "voucher_no": v["voucher_no"]}


class IdsIn(BaseModel):
    ids: List[str] = Field(min_length=1, max_length=500)


@router.post("/ca/clients/{bid}/ai/entries/approve")
async def approve_many(body: IdsIn, ctx=Depends(ai_ctx)):
    _w(ctx)
    done, failed = [], []
    for i in body.ids:
        try:
            done.append((await _approve(i, ctx))["voucher_no"])
        except HTTPException as ex:
            failed.append({"id": i, "error": ex.detail})
    return {"posted": len(done), "failed": failed}


class ReasonIn(BaseModel):
    reason: str = ""


@router.post("/ca/clients/{bid}/ai/entries/{eid}/reject")
async def reject(eid: str, body: ReasonIn, ctx=Depends(ai_ctx)):
    _w(ctx)
    e = await _entry(eid, ctx)
    if e["status"] in ("approved", "posting"):
        raise HTTPException(400, "This entry is posted - use Reverse instead")
    await db.ai_entries.update_one({"id": eid}, {"$set": {"status": "rejected", "reject_reason": body.reason[:200]},
                                                 "$push": {"history": {"at": now_iso(), "by": ctx["name"], "action": "rejected", "reason": body.reason[:200]}}})
    await audit("ai_entry", eid, "reject", ctx, note=body.reason[:200])
    return {"ok": True}


@router.post("/ca/clients/{bid}/ai/entries/{eid}/reverse")
async def reverse(eid: str, body: ReasonIn, ctx=Depends(ai_ctx)):
    _w(ctx)
    e = await _entry(eid, ctx)
    if e["status"] != "approved":
        raise HTTPException(400, "Only posted entries can be reversed")
    if await _final_of(ctx["business_id"], e["plan"]["date"]):
        raise HTTPException(400, "Final accounts for this year are approved and locked - reopen them first")
    from routes_vouchers import CancelIn, cancel_voucher
    await cancel_voucher(e["voucher_id"], CancelIn(reason=body.reason or "AI entry reversed"), user=ctx)
    await db.ai_entries.update_one({"id": eid}, {"$set": {"status": "review", "confirmed": False, "voucher_id": None, "voucher_no": None},
                                                 "$push": {"history": {"at": now_iso(), "by": ctx["name"], "action": "reversed", "reason": body.reason[:200]}}})
    await audit("ai_entry", eid, "reverse", ctx, note=body.reason[:200])
    return {"ok": True}


# ---------- AI instructions ----------
class InstructIn(BaseModel):
    text: str = Field(min_length=3, max_length=1000)
    remember: bool = False


def _brief(e):
    p = e["plan"]
    nm = lambda k: (p.get(k) or {}).get("name", "")
    return {"id": e["id"], "date": p.get("date"), "type": p["voucher_type"], "party": nm("party"), "account": nm("account"), "cash": nm("cash"),
            "amount": p.get("amount"), "narration": p.get("narration", "")[:80], "lines": [{"ledger": x.get("name"), "debit": x["debit"], "credit": x["credit"]} for x in p.get("lines", [])]}


THINK_PROMPT = """CA instruction: "{text}"

Client: {client}. Ledger groups: {groups}.
Existing ledgers (id | name | group): {ledgers}
Draft AI entries not yet posted: {entries}

Reply JSON: {{"explanation": "plain-English summary of what you changed and why",
"entry_updates": [{{"id": "entry id", "voucher_type": "sales|purchase|payment|receipt|journal|contra (optional)", "party_name": "", "party_group": "",
  "account_name": "", "account_group": "", "narration": ""}}],
"ledger_updates": [{{"ledger_id": "", "name": "new name (optional)", "group": "group key (optional)"}}],
"new_entries": [{{"date": "YYYY-MM-DD", "type": "journal", "narration": "", "lines": [{{"ledger": "", "group": "", "debit": 0, "credit": 0}}]}}],
"rule": {{"party_contains": "", "type": "", "account_ledger": "", "account_group": ""}},
"questions": ["only if you truly cannot decide"]}}
Only include keys you need. Use new_entries for year-end adjustments (outstanding/prepaid expenses, accrued income, provisions) when asked."""


@router.post("/ca/clients/{bid}/ai/instruct/preview")
async def instruct_preview(body: InstructIn, ctx=Depends(ai_ctx)):
    import bank_instr
    p = bank_instr.parse(body.text)
    return {"rules": [{k: r.get(k) for k in ("line", "action", "keyword", "side", "ledger", "group")} for r in p["rules"]], "not_understood": p["not_understood"]}


@router.post("/ca/clients/{bid}/ai/instruct")
async def instruct(body: InstructIn, ctx=Depends(ai_ctx)):
    """Free, rule-based instructions (same simple forms as the bank instruction box) applied to draft entries."""
    import bank_instr
    _w(ctx)
    bid = ctx["business_id"]
    parsed = bank_instr.parse(body.text)
    if not parsed["rules"]:
        raise HTTPException(400, "No instruction understood. Use forms like 'ZOMATO = Staff Welfare (expense)', 'Treat AMAZON as Office Expenses' or 'Ignore SWEEP'.")
    ledgers = await _ledger_list(bid)
    drafts = await db.ai_entries.find({"business_id": bid, "status": {"$in": ["review", "ready"]}}, NO_ID).to_list(400)
    res, changes = {"entry_updates": []}, []
    for e in drafts:
        t = e["source"]
        text = " ".join(str(x or "") for x in (t.get("party"), t.get("narration"), (e["plan"].get("party") or {}).get("name"), e["plan"].get("narration")))
        for r in parsed["rules"]:
            if not bank_instr.hit({**r, "side": "both"}, text, True):
                continue
            r["count"] = r.get("count", 0) + 1
            if r["action"] == "ignore":
                await db.ai_entries.update_one({"id": e["id"]}, {"$set": {"status": "rejected", "reject_reason": f"Instruction: {r['line']}"},
                                                                 "$push": {"history": {"at": now_iso(), "by": ctx["name"], "action": "rejected by instruction"}}})
                changes.append(f"Entry {e['plan'].get('date')} {e['plan'].get('amount') or 0:,.2f}: skipped ({r['line']})")
            elif r.get("group") in ("sundry_debtors", "sundry_creditors"):
                res["entry_updates"].append({"id": e["id"], "party_name": r["ledger"], "party_group": r["group"]})
            else:
                res["entry_updates"].append({"id": e["id"], "account_name": r["ledger"], "account_group": r.get("group") or e["plan"].get("account", {}).get("group") or ""})
            break
    changes += await _apply_instruction(res, ctx, ledgers, {e["id"]: e for e in drafts})
    if body.remember:
        for r in parsed["rules"]:
            if r["action"] == "map":
                await db.ai_rules.insert_one({"id": new_id(), "business_id": bid, "text": r["line"], "party_contains": r["keyword"], "type": "",
                                              "account_ledger": r["ledger"], "account_group": r.get("group") or "", "by": ctx["name"], "at": now_iso()})
        changes.append("Saved as standing rules for future documents")
    rec = {"id": new_id(), "business_id": bid, "text": body.text, "explanation": f"{len(parsed['rules'])} rule(s) understood, {sum(r.get('count', 0) for r in parsed['rules'])} draft(s) matched",
           "changes": changes or ["No draft entries matched these rules"], "questions": [f"Not understood: {l}" for l in parsed["not_understood"]], "credits": 0,
           "by": ctx["name"], "at": now_iso()}
    await db.ai_instructions.insert_one({**rec})
    await audit("ai_instruction", rec["id"], "apply", ctx, after={"text": body.text, "changes": changes})
    return clean(rec)


def _src_of(e) -> dict:
    p, t = e["plan"], {**e["source"]}
    vt = p["voucher_type"]
    t["type"] = t.get("type") if vt == "purchase" and t.get("type") == "expense" else vt
    t.update({"date": p.get("date"), "narration": p.get("narration"), "invoice_no": p.get("reference_no"), "taxable": p.get("taxable"), "total": p.get("amount")})
    tax = p.get("tax") or 0
    t.update({"igst": tax, "cgst": 0, "sgst": 0} if p.get("gst_type") == "inter" else {"igst": 0, "cgst": tax / 2, "sgst": tax / 2})
    party, acc = p.get("party") or {}, p.get("account") or p.get("cash") or {}
    if party.get("group") in CASH_BANK and vt in ("sales", "purchase"):
        t["paid_by"] = party["group"]
    else:
        t.update({"party": party.get("name", t.get("party")), "party_group": party.get("group"), "party_gstin": party.get("gstin", t.get("party_gstin")), "paid_by": "credit" if vt in ("sales", "purchase") else t.get("paid_by")})
    if p.get("cash"):
        t["paid_by"] = p["cash"].get("group")
    elif acc:
        t.update({"account_ledger": acc.get("name"), "account_group": acc.get("group")})
    if p.get("lines"):
        t["lines"] = [{"ledger": x.get("name"), "group": x.get("group"), "debit": x["debit"], "credit": x["credit"]} for x in p["lines"]]
    return t


async def _apply_instruction(res, ctx, ledgers, drafts) -> list:
    from routes_ledgers import LedgerIn, update_ledger
    bid, out = ctx["business_id"], []
    by_id = {l["id"]: l for l in ledgers}
    for u in (res.get("ledger_updates") or [])[:100]:
        l = by_id.get(u.get("ledger_id"))
        if not l:
            continue
        name, group = (u.get("name") or l["name"]).strip(), u.get("group") or l["group"]
        if group not in GROUP_MAP or (l.get("system_key") and group != l["group"]):
            out.append(f"Skipped ledger {l['name']}: that group change is not allowed")
            continue
        try:
            await update_ledger(l["id"], LedgerIn(**{**{k: l.get(k) for k in LedgerIn.model_fields if l.get(k) is not None}, "name": name, "group": group}), user=ctx)
            out.append(f"Ledger {l['name']} -> {name} ({GROUP_MAP[group]['name']})")
        except HTTPException as ex:
            out.append(f"Skipped ledger {l['name']}: {ex.detail}")
    ledgers = await _ledger_list(bid)
    for u in (res.get("entry_updates") or [])[:400]:
        e = drafts.get(u.get("id"))
        if not e:
            continue
        t = _src_of(e)
        for a, b in (("voucher_type", "type"), ("party_name", "party"), ("account_name", "account_ledger"), ("account_group", "account_group"), ("narration", "narration")):
            if u.get(a):
                t[b] = u[a]
        if u.get("party_group"):
            t["party_group"] = u["party_group"]
        t["confidence"] = max(_num(t.get("confidence")), 0.8)
        t.pop("question", None)
        await _save_entry(bid, e["doc_id"], t, ledgers, eid=e["id"], by="Instruction")
        await db.ai_entries.update_one({"id": e["id"]}, {"$set": {"history": e["history"] + [{"at": now_iso(), "by": ctx["name"], "action": "changed by instruction"}]}})
        out.append(f"Entry {e['plan'].get('date')} {e['plan'].get('amount'):,.2f}: updated")
    for n in (res.get("new_entries") or [])[:50]:
        t = {"type": n.get("type") or "journal", "date": n.get("date"), "narration": n.get("narration"), "lines": n.get("lines") or [], "confidence": 0.75,
             "question": "Year-end adjustment proposed by AI - please check"}
        e = await _save_entry(bid, None, t, ledgers, by="AI instruction")
        out.append(f"New {t['type']} {e['plan'].get('date')} for {e['plan'].get('amount', 0):,.2f}: {t.get('narration') or ''}")
    return out


@router.get("/ca/clients/{bid}/ai/instructions")
async def instructions(ctx=Depends(ai_ctx)):
    return [clean(d) for d in await db.ai_instructions.find({"business_id": ctx["business_id"]}, NO_ID).sort("at", -1).to_list(100)]


@router.get("/ca/clients/{bid}/ai/rules")
async def rules(ctx=Depends(ai_ctx)):
    return [clean(d) for d in await db.ai_rules.find({"business_id": ctx["business_id"]}, NO_ID).to_list(200)]


@router.delete("/ca/clients/{bid}/ai/rules/{rid}")
async def delete_rule(rid: str, ctx=Depends(ai_ctx)):
    _w(ctx)
    await db.ai_rules.delete_one({"id": rid, "business_id": ctx["business_id"]})
    return {"ok": True}


# ---------- ledgers: merge / deactivate ----------
class MergeIn(BaseModel):
    from_id: str
    into_id: str


@router.post("/ca/clients/{bid}/ai/ledgers/merge")
async def merge(body: MergeIn, ctx=Depends(ai_ctx)):
    _w(ctx)
    bid = ctx["business_id"]
    a = await db.ledgers.find_one({"id": body.from_id, "business_id": bid, "active": True}, NO_ID)
    b = await db.ledgers.find_one({"id": body.into_id, "business_id": bid, "active": True}, NO_ID)
    if not a or not b or a["id"] == b["id"]:
        raise HTTPException(400, "Choose two different active ledgers")
    if a.get("system_key"):
        raise HTTPException(400, "System ledgers cannot be merged away")
    if GROUP_MAP[a["group"]]["nature"] != GROUP_MAP[b["group"]]["nature"]:
        raise HTTPException(400, f"{a['name']} and {b['name']} are of different nature - fix the group first")
    if await db.financial_years.find_one({"business_id": bid, "locked": True}) and await db.vouchers.find_one({"business_id": bid, "entries.ledger_id": a["id"]}):
        raise HTTPException(400, "A financial year is locked - unlock it before merging ledgers that have entries")
    from routes_ledgers import opening_signed
    sb = opening_signed(a) + opening_signed(b)
    await db.vouchers.update_many({"business_id": bid, "entries.ledger_id": a["id"]}, {"$set": {"entries.$[e].ledger_id": b["id"], "entries.$[e].ledger_name": b["name"]}},
                                  array_filters=[{"e.ledger_id": a["id"]}])
    for k, n in (("party_ledger_id", "party_name"), ("account_ledger_id", None)):
        await db.vouchers.update_many({"business_id": bid, k: a["id"]}, {"$set": {k: b["id"], **({n: b["name"]} if n else {})}})
    await db.ledgers.update_one({"id": b["id"]}, {"$set": {"opening_balance": round(abs(sb), 2), "opening_type": "Dr" if sb >= 0 else "Cr"}})
    await db.ledgers.update_one({"id": a["id"]}, {"$set": {"active": False, "merged_into": b["id"], "opening_balance": 0, "updated_at": now_iso()}})
    await db.ai_entries.update_many({"business_id": bid, "plan.party.ledger_id": a["id"]}, {"$set": {"plan.party.ledger_id": b["id"], "plan.party.name": b["name"]}})
    for k in ("account", "cash"):
        await db.ai_entries.update_many({"business_id": bid, f"plan.{k}.ledger_id": a["id"]}, {"$set": {f"plan.{k}.ledger_id": b["id"], f"plan.{k}.name": b["name"]}})
    await db.ai_entries.update_many({"business_id": bid, "plan.lines.ledger_id": a["id"]}, {"$set": {"plan.lines.$[x].ledger_id": b["id"], "plan.lines.$[x].name": b["name"]}},
                                    array_filters=[{"x.ledger_id": a["id"]}])
    await audit("ledger", a["id"], "merge", ctx, before=clean(a), after={"into": b["id"], "into_name": b["name"]})
    return {"ok": True, "message": f"{a['name']} merged into {b['name']}"}


class LedgerEdit(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    group: str
    gstin: str = ""
    opening_balance: float = Field(0, ge=0)
    opening_type: Literal["Dr", "Cr"] = "Dr"


@router.put("/ca/clients/{bid}/ai/ledgers/{lid}")
async def edit_ledger(lid: str, body: LedgerEdit, ctx=Depends(ai_ctx)):
    _w(ctx)
    from routes_ledgers import LedgerIn, update_ledger
    l = await db.ledgers.find_one({"id": lid, "business_id": ctx["business_id"]}, NO_ID)
    if not l:
        raise HTTPException(404, "Ledger not found")
    if body.group not in GROUP_MAP:
        raise HTTPException(400, "Choose a valid group")
    base = {k: l.get(k) for k in LedgerIn.model_fields if l.get(k) is not None}
    return clean(await update_ledger(lid, LedgerIn(**{**base, **body.model_dump()}), user=ctx))


@router.delete("/ca/clients/{bid}/ai/ledgers/{lid}")
async def remove_ledger(lid: str, ctx=Depends(ai_ctx)):
    _w(ctx)
    from routes_ledgers import deactivate_ledger
    await deactivate_ledger(lid, user=ctx)
    return {"ok": True}


@router.get("/ca/clients/{bid}/ai/ledgers")
async def ai_ledgers(ctx=Depends(ai_ctx)):
    bid = ctx["business_id"]
    rows = await db.vouchers.aggregate([{"$match": {"business_id": bid, "status": "active"}}, {"$unwind": "$entries"}, {"$group": {"_id": "$entries.ledger_id", "n": {"$sum": 1}}}]).to_list(None)
    used = {r["_id"]: r["n"] for r in rows}
    out = []
    for l in await _ledger_list(bid):
        out.append({k: l.get(k) for k in ("id", "name", "group", "gstin", "opening_balance", "opening_type", "system_key", "ai_created")} |
                   {"group_name": GROUP_MAP.get(l["group"], {}).get("name", l["group"]), "entries": used.get(l["id"], 0)})
    names = {}
    for l in out:
        names.setdefault(_norm(l["name"]), []).append(l["id"])
    for l in out:
        l["possible_duplicate"] = len(names.get(_norm(l["name"]), [])) > 1
    return out


# ---------- review dashboard & final approval ----------
async def _final_of(bid, on_date):
    fy = await db.financial_years.find_one({"business_id": bid, "start_date": {"$lte": on_date}, "end_date": {"$gte": on_date}}, NO_ID)
    return fy and await db.ai_finals.find_one({"business_id": bid, "fy_id": fy["id"], "status": "approved"}, NO_ID)


async def _fy(bid, fy_id=None):
    q = {"business_id": bid, **({"id": fy_id} if fy_id else {"is_active": True})}
    fy = await db.financial_years.find_one(q, NO_ID) or await db.financial_years.find_one({"business_id": bid}, NO_ID, sort=[("start_date", -1)])
    if not fy:
        raise HTTPException(400, "This client has no financial year yet")
    return fy


@router.get("/ca/clients/{bid}/ai/summary")
async def summary(fy_id: str = "", ctx=Depends(ai_ctx)):
    from routes_reports import closing_signed
    bid = ctx["business_id"]
    fy = await _fy(bid, fy_id or None)
    cnt = lambda c, q: db[c].count_documents({"business_id": bid, **q})
    by = {r["_id"]: r["n"] for r in await db.ai_entries.aggregate([{"$match": {"business_id": bid}}, {"$group": {"_id": "$status", "n": {"$sum": 1}}}]).to_list(None)}
    warn = await cnt("ai_entries", {"status": {"$in": ["review", "ready"]}, "issues.level": "warn"})
    asks = await cnt("ai_entries", {"status": "review", "issues.level": {"$in": ["ask", "block"]}})
    bank_pending = await cnt("bank_txns", {"status": "pending"})
    no_doc = await cnt("bank_txns", {"status": "posted", "debit": {"$gt": 25000}, "docs.0": {"$exists": False}})
    ledgers, bal = await closing_signed(bid, fy["end_date"])
    tb = round(sum(bal.values()), 2)
    final = clean(await db.ai_finals.find_one({"business_id": bid, "fy_id": fy["id"]}, NO_ID) or {}) or None
    dep = bool(await db.vouchers.find_one({"business_id": bid, "status": "active", "system_tag": {"$regex": "^depreciation:"},
                                           "date": {"$gte": fy["start_date"], "$lte": fy["end_date"]}}))
    checks = [{"key": "docs", "label": "All documents read", "ok": not await cnt("ai_docs", {"status": "processing"})},
              {"key": "review", "label": "No AI entries waiting for review", "ok": not (by.get("review", 0) + by.get("ready", 0))},
              {"key": "bank", "label": "Bank statement entries all posted or matched", "ok": not bank_pending},
              {"key": "tb", "label": "Trial balance agrees", "ok": abs(tb) < 0.01},
              {"key": "dep", "label": "Depreciation posted (Dep & Tax)", "ok": dep, "optional": True}]
    return {"fy": {"id": fy["id"], "name": fy["name"], "start_date": fy["start_date"], "end_date": fy["end_date"], "locked": fy.get("locked", False)},
            "documents": await cnt("ai_docs", {}), "documents_failed": await cnt("ai_docs", {"status": "failed"}), "pages": sum(d.get("pages", 0) for d in await db.ai_docs.find({"business_id": bid}, {"pages": 1}).to_list(5000)),
            "entries": {"review": by.get("review", 0), "ready": by.get("ready", 0), "approved": by.get("approved", 0), "rejected": by.get("rejected", 0)},
            "ledgers_created": await cnt("ledgers", {"ai_created": True, "active": True}), "needs_clarification": asks, "warnings": warn,
            "unmatched_bank": bank_pending, "missing_documents": no_doc, "tb_difference": tb, "checks": checks,
            "final": final, "ready_for_final": all(c["ok"] for c in checks if not c.get("optional")),
            "credits": {"balance": await _balance(_home(ctx)), "used_for_client": -sum(x["credits"] for x in await db.ai_credit_log.find({"business_id": _home(ctx), "client_bid": bid, "kind": {"$in": ["usage", "refund"]}}, {"credits": 1}).to_list(10000))}}


class FinalIn(BaseModel):
    fy_id: str
    note: str = ""


@router.post("/ca/clients/{bid}/ai/final/approve")
async def approve_final(body: FinalIn, ctx=Depends(ai_ctx)):
    if ctx["role"] != "admin":
        raise HTTPException(403, "Only the CA admin can approve final accounts")
    s = await summary(body.fy_id, ctx)
    if not s["ready_for_final"]:
        raise HTTPException(400, "Not ready: " + "; ".join(c["label"] for c in s["checks"] if not c["ok"] and not c.get("optional")))
    fy = s["fy"]
    rec = {"business_id": ctx["business_id"], "fy_id": fy["id"], "status": "approved", "approved_by": ctx["name"], "approved_at": now_iso(), "note": body.note[:300]}
    await db.ai_finals.update_one({"business_id": ctx["business_id"], "fy_id": fy["id"]}, {"$set": rec}, upsert=True)
    await db.financial_years.update_one({"id": fy["id"]}, {"$set": {"locked": True}})
    await audit("ai_final", fy["id"], "approve", ctx, note=f"Final accounts {fy['name']} approved and year locked")
    return rec


@router.post("/ca/clients/{bid}/ai/final/reopen")
async def reopen_final(body: FinalIn, ctx=Depends(ai_ctx)):
    if ctx["role"] != "admin":
        raise HTTPException(403, "Only the CA admin can reopen final accounts")
    r = await db.ai_finals.update_one({"business_id": ctx["business_id"], "fy_id": body.fy_id, "status": "approved"},
                                      {"$set": {"status": "reopened", "reopened_by": ctx["name"], "reopened_at": now_iso(), "note": body.note[:300]}})
    if not r.modified_count:
        raise HTTPException(400, "These final accounts are not approved")
    await db.financial_years.update_one({"id": body.fy_id, "business_id": ctx["business_id"]}, {"$set": {"locked": False}})
    await audit("ai_final", body.fy_id, "reopen", ctx, note=body.note[:300])
    return {"ok": True}


# ---------- wallet & top-up ----------
@router.get("/ai/wallet")
async def wallet(user=Depends(ANY)):
    home = await wallet_key(_home(user))
    usage = await db.ai_credit_log.aggregate([{"$match": {"business_id": home, "kind": {"$in": ["usage", "refund"]}}}, {"$group": {"_id": "$client_bid", "used": {"$sum": "$credits"}}}]).to_list(None)
    names = {b["id"]: b["name"] for b in await db.businesses.find({"id": {"$in": [u["_id"] for u in usage]}}, {"_id": 0, "id": 1, "name": 1}).to_list(1000)}
    from billing import _rzp
    firm = await db.businesses.find_one({"id": home}, {"_id": 0, "name": 1}) or {}
    return {"balance": await _balance(home), "firm_name": firm.get("name", ""), "can_topup": (user.get("home_role") or user["role"]) == "admin",
            "settings": await ai_settings(), "payments_enabled": bool(_rzp()[1]),
            "per_client": sorted([{"business_id": u["_id"], "name": names.get(u["_id"], "-"), "used": round(-u["used"], 2)} for u in usage], key=lambda x: -x["used"]),
            "log": await db.ai_credit_log.find({"business_id": home}, NO_ID).sort("at", -1).to_list(50)}


def _firm_admin(user):
    if (user.get("home_role") or user["role"]) != "admin":
        raise HTTPException(403, "Only your firm's admin can top up AI credits")


class PackIn(BaseModel):
    pack: str


@router.post("/ai/topup/order")
async def topup_order(body: PackIn, user=Depends(ANY)):
    _firm_admin(user)
    from billing import _rzp
    pack = next((p for p in (await ai_settings())["packs"] if p["key"] == body.pack), None)
    if not pack:
        raise HTTPException(400, "Choose a credit pack")
    client, kid = _rzp()
    if not client:
        raise HTTPException(503, "Online top-up is not switched on yet. Pay by bank transfer or cash and support will add the credits for you.")
    order = client.order.create({"amount": int(round(pack["total"] * 100)), "currency": "INR", "payment_capture": 1, "notes": {"business_id": (await wallet_key(_home(user))), "ai_pack": pack["key"]}})
    await db.ai_payments.insert_one({"id": new_id(), "business_id": (await wallet_key(_home(user))), "order_id": order["id"], "pack": pack, "status": "created", "at": now_iso()})
    return {"order_id": order["id"], "amount": order["amount"], "currency": "INR", "key_id": kid, "pack": pack}


class VerifyIn(BaseModel):
    razorpay_order_id: str
    razorpay_payment_id: str
    razorpay_signature: str


@router.post("/ai/topup/verify")
async def topup_verify(body: VerifyIn, user=Depends(ANY)):
    _firm_admin(user)
    from billing import _rzp
    client, _ = _rzp()
    if not client:
        raise HTTPException(503, "Online payments are not configured")
    try:
        client.utility.verify_payment_signature(body.model_dump())
    except Exception:
        raise HTTPException(400, "Payment verification failed")
    pay = await db.ai_payments.find_one_and_update({"order_id": body.razorpay_order_id, "business_id": (await wallet_key(_home(user))), "status": "created"},
                                                   {"$set": {"status": "paid", "payment_id": body.razorpay_payment_id, "paid_at": now_iso()}})
    if not pay:
        return {"ok": True, "already": True, "balance": await _balance((await wallet_key(_home(user))))}
    await _credit((await wallet_key(_home(user))), pay["pack"]["credits"], "topup", user, f"Online top-up {pay['pack']['credits']} credits", ref=body.razorpay_payment_id)
    await audit("ai_credits", (await wallet_key(_home(user))), "topup", user, note=f"{pay['pack']['credits']} credits, Rs {pay['pack']['total']}")
    return {"ok": True, "balance": await _balance((await wallet_key(_home(user))))}


# ---------- super admin ----------
class PackDef(BaseModel):
    key: str = Field(pattern=r"^[a-z0-9_]{2,20}$")
    credits: int = Field(gt=0, le=1000000)
    price: float = Field(gt=0, le=1000000)


class AiSettingsIn(BaseModel):
    credits_per_page: float = Field(gt=0, le=100)
    instruction_credits: float = Field(ge=2, le=5)
    chat_credits: float = Field(1, gt=0, le=20)
    packs: List[PackDef] = Field(min_length=1, max_length=10)


@router.get("/super/ai")
async def super_ai(user=Depends(SUPER)):
    firms = await ca_firms()
    fids = {f["id"] for f in firms}
    ws = await db.ai_wallets.find({}, NO_ID).to_list(2000)
    names = {b["id"]: b for b in await db.businesses.find({"id": {"$in": [w["business_id"].removeprefix("own:") for w in ws]}}, {"_id": 0, "id": 1, "name": 1, "owner_email": 1}).to_list(2000)}
    names.update({f"own:{k}": {**v, "name": f"{v['name']} (own books)"} for k, v in list(names.items())})
    used = {r["_id"]: -r["n"] for r in await db.ai_credit_log.aggregate([{"$match": {"kind": {"$in": ["usage", "refund"]}}}, {"$group": {"_id": "$business_id", "n": {"$sum": "$credits"}}}]).to_list(None)}
    stranded = []
    for w in ws:
        if w["business_id"] not in fids and w.get("balance", 0) > 0:
            fs = await firms_of(w["business_id"])
            if fs:
                stranded.append({"business_id": w["business_id"], "name": names.get(w["business_id"], {}).get("name", "-"), "balance": round(w["balance"], 2), "firms": fs})
    return {"settings": await ai_settings(), "firms": firms, "stranded": stranded,
            "wallets": [{"business_id": w["business_id"], "name": names.get(w["business_id"], {}).get("name", "-"), "is_firm": w["business_id"] in fids,
                         "email": names.get(w["business_id"], {}).get("owner_email", ""), "balance": round(w["balance"], 2),
                         "used": round(used.get(w["business_id"], 0), 2)} for w in ws]}


@router.put("/super/ai/settings")
async def super_ai_settings(body: AiSettingsIn, user=Depends(SUPER)):
    if len({p.key for p in body.packs}) != len(body.packs):
        raise HTTPException(400, "Each pack needs its own key")
    before = await ai_settings()
    await db.ai_settings.update_one({"id": "default"}, {"$set": {"id": "default", **body.model_dump(), "updated_at": now_iso()}}, upsert=True)
    await audit("ai_settings", "default", "edit", user, before=before, after=body.model_dump())
    return await ai_settings()


async def firms_of(bid: str) -> list:
    """CA firms (home businesses of member users) that manage this client business."""
    uids = [m["user_id"] for m in await db.memberships.find({"business_id": bid}, {"_id": 0, "user_id": 1}).to_list(500)]
    homes = {u["business_id"] for u in await db.users.find({"id": {"$in": uids}}, {"_id": 0, "business_id": 1}).to_list(500)} - {bid}
    return [b async for b in db.businesses.find({"id": {"$in": list(homes)}}, {"_id": 0, "id": 1, "name": 1})]


async def ca_firms() -> list:
    rows = await db.memberships.aggregate([
        {"$lookup": {"from": "users", "localField": "user_id", "foreignField": "id", "as": "u"}}, {"$unwind": "$u"},
        {"$match": {"$expr": {"$ne": ["$u.business_id", "$business_id"]}}},
        {"$group": {"_id": "$u.business_id", "clients": {"$addToSet": "$business_id"}}}]).to_list(None)
    names = {b["id"]: b for b in await db.businesses.find({"id": {"$in": [r["_id"] for r in rows]}}, {"_id": 0, "id": 1, "name": 1, "owner_email": 1}).to_list(2000)}
    return sorted([{"id": r["_id"], "name": names[r["_id"]]["name"], "email": names[r["_id"]].get("owner_email", ""), "clients": len(r["clients"]),
                    "balance": await _balance(r["_id"])} for r in rows if r["_id"] in names], key=lambda x: x["name"].lower())


async def credit_target(bid: str, firm_id: str = "") -> dict:
    """Where credits for `bid` must go: itself if it is a CA firm / standalone, else the managing CA firm."""
    b = await db.businesses.find_one({"id": bid}, {"_id": 0, "id": 1, "name": 1})
    if not b:
        raise HTTPException(404, "Organization not found")
    if any(f["id"] == bid for f in await ca_firms()):
        return {"target": b, "firms": [], "client": None}
    firms = await firms_of(bid)
    if not firms:
        return {"target": b, "firms": [], "client": None}
    pick = next((f for f in firms if f["id"] == firm_id), None) or (firms[0] if len(firms) == 1 else None)
    return {"target": pick, "firms": firms, "client": b}


async def move_client_credits(client_bid: str, firm: dict, user: dict, reason: str) -> float:
    """Idempotent: zero the client wallet atomically with a pending marker, then credit the firm once per move id."""
    w = await db.ai_wallets.find_one({"business_id": client_bid}, NO_ID)
    if not w:
        return 0.0
    pend = w.get("move_pending")
    if not pend:
        if w.get("balance", 0) <= 0:
            return 0.0
        pend = {"move_id": new_id(), "firm_id": firm["id"], "credits": round(w["balance"], 2)}
        got = await db.ai_wallets.find_one_and_update({"business_id": client_bid, "balance": w["balance"], "move_pending": {"$exists": False}},
                                                      {"$set": {"balance": 0, "move_pending": pend}})
        if not got:
            return 0.0
    if not await db.ai_credit_log.find_one({"ref": pend["move_id"], "kind": "moved_in"}):
        fb = await db.businesses.find_one({"id": pend["firm_id"]}, {"_id": 0, "id": 1, "name": 1}) or firm
        cb = await db.businesses.find_one({"id": client_bid}, {"_id": 0, "name": 1}) or {}
        await _credit(pend["firm_id"], pend["credits"], "moved_in", user, f"Moved from client business {cb.get('name', client_bid)} ({reason})", client_bid, ref=pend["move_id"])
        await db.ai_credit_log.insert_one({"id": new_id(), "business_id": client_bid, "client_bid": client_bid, "kind": "moved_out", "credits": -pend["credits"],
                                           "note": f"Moved to CA firm {fb['name']}", "ref": pend["move_id"], "by": user.get("name"), "at": now_iso()})
        await audit("ai_credits", client_bid, "move_to_firm", {**user, "business_id": pend["firm_id"]},
                    note=f"{pend['credits']:g} AI credits moved from client {cb.get('name', client_bid)} to CA firm {fb['name']} ({reason})")
    await db.ai_wallets.update_one({"business_id": client_bid, "move_pending.move_id": pend["move_id"]}, {"$unset": {"move_pending": ""}})
    return pend["credits"]


async def migrate_client_credits():
    """Startup: move credits wrongly added to CA client businesses into the managing CA firm (single firm only)."""
    sysuser = {"id": "system", "name": "System migration", "email": "system", "role": "superadmin"}
    firm_ids = {f["id"] for f in await ca_firms()}
    async for w in db.ai_wallets.find({"$or": [{"balance": {"$gt": 0}}, {"move_pending": {"$exists": True}}]}, NO_ID):
        bid = w["business_id"]
        if bid in firm_ids:
            continue
        if w.get("move_pending"):
            await move_client_credits(bid, {"id": w["move_pending"]["firm_id"]}, sysuser, "startup migration (resumed)")
            continue
        firms = await firms_of(bid)
        if len(firms) == 1:
            n = await move_client_credits(bid, firms[0], sysuser, "startup migration")
            log.info("AI credits: moved %s from client %s to firm %s", n, bid, firms[0]["id"])
        elif len(firms) > 1:
            log.warning("AI credits on client %s managed by %d firms - Super Admin must choose", bid, len(firms))


class GrantIn(BaseModel):
    business_id: str
    credits: float = Field(gt=0, le=1000000)
    reference: str = Field(min_length=2, max_length=80)
    amount: float = Field(0, ge=0)
    note: str = ""
    firm_id: str = ""
    own_books: bool = False


@router.get("/super/ai/target")
async def super_target(business_id: str, firm_id: str = "", user=Depends(SUPER)):
    t = await credit_target(business_id, firm_id)
    if t["target"]:
        t["target"] = {**t["target"], "balance": await _balance(t["target"]["id"])}
    return t


@router.post("/super/ai/credits")
async def super_grant(body: GrantIn, user=Depends(SUPER)):
    if body.own_books:
        b = await db.businesses.find_one({"id": body.business_id}, {"_id": 0, "id": 1, "name": 1})
        if not b:
            raise HTTPException(404, "Organization not found")
        key = await wallet_key(b["id"])
        await _credit(key, body.credits, "manual", user, f"Added by support for own books: {body.note or 'payment received'} (Rs {body.amount:g})", ref=body.reference)
        await audit("ai_credits", b["id"], "manual_add_own", user, after={**body.model_dump(), "wallet": key})
        return {"ok": True, "credited_business_id": key, "credited_name": f"{b['name']} (own books)", "redirected_from": None, "balance": await _balance(key)}
    t = await credit_target(body.business_id, body.firm_id)
    if not t["target"]:
        raise HTTPException(409, f"{t['client']['name']} is managed by {len(t['firms'])} CA firms - choose which firm gets the credits")
    firm = t["target"]
    via = f" (picked client {t['client']['name']})" if t["client"] else ""
    await _credit(firm["id"], body.credits, "manual", user, f"Added by support: {body.note or 'payment received'} (Rs {body.amount:g}){via}", t["client"]["id"] if t["client"] else None, ref=body.reference)
    await audit("ai_credits", firm["id"], "manual_add", user, after={**body.model_dump(), "credited_business_id": firm["id"]})
    return {"ok": True, "credited_business_id": firm["id"], "credited_name": firm["name"], "redirected_from": t["client"]["name"] if t["client"] else None,
            "balance": await _balance(firm["id"])}


class MoveIn(BaseModel):
    client_bid: str
    firm_id: str


@router.post("/super/ai/move")
async def super_move(body: MoveIn, user=Depends(SUPER)):
    firm = next((f for f in await firms_of(body.client_bid) if f["id"] == body.firm_id), None)
    if not firm:
        raise HTTPException(400, "That CA firm does not manage this client")
    n = await move_client_credits(body.client_bid, firm, user, "moved by Super Admin")
    return {"ok": True, "moved": n, "balance": await _balance(firm["id"])}
