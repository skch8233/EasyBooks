"""Round 37 Phase 3 part 2: Event Management - event-wise budgets, vendor bookings, client billing and profit on the accounting engine."""
from typing import List, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from accounting import Entry, Item, VoucherIn
from auth import ANY, WRITE
from db import db, NO_ID, new_id, now_iso, audit, clean
from industry import sys_ledger, _cash_bank, _next
from modules import module_gate
from routes_vouchers import create_voucher

router = APIRouter(prefix="/api/events", dependencies=[Depends(module_gate)])
r2 = lambda x: round(float(x or 0) + 1e-9, 2)
DATE = r"^\d{4}-\d{2}-\d{2}$"
CATEGORIES = ["Venue", "Catering", "Decor", "Sound & light", "Photography", "Artists", "Travel & stay", "Printing", "Staff", "Other"]
Status = Literal["Enquiry", "Confirmed", "Completed", "Cancelled"]


class BudgetLine(BaseModel):
    category: str = Field(min_length=1, max_length=40)
    amount: float = Field(ge=0)


class EventIn(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    client_ledger_id: str
    event_date: str = Field(pattern=DATE)
    end_date: str = ""
    venue: str = Field("", max_length=200)
    guests: int = Field(0, ge=0)
    quoted_amount: float = Field(0, ge=0)
    status: Status = "Confirmed"
    notes: str = Field("", max_length=500)
    budget: List[BudgetLine] = []


async def _party(bid, lid, group, who):
    led = await db.ledgers.find_one({"id": lid, "business_id": bid, "active": True}, NO_ID)
    if not led or led["group"] != group:
        raise HTTPException(400, f"Choose the {who} from {'Sundry Debtors (Customers)' if group == 'sundry_debtors' else 'Sundry Creditors (Suppliers)'}")
    return led


async def _event(bid, eid):
    e = await db.evt_events.find_one({"id": eid, "business_id": bid}, NO_ID)
    if not e:
        raise HTTPException(404, "Event not found")
    return e


def _check(body: EventIn):
    if body.end_date and body.end_date < body.event_date:
        raise HTTPException(400, "The end date cannot be before the event date")
    cats = [b.category.strip().lower() for b in body.budget]
    if len(cats) != len(set(cats)):
        raise HTTPException(400, "Each budget category can appear only once")


@router.get("/categories")
async def categories(user=Depends(ANY)):
    return CATEGORIES


@router.post("")
async def add_event(body: EventIn, user=Depends(WRITE)):
    bid = user["business_id"]
    _check(body)
    client = await _party(bid, body.client_ledger_id, "sundry_debtors", "client")
    code = await _next(bid, "event", "EVT")
    # a project record lets every voucher carry the event tag (job-wise profit in ERP reports too)
    pid = new_id()
    await db.erp_projects.insert_one({"id": pid, "business_id": bid, "code": code, "name": body.name, "client_id": "", "client_name": client["name"], "kind": "event",
                                      "start_date": body.event_date, "end_date": body.end_date, "contract_value": body.quoted_amount, "status": "Running",
                                      "progress": 0, "location": body.venue, "manager": "", "description": "Event", "created_by": user["name"], "created_at": now_iso()})
    doc = {**body.model_dump(), "id": new_id(), "business_id": bid, "code": code, "project_id": pid, "client_name": client["name"],
           "created_by": user["name"], "created_at": now_iso()}
    await db.evt_events.insert_one({**doc})
    await audit("event", doc["id"], "create", user, note=f"{code} {body.name}")
    return clean(doc)


@router.put("/{eid}")
async def edit_event(eid: str, body: EventIn, user=Depends(WRITE)):
    bid = user["business_id"]
    e = await _event(bid, eid)
    _check(body)
    client = await _party(bid, body.client_ledger_id, "sundry_debtors", "client")
    if client["id"] != e["client_ledger_id"] and await db.vouchers.count_documents({"business_id": bid, "project_id": e["project_id"], "voucher_type": {"$in": ["sales", "receipt"]}, "status": "active"}):
        raise HTTPException(400, "The client cannot be changed after an invoice or advance is entered for this event")
    upd = {**body.model_dump(), "client_name": client["name"]}
    await db.evt_events.update_one({"id": eid}, {"$set": upd})
    await db.erp_projects.update_one({"id": e["project_id"]}, {"$set": {"name": body.name, "client_name": client["name"], "start_date": body.event_date, "end_date": body.end_date,
                                                                      "contract_value": body.quoted_amount, "location": body.venue,
                                                                      "status": {"Completed": "Completed", "Cancelled": "Cancelled"}.get(body.status, "Running")}})
    await audit("event", eid, "update", user, before=clean(e), after=upd)
    return {**clean(e), **upd}


async def _pnl(bid: str, e: dict) -> dict:
    vs = await db.vouchers.find({"business_id": bid, "project_id": e["project_id"], "status": "active"}, NO_ID).to_list(5000)
    income = sum((v.get("totals") or {}).get("taxable", 0) * (-1 if v["voucher_type"] == "credit_note" else 1) for v in vs if v["voucher_type"] in ("sales", "credit_note"))
    billed_cost = sum((v.get("totals") or {}).get("taxable", 0) * (-1 if v["voucher_type"] == "debit_note" else 1) for v in vs if v["voucher_type"] in ("purchase", "debit_note"))
    received = sum(en.get("credit", 0) for v in vs if v["voucher_type"] == "receipt" for en in v["entries"] if en["ledger_id"] == e["client_ledger_id"])
    invoiced_total = sum((v.get("totals") or {}).get("total", 0) for v in vs if v["voucher_type"] == "sales")
    bookings = await db.evt_bookings.find({"business_id": bid, "event_id": e["id"], "status": {"$ne": "cancelled"}}, NO_ID).to_list(2000)
    if e.get("status") == "Cancelled":
        bookings = [b for b in bookings if b["status"] == "billed"]
    budget = {b["category"]: b["amount"] for b in e.get("budget", [])}
    cats = list(dict.fromkeys(list(budget) + [b["category"] for b in bookings]))
    rows = []
    for c in cats:
        bk = [b for b in bookings if b["category"] == c]
        booked, billed = sum(b["amount"] for b in bk), sum(b["amount"] for b in bk if b["status"] == "billed")
        rows.append({"category": c, "budget": r2(budget.get(c, 0)), "booked": r2(booked), "billed": r2(billed), "variance": r2(budget.get(c, 0) - booked),
                     "over": booked > budget.get(c, 0) + 0.005})
    committed = 0 if e.get("status") == "Cancelled" else sum(b["amount"] for b in bookings if b["status"] == "booked")
    cost = billed_cost + committed
    return {"income": r2(income), "billed_cost": r2(billed_cost), "committed_cost": r2(committed), "cost": r2(cost), "profit": r2(income - cost),
            "margin": round((income - cost) / income * 100, 1) if income else 0, "budget_total": r2(sum(budget.values())),
            "invoiced_total": r2(invoiced_total), "received": r2(received), "client_due": r2(invoiced_total - received), "budget_rows": rows}


@router.get("")
async def list_events(status: Optional[str] = None, user=Depends(ANY)):
    bid = user["business_id"]
    q = {"business_id": bid, **({"status": status} if status else {})}
    out = []
    for e in await db.evt_events.find(q, NO_ID).sort("event_date", -1).to_list(2000):
        p = await _pnl(bid, e)
        out.append({**clean(e), "pnl": {k: v for k, v in p.items() if k != "budget_rows"}})
    return out


@router.get("/{eid}")
async def get_event(eid: str, user=Depends(ANY)):
    bid = user["business_id"]
    e = await _event(bid, eid)
    bookings = await db.evt_bookings.find({"business_id": bid, "event_id": eid}, NO_ID).sort("created_at", 1).to_list(2000)
    vs = await db.vouchers.find({"business_id": bid, "project_id": e["project_id"], "status": "active"},
                                {"_id": 0, "id": 1, "voucher_no": 1, "voucher_type": 1, "date": 1, "totals": 1, "narration": 1, "reference_no": 1, "entries": 1}).sort("date", 1).to_list(2000)
    docs = [{"id": v["id"], "voucher_no": v["voucher_no"], "voucher_type": v["voucher_type"], "date": v["date"], "reference_no": v.get("reference_no", ""), "narration": v.get("narration", ""),
             "amount": r2((v.get("totals") or {}).get("total") or sum(en.get("debit", 0) for en in v["entries"]))} for v in vs]
    return {**clean(e), "bookings": clean(bookings), "documents": docs, "pnl": await _pnl(bid, e)}


class BookingIn(BaseModel):
    vendor_ledger_id: str
    category: str = Field(min_length=1, max_length=40)
    description: str = Field(min_length=1, max_length=200)
    amount: float = Field(gt=0)
    gst_rate: float = Field(18, ge=0, le=28)
    gst_type: Literal["intra", "inter", "none"] = "intra"
    booking_date: str = Field(pattern=DATE)


@router.post("/{eid}/bookings")
async def add_booking(eid: str, body: BookingIn, user=Depends(WRITE)):
    bid = user["business_id"]
    e = await _event(bid, eid)
    if e["status"] == "Cancelled":
        raise HTTPException(400, "This event is cancelled")
    ven = await _party(bid, body.vendor_ledger_id, "sundry_creditors", "vendor")
    doc = {**body.model_dump(), "id": new_id(), "business_id": bid, "event_id": eid, "vendor_name": ven["name"], "status": "booked", "voucher_ids": [],
           "created_by": user["name"], "created_at": now_iso()}
    await db.evt_bookings.insert_one({**doc})
    await audit("event_booking", doc["id"], "create", user, note=f"{e['code']} {ven['name']} {body.category} {body.amount}")
    return clean(doc)


async def _booking(bid, bkid):
    b = await db.evt_bookings.find_one({"id": bkid, "business_id": bid}, NO_ID)
    if not b:
        raise HTTPException(404, "Booking not found")
    return b


class BillIn(BaseModel):
    bill_no: str = Field(min_length=1, max_length=40)
    date: str = Field(pattern=DATE)
    amount: Optional[float] = Field(None, gt=0)
    advance_paid: float = Field(0, ge=0)
    money_ledger_id: str = ""


@router.post("/bookings/{bkid}/bill")
async def bill_booking(bkid: str, body: BillIn, user=Depends(WRITE)):
    """Vendor's bill against a booking: purchase voucher tagged to the event, optional payment."""
    bid = user["business_id"]
    b = await _booking(bid, bkid)
    if b["status"] != "booked":
        raise HTTPException(400, f"This booking is already {b['status']}")
    e = await _event(bid, b["event_id"])
    if e["status"] == "Cancelled":
        raise HTTPException(400, "This event is cancelled. Bookings of a cancelled event cannot be billed.")
    if await db.vouchers.find_one({"business_id": bid, "voucher_type": "purchase", "party_ledger_id": b["vendor_ledger_id"], "reference_no": body.bill_no.strip(), "status": "active"}):
        raise HTTPException(400, f"Bill {body.bill_no} of {b['vendor_name']} is already entered")
    if body.advance_paid:
        await _cash_bank(bid, body.money_ledger_id)
    amount = body.amount or b["amount"]
    gr = b["gst_rate"] if b["gst_type"] != "none" else 0
    if body.advance_paid > r2(amount * (1 + gr / 100)) + 0.005:
        raise HTTPException(400, "Payment cannot be more than the bill total")
    exp = await sys_ledger(bid, "event_costs", "Event Direct Costs", "purchase")
    v1 = await create_voucher(VoucherIn(voucher_type="purchase", date=body.date, reference_no=body.bill_no.strip(), party_ledger_id=b["vendor_ledger_id"], account_ledger_id=exp,
                                        gst_type=b["gst_type"], project_id=e["project_id"], invoice_format="service", narration=f"{e['code']} {e['name']} · {b['category']}",
                                        items=[Item(description=b["description"], hsn="9983", qty=1, rate=amount, gst_rate=gr)]), user)
    ids = [v1["id"]]
    if body.advance_paid:
        v2 = await create_voucher(VoucherIn(voucher_type="payment", date=body.date, reference_no=body.bill_no.strip(), project_id=e["project_id"], narration=f"Paid {b['vendor_name']} for {e['code']}",
                                            entries=[Entry(ledger_id=b["vendor_ledger_id"], debit=body.advance_paid), Entry(ledger_id=body.money_ledger_id, credit=body.advance_paid)]), user)
        ids.append(v2["id"])
    upd = {"status": "billed", "amount": r2(amount), "bill_no": body.bill_no.strip(), "bill_date": body.date, "bill_total": r2(v1["totals"]["total"]), "paid": r2(body.advance_paid),
           "voucher_ids": ids}
    await db.evt_bookings.update_one({"id": bkid}, {"$set": upd})
    await audit("event_booking", bkid, "bill", user, note=f"{v1['voucher_no']} {amount}")
    return {**clean(b), **upd}


@router.post("/bookings/{bkid}/cancel")
async def cancel_booking(bkid: str, user=Depends(WRITE)):
    bid = user["business_id"]
    b = await _booking(bid, bkid)
    if b["status"] != "booked":
        raise HTTPException(400, "Only a booking without a vendor bill can be cancelled. Use a debit note for a billed booking.")
    await db.evt_bookings.update_one({"id": bkid}, {"$set": {"status": "cancelled", "cancelled_at": now_iso()}})
    await audit("event_booking", bkid, "cancel", user)
    return {"ok": True}


class InvLine(BaseModel):
    description: str = Field(min_length=1, max_length=200)
    amount: float = Field(gt=0)
    gst_rate: float = Field(18, ge=0, le=28)


class InvoiceIn(BaseModel):
    date: str = Field(pattern=DATE)
    gst_type: Literal["intra", "inter", "none"] = "intra"
    lines: List[InvLine] = Field(min_length=1)


@router.post("/{eid}/invoice")
async def invoice_client(eid: str, body: InvoiceIn, user=Depends(WRITE)):
    bid = user["business_id"]
    e = await _event(bid, eid)
    if e["status"] == "Cancelled":
        raise HTTPException(400, "This event is cancelled")
    inc = await sys_ledger(bid, "event_income", "Event Management Income", "sales")
    v = await create_voucher(VoucherIn(voucher_type="sales", date=body.date, party_ledger_id=e["client_ledger_id"], account_ledger_id=inc, gst_type=body.gst_type,
                                       project_id=e["project_id"], invoice_format="service", narration=f"{e['code']} {e['name']}",
                                       items=[Item(description=l.description, hsn="998596", qty=1, rate=l.amount, gst_rate=l.gst_rate if body.gst_type != "none" else 0) for l in body.lines]), user)
    await audit("event", eid, "invoice", user, note=v["voucher_no"])
    return {"voucher_id": v["id"], "voucher_no": v["voucher_no"], "total": v["totals"]["total"]}


class ReceiptIn(BaseModel):
    date: str = Field(pattern=DATE)
    amount: float = Field(gt=0)
    money_ledger_id: str
    reference: str = Field("", max_length=60)


@router.post("/{eid}/receipt")
async def client_receipt(eid: str, body: ReceiptIn, user=Depends(WRITE)):
    """Advance or payment from the client, tagged to the event."""
    bid = user["business_id"]
    e = await _event(bid, eid)
    await _cash_bank(bid, body.money_ledger_id)
    v = await create_voucher(VoucherIn(voucher_type="receipt", date=body.date, reference_no=body.reference, project_id=e["project_id"], narration=f"Received from {e['client_name']} for {e['code']}",
                                       entries=[Entry(ledger_id=body.money_ledger_id, debit=body.amount), Entry(ledger_id=e["client_ledger_id"], credit=body.amount)]), user)
    return {"voucher_id": v["id"], "voucher_no": v["voucher_no"]}
