"""Round 28 Phase 2: automatic year-end closing. Posts one closing journal on the last day of the year that clears every income and
expense ledger into the chosen capital / reserves ledger, creates the next year if needed, and locks the year. Re-open reverses it."""
from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from accounting import GROUP_MAP
from auth import ADMIN, ANY
from db import NO_ID, audit, clean, db, new_id, now_iso

router = APIRouter(prefix="/api/year-end")


async def _fy(fid, bid):
    fy = await db.financial_years.find_one({"id": fid, "business_id": bid}, NO_ID)
    if not fy:
        raise HTTPException(404, "Financial year not found")
    return fy


async def _lines(bid, fy):
    from routes_reports import _ledgers, _moves
    leds = await _ledgers(bid)
    mv = await _moves(bid, from_date=fy["start_date"], to_date=fy["end_date"], exclude_closing=True)
    lines, net = [], 0.0
    for lid, (dr, cr) in mv.items():
        l = leds.get(lid)
        if not l or GROUP_MAP.get(l["group"], {}).get("nature") not in ("income", "expense"):
            continue
        b = round(dr - cr, 2)
        if abs(b) < 0.005:
            continue
        lines.append({"ledger_id": lid, "ledger": l["name"], "group": GROUP_MAP[l["group"]]["name"], "debit": -b if b < 0 else 0, "credit": b if b > 0 else 0})
        net -= b
    return sorted(lines, key=lambda x: (x["group"], x["ledger"])), round(net, 2)


@router.get("/{fid}/preview")
async def preview(fid: str, user=Depends(ANY)):
    bid = user["business_id"]
    fy = await _fy(fid, bid)
    lines, net = await _lines(bid, fy)
    from routes_reports import trial_balance
    tb = await trial_balance(to_date=fy["end_date"], project_id=None, user=user)
    pend = await db.voucher_drafts.count_documents({"business_id": bid, "status": "pending", "date": {"$gte": fy["start_date"], "$lte": fy["end_date"]}})
    earlier_open = await db.financial_years.count_documents({"business_id": bid, "end_date": {"$lt": fy["start_date"]}, "closed": {"$ne": True}})
    nxt = await db.financial_years.find_one({"business_id": bid, "start_date": {"$gt": fy["end_date"]}}, NO_ID)
    capital = await db.ledgers.find({"business_id": bid, "active": True, "group": "capital"},
                                    {"_id": 0, "id": 1, "name": 1}).sort("name", 1).to_list(200)
    checks = [
        {"key": "balanced", "ok": tb["balanced"], "label": "Trial balance is balanced at year end"},
        {"key": "approvals", "ok": pend == 0, "label": f"No vouchers waiting for approval in this year ({pend} pending)" if pend else "No vouchers waiting for approval in this year"},
        {"key": "earlier", "ok": earlier_open == 0, "label": "Earlier years are closed" if not earlier_open else f"{earlier_open} earlier year(s) are not closed yet (allowed, but close them in order)", "warn_only": True},
    ]
    return {"fy": clean(fy), "closed": bool(fy.get("closed")), "closing": fy.get("closing"), "lines": lines, "net_profit": net, "checks": checks,
            "next_year": nxt["name"] if nxt else None, "capital_ledgers": capital,
            "can_close": all(c["ok"] or c.get("warn_only") for c in checks) and not fy.get("closed")}


class CloseIn(BaseModel):
    transfer_ledger_id: str


@router.post("/{fid}/close")
async def close_year(fid: str, body: CloseIn, user=Depends(ADMIN)):
    bid = user["business_id"]
    p = await preview(fid, user)
    fy = p["fy"]
    if fy.get("closed"):
        raise HTTPException(400, f"{fy['name']} is already closed")
    bad = [c["label"] for c in p["checks"] if not c["ok"] and not c.get("warn_only")]
    if bad:
        raise HTTPException(400, "Cannot close yet: " + "; ".join(bad))
    cap = await db.ledgers.find_one({"id": body.transfer_ledger_id, "business_id": bid, "active": True}, NO_ID)
    if not cap or cap["group"] != "capital":
        raise HTTPException(400, "Choose a capital or reserves ledger to receive the year's profit or loss")
    claim = await db.financial_years.update_one({"id": fid, "closed": {"$ne": True}, "closing_in_progress": {"$ne": True}}, {"$set": {"closing_in_progress": True}})
    if not claim.modified_count:
        raise HTTPException(400, "This year is already being closed")
    try:
        entries = [{"ledger_id": l["ledger_id"], "ledger_name": l["ledger"], "debit": l["debit"], "credit": l["credit"]} for l in p["lines"]]
        net = p["net_profit"]
        if abs(net) >= 0.005:
            entries.append({"ledger_id": cap["id"], "ledger_name": cap["name"], "debit": -net if net < 0 else 0, "credit": net if net > 0 else 0})
        vid = None
        if entries:
            vid = new_id()
            n = await db.vouchers.count_documents({"business_id": bid, "fy_id": fid, "closing": True})
            doc = {"id": vid, "business_id": bid, "fy_id": fid, "seq": 0, "voucher_no": f"JV/{fy['name']}/CLOSING" + (f"-{n + 1}" if n else ""), "voucher_type": "journal", "date": fy["end_date"],
                   "narration": f"Year-end closing {fy['name']}: income and expenses transferred to {cap['name']} ({'profit' if net >= 0 else 'loss'} {abs(net):,.2f})",
                   "reference_no": "YEAR-END", "gst_type": "none", "party_ledger_id": cap["id"], "party_name": cap["name"], "account_ledger_id": None,
                   "items": [], "totals": {}, "amount": round(sum(e["debit"] for e in entries), 2), "entries": entries, "project_id": None, "project_code": "", "project_name": "",
                   "invoice_format": "goods", "gst_meta": {}, "status": "active", "closing": True, "created_by": user["name"], "created_at": now_iso(), "updated_at": now_iso()}
            await db.vouchers.insert_one({**doc})
        closing = {"voucher_id": vid, "was_locked": bool(fy.get("locked")), "net_profit": net, "transfer_ledger_id": cap["id"], "transfer_ledger": cap["name"], "closed_by": user["name"], "closed_at": now_iso()}
        nxt = None
        if not p["next_year"]:
            from business import fy_doc
            nxt = fy_doc(int(fy["end_date"][:4]), bid)
            if not await db.financial_years.find_one({"business_id": bid, "name": nxt["name"]}):
                await db.financial_years.insert_one({**nxt})
        await db.financial_years.update_one({"id": fid}, {"$set": {"closed": True, "locked": True, "closing": closing}, "$unset": {"closing_in_progress": ""}})
    except Exception:
        await db.financial_years.update_one({"id": fid}, {"$unset": {"closing_in_progress": ""}})
        raise
    await audit("financial_year", fid, "year_end_close", user, after=closing, note=f"Closed {fy['name']} - net {net:,.2f} to {cap['name']}")
    return {"ok": True, "closing": closing, "next_year_created": nxt["name"] if nxt else None}


class ReopenIn(BaseModel):
    reason: str


@router.post("/{fid}/reopen")
async def reopen(fid: str, body: ReopenIn, user=Depends(ADMIN)):
    bid = user["business_id"]
    fy = await _fy(fid, bid)
    if not fy.get("closed"):
        raise HTTPException(400, "This year is not closed")
    if len(body.reason.strip()) < 3:
        raise HTTPException(400, "Give a reason for re-opening the year")
    later = await db.financial_years.count_documents({"business_id": bid, "start_date": {"$gt": fy["end_date"]}, "closed": True})
    if later:
        raise HTTPException(400, "Re-open the later closed year(s) first")
    vid = (fy.get("closing") or {}).get("voucher_id")
    if vid:
        await db.vouchers.update_one({"id": vid, "closing": True}, {"$set": {"status": "cancelled", "cancel_reason": f"Year re-opened: {body.reason.strip()}",
                                                                           "cancelled_by": user["name"], "cancelled_at": now_iso()}})
    was_locked = bool((fy.get("closing") or {}).get("was_locked"))
    await db.financial_years.update_one({"id": fid}, {"$set": {"closed": False, "locked": was_locked, "closing": None}})
    await audit("financial_year", fid, "year_end_reopen", user, before=fy.get("closing"), note=body.reason)
    return {"ok": True}
