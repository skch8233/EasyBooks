"""Round 30: named stock locations (factories, godowns, shops...) and stock transfers between them.
Stock without a location (opening, old vouchers, manufacturing without a location) belongs to the main location. A transfer is
two stock_moves (out at source, in at destination) so totals and value are unchanged and item movements show it."""
from collections import defaultdict
from typing import List, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from pymongo import ReturnDocument

from auth import ANY, WRITE
from db import NO_ID, audit, clean, db, new_id, now_iso
import stock as stock_mod

router = APIRouter(prefix="/api/stock-locations")
DATE = r"^\d{4}-\d{2}-\d{2}$"
KINDS = ("factory", "godown", "shop", "office", "site", "other")
q3 = lambda x: round(float(x) + 0.0, 3)
fq = lambda x: f"{q3(x):g}"
fd = lambda d: f"{d[8:10]}-{d[5:7]}-{d[:4]}"


async def locations(bid: str) -> list:
    ls = await db.stock_locations.find({"business_id": bid}, NO_ID).sort([("is_main", -1), ("name", 1)]).to_list(500)
    if not any(l.get("is_main") for l in ls):
        main = {"id": new_id(), "business_id": bid, "name": "Main Location", "name_lower": "main location", "kind": "godown", "address": "", "is_main": True,
                "active": True, "created_at": now_iso()}
        try:
            await db.stock_locations.insert_one({**main})
        except Exception:
            return clean(await db.stock_locations.find({"business_id": bid}, NO_ID).sort([("is_main", -1), ("name", 1)]).to_list(500))
        ls.insert(0, clean(main))
    return clean(ls)


async def main_id(bid: str) -> str:
    return next(l["id"] for l in await locations(bid) if l.get("is_main"))


async def check_location(bid: str, lid: Optional[str]) -> Optional[str]:
    if not lid:
        return None
    if not await db.stock_locations.find_one({"id": lid, "business_id": bid, "active": True}):
        raise HTTPException(400, "Choose an active stock location")
    return lid


async def balances(bid: str, to_date: Optional[str] = None, before: Optional[str] = None, item_ids=None) -> dict:
    """{location_id: {item_id: qty}} - items, vouchers and stock moves without a location count at the main location."""
    main = await main_id(bid)
    out = defaultdict(lambda: defaultdict(float))
    d = {k: v for k, v in (("$lte", to_date), ("$lt", before)) if v}
    iq = {"id": {"$in": list(item_ids)}} if item_ids is not None else {}
    for s in await db.stock_items.find({"business_id": bid, "active": True, **iq}, {"_id": 0, "id": 1, "opening_qty": 1, "opening_location_id": 1}).to_list(5000):
        out[s.get("opening_location_id") or main][s["id"]] += s.get("opening_qty", 0)
    inner = {"items.item_id": {"$in": list(item_ids)}} if item_ids is not None else {"items.item_id": {"$nin": [None, ""]}}
    for r in await db.vouchers.aggregate([
            {"$match": {"business_id": bid, "status": "active", "voucher_type": {"$in": list(stock_mod.SIGN)}, **({"date": d} if d else {})}},
            {"$unwind": "$items"}, {"$match": inner},
            {"$group": {"_id": {"item": "$items.item_id", "type": "$voucher_type", "loc": "$location_id"}, "qty": {"$sum": "$items.qty"}}}]).to_list(None):
        out[r["_id"].get("loc") or main][r["_id"]["item"]] += stock_mod.SIGN[r["_id"]["type"]] * r["qty"]
    mq = {"business_id": bid, "status": "active", **({"date": d} if d else {}), **({"item_id": {"$in": list(item_ids)}} if item_ids is not None else {})}
    for r in await db.stock_moves.aggregate([{"$match": mq}, {"$group": {"_id": {"item": "$item_id", "loc": "$location_id"}, "qty": {"$sum": "$qty"}}}]).to_list(None):
        out[r["_id"].get("loc") or main][r["_id"]["item"]] += r["qty"]
    return out


class LocIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    kind: Literal[KINDS] = "godown"
    address: str = Field("", max_length=300)


@router.get("")
async def list_locations(user=Depends(ANY)):
    return await locations(user["business_id"])


@router.post("")
async def add_location(body: LocIn, user=Depends(WRITE)):
    bid = user["business_id"]
    await locations(bid)
    name = body.name.strip()
    if await db.stock_locations.find_one({"business_id": bid, "name_lower": name.lower()}):
        raise HTTPException(400, f"A location named '{name}' already exists")
    doc = {"id": new_id(), "business_id": bid, "name": name, "name_lower": name.lower(), "kind": body.kind, "address": body.address.strip(), "is_main": False,
           "active": True, "created_at": now_iso()}
    await db.stock_locations.insert_one({**doc})
    await audit("stock_location", doc["id"], "create", user, note=f"{name} ({body.kind})")
    return clean(doc)


@router.put("/{lid}")
async def edit_location(lid: str, body: LocIn, user=Depends(WRITE)):
    bid = user["business_id"]
    name = body.name.strip()
    if await db.stock_locations.find_one({"business_id": bid, "name_lower": name.lower(), "id": {"$ne": lid}}):
        raise HTTPException(400, f"A location named '{name}' already exists")
    r = await db.stock_locations.find_one_and_update({"id": lid, "business_id": bid}, {"$set": {"name": name, "name_lower": name.lower(), "kind": body.kind,
                                                     "address": body.address.strip()}}, projection=NO_ID, return_document=ReturnDocument.AFTER)
    if not r:
        raise HTTPException(404, "Location not found")
    await audit("stock_location", lid, "update", user, note=name)
    return clean(r)


@router.post("/{lid}/main")
async def make_main(lid: str, user=Depends(WRITE)):
    """Stock without a location (opening, entries without a location) counts here. Not allowed once that stock exists elsewhere."""
    bid = user["business_id"]
    loc = await db.stock_locations.find_one({"id": lid, "business_id": bid, "active": True}, NO_ID)
    if not loc:
        raise HTTPException(404, "Location not found")
    old = await main_id(bid)
    if old == lid:
        return {"ok": True}
    await db.vouchers.update_many({"business_id": bid, "location_id": {"$in": [None, ""]}, "items.item_id": {"$nin": [None, ""]}}, {"$set": {"location_id": old}})
    await db.stock_moves.update_many({"business_id": bid, "location_id": {"$in": [None, ""]}}, {"$set": {"location_id": old}})
    await db.mfg_orders.update_many({"business_id": bid, "location_id": {"$in": [None, ""]}}, {"$set": {"location_id": old}})
    await db.stock_items.update_many({"business_id": bid, "opening_location_id": {"$in": [None, ""]}}, {"$set": {"opening_location_id": old}})
    await db.stock_locations.update_one({"id": old}, {"$set": {"is_main": False}})
    await db.stock_locations.update_one({"id": lid}, {"$set": {"is_main": True}})
    await audit("stock_location", lid, "make_main", user, note=f"{loc['name']} is now the main location; existing entries stay at the old main location")
    return {"ok": True}


@router.delete("/{lid}")
async def remove_location(lid: str, user=Depends(WRITE)):
    bid = user["business_id"]
    loc = await db.stock_locations.find_one({"id": lid, "business_id": bid}, NO_ID)
    if not loc:
        raise HTTPException(404, "Location not found")
    if loc.get("is_main"):
        raise HTTPException(400, "The main location can't be removed. Make another location the main one first.")
    left = {i: q for i, q in (await balances(bid))[lid].items() if abs(q) > 1e-9}
    if left:
        raise HTTPException(400, f"{len(left)} item(s) still have stock here. Transfer it out first.")
    used = await db.stock_moves.find_one({"business_id": bid, "location_id": lid}) or await db.vouchers.find_one({"business_id": bid, "location_id": lid})
    if used:
        await db.stock_locations.update_one({"id": lid}, {"$set": {"active": False}})
        await audit("stock_location", lid, "deactivate", user, note=loc["name"])
        return {"ok": True, "deactivated": True}
    await db.stock_locations.delete_one({"id": lid})
    await audit("stock_location", lid, "delete", user, note=loc["name"])
    return {"ok": True}


@router.get("/summary")
async def summary(to_date: Optional[str] = None, user=Depends(ANY)):
    """Item x location quantities with value at average cost."""
    bid = user["business_id"]
    locs = [l for l in await locations(bid)]
    bal = await balances(bid, to_date=to_date)
    items = await db.stock_items.find({"business_id": bid, "active": True}, NO_ID).sort("name", 1).to_list(5000)
    mv = await stock_mod._moves(bid, to_date=to_date)
    rows = []
    for s in items:
        v = stock_mod._view(s, mv[s["id"]])
        q = {l["id"]: q3(bal[l["id"]].get(s["id"], 0)) for l in locs}
        rows.append({"item_id": s["id"], "name": s["name"], "unit": s.get("unit", ""), "item_type": s.get("item_type", "goods"), "avg_cost": v["avg_cost"],
                     "qty": q, "total": q3(sum(q.values())), "value": v["value"]})
    tot = {l["id"]: round(sum(max(r["qty"][l["id"]], 0) * r["avg_cost"] for r in rows), 2) for l in locs}
    shown = [l for l in locs if l["active"] or any(abs(r["qty"][l["id"]]) > 1e-9 for r in rows)]
    return {"locations": shown, "rows": rows, "location_value": tot, "total_value": round(sum(r["value"] for r in rows), 2)}


class Line(BaseModel):
    item_id: str
    qty: float = Field(gt=0)


class TransferIn(BaseModel):
    date: str = Field(pattern=DATE)
    from_location_id: str
    to_location_id: str
    lines: List[Line] = Field(min_length=1, max_length=200)
    vehicle_no: str = Field("", max_length=20)
    note: str = Field("", max_length=300)


@router.post("/transfers")
async def create_transfer(body: TransferIn, user=Depends(WRITE)):
    bid = user["business_id"]
    if body.from_location_id == body.to_location_id:
        raise HTTPException(400, "From and To locations must be different")
    locs = {l["id"]: l for l in await locations(bid)}
    src, dst = locs.get(body.from_location_id), locs.get(body.to_location_id)
    if not src or not dst or not src["active"] or not dst["active"]:
        raise HTTPException(400, "Choose active From and To locations")
    from routes_vouchers import _fy_for
    await _fy_for(stock_mod._valid_date(body.date), bid)
    qty = defaultdict(float)
    for l in body.lines:
        qty[l.item_id] += l.qty
    items = {i["id"]: i for i in await db.stock_items.find({"business_id": bid, "active": True, "id": {"$in": list(qty)}}, NO_ID).to_list(500)}
    if len(items) != len(qty):
        raise HTTPException(400, "One of the selected stock items does not exist")
    now = (await balances(bid, to_date=body.date, item_ids=list(qty)))[src["id"]]
    later = (await balances(bid, item_ids=list(qty)))[src["id"]]
    for iid, q in qty.items():
        have = min(now.get(iid, 0), later.get(iid, 0))
        if have + 1e-9 < q:
            raise HTTPException(400, f"Only {fq(max(have, 0))} {items[iid].get('unit', '')} of {items[iid]['name']} is available at {src['name']} on {fd(body.date)}".replace("  ", " "))
    c = await db.counters.find_one_and_update({"_id": f"stocktrf:{bid}"}, {"$inc": {"seq": 1}}, upsert=True, return_document=ReturnDocument.AFTER)
    no = f"TRF/{c['seq']:04d}"
    tid, at = new_id(), now_iso()
    lines = [{"item_id": i, "name": items[i]["name"], "unit": items[i].get("unit", ""), "qty": q3(q)} for i, q in qty.items()]
    doc = {"id": tid, "business_id": bid, "number": no, "date": body.date, "from_location_id": src["id"], "from_name": src["name"], "to_location_id": dst["id"],
           "to_name": dst["name"], "lines": lines, "vehicle_no": body.vehicle_no.strip().upper(), "note": body.note.strip(), "status": "active",
           "created_by": user["name"], "created_at": at}
    await db.stock_transfers.insert_one({**doc})
    moves = []
    for ln in lines:
        for sign, loc, other in ((-1, src, dst), (1, dst, src)):
            moves.append({"id": new_id(), "business_id": bid, "item_id": ln["item_id"], "item_name": ln["name"], "unit": ln["unit"], "qty": q3(sign * ln["qty"]),
                          "value": 0, "rate": 0, "kind": "transfer", "date": body.date, "ref": no, "wip": 0, "costing": False, "order_id": None, "jobwork_id": None,
                          "transfer_id": tid, "location_id": loc["id"], "note": f"{'To' if sign < 0 else 'From'} {other['name']}", "status": "active", "created_at": at})
    await db.stock_moves.insert_many([{**m} for m in moves])
    await audit("stock_transfer", tid, "create", user, note=f"{no}: {src['name']} -> {dst['name']}, {len(lines)} item(s)")
    return clean(doc)


@router.get("/transfers")
async def list_transfers(from_date: Optional[str] = None, to_date: Optional[str] = None, location_id: Optional[str] = None, user=Depends(ANY)):
    q = {"business_id": user["business_id"]}
    d = {k: v for k, v in (("$gte", from_date), ("$lte", to_date)) if v}
    if d:
        q["date"] = d
    if location_id:
        q["$or"] = [{"from_location_id": location_id}, {"to_location_id": location_id}]
    return clean(await db.stock_transfers.find(q, NO_ID).sort([("date", -1), ("created_at", -1)]).to_list(2000))


@router.post("/transfers/{tid}/cancel")
async def cancel_transfer(tid: str, user=Depends(WRITE)):
    bid = user["business_id"]
    t = await db.stock_transfers.find_one({"id": tid, "business_id": bid}, NO_ID)
    if not t:
        raise HTTPException(404, "Transfer not found")
    if t["status"] != "active":
        raise HTTPException(400, "This transfer is already cancelled")
    ids = [l["item_id"] for l in t["lines"]]
    dst = (await balances(bid, item_ids=ids))[t["to_location_id"]]
    for l in t["lines"]:
        if dst.get(l["item_id"], 0) + 1e-9 < l["qty"]:
            raise HTTPException(400, f"{l['name']} has already been used or moved from {t['to_name']}. Only {fq(max(dst.get(l['item_id'], 0), 0))} {l.get('unit', '')} is left there.")
    await db.stock_transfers.update_one({"id": tid}, {"$set": {"status": "cancelled", "cancelled_by": user["name"], "cancelled_at": now_iso()}})
    await db.stock_moves.update_many({"business_id": bid, "transfer_id": tid}, {"$set": {"status": "cancelled"}})
    await audit("stock_transfer", tid, "cancel", user, note=t["number"])
    return {"ok": True}


async def guard_location_stock(bid: str, location_id: Optional[str], on_date: str, item_qty: dict, exclude_voucher: Optional[str] = None):
    """Stock going out of a named (non-main) location can't exceed what is there."""
    if not location_id or not item_qty:
        return
    main = await main_id(bid)
    if location_id == main:
        return
    loc = await db.stock_locations.find_one({"id": location_id}, NO_ID)
    b1 = (await balances(bid, to_date=on_date, item_ids=list(item_qty)))[location_id]
    b2 = (await balances(bid, item_ids=list(item_qty)))[location_id]
    back = defaultdict(float)
    if exclude_voucher:
        old = await db.vouchers.find_one({"id": exclude_voucher, "location_id": location_id, "status": "active"}, NO_ID)
        for it in (old or {}).get("items", []):
            if it.get("item_id"):
                back[it["item_id"]] -= stock_mod.SIGN.get(old["voucher_type"], 0) * it["qty"]
    for iid, q in item_qty.items():
        have = min(b1.get(iid, 0), b2.get(iid, 0)) + back[iid]
        if have + 1e-9 < q:
            it = await db.stock_items.find_one({"id": iid}, {"_id": 0, "name": 1, "unit": 1}) or {}
            raise HTTPException(400, f"Only {fq(max(have, 0))} {it.get('unit', '')} of {it.get('name', 'this item')} is available at {loc['name']}. Transfer stock there first or choose another location.")
