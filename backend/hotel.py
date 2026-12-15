"""Round 37 Phase 3 part 3: Hotel & Restaurant - table billing, kitchen orders (KOT) and room bills on the accounting engine."""
from datetime import date
from typing import List, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from accounting import Entry, Item, VoucherIn
from auth import ANY, WRITE
from db import db, NO_ID, new_id, now_iso, audit, clean
from industry import sys_ledger, _cash_bank, _next
from modules import module_gate
from routes_vouchers import create_voucher

router = APIRouter(prefix="/api/hotel", dependencies=[Depends(module_gate)])
r2 = lambda x: round(float(x or 0) + 1e-9, 2)
DATE = r"^\d{4}-\d{2}-\d{2}$"
ROOM_GST_LIMIT = 7500  # room tariff per night up to this: 5% GST, above: 18%


def room_gst(tariff: float) -> float:
    return 5 if tariff <= ROOM_GST_LIMIT else 18


async def _get(coll, bid, oid, what):
    d = await db[coll].find_one({"id": oid, "business_id": bid}, NO_ID)
    if not d:
        raise HTTPException(404, f"{what} not found")
    return d


# ---------- menu ----------
class MenuIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    category: str = Field("Main course", max_length=40)
    price: float = Field(gt=0)
    gst_rate: float = Field(5, ge=0, le=28)
    veg: bool = True
    active: bool = True
    code: str = Field("", max_length=40)


@router.get("/menu")
async def list_menu(user=Depends(ANY)):
    return clean(await db.hotel_menu.find({"business_id": user["business_id"]}, NO_ID).sort([("category", 1), ("name", 1)]).to_list(3000))


@router.post("/menu")
async def add_menu(body: MenuIn, user=Depends(WRITE)):
    bid = user["business_id"]
    if await db.hotel_menu.find_one({"business_id": bid, "name_lower": body.name.strip().lower()}):
        raise HTTPException(400, f"{body.name} is already on the menu")
    if body.code.strip() and await db.hotel_menu.find_one({"business_id": bid, "code": body.code.strip()}):
        raise HTTPException(400, f"Code {body.code.strip()} is already used by another dish")
    doc = {**body.model_dump(), "name": body.name.strip(), "name_lower": body.name.strip().lower(), "id": new_id(), "business_id": bid, "created_at": now_iso()}
    await db.hotel_menu.insert_one({**doc})
    return clean(doc)


@router.put("/menu/{mid}")
async def edit_menu(mid: str, body: MenuIn, user=Depends(WRITE)):
    bid = user["business_id"]
    await _get("hotel_menu", bid, mid, "Menu item")
    if await db.hotel_menu.find_one({"business_id": bid, "name_lower": body.name.strip().lower(), "id": {"$ne": mid}}):
        raise HTTPException(400, f"{body.name} is already on the menu")
    if body.code.strip() and await db.hotel_menu.find_one({"business_id": bid, "code": body.code.strip(), "id": {"$ne": mid}}):
        raise HTTPException(400, f"Code {body.code.strip()} is already used by another dish")
    upd = {**body.model_dump(), "name": body.name.strip(), "name_lower": body.name.strip().lower()}
    await db.hotel_menu.update_one({"id": mid}, {"$set": upd})
    return {"id": mid, **upd}


# ---------- tables & orders ----------
class TableIn(BaseModel):
    name: str = Field(min_length=1, max_length=30)
    seats: int = Field(4, ge=1, le=50)


@router.post("/tables")
async def add_table(body: TableIn, user=Depends(WRITE)):
    bid = user["business_id"]
    if await db.hotel_tables.find_one({"business_id": bid, "name": body.name.strip()}):
        raise HTTPException(400, f"Table {body.name} already exists")
    doc = {**body.model_dump(), "name": body.name.strip(), "id": new_id(), "business_id": bid, "created_at": now_iso()}
    await db.hotel_tables.insert_one({**doc})
    return clean(doc)


def _order_totals(o):
    sub = sum(l["qty"] * l["rate"] for l in o["lines"])
    disc = r2(sub * o.get("discount_pct", 0) / 100)
    gst = sum(l["qty"] * l["rate"] * (1 - o.get("discount_pct", 0) / 100) * l["gst_rate"] / 100 for l in o["lines"])
    return {"subtotal": r2(sub), "discount": disc, "gst": r2(gst), "total": r2(sub - disc + gst)}


@router.get("/tables")
async def list_tables(user=Depends(ANY)):
    bid = user["business_id"]
    open_ = {o["table_id"]: o for o in await db.hotel_orders.find({"business_id": bid, "status": "open"}, NO_ID).to_list(1000)}
    out = []
    for t in await db.hotel_tables.find({"business_id": bid}, NO_ID).sort("name", 1).to_list(500):
        o = open_.get(t["id"])
        out.append({**clean(t), "order_id": o["id"] if o else None, "order_no": o["number"] if o else None, "running_total": _order_totals(o)["total"] if o else 0,
                    "status": "occupied" if o else "free"})
    return out


class OrderIn(BaseModel):
    table_id: str = ""  # blank = takeaway
    covers: int = Field(1, ge=1, le=100)


@router.post("/orders")
async def open_order(body: OrderIn, user=Depends(WRITE)):
    bid = user["business_id"]
    if body.table_id:
        t = await _get("hotel_tables", bid, body.table_id, "Table")
        if await db.hotel_orders.find_one({"business_id": bid, "table_id": t["id"], "status": "open"}):
            raise HTTPException(400, f"Table {t['name']} already has an open order")
    no = await _next(bid, "hotel_order", "ORD")
    doc = {"id": new_id(), "business_id": bid, "number": no, "table_id": body.table_id, "table_name": t["name"] if body.table_id else "Takeaway", "covers": body.covers,
           "lines": [], "discount_pct": 0, "status": "open", "opened_by": user["name"], "created_at": now_iso()}
    await db.hotel_orders.insert_one({**doc})
    return clean(doc)


@router.get("/orders")
async def list_orders(status: str = "open", user=Depends(ANY)):
    rows = await db.hotel_orders.find({"business_id": user["business_id"], "status": status}, NO_ID).sort("created_at", -1).to_list(500)
    return [{**clean(o), "totals": _order_totals(o)} for o in rows]


@router.get("/orders/{oid}")
async def get_order(oid: str, user=Depends(ANY)):
    o = await _get("hotel_orders", user["business_id"], oid, "Order")
    kots = await db.hotel_kots.find({"business_id": user["business_id"], "order_id": oid}, NO_ID).sort("created_at", 1).to_list(500)
    return {**clean(o), "totals": _order_totals(o), "kots": clean(kots)}


class KotLine(BaseModel):
    menu_id: str
    qty: float = Field(gt=0, le=999)
    note: str = Field("", max_length=100)


class KotIn(BaseModel):
    items: List[KotLine] = Field(min_length=1)


@router.post("/orders/{oid}/kot")
async def send_kot(oid: str, body: KotIn, user=Depends(WRITE)):
    """Kitchen order ticket: items go to the kitchen screen and onto the table's bill."""
    bid = user["business_id"]
    o = await _get("hotel_orders", bid, oid, "Order")
    if o["status"] != "open":
        raise HTTPException(400, "This order is already billed")
    menu = {m["id"]: m for m in await db.hotel_menu.find({"business_id": bid, "id": {"$in": [i.menu_id for i in body.items]}}, NO_ID).to_list(500)}
    lines = []
    for i in body.items:
        m = menu.get(i.menu_id)
        if not m or not m.get("active", True):
            raise HTTPException(400, "A menu item is not available")
        lines.append({"line_id": new_id(), "menu_id": m["id"], "name": m["name"], "qty": i.qty, "rate": m["price"], "gst_rate": m["gst_rate"], "veg": m.get("veg", True), "category": m.get("category", ""), "note": i.note})
    no = await _next(bid, "kot", "KOT")
    kot = {"id": new_id(), "business_id": bid, "number": no, "order_id": oid, "order_no": o["number"], "table_name": o["table_name"], "items": lines,
           "status": "new", "created_by": user["name"], "created_at": now_iso()}
    await db.hotel_kots.insert_one({**kot})
    await db.hotel_orders.update_one({"id": oid, "status": "open"}, {"$push": {"lines": {"$each": [{**l, "kot_id": kot["id"], "kot_no": no} for l in lines]}}})
    return clean(kot)


@router.get("/kots")
async def list_kots(user=Depends(ANY)):
    return clean(await db.hotel_kots.find({"business_id": user["business_id"], "status": {"$in": ["new", "preparing", "ready"]}}, NO_ID).sort("created_at", 1).to_list(500))


class KotStatusIn(BaseModel):
    status: Literal["preparing", "ready", "served", "cancelled"]


NEXT = {"new": ("preparing", "cancelled"), "preparing": ("ready",), "ready": ("served",)}


@router.post("/kots/{kid}/status")
async def kot_status(kid: str, body: KotStatusIn, user=Depends(ANY)):
    if user.get("role") == "viewer":
        raise HTTPException(403, "Viewers cannot change kitchen orders")
    bid = user["business_id"]
    k = await _get("hotel_kots", bid, kid, "Kitchen order")
    if body.status not in NEXT.get(k["status"], ()):
        raise HTTPException(400, f"A {k['status']} kitchen order cannot be marked {body.status}" + (" - only a new order can be cancelled" if body.status == "cancelled" else ""))
    if body.status == "cancelled":
        o = await db.hotel_orders.find_one({"id": k["order_id"]}, NO_ID)
        if o and o["status"] != "open":
            raise HTTPException(400, "The bill for this order is already made")
        await db.hotel_orders.update_one({"id": k["order_id"]}, {"$pull": {"lines": {"kot_id": kid}}})
    await db.hotel_kots.update_one({"id": kid}, {"$set": {"status": body.status, f"{body.status}_at": now_iso()}})
    return {"ok": True, "status": body.status}


class BillIn(BaseModel):
    date: str = Field(pattern=DATE)
    discount_pct: float = Field(0, ge=0, le=100)
    mode: Literal["paid", "room", "credit"] = "paid"
    money_ledger_id: str = ""
    stay_id: str = ""
    party_ledger_id: str = ""


@router.post("/orders/{oid}/bill")
async def bill_order(oid: str, body: BillIn, user=Depends(WRITE)):
    bid = user["business_id"]
    o = await _get("hotel_orders", bid, oid, "Order")
    if o["status"] != "open":
        raise HTTPException(400, "This order is already billed")
    if not o["lines"]:
        raise HTTPException(400, "Add items with a kitchen order before billing")
    if await db.hotel_kots.find_one({"business_id": bid, "order_id": oid, "status": {"$in": ["new", "preparing"]}}):
        raise HTTPException(400, "Some kitchen orders are still being prepared. Mark them ready or cancel them first.")
    totals = _order_totals({**o, "discount_pct": body.discount_pct})
    f = 1 - body.discount_pct / 100
    upd = {"status": "billed", "discount_pct": body.discount_pct, "billed_at": now_iso(), "bill_date": body.date, "mode": body.mode, "totals": totals}
    if not (await db.hotel_orders.update_one({"id": oid, "status": "open"}, {"$set": {"status": "billing"}})).modified_count:
        raise HTTPException(409, "This order was billed by someone else just now")
    try:
        upd.update(await _settle(bid, o, body, totals, f, user))
    except Exception:
        await db.hotel_orders.update_one({"id": oid, "status": "billing"}, {"$set": {"status": "open"}})
        raise
    await db.hotel_orders.update_one({"id": oid}, {"$set": upd})
    await audit("hotel_order", oid, "bill", user, note=f"{o['number']} {body.mode} {upd['totals']['total']}")
    return {**clean(o), **upd}


async def _settle(bid, o, body, totals, f, user) -> dict:
    oid, upd = o["id"], {}
    if body.mode == "room":
        s = await _get("hotel_stays", bid, body.stay_id, "Room stay")
        if s["status"] != "in_house":
            raise HTTPException(400, "This guest has already checked out")
        charges = [{"id": new_id(), "date": body.date, "description": f"Restaurant {o['number']} ({l['name']} x {l['qty']:g})", "amount": r2(l["qty"] * l["rate"] * f),
                    "gst_rate": l["gst_rate"], "source": "restaurant", "order_id": oid} for l in o["lines"]]
        if not (await db.hotel_stays.update_one({"id": s["id"], "status": "in_house"}, {"$push": {"charges": {"$each": charges}}})).modified_count:
            raise HTTPException(400, "This guest has already checked out")
        upd.update({"stay_id": s["id"], "room_no": s["room_no"]})
    else:
        if body.mode == "paid":
            await _cash_bank(bid, body.money_ledger_id)
            party = await sys_ledger(bid, "hotel_walkin", "Restaurant Walk-in Guests", "sundry_debtors")
        else:
            led = await db.ledgers.find_one({"id": body.party_ledger_id, "business_id": bid, "active": True}, NO_ID)
            if not led or led["group"] != "sundry_debtors":
                raise HTTPException(400, "Choose the customer from Sundry Debtors for a credit bill")
            party = led["id"]
        inc = await sys_ledger(bid, "restaurant_sales", "Restaurant Sales", "sales")
        v = await create_voucher(VoucherIn(voucher_type="sales", date=body.date, party_ledger_id=party, account_ledger_id=inc, gst_type="intra", invoice_format="service",
                                           reference_no=o["number"], narration=f"{o['table_name']} · {o['number']}",
                                           items=[Item(description=l["name"], hsn="996331", qty=l["qty"], rate=r2(l["rate"] * f), gst_rate=l["gst_rate"]) for l in o["lines"]]), user)
        ids = [v["id"]]
        if body.mode == "paid":
            rc = await create_voucher(VoucherIn(voucher_type="receipt", date=body.date, reference_no=o["number"], narration=f"Paid at counter · {o['number']}",
                                                entries=[Entry(ledger_id=body.money_ledger_id, debit=v["totals"]["total"]), Entry(ledger_id=party, credit=v["totals"]["total"])]), user)
            ids.append(rc["id"])
        upd.update({"voucher_ids": ids, "voucher_no": v["voucher_no"], "totals": {**totals, "total": r2(v["totals"]["total"])}})
    return upd


# ---------- rooms & stays ----------
class RoomIn(BaseModel):
    number: str = Field(min_length=1, max_length=20)
    room_type: str = Field("Deluxe", max_length=40)
    tariff: float = Field(gt=0)


@router.post("/rooms")
async def add_room(body: RoomIn, user=Depends(WRITE)):
    bid = user["business_id"]
    if await db.hotel_rooms.find_one({"business_id": bid, "number": body.number.strip()}):
        raise HTTPException(400, f"Room {body.number} already exists")
    doc = {**body.model_dump(), "number": body.number.strip(), "id": new_id(), "business_id": bid, "created_at": now_iso()}
    await db.hotel_rooms.insert_one({**doc})
    return clean(doc)


@router.get("/rooms")
async def list_rooms(user=Depends(ANY)):
    bid = user["business_id"]
    stays = {s["room_id"]: s for s in await db.hotel_stays.find({"business_id": bid, "status": "in_house"}, NO_ID).to_list(1000)}
    return [{**clean(r), "gst_rate": room_gst(r["tariff"]), "status": "occupied" if r["id"] in stays else "vacant",
             "stay_id": stays[r["id"]]["id"] if r["id"] in stays else None, "guest_name": stays[r["id"]]["guest_name"] if r["id"] in stays else ""}
            for r in await db.hotel_rooms.find({"business_id": bid}, NO_ID).sort("number", 1).to_list(1000)]


class StayIn(BaseModel):
    room_id: str
    guest_name: str = Field(min_length=1, max_length=100)
    phone: str = Field("", max_length=15)
    guest_gstin: str = Field("", max_length=15)
    id_proof: str = Field("", max_length=60)
    adults: int = Field(1, ge=1, le=20)
    check_in: str = Field(pattern=DATE)
    tariff: Optional[float] = Field(None, gt=0)


@router.post("/stays")
async def check_in(body: StayIn, user=Depends(WRITE)):
    bid = user["business_id"]
    r = await _get("hotel_rooms", bid, body.room_id, "Room")
    if await db.hotel_stays.find_one({"business_id": bid, "room_id": r["id"], "status": "in_house"}):
        raise HTTPException(400, f"Room {r['number']} is occupied")
    no = await _next(bid, "stay", "GRC")
    doc = {**body.model_dump(), "tariff": body.tariff or r["tariff"], "id": new_id(), "business_id": bid, "number": no, "room_no": r["number"], "room_type": r["room_type"],
           "charges": [], "advances": [], "status": "in_house", "created_by": user["name"], "created_at": now_iso()}
    await db.hotel_stays.insert_one({**doc})
    await audit("hotel_stay", doc["id"], "check_in", user, note=f"{r['number']} {body.guest_name}")
    return clean(doc)


def _nights(s, upto: str) -> int:
    return max(1, (date.fromisoformat(upto) - date.fromisoformat(s["check_in"])).days)


def _folio(s, upto: str) -> dict:
    n = _nights(s, upto)
    rg = room_gst(s["tariff"])
    room = {"description": f"Room {s['room_no']} · {n} night(s) × ₹{s['tariff']:g}", "amount": r2(n * s["tariff"]), "gst_rate": rg}
    lines = [room] + [{"description": c["description"], "amount": c["amount"], "gst_rate": c["gst_rate"], "source": c.get("source", "extra")} for c in s["charges"]]
    gst = sum(l["amount"] * l["gst_rate"] / 100 for l in lines)
    taxable = sum(l["amount"] for l in lines)
    adv = sum(a["amount"] for a in s["advances"])
    return {"nights": n, "lines": lines, "taxable": r2(taxable), "gst": r2(gst), "total": r2(taxable + gst), "advance": r2(adv), "balance": r2(taxable + gst - adv)}


@router.get("/stays")
async def list_stays(status: str = "in_house", user=Depends(ANY)):
    today = date.today().isoformat()
    rows = await db.hotel_stays.find({"business_id": user["business_id"], "status": status}, NO_ID).sort("created_at", -1).to_list(500)
    return [{**clean(s), "folio": s.get("folio") or _folio(s, max(today, s["check_in"]))} for s in rows]


@router.get("/stays/{sid}")
async def get_stay(sid: str, upto: Optional[str] = None, user=Depends(ANY)):
    s = await _get("hotel_stays", user["business_id"], sid, "Room stay")
    upto = upto or date.today().isoformat()
    return {**clean(s), "folio": s.get("folio") or _folio(s, max(upto, s["check_in"]))}


class ChargeIn(BaseModel):
    date: str = Field(pattern=DATE)
    description: str = Field(min_length=1, max_length=150)
    amount: float = Field(gt=0)
    gst_rate: float = Field(18, ge=0, le=28)


async def _in_house(bid, sid):
    s = await _get("hotel_stays", bid, sid, "Room stay")
    if s["status"] != "in_house":
        raise HTTPException(400, "This guest has already checked out")
    return s


@router.post("/stays/{sid}/charges")
async def add_charge(sid: str, body: ChargeIn, user=Depends(WRITE)):
    await _in_house(user["business_id"], sid)
    c = {**body.model_dump(), "id": new_id(), "source": "extra"}
    await db.hotel_stays.update_one({"id": sid}, {"$push": {"charges": c}})
    return c


class AdvanceIn(BaseModel):
    date: str = Field(pattern=DATE)
    amount: float = Field(gt=0)
    money_ledger_id: str


async def _guest_ledger(bid):
    return await sys_ledger(bid, "hotel_guests", "Hotel Guests", "sundry_debtors")


@router.post("/stays/{sid}/advance")
async def add_advance(sid: str, body: AdvanceIn, user=Depends(WRITE)):
    bid = user["business_id"]
    s = await _in_house(bid, sid)
    await _cash_bank(bid, body.money_ledger_id)
    g = await _guest_ledger(bid)
    v = await create_voucher(VoucherIn(voucher_type="receipt", date=body.date, reference_no=s["number"], narration=f"Advance · Room {s['room_no']} · {s['guest_name']}",
                                       entries=[Entry(ledger_id=body.money_ledger_id, debit=body.amount), Entry(ledger_id=g, credit=body.amount)]), user)
    a = {"id": new_id(), "date": body.date, "amount": body.amount, "voucher_id": v["id"], "voucher_no": v["voucher_no"]}
    await db.hotel_stays.update_one({"id": sid}, {"$push": {"advances": a}})
    return a


class CheckoutIn(BaseModel):
    check_out: str = Field(pattern=DATE)
    money_ledger_id: str = ""
    paid: float = Field(0, ge=0)


@router.post("/stays/{sid}/checkout")
async def check_out(sid: str, body: CheckoutIn, user=Depends(WRITE)):
    """Room bill: one GST invoice for room nights (5% / 18% by tariff) and all charges; advances adjust; balance paid now or left due."""
    bid = user["business_id"]
    s = await _in_house(bid, sid)
    if body.check_out < s["check_in"]:
        raise HTTPException(400, "Check-out cannot be before check-in")
    f = _folio(s, body.check_out)
    if body.paid > f["balance"] + 0.005:
        raise HTTPException(400, f"Payment is more than the balance of ₹{f['balance']:,.2f}")
    if body.paid:
        await _cash_bank(bid, body.money_ledger_id)
    g = await _guest_ledger(bid)
    inc = await sys_ledger(bid, "room_revenue", "Room Revenue", "sales")
    claim = await db.hotel_stays.update_one({"id": sid, "status": "in_house"}, {"$set": {"status": "checking_out"}})
    if not claim.modified_count:
        raise HTTPException(409, "This guest is being checked out by someone else")
    try:
        room_lines = [l for l in f["lines"] if l.get("source") != "restaurant"]
        food = [l for l in f["lines"] if l.get("source") == "restaurant"]
        nar = f"Room {s['room_no']} · {s['guest_name']} · {s['check_in']} to {body.check_out}"
        v = await create_voucher(VoucherIn(voucher_type="sales", date=body.check_out, party_ledger_id=g, account_ledger_id=inc, gst_type="intra", invoice_format="service",
                                           reference_no=s["number"], narration=nar,
                                           items=[Item(description=l["description"][:200], hsn="996311", qty=1, rate=l["amount"], gst_rate=l["gst_rate"]) for l in room_lines]), user)
        ids, total = [v["id"]], v["totals"]["total"]
        if food:
            rs = await sys_ledger(bid, "restaurant_sales", "Restaurant Sales", "sales")
            v2 = await create_voucher(VoucherIn(voucher_type="sales", date=body.check_out, party_ledger_id=g, account_ledger_id=rs, gst_type="intra", invoice_format="service",
                                                reference_no=s["number"], narration=f"Restaurant charged to room · {nar}",
                                                items=[Item(description=l["description"][:200], hsn="996331", qty=1, rate=l["amount"], gst_rate=l["gst_rate"]) for l in food]), user)
            ids.append(v2["id"]); total += v2["totals"]["total"]
        if body.paid:
            rc = await create_voucher(VoucherIn(voucher_type="receipt", date=body.check_out, reference_no=s["number"], narration=f"Checkout · Room {s['room_no']} · {s['guest_name']}",
                                                entries=[Entry(ledger_id=body.money_ledger_id, debit=body.paid), Entry(ledger_id=g, credit=body.paid)]), user)
            ids.append(rc["id"])
    except Exception:
        await db.hotel_stays.update_one({"id": sid}, {"$set": {"status": "in_house"}})
        raise
    f = {**f, "total": r2(total), "paid_at_checkout": r2(body.paid), "due": r2(total - f["advance"] - body.paid)}
    await db.hotel_stays.update_one({"id": sid}, {"$set": {"status": "checked_out", "check_out": body.check_out, "folio": f, "voucher_ids": ids, "voucher_no": v["voucher_no"]}})
    await audit("hotel_stay", sid, "check_out", user, note=f"{v['voucher_no']} {f['total']}")
    return {**clean(s), "status": "checked_out", "check_out": body.check_out, "folio": f, "voucher_no": v["voucher_no"]}
