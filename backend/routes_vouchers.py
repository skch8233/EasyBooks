import re
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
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


async def _prepare(v: VoucherIn, bid: str) -> dict:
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
        entries, items, totals = build_item_entries(v, ledgers, gst)
    amount = validate_entries(v.voucher_type, entries, ledgers)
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
        "entries": [{"ledger_id": e.ledger_id, "ledger_name": ledgers[e.ledger_id]["name"],
                     "debit": float(D(e.debit)), "credit": float(D(e.credit))} for e in entries],
    }


@router.get("/next-number")
async def next_number(voucher_type: VoucherType, date: str, user=Depends(ANY)):
    fy = await _fy_for(date, user["business_id"])
    c = await db.counters.find_one({"_id": f"{fy['id']}:{voucher_type}"})
    seq = (c["seq"] if c else 0) + 1
    return {"voucher_no": f"{VOUCHER_TYPES[voucher_type]}/{fy['name']}/{seq:04d}"}


@router.post("")
async def create_voucher(v: VoucherIn, user=Depends(WRITE)):
    fy = await _fy_for(v.date, user["business_id"])
    data = await _prepare(v, user["business_id"])
    from routes_ledgers import ensure_not_blocked
    await ensure_not_blocked(user["business_id"], [e["ledger_id"] for e in data["entries"]] + [data.get("party_ledger_id")])
    if v.tds and v.voucher_type == "payment":
        import tds as tdsmod
        await tdsmod.validate(user["business_id"], v.tds, data["entries"])
        data["tds"] = {k: v.tds.get(k) for k in ("action", "section", "rate", "tds", "reason")}
    c = await db.counters.find_one_and_update({"_id": f"{fy['id']}:{v.voucher_type}"}, {"$inc": {"seq": 1}},
                                              upsert=True, return_document=ReturnDocument.AFTER)
    doc = {**data, "id": new_id(), "business_id": user["business_id"], "fy_id": fy["id"], "seq": c["seq"],
           "voucher_no": f"{VOUCHER_TYPES[v.voucher_type]}/{fy['name']}/{c['seq']:04d}",
           "status": "active", "created_by": user["name"], "created_at": now_iso(), "updated_at": now_iso()}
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
    data = await _prepare(v, user["business_id"])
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
    await db.vouchers.update_one({"id": vid}, {"$set": {**data, "updated_at": now_iso(), "updated_by": user["name"]}})
    after = await db.vouchers.find_one({"id": vid}, NO_ID)
    await audit("voucher", vid, "update", user, before=clean(before), after=clean(after))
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
    fy = await db.financial_years.find_one({"id": before["fy_id"]}, NO_ID)
    if fy and fy.get("locked"):
        raise HTTPException(400, f"Financial year {fy['name']} is locked")
    upd = {"status": "cancelled", "cancel_reason": body.reason, "cancelled_by": user["name"], "cancelled_at": now_iso()}
    await db.vouchers.update_one({"id": vid}, {"$set": upd})
    await audit("voucher", vid, "cancel", user, before=clean(before), note=body.reason)
    return {"ok": True}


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
        query["$or"] = [{"voucher_no": rx}, {"narration": rx}, {"party_name": rx}, {"reference_no": rx}]
    rows = await db.vouchers.find(query, NO_ID).sort([("date", -1), ("created_at", -1)]).to_list(min(limit, 5000))
    return clean(rows)


@router.get("/{vid}")
async def get_voucher(vid: str, user=Depends(ANY)):
    v = await db.vouchers.find_one({"id": vid, "business_id": user["business_id"]}, NO_ID)
    if not v:
        raise HTTPException(404, "Voucher not found")
    history = await db.audit_logs.find({"entity_id": vid}, {**NO_ID, "before": 0, "after": 0}).sort("timestamp", 1).to_list(200)
    return {**clean(v), "history": clean(history)}
