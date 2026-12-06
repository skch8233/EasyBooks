"""Round 28 Phase 2: bill-wise allocation. Natural-side lines (Dr for customers, Cr for suppliers) create bills; opposite-side lines settle them -
first the bills named in their 'against' allocations, then oldest-first (FIFO, as before for unallocated entries). Leftover is an advance / on account."""
from datetime import date, timedelta
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException

from auth import ANY
from db import NO_ID, db
from routes_ledgers import opening_signed

router = APIRouter(prefix="/api")
PARTY = {"sundry_debtors": 1, "sundry_creditors": -1}


def _due(d, days):
    return (date.fromisoformat(d) + timedelta(days=days)).isoformat() if d else None


async def _vouchers(bid, ids, as_of=None, exclude_vid=None):
    q = {"business_id": bid, "status": "active", "entries.ledger_id": {"$in": ids}}
    if as_of:
        q["date"] = {"$lte": as_of}
    if exclude_vid:
        q["id"] = {"$ne": exclude_vid}
    return await db.vouchers.find(q, {"_id": 0, "items": 0}).sort([("date", 1), ("created_at", 1)]).to_list(100000)


def party_bills(led: dict, vouchers: list, days: int, as_of: str) -> dict:
    sign = PARTY[led["group"]]
    ob = opening_signed(led) * sign
    bills, settle = [], []
    if ob > 0.005:
        bills.append({"voucher_id": None, "voucher_no": "Opening Balance", "ref_no": "Opening", "date": None, "due_date": None, "amount": round(ob, 2)})
    pool = max(-ob, 0)
    for v in vouchers:
        es = [e for e in v["entries"] if e["ledger_id"] == led["id"]]
        net = round(sum((e["debit"] - e["credit"]) * sign for e in es), 2)
        if net > 0.005:
            bills.append({"voucher_id": v["id"], "voucher_no": v["voucher_no"], "ref_no": v.get("reference_no") or v["voucher_no"], "date": v["date"],
                          "due_date": _due(v["date"], days), "amount": net, "voucher_type": v["voucher_type"]})
        elif net < -0.005:
            refs = [r for e in es for r in e.get("bill_refs") or [] if r.get("type") == "against" and r.get("ref_id")]
            settle.append((v, -net, refs))
    by_id = {b["voucher_id"]: b for b in bills if b["voucher_id"]}
    for b in bills:
        b["pending"] = b["amount"]
    for v, amt, refs in settle:
        for r in refs:
            b = by_id.get(r["ref_id"])
            use = min(r["amount"], amt, b["pending"]) if b else 0
            if b:
                b["pending"] = round(b["pending"] - use, 2)
            amt -= use
        pool += amt
    for b in sorted(bills, key=lambda x: x["date"] or ""):
        use = min(pool, b["pending"])
        b["pending"] = round(b["pending"] - use, 2)
        pool -= use
    open_ = []
    for b in bills:
        if b["pending"] > 0.005:
            od = (date.fromisoformat(as_of) - date.fromisoformat(b["due_date"])).days if b["due_date"] else None
            age = (date.fromisoformat(as_of) - date.fromisoformat(b["date"])).days if b["date"] else None
            open_.append({**b, "days_overdue": max(od, 0) if od is not None else None, "age_days": age, "overdue": b["due_date"] is None or b["due_date"] < as_of})
    return {"bills": open_, "advance": round(pool, 2)}


async def _ledger(bid, lid):
    led = await db.ledgers.find_one({"id": lid, "business_id": bid}, NO_ID)
    if not led or led["group"] not in PARTY:
        raise HTTPException(400, "Bill-wise details are kept for customer and supplier ledgers only")
    return led


async def _days(bid, led):
    s = await db.settings.find_one({"business_id": bid}, {"_id": 0, "default_credit_days": 1}) or {}
    return led["credit_days"] if led.get("credit_days") is not None else s.get("default_credit_days", 30)


@router.get("/bills/open")
async def open_bills(ledger_id: str, exclude_voucher_id: Optional[str] = None, as_of: Optional[str] = None, user=Depends(ANY)):
    bid = user["business_id"]
    led = await _ledger(bid, ledger_id)
    as_of = as_of or date.today().isoformat()
    r = party_bills(led, await _vouchers(bid, [ledger_id], exclude_vid=exclude_voucher_id), await _days(bid, led), max(as_of, "1900-01-01"))
    return {"ledger": led["name"], "side": "Dr" if PARTY[led["group"]] == 1 else "Cr", **r}


async def check_refs(bid: str, entries: list, ledgers: dict, vid: Optional[str] = None):
    for e in entries:
        if not e.bill_refs:
            continue
        led = ledgers[e.ledger_id]
        if led["group"] not in PARTY:
            raise HTTPException(400, f"Bill-wise allocation is only for customer and supplier ledgers ('{led['name']}')")
        line = e.debit or e.credit
        if round(sum(r.amount for r in e.bill_refs), 2) > round(line, 2) + 0.005:
            raise HTTPException(400, f"Bill allocations for '{led['name']}' are more than the line amount {line:,.2f}")
        against = [r for r in e.bill_refs if r.type == "against"]
        if not against:
            continue
        natural = (e.debit > 0) == (PARTY[led["group"]] == 1)
        if natural:
            raise HTTPException(400, f"'Against bill' settles bills, so use it on the {'credit' if PARTY[led['group']] == 1 else 'debit'} side of '{led['name']}'")
        full = await _ledger(bid, e.ledger_id)
        allb = {b["voucher_id"]: b for b in party_bills_raw(full, await _vouchers(bid, [e.ledger_id], exclude_vid=vid)) if b["voucher_id"]}
        for a in against:
            b = allb.get(a.ref_id)
            if not b:
                raise HTTPException(400, f"Bill {a.ref_no or a.ref_id} is not an open bill of '{led['name']}'")
            if a.amount > b["pending"] + 0.005:
                raise HTTPException(400, f"Only {b['pending']:,.2f} is pending on bill {b['voucher_no']}")
            a.ref_no = b["voucher_no"]
            b["pending"] = round(b["pending"] - a.amount, 2)


def party_bills_raw(led: dict, vouchers: list) -> list:
    """Bills with only explicit allocations applied (no FIFO) - the limit for a new 'against' allocation."""
    sign = PARTY[led["group"]]
    bills = {}
    for v in vouchers:
        es = [e for e in v["entries"] if e["ledger_id"] == led["id"]]
        net = round(sum((e["debit"] - e["credit"]) * sign for e in es), 2)
        if net > 0.005:
            bills[v["id"]] = {"voucher_id": v["id"], "voucher_no": v["voucher_no"], "pending": net}
    for v in vouchers:
        for e in v["entries"]:
            if e["ledger_id"] == led["id"]:
                for r in e.get("bill_refs") or []:
                    if r.get("type") == "against" and r.get("ref_id") in bills:
                        bills[r["ref_id"]]["pending"] = round(bills[r["ref_id"]]["pending"] - r["amount"], 2)
    return list(bills.values())


@router.get("/reports/bill-outstanding")
async def bill_outstanding(kind: Literal["receivable", "payable"] = "receivable", to_date: Optional[str] = None, user=Depends(ANY)):
    bid = user["business_id"]
    to_date = to_date or date.today().isoformat()
    grp = "sundry_debtors" if kind == "receivable" else "sundry_creditors"
    leds = await db.ledgers.find({"business_id": bid, "group": grp, "active": True}, NO_ID).sort("name", 1).to_list(10000)
    vs = await _vouchers(bid, [l["id"] for l in leds], as_of=to_date)
    by = {l["id"]: [] for l in leds}
    for v in vs:
        for lid in {e["ledger_id"] for e in v["entries"]} & set(by):
            by[lid].append(v)
    s = await db.settings.find_one({"business_id": bid}, {"_id": 0, "default_credit_days": 1}) or {}
    parties, buckets = [], {"0-30": 0.0, "31-60": 0.0, "61-90": 0.0, "90+": 0.0}
    for l in leds:
        r = party_bills(l, by[l["id"]], l["credit_days"] if l.get("credit_days") is not None else s.get("default_credit_days", 30), to_date)
        if not r["bills"] and r["advance"] < 0.005:
            continue
        for b in r["bills"]:
            a = b["age_days"] or 0
            k = "0-30" if a <= 30 else "31-60" if a <= 60 else "61-90" if a <= 90 else "90+"
            b["bucket"] = k
            buckets[k] += b["pending"]
        parties.append({"ledger_id": l["id"], "party": l["name"], "pending": round(sum(b["pending"] for b in r["bills"]), 2), **r})
    return {"kind": kind, "to_date": to_date, "parties": parties, "buckets": {k: round(v, 2) for k, v in buckets.items()},
            "total": round(sum(p["pending"] for p in parties), 2), "advances": round(sum(p["advance"] for p in parties), 2)}
