from datetime import date as _date
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

import stock as stock_mod
from accounting import Entry, Item, VoucherIn
from auth import ANY, WRITE, ADMIN
from business import get_business, industry_of, status_of
from db import db, NO_ID, new_id, now_iso, audit, clean
from industry import sys_ledger
from routes_vouchers import create_voucher

router = APIRouter(prefix="/api/mfg")
r2 = lambda x: round(float(x) + 1e-9, 2)
q3 = lambda x: round(float(x) + 1e-12, 3)
DATE = r"^\d{4}-\d{2}-\d{2}$"


def mfg_on(b: dict) -> bool:
    ind, mode = industry_of(b)
    if mode == "billing":
        return False
    return ind == "manufacturing" or bool((b.get("modules") or {}).get("mfg"))


def need(write: bool = False):
    async def dep(user=Depends(WRITE if write else ANY)):
        if not mfg_on(await get_business(user["business_id"])):
            raise HTTPException(403, "Manufacturing is not switched on for this business. Turn on the Manufacturing add-on in Settings → Subscription.")
        return user
    return dep


READ, EDIT = need(), need(True)


async def _once(bid: str, req_id: Optional[str]):
    if req_id:
        try:
            await db.mfg_requests.insert_one({"_id": f"{bid}:{req_id}", "at": now_iso()})
        except DuplicateKeyError:
            raise HTTPException(409, "This entry was already saved (double click). Refresh to see it.")


async def _seq(bid: str, kind: str) -> int:
    c = await db.counters.find_one_and_update({"_id": f"mfg:{bid}:{kind}"}, {"$inc": {"seq": 1}}, upsert=True, return_document=ReturnDocument.AFTER)
    return c["seq"]


async def _item(bid: str, iid: str) -> dict:
    it = await db.stock_items.find_one({"id": iid, "business_id": bid, "active": True}, NO_ID)
    if not it:
        raise HTTPException(404, "Stock item not found")
    return it


async def _states(bid: str, ids=None, to_date=None) -> dict:
    q = {"business_id": bid, "active": True, **({"id": {"$in": list(ids)}} if ids is not None else {})}
    items = await db.stock_items.find(q, NO_ID).to_list(5000)
    moves = await stock_mod._moves(bid, to_date=to_date)
    return {i["id"]: stock_mod._view(i, moves[i["id"]]) for i in items}


async def _move(bid, item, qty, value, kind, d, ref, wip, costing=False, order_id=None, jw_id=None, note=""):
    doc = {"id": new_id(), "business_id": bid, "item_id": item["id"], "item_name": item["name"], "unit": item.get("unit", ""), "qty": q3(qty), "value": r2(value),
           "rate": r2(abs(value) / abs(qty)) if qty else 0, "kind": kind, "date": d, "ref": ref, "wip": r2(wip), "costing": costing,
           "order_id": order_id, "jobwork_id": jw_id, "note": note, "status": "active", "created_at": now_iso()}
    if order_id:
        o = await db.mfg_orders.find_one({"id": order_id}, {"_id": 0, "location_id": 1}) or {}
        doc["location_id"] = o.get("location_id")
    await db.stock_moves.insert_one({**doc})
    return doc


async def wip_value(bid: str, on_date: Optional[str] = None) -> float:
    m = {"business_id": bid, "status": "active", **({"date": {"$lte": on_date}} if on_date else {})}
    tot = 0.0
    for coll in ("stock_moves", "mfg_costs"):
        r = await db[coll].aggregate([{"$match": m}, {"$group": {"_id": None, "w": {"$sum": "$wip"}}}]).to_list(1)
        tot += r[0]["w"] if r else 0
    return r2(tot)


def _not_future(d: str):
    if d > _date.today().isoformat():
        raise HTTPException(400, "Date can't be in the future")


# ---------- add-on / status ----------
@router.get("/status")
async def status(user=Depends(ANY)):
    b = await get_business(user["business_id"])
    ind, mode = industry_of(b)
    st = status_of(b)
    return {"enabled": mfg_on(b), "industry": ind == "manufacturing", "addon": bool((b.get("modules") or {}).get("mfg")), "billing_only": mode == "billing",
            "can_self_enable": st["status"] == "trial" and mode != "billing" and ind != "manufacturing"}


class AddonIn(BaseModel):
    enable: bool


@router.post("/addon")
async def addon(body: AddonIn, user=Depends(ADMIN)):
    b = await get_business(user["business_id"])
    s = await status(user)
    if body.enable and not s["can_self_enable"] and not s["addon"]:
        raise HTTPException(402, "The Manufacturing add-on (₹15,000 + GST / year) is switched on by our team after payment. Contact support from the Subscription page.")
    mods = {**(b.get("modules") or {}), "mfg": body.enable}
    await db.businesses.update_one({"id": b["id"]}, {"$set": {"modules": mods}})
    await audit("business", b["id"], "mfg_addon", user, note="Manufacturing add-on " + ("on (trial)" if body.enable else "off"))
    return await status(user)


# ---------- BOM ----------
class Comp(BaseModel):
    item_id: str
    qty: float = Field(gt=0)
    wastage_pct: float = Field(0, ge=0, le=90)


class BomIn(BaseModel):
    product_id: str
    output_qty: float = Field(1, gt=0)
    components: List[Comp] = Field(min_length=1)
    labour_per_unit: float = Field(0, ge=0)
    overhead_per_unit: float = Field(0, ge=0)
    scrap_item_id: Optional[str] = None
    scrap_per_unit: float = Field(0, ge=0)
    note: str = Field("", max_length=300)


async def _bom_doc(bid: str, body: BomIn) -> dict:
    prod = await _item(bid, body.product_id)
    comps = []
    for c in body.components:
        if c.item_id == body.product_id:
            raise HTTPException(400, "A product can't be a raw material of itself")
        it = await _item(bid, c.item_id)
        comps.append({**c.model_dump(), "name": it["name"], "unit": it.get("unit", "")})
    if len({c["item_id"] for c in comps}) != len(comps):
        raise HTTPException(400, "The same raw material is listed twice")
    scrap = await _item(bid, body.scrap_item_id) if body.scrap_item_id else None
    return {**body.model_dump(), "components": comps, "product_name": prod["name"], "unit": prod.get("unit", ""), "scrap_name": scrap["name"] if scrap else ""}


async def _with_cost(bid: str, b: dict) -> dict:
    st = await _states(bid, [c["item_id"] for c in b["components"]])
    per = 0.0
    comps = []
    for c in b["components"]:
        need_ = c["qty"] * (1 + c["wastage_pct"] / 100) / b["output_qty"]
        rate = st.get(c["item_id"], {}).get("avg_cost", 0)
        per += need_ * rate
        comps.append({**c, "per_unit": q3(need_), "rate": rate, "on_hand": st.get(c["item_id"], {}).get("on_hand", 0)})
    mat = r2(per)
    return {**clean(b), "components": comps, "material_cost_per_unit": mat, "std_cost_per_unit": r2(mat + b["labour_per_unit"] + b["overhead_per_unit"]),
            "can_make": int(min((cc["on_hand"] / cc["per_unit"] for cc in comps if cc["per_unit"] > 0), default=0)) if comps else 0}


@router.get("/boms")
async def list_boms(user=Depends(READ)):
    bid = user["business_id"]
    return [await _with_cost(bid, b) for b in await db.mfg_boms.find({"business_id": bid, "active": True}, NO_ID).sort("product_name", 1).to_list(2000)]


@router.post("/boms")
async def add_bom(body: BomIn, user=Depends(EDIT)):
    bid = user["business_id"]
    if await db.mfg_boms.find_one({"business_id": bid, "product_id": body.product_id, "active": True}):
        raise HTTPException(400, "This product already has a BOM. Edit it instead.")
    doc = {**await _bom_doc(bid, body), "id": new_id(), "business_id": bid, "active": True, "version": 1, "created_at": now_iso()}
    await db.mfg_boms.insert_one({**doc})
    await db.stock_items.update_one({"id": body.product_id, "business_id": bid, "item_type": {"$in": [None, "goods"]}}, {"$set": {"item_type": "finished"}})
    await audit("mfg_bom", doc["id"], "create", user, note=doc["product_name"])
    return await _with_cost(bid, doc)


@router.put("/boms/{bom_id}")
async def edit_bom(bom_id: str, body: BomIn, user=Depends(EDIT)):
    bid = user["business_id"]
    b = await db.mfg_boms.find_one({"id": bom_id, "business_id": bid, "active": True}, NO_ID)
    if not b:
        raise HTTPException(404, "BOM not found")
    if body.product_id != b["product_id"]:
        raise HTTPException(400, "The product of a BOM can't be changed. Create a new BOM.")
    upd = {**await _bom_doc(bid, body), "version": b.get("version", 1) + 1, "updated_at": now_iso()}
    await db.mfg_boms.update_one({"id": bom_id}, {"$set": upd})
    await audit("mfg_bom", bom_id, "update", user, before=clean(b), after=upd)
    return await _with_cost(bid, {**b, **upd})


@router.delete("/boms/{bom_id}")
async def del_bom(bom_id: str, user=Depends(EDIT)):
    bid = user["business_id"]
    if await db.mfg_orders.find_one({"business_id": bid, "bom_id": bom_id, "status": {"$in": ["planned", "in_progress"]}}):
        raise HTTPException(400, "This BOM has open production orders")
    res = await db.mfg_boms.update_one({"id": bom_id, "business_id": bid}, {"$set": {"active": False}})
    if not res.matched_count:
        raise HTTPException(404, "BOM not found")
    return {"ok": True}


# ---------- production orders ----------
class OrderIn(BaseModel):
    bom_id: str
    qty: float = Field(gt=0)
    start_date: str = Field(pattern=DATE)
    due_date: str = Field(pattern=DATE)
    plan_id: Optional[str] = None
    note: str = Field("", max_length=300)
    location_id: Optional[str] = None


def _req(bom: dict, qty: float) -> list:
    return [{"item_id": c["item_id"], "name": c["name"], "unit": c["unit"], "per_unit": q3(c["qty"] * (1 + c["wastage_pct"] / 100) / bom["output_qty"]),
             "required": q3(c["qty"] * (1 + c["wastage_pct"] / 100) * qty / bom["output_qty"]), "issued": 0.0, "issued_value": 0.0, "returned": 0.0,
             "returned_value": 0.0, "consumed": 0.0, "consumed_value": 0.0} for c in bom["components"]]


async def _new_order(bid: str, body: OrderIn, user: dict) -> dict:
    if body.due_date < body.start_date:
        raise HTTPException(400, "Due date can't be before the start date")
    bom = await db.mfg_boms.find_one({"id": body.bom_id, "business_id": bid, "active": True}, NO_ID)
    if not bom:
        raise HTTPException(404, "BOM not found")
    import stock_locations
    await stock_locations.check_location(bid, body.location_id)
    n = await _seq(bid, "order")
    doc = {**body.model_dump(), "id": new_id(), "business_id": bid, "number": f"MO/{n:04d}", "product_id": bom["product_id"], "product_name": bom["product_name"],
           "unit": bom["unit"], "bom_version": bom.get("version", 1), "labour_per_unit": bom["labour_per_unit"], "overhead_per_unit": bom["overhead_per_unit"],
           "scrap_item_id": bom.get("scrap_item_id"), "scrap_per_unit": bom.get("scrap_per_unit", 0), "materials": _req(bom, body.qty), "status": "planned",
           "good_qty": 0.0, "rejected_qty": 0.0, "scrap_qty": 0.0, "labour": 0.0, "overhead": 0.0, "fg_value": 0.0, "scrap_value": 0.0, "wastage_value": 0.0,
           "created_by": user["name"], "created_at": now_iso()}
    await db.mfg_orders.insert_one({**doc})
    await audit("mfg_order", doc["id"], "create", user, note=f"{doc['number']} {doc['product_name']} x {body.qty}")
    return clean(doc)


def _order_view(o: dict) -> dict:
    live = o["status"] in ("planned", "in_progress")
    mats = [{**m, "balance_to_issue": q3(max(0, m["required"] - (m["issued"] - m["returned"]))) if live else 0, "in_wip": q3(m["issued"] - m["returned"] - m["consumed"])} for m in o["materials"]]
    done = o["good_qty"] + o["rejected_qty"]
    return {**clean(o), "materials": mats, "progress": round(min(100, done / o["qty"] * 100), 1) if o["qty"] else 0,
            "cost_per_unit": r2(o["fg_value"] / o["good_qty"]) if o["good_qty"] else 0,
            "material_cost": r2(sum(m["consumed_value"] for m in o["materials"])), "rejection_pct": round(o["rejected_qty"] / done * 100, 2) if done else 0,
            "overdue": o["status"] in ("planned", "in_progress") and o["due_date"] < _date.today().isoformat()}


async def _order(bid: str, oid: str) -> dict:
    o = await db.mfg_orders.find_one({"id": oid, "business_id": bid}, NO_ID)
    if not o:
        raise HTTPException(404, "Production order not found")
    return o


@router.get("/orders")
async def list_orders(status: Optional[str] = None, user=Depends(READ)):
    q = {"business_id": user["business_id"], **({"status": status} if status else {})}
    return [_order_view(o) for o in await db.mfg_orders.find(q, NO_ID).sort("created_at", -1).to_list(2000)]


@router.post("/orders")
async def add_order(body: OrderIn, user=Depends(EDIT)):
    return _order_view(await _new_order(user["business_id"], body, user))


@router.get("/orders/{oid}")
async def get_order(oid: str, user=Depends(READ)):
    bid = user["business_id"]
    o = await _order(bid, oid)
    moves = await db.stock_moves.find({"business_id": bid, "order_id": oid}, NO_ID).sort("created_at", 1).to_list(5000)
    entries = await db.mfg_entries.find({"business_id": bid, "order_id": oid}, NO_ID).sort("created_at", 1).to_list(1000)
    st = await _states(bid, [m["item_id"] for m in o["materials"]])
    v = _order_view(o)
    v["materials"] = [{**m, "on_hand": st.get(m["item_id"], {}).get("on_hand", 0), "avg_cost": st.get(m["item_id"], {}).get("avg_cost", 0)} for m in v["materials"]]
    scrap = await db.stock_items.find_one({"id": o.get("scrap_item_id"), "business_id": bid}, NO_ID) if o.get("scrap_item_id") else None
    return {**v, "moves": clean(moves), "entries": clean(entries), "scrap_rate": (scrap.get("sale_rate") or scrap.get("purchase_rate") or 0) if scrap else 0}


def _open(o: dict):
    if o["status"] not in ("planned", "in_progress"):
        raise HTTPException(400, f"This order is {o['status'].replace('_', ' ')}")


class Line(BaseModel):
    item_id: str
    qty: float = Field(gt=0)


class IssueIn(BaseModel):
    date: str = Field(pattern=DATE)
    lines: List[Line] = Field(min_length=1)
    req_id: Optional[str] = Field(None, max_length=60)


@router.post("/orders/{oid}/issue")
async def issue(oid: str, body: IssueIn, user=Depends(EDIT)):
    bid = user["business_id"]
    o = await _order(bid, oid)
    _open(o)
    _not_future(body.date)
    if body.date < o["start_date"]:
        raise HTTPException(400, "Materials can't be issued before the order's start date")
    mats = {m["item_id"]: m for m in o["materials"]}
    st = await _states(bid, [l.item_id for l in body.lines])
    for l in body.lines:
        if l.item_id not in mats:
            raise HTTPException(400, "Only the order's raw materials can be issued")
        if l.item_id not in st:
            raise HTTPException(400, f"{mats[l.item_id]['name']} is no longer an active stock item")
        if st[l.item_id]["on_hand"] + 1e-9 < l.qty:
            raise HTTPException(400, f"Not enough {mats[l.item_id]['name']} in stock: {st[l.item_id]['on_hand']} available, {l.qty} asked")
    await _once(bid, body.req_id)
    for l in body.lines:
        rate = st[l.item_id]["avg_cost"]
        it = {"id": l.item_id, "name": mats[l.item_id]["name"], "unit": mats[l.item_id]["unit"]}
        await _move(bid, it, -l.qty, l.qty * rate, "issue", body.date, o["number"], l.qty * rate, order_id=oid, note=f"Issued to {o['number']}")
        await db.mfg_orders.update_one({"id": oid, "materials.item_id": l.item_id}, {"$inc": {"materials.$.issued": l.qty, "materials.$.issued_value": r2(l.qty * rate)}})
    await db.mfg_orders.update_one({"id": oid}, {"$set": {"status": "in_progress"}})
    await audit("mfg_order", oid, "issue", user, note=", ".join(f"{mats[l.item_id]['name']} {l.qty}" for l in body.lines))
    return await get_order(oid, user)


@router.post("/orders/{oid}/return")
async def ret(oid: str, body: IssueIn, user=Depends(EDIT)):
    bid = user["business_id"]
    o = await _order(bid, oid)
    _open(o)
    _not_future(body.date)
    mats = {m["item_id"]: m for m in o["materials"]}
    for l in body.lines:
        m = mats.get(l.item_id)
        if not m or m["issued"] - m["returned"] - m["consumed"] + 1e-9 < l.qty:
            raise HTTPException(400, f"Only {q3(m['issued'] - m['returned'] - m['consumed']) if m else 0} of this material is left on the order to return")
    await _once(bid, body.req_id)
    for l in body.lines:
        m = mats[l.item_id]
        rate = (m["issued_value"] - m["returned_value"] - m["consumed_value"]) / (m["issued"] - m["returned"] - m["consumed"])
        await _move(bid, {"id": l.item_id, "name": m["name"], "unit": m["unit"]}, l.qty, l.qty * rate, "return", body.date, o["number"], -l.qty * rate,
                    order_id=oid, note=f"Returned from {o['number']}")
        await db.mfg_orders.update_one({"id": oid, "materials.item_id": l.item_id}, {"$inc": {"materials.$.returned": l.qty, "materials.$.returned_value": r2(l.qty * rate)}})
    await audit("mfg_order", oid, "return", user)
    return await get_order(oid, user)


class ProduceIn(BaseModel):
    date: str = Field(pattern=DATE)
    good_qty: float = Field(gt=0)
    rejected_qty: float = Field(0, ge=0)
    scrap_qty: float = Field(0, ge=0)
    labour: float = Field(0, ge=0)
    overhead: float = Field(0, ge=0)
    paid_from_ledger_id: Optional[str] = None
    qc_status: str = Field("passed", pattern="^(passed|partly|failed)$")
    qc_note: str = Field("", max_length=300)
    req_id: Optional[str] = Field(None, max_length=60)


@router.post("/orders/{oid}/produce")
async def produce(oid: str, body: ProduceIn, user=Depends(EDIT)):
    bid = user["business_id"]
    o = await _order(bid, oid)
    _open(o)
    _not_future(body.date)
    if body.date < o["start_date"]:
        raise HTTPException(400, "Production can't be before the order's start date")
    made = body.good_qty + body.rejected_qty
    use, short = [], []
    for m in o["materials"]:
        q = q3(m["per_unit"] * made)
        left = m["issued"] - m["returned"] - m["consumed"]
        if left + 1e-9 < q:
            short.append(f"{m['name']} needs {q} {m['unit']}, {q3(left)} issued")
        else:
            rate = (m["issued_value"] - m["returned_value"] - m["consumed_value"]) / left if left > 0 else 0
            use.append((m, q, r2(q * rate)))
    if short:
        raise HTTPException(400, "Issue more materials first: " + "; ".join(short))
    scrap_item = await _item(bid, o["scrap_item_id"]) if body.scrap_qty and o.get("scrap_item_id") else None
    if body.scrap_qty and not scrap_item:
        raise HTTPException(400, "Set a scrap item in this product's BOM to record scrap")
    if body.paid_from_ledger_id:
        led = await db.ledgers.find_one({"id": body.paid_from_ledger_id, "business_id": bid}, NO_ID)
        if not led or led["group"] not in ("cash", "bank"):
            raise HTTPException(400, "Paid from must be a Cash or Bank ledger")
    prod = await _item(bid, o["product_id"])
    await _once(bid, body.req_id)
    mat = r2(sum(v for _, _, v in use))
    scrap_value = r2(body.scrap_qty * (scrap_item.get("sale_rate") or scrap_item.get("purchase_rate") or 0)) if scrap_item else 0.0
    fg_value = r2(max(0, mat + body.labour + body.overhead - scrap_value))
    entry_id, vno = new_id(), None
    if body.labour or body.overhead:
        lines = []
        if body.labour:
            lines.append(Entry(ledger_id=await sys_ledger(bid, "mfg_wages", "Manufacturing Wages", "direct_expense"), debit=r2(body.labour)))
        if body.overhead:
            lines.append(Entry(ledger_id=await sys_ledger(bid, "factory_overheads", "Factory Overheads", "direct_expense"), debit=r2(body.overhead)))
        cr = body.paid_from_ledger_id or await sys_ledger(bid, "mfg_payable", "Wages & Overheads Payable", "current_liabilities")
        v = await create_voucher(VoucherIn(voucher_type="payment" if body.paid_from_ledger_id else "journal", date=body.date, reference_no=o["number"],
                                           narration=f"Labour & overheads for {o['number']} {o['product_name']} ({body.good_qty} {o['unit']})",
                                           entries=lines + [Entry(ledger_id=cr, credit=r2(body.labour + body.overhead))]), user)
        vno = v["voucher_no"]
        await db.mfg_costs.insert_one({"id": new_id(), "business_id": bid, "order_id": oid, "entry_id": entry_id, "date": body.date, "labour": body.labour,
                                       "overhead": body.overhead, "wip": r2(body.labour + body.overhead), "voucher_id": v["id"], "status": "active", "created_at": now_iso()})
    await _move(bid, prod, body.good_qty, fg_value, "fg_receipt", body.date, o["number"], -fg_value, costing=True, order_id=oid, note=f"Produced on {o['number']}")
    if scrap_item:
        await _move(bid, scrap_item, body.scrap_qty, scrap_value, "scrap_receipt", body.date, o["number"], -scrap_value, costing=True, order_id=oid, note=f"Scrap from {o['number']}")
    for m, q, v_ in use:
        await db.mfg_orders.update_one({"id": oid, "materials.item_id": m["item_id"]}, {"$inc": {"materials.$.consumed": q, "materials.$.consumed_value": v_}})
    entry = {"id": entry_id, "business_id": bid, "order_id": oid, "order_no": o["number"], "product_name": o["product_name"], "unit": o["unit"], "date": body.date,
             "good_qty": body.good_qty, "rejected_qty": body.rejected_qty, "scrap_qty": body.scrap_qty, "material_cost": mat, "labour": body.labour,
             "overhead": body.overhead, "scrap_value": scrap_value, "fg_value": fg_value, "cost_per_unit": r2(fg_value / body.good_qty),
             "qc_status": body.qc_status, "qc_note": body.qc_note, "voucher_no": vno, "created_by": user["name"], "created_at": now_iso()}
    await db.mfg_entries.insert_one({**entry})
    inc = {"good_qty": body.good_qty, "rejected_qty": body.rejected_qty, "scrap_qty": body.scrap_qty, "labour": body.labour, "overhead": body.overhead,
           "fg_value": fg_value, "scrap_value": scrap_value}
    await db.mfg_orders.update_one({"id": oid}, {"$inc": inc, "$set": {"status": "in_progress"}})
    o = await _order(bid, oid)
    if o["good_qty"] + o["rejected_qty"] + 1e-9 >= o["qty"]:
        await db.mfg_orders.update_one({"id": oid}, {"$set": {"status": "completed"}})
    await audit("mfg_order", oid, "produce", user, note=f"{body.good_qty} good, {body.rejected_qty} rejected, cost/unit {entry['cost_per_unit']}")
    return await get_order(oid, user)


class CloseIn(BaseModel):
    date: str = Field(pattern=DATE)
    reason: str = Field("", max_length=200)


@router.post("/orders/{oid}/close")
async def close(oid: str, body: CloseIn, user=Depends(EDIT)):
    """Close: any material still on the order is written off as wastage (return it first to keep it in stock)."""
    bid = user["business_id"]
    o = await _order(bid, oid)
    if o["status"] not in ("planned", "in_progress", "completed"):
        raise HTTPException(400, "This order is already closed or cancelled")
    _not_future(body.date)
    waste = 0.0
    for m in o["materials"]:
        left = m["issued"] - m["returned"] - m["consumed"]
        if left > 1e-9:
            val = r2(m["issued_value"] - m["returned_value"] - m["consumed_value"])
            waste += val
            await db.stock_moves.insert_one({"id": new_id(), "business_id": bid, "item_id": m["item_id"], "item_name": m["name"], "unit": m["unit"], "qty": 0,
                                             "value": val, "rate": 0, "kind": "wastage", "date": body.date, "ref": o["number"], "wip": -val, "costing": False,
                                             "order_id": oid, "note": f"Wastage {q3(left)} {m['unit']} written off", "status": "active", "created_at": now_iso()})
            await db.mfg_orders.update_one({"id": oid, "materials.item_id": m["item_id"]}, {"$inc": {"materials.$.consumed": q3(left), "materials.$.consumed_value": val}})
    status_ = "cancelled" if not o["good_qty"] and not o["rejected_qty"] and not any(m["issued"] for m in o["materials"]) else "closed"
    await db.mfg_orders.update_one({"id": oid}, {"$set": {"status": status_, "closed_at": now_iso(), "close_reason": body.reason}, "$inc": {"wastage_value": r2(waste)}})
    await audit("mfg_order", oid, status_, user, note=f"wastage {r2(waste)} {body.reason}")
    return await get_order(oid, user)


# ---------- planning & MRP ----------
class PlanLine(BaseModel):
    bom_id: str
    qty: float = Field(gt=0)
    due_date: str = Field(pattern=DATE)


class PlanIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    lines: List[PlanLine] = Field(min_length=1)


async def _mrp(bid: str, lines: list, exclude=()) -> list:
    boms = {b["id"]: b for b in await db.mfg_boms.find({"business_id": bid, "active": True}, NO_ID).to_list(2000)}
    need_ = {}
    for l in lines:
        b = boms.get(l["bom_id"])
        if not b:
            continue
        for r in _req(b, l["qty"]):
            n = need_.setdefault(r["item_id"], {"item_id": r["item_id"], "name": r["name"], "unit": r["unit"], "required": 0.0})
            n["required"] += r["required"]
    open_ = await db.mfg_orders.find({"business_id": bid, "status": {"$in": ["planned", "in_progress"]}, "id": {"$nin": list(exclude)}}, NO_ID).to_list(2000)
    reserved = {}
    for o in open_:
        for m in o["materials"]:
            reserved[m["item_id"]] = reserved.get(m["item_id"], 0) + max(0, m["required"] - (m["issued"] - m["returned"]))
    st = await _states(bid, list(need_))
    out = []
    for n in need_.values():
        s = st.get(n["item_id"], {})
        free = s.get("on_hand", 0) - reserved.get(n["item_id"], 0)
        short = max(0, n["required"] - max(free, 0))
        out.append({**n, "required": q3(n["required"]), "on_hand": s.get("on_hand", 0), "reserved": q3(reserved.get(n["item_id"], 0)), "free": q3(free),
                    "shortage": q3(short), "rate": s.get("avg_cost", 0), "purchase_value": r2(short * (s.get("purchase_rate") or s.get("avg_cost", 0))),
                    "reorder_level": s.get("reorder_level", 0)})
    return sorted(out, key=lambda x: (-x["shortage"], x["name"]))


@router.post("/mrp")
async def mrp_preview(body: PlanIn, user=Depends(READ)):
    return {"materials": await _mrp(user["business_id"], [l.model_dump() for l in body.lines])}


@router.get("/plans")
async def list_plans(user=Depends(READ)):
    bid = user["business_id"]
    rows = await db.mfg_plans.find({"business_id": bid}, NO_ID).sort("created_at", -1).to_list(500)
    return [{**clean(p), "materials": await _mrp(bid, p["lines"], p.get("order_ids", []))} for p in rows]


@router.post("/plans")
async def add_plan(body: PlanIn, user=Depends(EDIT)):
    bid = user["business_id"]
    boms = {b["id"]: b for b in await db.mfg_boms.find({"business_id": bid, "id": {"$in": [l.bom_id for l in body.lines]}, "active": True}, NO_ID).to_list(500)}
    if len(boms) != len({l.bom_id for l in body.lines}):
        raise HTTPException(400, "A product in the plan has no BOM")
    doc = {"id": new_id(), "business_id": bid, "name": body.name, "lines": [{**l.model_dump(), "product_name": boms[l.bom_id]["product_name"], "unit": boms[l.bom_id]["unit"]} for l in body.lines],
           "status": "draft", "order_ids": [], "created_by": user["name"], "created_at": now_iso()}
    await db.mfg_plans.insert_one({**doc})
    return {**clean(doc), "materials": await _mrp(bid, doc["lines"])}


@router.post("/plans/{pid}/orders")
async def plan_orders(pid: str, user=Depends(EDIT)):
    bid = user["business_id"]
    p = await db.mfg_plans.find_one_and_update({"id": pid, "business_id": bid, "status": "draft"}, {"$set": {"status": "ordering"}})
    if not p:
        raise HTTPException(400, "This plan already has production orders")
    ids = []
    try:
        today = _date.today().isoformat()
        for l in p["lines"]:
            o = await _new_order(bid, OrderIn(bom_id=l["bom_id"], qty=l["qty"], start_date=min(today, l["due_date"]), due_date=l["due_date"], plan_id=pid), user)
            ids.append(o["id"])
    except Exception:
        await db.mfg_plans.update_one({"id": pid}, {"$set": {"status": "draft"}})
        raise
    await db.mfg_plans.update_one({"id": pid}, {"$set": {"status": "ordered", "order_ids": ids}})
    return {"order_ids": ids}


# ---------- job work ----------
class JobOutIn(BaseModel):
    vendor_ledger_id: str
    date: str = Field(pattern=DATE)
    lines: List[Line] = Field(min_length=1)
    process: str = Field(min_length=1, max_length=120)
    receive_item_id: str
    expected_qty: float = Field(gt=0)
    req_id: Optional[str] = Field(None, max_length=60)


@router.get("/jobwork")
async def list_jw(user=Depends(READ)):
    return clean(await db.mfg_jobwork.find({"business_id": user["business_id"]}, NO_ID).sort("created_at", -1).to_list(2000))


@router.post("/jobwork")
async def jw_out(body: JobOutIn, user=Depends(EDIT)):
    bid = user["business_id"]
    _not_future(body.date)
    ven = await db.ledgers.find_one({"id": body.vendor_ledger_id, "business_id": bid, "active": True}, NO_ID)
    if not ven or ven["group"] != "sundry_creditors":
        raise HTTPException(400, "Choose the job worker from Sundry Creditors (Suppliers)")
    recv = await _item(bid, body.receive_item_id)
    st = await _states(bid, [l.item_id for l in body.lines])
    for l in body.lines:
        if l.item_id not in st:
            raise HTTPException(404, "Stock item not found")
        if st[l.item_id]["on_hand"] + 1e-9 < l.qty:
            raise HTTPException(400, f"Not enough {st[l.item_id]['name']} in stock: {st[l.item_id]['on_hand']} available")
    await _once(bid, body.req_id)
    n = await _seq(bid, "jobwork")
    jid, number, sent, total = new_id(), f"JW/{n:04d}", [], 0.0
    for l in body.lines:
        s = st[l.item_id]
        val = r2(l.qty * s["avg_cost"])
        total += val
        await _move(bid, s, -l.qty, -val, "jw_out", body.date, number, val, costing=True, jw_id=jid, note=f"Sent to {ven['name']} for {body.process}")
        sent.append({"item_id": l.item_id, "name": s["name"], "unit": s.get("unit", ""), "qty": l.qty, "value": val})
    doc = {"id": jid, "business_id": bid, "number": number, "vendor_ledger_id": ven["id"], "vendor_name": ven["name"], "date": body.date, "process": body.process,
           "sent": sent, "sent_value": r2(total), "receive_item_id": recv["id"], "receive_item_name": recv["name"], "unit": recv.get("unit", ""),
           "expected_qty": body.expected_qty, "received_qty": 0.0, "absorbed_value": 0.0, "charges": 0.0, "receipts": [], "status": "with_job_worker",
           "created_by": user["name"], "created_at": now_iso()}
    await db.mfg_jobwork.insert_one({**doc})
    await audit("mfg_jobwork", jid, "send", user, note=f"{number} to {ven['name']}")
    return clean(doc)


class JobInIn(BaseModel):
    date: str = Field(pattern=DATE)
    qty: float = Field(gt=0)
    charges: float = Field(0, ge=0)
    gst_rate: float = Field(18, ge=0, le=28)
    gst_type: str = Field("intra", pattern="^(intra|inter|none)$")
    bill_no: str = Field("", max_length=40)
    req_id: Optional[str] = Field(None, max_length=60)


@router.post("/jobwork/{jid}/receive")
async def jw_in(jid: str, body: JobInIn, user=Depends(EDIT)):
    bid = user["business_id"]
    j = await db.mfg_jobwork.find_one({"id": jid, "business_id": bid}, NO_ID)
    if not j:
        raise HTTPException(404, "Job work not found")
    if j["status"] != "with_job_worker":
        raise HTTPException(400, "Everything on this job work is already received")
    _not_future(body.date)
    if body.date < j["date"]:
        raise HTTPException(400, "Receipt can't be before the date the material was sent")
    if body.charges and not body.bill_no.strip():
        raise HTTPException(400, "Enter the job worker's bill number for the charges")
    item = await _item(bid, j["receive_item_id"])
    await _once(bid, body.req_id)
    left_qty = j["expected_qty"] - j["received_qty"]
    full = body.qty + 1e-9 >= left_qty
    share = r2(j["sent_value"] - j["absorbed_value"]) if full else r2((j["sent_value"] - j["absorbed_value"]) * min(1, body.qty / left_qty))
    vno = None
    if body.charges:
        exp = await sys_ledger(bid, "job_work_charges", "Job Work Charges", "purchase")
        v = await create_voucher(VoucherIn(voucher_type="purchase", date=body.date, reference_no=body.bill_no.strip(), party_ledger_id=j["vendor_ledger_id"],
                                           account_ledger_id=exp, gst_type=body.gst_type, invoice_format="service", narration=f"Job work charges {j['number']} · {j['process']}",
                                           items=[Item(description=f"Job work: {j['process']}"[:200], hsn="9988", qty=1, rate=body.charges,
                                                       gst_rate=body.gst_rate if body.gst_type != "none" else 0)]), user)
        vno = v["voucher_no"]
    await _move(bid, item, body.qty, share + body.charges, "jw_in", body.date, j["number"], -share, costing=True, jw_id=jid, note=f"Received from {j['vendor_name']}")
    rec = {"date": body.date, "qty": body.qty, "value": r2(share + body.charges), "charges": body.charges, "bill_no": body.bill_no, "voucher_no": vno}
    await db.mfg_jobwork.update_one({"id": jid}, {"$inc": {"received_qty": body.qty, "absorbed_value": share, "charges": body.charges}, "$push": {"receipts": rec},
                                                  "$set": {"status": "received" if full else "with_job_worker"}})
    await audit("mfg_jobwork", jid, "receive", user, note=f"{body.qty} received, charges {body.charges}")
    return clean(await db.mfg_jobwork.find_one({"id": jid}, NO_ID))


# ---------- dashboard & reports ----------
@router.get("/entries")
async def entries(from_date: Optional[str] = None, to_date: Optional[str] = None, user=Depends(READ)):
    d = {k: v for k, v in (("$gte", from_date), ("$lte", to_date)) if v}
    return clean(await db.mfg_entries.find({"business_id": user["business_id"], **({"date": d} if d else {})}, NO_ID).sort("date", -1).to_list(5000))


@router.get("/wastage")
async def wastage(from_date: Optional[str] = None, to_date: Optional[str] = None, user=Depends(READ)):
    d = {k: v for k, v in (("$gte", from_date), ("$lte", to_date)) if v}
    return clean(await db.stock_moves.find({"business_id": user["business_id"], "kind": "wastage", "status": "active", **({"date": d} if d else {})}, NO_ID).sort("date", -1).to_list(5000))


@router.get("/dashboard")
async def dashboard(from_date: str, to_date: str, user=Depends(READ)):
    bid = user["business_id"]
    st = await _states(bid, to_date=to_date)
    by = {}
    for s in st.values():
        by[s.get("item_type") or "goods"] = by.get(s.get("item_type") or "goods", 0) + s["value"]
    orders = [_order_view(o) for o in await db.mfg_orders.find({"business_id": bid}, NO_ID).sort("created_at", -1).to_list(2000)]
    ents = await db.mfg_entries.find({"business_id": bid, "date": {"$gte": from_date, "$lte": to_date}}, NO_ID).to_list(5000)
    made = sum(e["good_qty"] + e["rejected_qty"] for e in ents)
    jw = await db.mfg_jobwork.find({"business_id": bid, "status": "with_job_worker"}, NO_ID).to_list(500)
    open_lines = [{"bom_id": o["bom_id"], "qty": max(0, o["qty"] - o["good_qty"] - o["rejected_qty"]), "due_date": o["due_date"]} for o in orders if o["status"] == "planned"]
    shortages = [m for m in await _mrp(bid, open_lines) if m["shortage"] > 0] if open_lines else []
    waste = await db.stock_moves.aggregate([{"$match": {"business_id": bid, "kind": "wastage", "status": "active", "date": {"$gte": from_date, "$lte": to_date}}},
                                            {"$group": {"_id": None, "v": {"$sum": "$value"}}}]).to_list(1)
    prod = {}
    for e in ents:
        p = prod.setdefault(e["product_name"], {"product": e["product_name"], "unit": e["unit"], "good_qty": 0, "rejected_qty": 0, "value": 0})
        p["good_qty"] += e["good_qty"]
        p["rejected_qty"] += e["rejected_qty"]
        p["value"] += e["fg_value"]
    return {"counts": {s: sum(1 for o in orders if o["status"] == s) for s in ("planned", "in_progress", "completed", "closed")},
            "overdue": sum(1 for o in orders if o["overdue"]),
            "stock": {"raw": r2(by.get("raw", 0)), "semi": r2(by.get("semi", 0)), "finished": r2(by.get("finished", 0)), "scrap": r2(by.get("scrap", 0)),
                      "wip": await wip_value(bid, to_date), "with_job_workers": r2(sum(j["sent_value"] - j["absorbed_value"] for j in jw))},
            "period": {"good_qty": q3(sum(e["good_qty"] for e in ents)), "rejected_qty": q3(sum(e["rejected_qty"] for e in ents)),
                       "production_value": r2(sum(e["fg_value"] for e in ents)), "material_cost": r2(sum(e["material_cost"] for e in ents)),
                       "labour": r2(sum(e["labour"] for e in ents)), "overhead": r2(sum(e["overhead"] for e in ents)), "scrap_value": r2(sum(e["scrap_value"] for e in ents)), "wastage_value": r2(waste[0]["v"]) if waste else 0.0,
                       "rejection_pct": round(sum(e["rejected_qty"] for e in ents) / made * 100, 2) if made else 0},
            "by_product": [{**p, "cost_per_unit": r2(p["value"] / p["good_qty"]) if p["good_qty"] else 0} for p in prod.values()],
            "shortages": shortages[:10], "recent_orders": orders[:8], "jobwork_open": len(jw)}
