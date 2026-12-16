import re
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from pymongo import ReturnDocument

from accounting import VoucherIn, VoucherType, VOUCHER_TYPES, ITEM_TYPES, CASH_BANK, D, build_item_entries, validate_entries
from auth import ANY, WRITE
from db import db, NO_ID, new_id, now_iso, audit, clean

router = APIRouter(prefix="/api/vouchers")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class CancelIn(BaseModel):
    reason: str = ""


async def _fy_for(date: str, bid: str) -> dict:
    if not DATE_RE.match(date):
        raise HTTPException(400, "Invalid date")
    fy = await db.financial_years.find_one({"business_id": bid, "start_date": {"$lte": date}, "end_date": {"$gte": date}}, NO_ID)
    if not fy:
        raise HTTPException(400, "No financial year found for this date. Create it in Settings.")
    if fy.get("locked"):
        raise HTTPException(400, f"Financial year {fy['name']} is locked")
    return fy


async def _prepare(v: VoucherIn, bid: str, vid: Optional[str] = None) -> dict:
    ids = {e.ledger_id for e in v.entries} | {v.party_ledger_id, v.account_ledger_id} - {None}
    ledgers = {l["id"]: l for l in await db.ledgers.find({"business_id": bid, "active": True}, NO_ID).to_list(10000) if l["id"] in ids or l.get("system_key") in ("cgst", "sgst", "igst")}
    gst = {l["system_key"]: l["id"] for l in ledgers.values() if l.get("system_key") in ("cgst", "sgst", "igst")}
    items, totals = [], {}
    entries = v.entries
    if v.voucher_type == "sales" and v.items:
        from stock import block_expired_sale
        await block_expired_sale(bid, v.date, [i.item_id for i in v.items])
    if v.voucher_type in ITEM_TYPES:
        item_ids = {it.item_id for it in v.items if it.item_id}
        stock = {s["id"]: s for s in await db.stock_items.find({"business_id": bid, "id": {"$in": list(item_ids)}, "active": True}, NO_ID).to_list(5000)}
        if item_ids - set(stock):
            raise HTTPException(400, "One of the selected stock items does not exist")
        for it in v.items:
            if it.item_id:
                it.description = it.description.strip() or stock[it.item_id]["name"]
                it.unit = stock[it.item_id].get("unit", "")
        import stock_locations
        await stock_locations.check_location(bid, v.location_id)
        if v.voucher_type in ("sales", "debit_note") and v.location_id:
            out = {}
            for it in v.items:
                if it.item_id:
                    out[it.item_id] = out.get(it.item_id, 0) + it.qty
            await stock_locations.guard_location_stock(bid, v.location_id, v.date, out, exclude_voucher=vid)
        entries, items, totals = build_item_entries(v, ledgers, gst)
        if v.cost_centre_id:
            for e in entries:
                if e.ledger_id == v.account_ledger_id:
                    e.cost_centre_id = v.cost_centre_id
    amount = validate_entries(v.voucher_type, entries, ledgers)
    from ledger_groups import check_centres
    from billwise import check_refs
    await check_centres(bid, entries, ledgers)
    await check_refs(bid, entries, ledgers, vid)
    party_id = v.party_ledger_id if v.voucher_type in ITEM_TYPES else None
    if not party_id:
        non_cash = [e.ledger_id for e in entries if ledgers[e.ledger_id]["group"] not in CASH_BANK]
        party_id = (non_cash or [entries[0].ledger_id])[0]
    proj = await db.erp_projects.find_one({"id": v.project_id, "business_id": bid}, NO_ID) if v.project_id else None
    if v.project_id and not proj:
        raise HTTPException(400, "Project not found")
    meta = {k: str(val)[:300] for k, val in (v.gst_meta or {}).items() if isinstance(val, (str, int, float))}
    return {
        "project_id": v.project_id or None, "project_code": proj["code"] if proj else "", "project_name": proj["name"] if proj else "",
        "invoice_format": v.invoice_format, "gst_meta": meta,
        "voucher_type": v.voucher_type, "date": v.date, "narration": v.narration.strip(),
        "reference_no": v.reference_no.strip(), "gst_type": v.gst_type if v.voucher_type in ITEM_TYPES else "none",
        "party_ledger_id": party_id, "party_name": ledgers[party_id]["name"],
        "account_ledger_id": v.account_ledger_id if v.voucher_type in ITEM_TYPES else None,
        "items": items, "totals": totals, "amount": amount,
        "cost_centre_id": v.cost_centre_id if v.voucher_type in ITEM_TYPES else None,
        "location_id": v.location_id if v.voucher_type in ITEM_TYPES and any(i.item_id for i in v.items) else None,
        "entries": [{"ledger_id": e.ledger_id, "ledger_name": ledgers[e.ledger_id]["name"], "debit": float(D(e.debit)), "credit": float(D(e.credit)),
                     **({"cost_centre_id": e.cost_centre_id} if e.cost_centre_id else {}),
                     **({"bill_refs": [r.model_dump() for r in e.bill_refs]} if e.bill_refs else {})} for e in entries],
    }


@router.get("/next-number")
async def next_number(voucher_type: VoucherType, date: str, user=Depends(ANY)):
    fy = await _fy_for(date, user["business_id"])
    c = await db.counters.find_one({"_id": f"{fy['id']}:{voucher_type}"})
    seq = (c["seq"] if c else 0) + 1
    return {"voucher_no": f"{VOUCHER_TYPES[voucher_type]}/{fy['name']}/{seq:04d}"}


@router.post("")
async def create_voucher_route(v: VoucherIn, user=Depends(WRITE)):
    return await create(v, user)


async def create_voucher(v: VoucherIn, user: dict):
    """Internal callers (ERP, AI, bank, industry modules) have their own approval flows."""
    return await create(v, user, approved=True)


async def create(v: VoucherIn, user: dict, approved: bool = False, extra: Optional[dict] = None):
    fy = await _fy_for(v.date, user["business_id"])
    data = await _prepare(v, user["business_id"])
    from routes_ledgers import ensure_not_blocked
    await ensure_not_blocked(user["business_id"], [e["ledger_id"] for e in data["entries"]] + [data.get("party_ledger_id")])
    if v.tds and v.voucher_type == "payment":
        import tds as tdsmod
        await tdsmod.validate(user["business_id"], v.tds, data["entries"])
        data["tds"] = {k: v.tds.get(k) for k in ("action", "section", "rate", "tds", "reason")}
    import approvals
    if not approved and await approvals.needs_approval(user, v.voucher_type, data["amount"]):
        return await approvals.submit(user, v, data)
    return await _insert(v, data, fy, user, extra)


async def check_numbers(v: VoucherIn, bid: str, fy: dict, party: Optional[str], vid: Optional[str] = None):
    """Round 42: invoice numbers unique per financial year (sales); supplier bill numbers unique per supplier per year (purchase)."""
    base = {"business_id": bid, "fy_id": fy["id"], "status": "active", **({"id": {"$ne": vid}} if vid else {})}
    inv = (v.invoice_no or "").strip()
    if v.voucher_type == "sales" and inv:
        rx = {"$regex": f"^{re.escape(inv)}$", "$options": "i"}
        if await db.vouchers.find_one({**base, "voucher_type": "sales", "$or": [{"invoice_no": rx}, {"invoice_no": {"$in": [None, ""]}, "voucher_no": rx}]}, {"_id": 1}):
            raise HTTPException(400, f"Invoice number {inv} is already used in {fy['name']}. Enter a different invoice number.")
    ref = (v.reference_no or "").strip()
    if v.voucher_type == "purchase" and ref and party:
        rx = {"$regex": f"^{re.escape(ref)}$", "$options": "i"}
        if await db.vouchers.find_one({**base, "voucher_type": "purchase", "party_ledger_id": party, "reference_no": rx}, {"_id": 1}):
            raise HTTPException(400, f"Supplier invoice {ref} of this supplier is already entered in {fy['name']}.")


async def _insert(v: VoucherIn, data: dict, fy: dict, user: dict, extra: Optional[dict] = None) -> dict:
    await check_numbers(v, user["business_id"], fy, data.get("party_ledger_id"))
    custom = v.voucher_type == "sales" and (v.invoice_no or "").strip()
    while True:
        c = await db.counters.find_one_and_update({"_id": f"{fy['id']}:{v.voucher_type}"}, {"$inc": {"seq": 1}},
                                                  upsert=True, return_document=ReturnDocument.AFTER)
        auto = f"{VOUCHER_TYPES[v.voucher_type]}/{fy['name']}/{c['seq']:04d}"
        if v.voucher_type != "sales" or custom or not await db.vouchers.find_one(
                {"business_id": user["business_id"], "fy_id": fy["id"], "voucher_type": "sales", "status": {"$ne": "cancelled"},
                 "invoice_no": {"$regex": f"^{re.escape(auto)}$", "$options": "i"}}, {"_id": 1}):
            break
    doc = {**data, "id": new_id(), "business_id": user["business_id"], "fy_id": fy["id"], "seq": c["seq"],
           "voucher_no": f"{VOUCHER_TYPES[v.voucher_type]}/{fy['name']}/{c['seq']:04d}",
           "status": "active", "created_by": user["name"], "created_at": now_iso(), "updated_at": now_iso(), **(extra or {})}
    if v.voucher_type == "sales":
        doc["invoice_no"] = (v.invoice_no or "").strip() or doc["voucher_no"]
    await db.vouchers.insert_one(doc)
    doc = clean(doc)
    await audit("voucher", doc["id"], "create", user, after=doc)
    if doc.get("tds"):
        import tds as tdsmod
        await tdsmod.record(doc, doc["tds"], user)
    return doc


@router.put("/{vid}")
async def update_voucher(vid: str, v: VoucherIn, user=Depends(WRITE)):
    before = await db.vouchers.find_one({"id": vid, "business_id": user["business_id"]}, NO_ID)
    if not before:
        raise HTTPException(404, "Voucher not found")
    if before["status"] != "active":
        raise HTTPException(400, "Cancelled vouchers cannot be edited")
    if v.voucher_type != before["voucher_type"]:
        raise HTTPException(400, "Voucher type cannot be changed")
    old_fy = await db.financial_years.find_one({"id": before["fy_id"]}, NO_ID)
    if old_fy and old_fy.get("locked"):
        raise HTTPException(400, f"Financial year {old_fy['name']} is locked")
    fy = await _fy_for(v.date, user["business_id"])
    if fy["id"] != before["fy_id"]:
        raise HTTPException(400, "Voucher date must stay within its financial year")
    if before.get("closing"):
        raise HTTPException(400, "The year-end closing entry cannot be edited. Re-open the year instead.")
    data = await _prepare(v, user["business_id"], vid)
    await check_numbers(v, user["business_id"], fy, data.get("party_ledger_id"), vid)
    if v.voucher_type == "sales":
        data["invoice_no"] = (v.invoice_no or "").strip() or before.get("invoice_no") or before["voucher_no"]
    from routes_ledgers import ensure_not_blocked
    old = {e["ledger_id"] for e in before["entries"]} | {before.get("party_ledger_id")}
    await ensure_not_blocked(user["business_id"], [e["ledger_id"] for e in data["entries"] if e["ledger_id"] not in old])
    if v.voucher_type == "payment":
        import tds as tdsmod
        tl = await tdsmod.tds_ledger(user["business_id"]) if (v.tds or before.get("tds")) else None
        line = round(sum(e["credit"] for e in data["entries"] if tl and e["ledger_id"] == tl["id"]), 2)
        if v.tds:
            await tdsmod.validate(user["business_id"], v.tds, data["entries"])
            data["tds"] = {k: v.tds.get(k) for k in ("action", "section", "rate", "tds", "reason")}
        elif line > 0:
            data["tds"] = {**(before.get("tds") or {"section": "", "rate": 0, "reason": ""}), "action": "deduct", "tds": line}
        else:
            data["tds"] = None
    import approvals
    if await approvals.needs_approval(user, v.voucher_type, data["amount"]):
        return await approvals.submit(user, v, data, edit_of=before)
    await db.vouchers.update_one({"id": vid}, {"$set": {**data, "updated_at": now_iso(), "updated_by": user["name"]}})
    after = await db.vouchers.find_one({"id": vid}, NO_ID)
    await audit("voucher", vid, "update", user, before=clean(before), after=clean(after))
    old_no = before.get("invoice_no") or before["voucher_no"]
    if v.voucher_type == "sales" and after.get("invoice_no") != old_no:
        await audit("voucher", vid, "invoice_no_change", user, note=f"{old_no} → {after['invoice_no']}")
    if v.voucher_type == "payment" and (before.get("tds") or after.get("tds")):
        import tds as tdsmod
        await tdsmod.sync_on_edit(after, after.get("tds"), user)
    return clean(after)


@router.post("/{vid}/cancel")
async def cancel_voucher(vid: str, body: CancelIn, user=Depends(WRITE)):
    before = await db.vouchers.find_one({"id": vid, "business_id": user["business_id"]}, NO_ID)
    if not before:
        raise HTTPException(404, "Voucher not found")
    if before["status"] == "cancelled":
        raise HTTPException(400, "Voucher already cancelled")
    if before.get("closing"):
        raise HTTPException(400, "The year-end closing entry cannot be cancelled. Re-open the year instead.")
    fy = await db.financial_years.find_one({"id": before["fy_id"]}, NO_ID)
    if fy and fy.get("locked"):
        raise HTTPException(400, f"Financial year {fy['name']} is locked")
    upd = {"status": "cancelled", "cancel_reason": body.reason, "cancelled_by": user["name"], "cancelled_at": now_iso()}
    await db.vouchers.update_one({"id": vid}, {"$set": upd})
    if before.get("reverses"):
        await db.vouchers.update_one({"id": before["reverses"], "reversed_by": vid}, {"$set": {"reversed_by": None, "reversed_by_no": None}})
    await audit("voucher", vid, "cancel", user, before=clean(before), note=body.reason)
    return {"ok": True}


class ReverseIn(BaseModel):
    date: str
    reason: str = Field(min_length=3, max_length=300)


@router.post("/{vid}/reverse")
async def reverse_voucher(vid: str, body: ReverseIn, user=Depends(WRITE)):
    return await do_reverse(vid, body, user)


async def do_reverse(vid: str, body: ReverseIn, user: dict, _approved: bool = False):
    bid = user["business_id"]
    o = await db.vouchers.find_one({"id": vid, "business_id": bid}, NO_ID)
    if not o:
        raise HTTPException(404, "Voucher not found")
    if o["status"] != "active" or o.get("closing"):
        raise HTTPException(400, "Only active vouchers can be reversed")
    if o["voucher_type"] in ITEM_TYPES:
        raise HTTPException(400, "Sales and purchase invoices are reversed with a credit note / debit note, not a reversing entry")
    if o.get("reversed_by"):
        raise HTTPException(400, f"Already reversed by {o.get('reversed_by_no', 'another voucher')}")
    if o.get("reverses"):
        raise HTTPException(400, f"This is the reversal of {o.get('reverses_no', 'another voucher')} - a reversal cannot be reversed. Cancel it instead.")
    if body.date < o["date"]:
        raise HTTPException(400, "The reversal date cannot be before the original voucher date")
    rv = VoucherIn(voucher_type="journal", date=body.date, narration=f"Reversal of {o['voucher_no']}: {body.reason.strip()}", reference_no=o["voucher_no"],
                   project_id=o.get("project_id"), entries=[{"ledger_id": e["ledger_id"], "debit": e["credit"], "credit": e["debit"],
                                                            **({"cost_centre_id": e["cost_centre_id"]} if e.get("cost_centre_id") else {})} for e in o["entries"]])
    fy = await _fy_for(rv.date, bid)
    data = await _prepare(rv, bid)
    import approvals
    if not _approved and await approvals.needs_approval(user, "reversal", data["amount"]):
        return await approvals.submit(user, rv, data, reverse_of=o)
    claim = await db.vouchers.update_one({"id": vid, "reversed_by": None}, {"$set": {"reversed_by": "pending"}})
    if not claim.modified_count:
        raise HTTPException(400, "Already reversed")
    try:
        doc = await _insert(rv, data, fy, user, {"reverses": vid, "reverses_no": o["voucher_no"]})
    except Exception:
        await db.vouchers.update_one({"id": vid}, {"$set": {"reversed_by": None}})
        raise
    await db.vouchers.update_one({"id": vid}, {"$set": {"reversed_by": doc["id"], "reversed_by_no": doc["voucher_no"]}})
    await audit("voucher", vid, "reverse", user, note=f"Reversed by {doc['voucher_no']} on {body.date}: {body.reason}")
    return doc


@router.get("")
async def list_vouchers(from_date: Optional[str] = None, to_date: Optional[str] = None, voucher_type: Optional[str] = None,
                        ledger_id: Optional[str] = None, q: Optional[str] = None, status: Optional[str] = None,
                        limit: int = 500, project_id: Optional[str] = None, user=Depends(ANY)):
    query = {"business_id": user["business_id"]}
    if from_date or to_date:
        query["date"] = {k: v for k, v in (("$gte", from_date), ("$lte", to_date)) if v}
    if voucher_type:
        query["voucher_type"] = {"$in": voucher_type.split(",")}
    if ledger_id:
        query["entries.ledger_id"] = ledger_id
    if status:
        query["status"] = status
    if project_id:
        query["project_id"] = project_id
    if q:
        rx = {"$regex": re.escape(q), "$options": "i"}
        query["$or"] = [{"voucher_no": rx}, {"invoice_no": rx}, {"narration": rx}, {"party_name": rx}, {"reference_no": rx}]
    rows = await db.vouchers.find(query, NO_ID).sort([("date", -1), ("created_at", -1)]).to_list(min(limit, 5000))
    return clean(rows)


@router.get("/{vid}")
async def get_voucher(vid: str, user=Depends(ANY)):
    v = await db.vouchers.find_one({"id": vid, "business_id": user["business_id"]}, NO_ID)
    if not v:
        raise HTTPException(404, "Voucher not found")
    history = await db.audit_logs.find({"entity_id": vid}, {**NO_ID, "before": 0, "after": 0}).sort("timestamp", 1).to_list(200)
    return {**clean(v), "history": clean(history)}
