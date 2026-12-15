"""Round 37 Phase 4 part 1: Practice management for CA firms - task allotment, staff timesheets, client billing, fee reminders, DSC expiry alerts."""
from datetime import date, timedelta
from typing import List, Literal, Optional
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from accounting import Item, VoucherIn
from auth import ANY
from db import db, NO_ID, new_id, now_iso, audit, clean
from modules import module_gate
from routes_ledgers import ledger_balances, opening_signed
from routes_vouchers import create_voucher

router = APIRouter(prefix="/api/practice", dependencies=[Depends(module_gate)])
r2 = lambda x: round(float(x or 0) + 1e-9, 2)
DATE = r"^\d{4}-\d{2}-\d{2}$"
KINDS = ["GST return", "Income tax return", "TDS return", "Tax audit", "Company audit", "ROC filing", "Accounts / bookkeeping", "Advisory", "Other"]
Status = Literal["todo", "in_progress", "review", "done"]


def firm_of(user) -> str:
    return user.get("home_business_id") or user["business_id"]


def role_of(user) -> str:
    return user.get("home_role") or user["role"]


def FIRM_WRITE(user=Depends(ANY)):
    if role_of(user) not in ("admin", "accountant"):
        raise HTTPException(403, "Only the firm's Admin or Accountant can change practice records")
    return user


async def _clients(firm: str) -> dict:
    uids = [u["id"] for u in await db.users.find({"business_id": firm}, {"_id": 0, "id": 1}).to_list(500)]
    bids = set(await db.memberships.distinct("business_id", {"user_id": {"$in": uids}})) - {firm}
    names = {s["business_id"]: s.get("company_name") for s in await db.settings.find({"business_id": {"$in": list(bids)}}, {"_id": 0, "business_id": 1, "company_name": 1}).to_list(None)}
    return {b["id"]: names.get(b["id"]) or b.get("name", "") for b in await db.businesses.find({"id": {"$in": list(bids)}}, {"_id": 0, "id": 1, "name": 1}).to_list(None)}


async def _staff(firm: str) -> dict:
    return {u["id"]: u["name"] for u in await db.users.find({"business_id": firm, "active": {"$ne": False}, "role": {"$ne": "employee"}}, {"_id": 0, "id": 1, "name": 1}).to_list(500)}


@router.get("/meta")
async def meta(user=Depends(ANY)):
    f = firm_of(user)
    c, s = await _clients(f), await _staff(f)
    return {"kinds": KINDS, "clients": [{"id": k, "name": v} for k, v in sorted(c.items(), key=lambda x: x[1].lower())],
            "staff": [{"id": k, "name": v} for k, v in s.items()], "me": user["id"], "can_write": role_of(user) in ("admin", "accountant"), "is_admin": role_of(user) == "admin"}


async def _check(firm, client_id="", staff_id=""):
    if client_id and client_id not in await _clients(firm):
        raise HTTPException(400, "Choose one of your CA clients")
    if staff_id and staff_id not in await _staff(firm):
        raise HTTPException(400, "Choose a staff member of your firm")


# ---------- tasks ----------
class TaskIn(BaseModel):
    client_id: str
    title: str = Field(min_length=1, max_length=150)
    kind: str = Field("Other", max_length=40)
    period: str = Field("", max_length=30)
    assigned_to: str
    due_date: str = Field(pattern=DATE)
    priority: Literal["low", "normal", "high"] = "normal"
    status: Status = "todo"
    fee: float = Field(0, ge=0)
    notes: str = Field("", max_length=500)


@router.get("/tasks")
async def list_tasks(assigned_to: str = "", status: str = "", client_id: str = "", user=Depends(ANY)):
    f = firm_of(user)
    q = {"firm_id": f, **({"assigned_to": assigned_to} if assigned_to else {}), **({"status": status} if status else {}), **({"client_id": client_id} if client_id else {})}
    today = date.today().isoformat()
    c, s = await _clients(f), await _staff(f)
    hours = {r["_id"]: r["h"] for r in await db.prac_time.aggregate([{"$match": {"firm_id": f}}, {"$group": {"_id": "$task_id", "h": {"$sum": "$hours"}}}]).to_list(None)}
    rows = await db.prac_tasks.find(q, NO_ID).sort([("due_date", 1)]).to_list(3000)
    return [{**clean(t), "client_name": c.get(t["client_id"], "(removed client)"), "staff_name": s.get(t["assigned_to"], ""), "hours": r2(hours.get(t["id"], 0)),
             "overdue": t["status"] != "done" and t["due_date"] < today} for t in rows]


@router.post("/tasks")
async def add_task(body: TaskIn, user=Depends(FIRM_WRITE)):
    f = firm_of(user)
    await _check(f, body.client_id, body.assigned_to)
    doc = {**body.model_dump(), "id": new_id(), "firm_id": f, "business_id": f, "billed": False, "created_by": user["name"], "created_at": now_iso()}
    await db.prac_tasks.insert_one({**doc})
    await audit("practice_task", doc["id"], "create", {**user, "business_id": f}, note=f"{body.title} -> {body.assigned_to}")
    return clean(doc)


async def _task(f, tid):
    t = await db.prac_tasks.find_one({"id": tid, "firm_id": f}, NO_ID)
    if not t:
        raise HTTPException(404, "Task not found")
    return t


@router.put("/tasks/{tid}")
async def edit_task(tid: str, body: TaskIn, user=Depends(ANY)):
    f = firm_of(user)
    t = await _task(f, tid)
    if role_of(user) not in ("admin", "accountant"):
        # staff may only move their own task's status
        if t["assigned_to"] != user["id"] or {**t, "status": body.status} != {**t, **body.model_dump()}:
            raise HTTPException(403, "You can only change the status of tasks given to you")
    if t.get("billed") and (body.client_id != t["client_id"] or body.fee != t["fee"]):
        raise HTTPException(400, f"This task is billed in {t.get('bill_voucher_no', 'a fee bill')}. Its client and fee cannot be changed.")
    await _check(f, body.client_id, body.assigned_to)
    upd = {**body.model_dump(), "updated_at": now_iso(), **({"done_at": now_iso()} if body.status == "done" and t["status"] != "done" else {})}
    await db.prac_tasks.update_one({"id": tid}, {"$set": upd})
    return {**clean(t), **upd}


# ---------- timesheets ----------
class TimeIn(BaseModel):
    date: str = Field(pattern=DATE)
    task_id: str = ""
    client_id: str = ""
    hours: float = Field(gt=0)
    note: str = Field("", max_length=200)
    staff_id: str = ""


@router.post("/time")
async def log_time(body: TimeIn, user=Depends(ANY)):
    f = firm_of(user)
    staff = body.staff_id or user["id"]
    if staff != user["id"] and role_of(user) != "admin":
        raise HTTPException(403, "Only the Admin can enter time for another staff member")
    if body.hours > 24:
        raise HTTPException(400, "Hours must be between 0 and 24 for one entry")
    client = body.client_id
    task = await _task(f, body.task_id) if body.task_id else None
    if role_of(user) == "viewer" and (not task or task["assigned_to"] != user["id"]):
        raise HTTPException(403, "Viewers can enter time only on tasks given to them")
    if task:
        client = task["client_id"]
    if not client:
        raise HTTPException(400, "Choose the task or the client")
    if body.date > date.today().isoformat():
        raise HTTPException(400, "Time cannot be entered for a future date")
    await _check(f, client, staff)
    day = sum(x["hours"] for x in await db.prac_time.find({"firm_id": f, "staff_id": staff, "date": body.date}, {"_id": 0, "hours": 1}).to_list(100))
    if day + body.hours > 24:
        raise HTTPException(400, f"That makes more than 24 hours on {body.date} ({day:g} already entered)")
    doc = {**body.model_dump(), "client_id": client, "staff_id": staff, "id": new_id(), "firm_id": f, "business_id": f, "created_at": now_iso()}
    await db.prac_time.insert_one({**doc})
    return clean(doc)


@router.get("/time")
async def list_time(from_date: str, to_date: str, staff_id: str = "", user=Depends(ANY)):
    f = firm_of(user)
    q = {"firm_id": f, "date": {"$gte": from_date, "$lte": to_date}, **({"staff_id": staff_id} if staff_id else {})}
    c, s = await _clients(f), await _staff(f)
    tl = await db.prac_tasks.find({"firm_id": f}, {"_id": 0, "id": 1, "title": 1, "billed": 1}).to_list(5000)
    tasks, billed = {t["id"]: t["title"] for t in tl}, {t["id"] for t in tl if t.get("billed")}
    rows = [{**clean(x), "client_name": c.get(x["client_id"], ""), "staff_name": s.get(x["staff_id"], ""), "task_title": tasks.get(x.get("task_id")) or x.get("task_title", ""), "billed": x.get("task_id") in billed}
            for x in await db.prac_time.find(q, NO_ID).sort("date", -1).to_list(5000)]
    by = lambda k, names: sorted(({"name": names.get(i, ""), "hours": r2(sum(r["hours"] for r in rows if r[k] == i))} for i in {r[k] for r in rows}), key=lambda x: -x["hours"])
    return {"rows": rows, "total": r2(sum(r["hours"] for r in rows)), "by_staff": by("staff_id", s), "by_client": by("client_id", c)}


# ---------- client billing & fee reminders ----------
async def _client_ledger(f, client_id, name):
    led = await db.ledgers.find_one({"business_id": f, "practice_client_id": client_id}, NO_ID)
    if led:
        return led["id"]
    nm = name if not await db.ledgers.find_one({"business_id": f, "name_lower": name.lower()}) else f"{name} (client)"
    doc = {"id": new_id(), "business_id": f, "name": nm, "name_lower": nm.lower(), "group": "sundry_debtors", "opening_balance": 0, "opening_type": "Dr", "active": True,
           "system_key": None, "practice_client_id": client_id, "gstin": "", "state": "", "phone": "", "email": "", "address": "", "created_at": now_iso()}
    await db.ledgers.insert_one(doc)
    return doc["id"]


@router.get("/unbilled")
async def unbilled(user=Depends(ANY)):
    f = firm_of(user)
    c = await _clients(f)
    out = {}
    for t in await db.prac_tasks.find({"firm_id": f, "status": "done", "billed": False, "fee": {"$gt": 0}}, NO_ID).to_list(3000):
        o = out.setdefault(t["client_id"], {"client_id": t["client_id"], "client_name": c.get(t["client_id"], ""), "tasks": [], "amount": 0})
        o["tasks"].append({"id": t["id"], "title": t["title"], "period": t.get("period", ""), "fee": t["fee"]})
        o["amount"] = r2(o["amount"] + t["fee"])
    return sorted(out.values(), key=lambda x: -x["amount"])


class BillLine(BaseModel):
    description: str = Field(min_length=1, max_length=200)
    amount: float = Field(gt=0)


class ClientBillIn(BaseModel):
    client_id: str
    date: str = Field(pattern=DATE)
    task_ids: List[str] = []
    lines: List[BillLine] = []
    gst_rate: float = Field(18, ge=0, le=28)
    gst_type: Literal["intra", "inter", "none"] = "intra"


@router.post("/bills")
async def bill_client(body: ClientBillIn, user=Depends(FIRM_WRITE)):
    """Professional fee invoice in the firm's own books, from finished tasks and/or extra lines."""
    f = firm_of(user)
    c = await _clients(f)
    if body.client_id not in c:
        raise HTTPException(400, "Choose one of your CA clients")
    tasks = await db.prac_tasks.find({"firm_id": f, "id": {"$in": body.task_ids}, "client_id": body.client_id}, NO_ID).to_list(500)
    if len(tasks) != len(set(body.task_ids)):
        raise HTTPException(400, "Some tasks are not for this client")
    if any(t["billed"] for t in tasks):
        raise HTTPException(400, "A task is already billed")
    if any(t["status"] != "done" or t["fee"] <= 0 for t in tasks):
        raise HTTPException(400, "Only finished tasks with a fee can be billed")
    lines = [(f"{t['title']}{' - ' + t['period'] if t.get('period') else ''}", t["fee"]) for t in tasks if t["fee"] > 0] + [(l.description, l.amount) for l in body.lines]
    if not lines:
        raise HTTPException(400, "Add at least one fee line or a finished task with a fee")
    fu = {**user, "business_id": f, "role": role_of(user)}
    party = await _client_ledger(f, body.client_id, c[body.client_id])
    from industry import sys_ledger
    inc = await sys_ledger(f, "professional_fees", "Professional Fees", "sales")
    gr = body.gst_rate if body.gst_type != "none" else 0
    lock, claimed = new_id(), []
    for t in tasks:  # claim each task atomically so two clicks cannot bill it twice
        if not await db.prac_tasks.find_one_and_update({"id": t["id"], "billed": False, "billing_lock": None}, {"$set": {"billing_lock": lock}}):
            await db.prac_tasks.update_many({"id": {"$in": claimed}}, {"$set": {"billing_lock": None}})
            raise HTTPException(400, "A task is already billed or being billed")
        claimed.append(t["id"])
    try:
        v = await create_voucher(VoucherIn(voucher_type="sales", date=body.date, party_ledger_id=party, account_ledger_id=inc, gst_type=body.gst_type, invoice_format="service",
                                           narration=f"Professional fees · {c[body.client_id]}", items=[Item(description=d[:200], hsn="998221", qty=1, rate=a, gst_rate=gr) for d, a in lines]), fu)
    except Exception:
        await db.prac_tasks.update_many({"id": {"$in": claimed}}, {"$set": {"billing_lock": None}})
        raise
    if tasks:
        await db.prac_tasks.update_many({"id": {"$in": claimed}}, {"$set": {"billed": True, "bill_voucher_no": v["voucher_no"], "billing_lock": None}})
    await audit("practice_bill", v["id"], "create", fu, note=f"{c[body.client_id]} {v['voucher_no']}")
    return {"voucher_id": v["id"], "voucher_no": v["voucher_no"], "total": v["totals"]["total"]}


@router.get("/fees")
async def fees_due(user=Depends(ANY)):
    """Fee outstanding per client from the firm's books (client ledgers), with the oldest unpaid bill age."""
    f = firm_of(user)
    leds = await db.ledgers.find({"business_id": f, "practice_client_id": {"$exists": True}}, NO_ID).to_list(2000)
    bal = await ledger_balances(f)
    today = date.today()
    out = []
    for l in leds:
        due = r2(opening_signed(l) + bal.get(l["id"], 0))
        if due <= 0.5:
            continue
        last = await db.prac_reminders.find_one({"firm_id": f, "client_id": l["practice_client_id"]}, NO_ID, sort=[("at", -1)])
        bills = await db.vouchers.find({"business_id": f, "voucher_type": "sales", "party_ledger_id": l["id"], "status": "active"}, {"_id": 0, "date": 1}).sort("date", 1).to_list(500)
        out.append({"client_id": l["practice_client_id"], "client_name": l["name"], "ledger_id": l["id"], "due": due, "phone": l.get("phone", ""),
                    "oldest_days": (today - date.fromisoformat(bills[0]["date"])).days if bills else 0, "last_reminder": (last or {}).get("at", "")})
    return sorted(out, key=lambda x: -x["due"])


@router.post("/fees/{client_id}/remind")
async def remind(client_id: str, user=Depends(FIRM_WRITE)):
    f = firm_of(user)
    row = next((x for x in await fees_due(user) if x["client_id"] == client_id), None)
    if not row:
        raise HTTPException(400, "No fee is due from this client")
    firm = await db.settings.find_one({"business_id": f}, {"_id": 0, "company_name": 1}) or {}
    msg = (f"Dear {row['client_name']}, a professional fee of Rs {row['due']:,.2f} is due to {firm.get('company_name') or 'us'}. "
           f"Kindly arrange the payment at the earliest. Thank you.")
    phone = "".join(ch for ch in (row.get("phone") or "") if ch.isdigit())[-10:]
    await db.prac_reminders.insert_one({"id": new_id(), "firm_id": f, "business_id": f, "client_id": client_id, "amount": row["due"], "by": user["name"], "at": now_iso()})
    return {"message": msg, "whatsapp_url": f"https://wa.me/{'91' + phone if phone else ''}?text={quote(msg)}"}


# ---------- DSC register ----------
class DscIn(BaseModel):
    client_id: str
    holder_name: str = Field(min_length=1, max_length=100)
    pan: str = Field("", max_length=10)
    dsc_class: Literal["Class 3", "DGFT", "Other"] = "Class 3"
    issued_by: str = Field("", max_length=60)
    valid_from: str = Field("", pattern=r"^(\d{4}-\d{2}-\d{2})?$")
    valid_to: str = Field(pattern=DATE)
    kept_at: str = Field("", max_length=60)


def _dsc_status(valid_to: str) -> tuple:
    days = (date.fromisoformat(valid_to) - date.today()).days
    return days, "expired" if days < 0 else "expiring" if days <= 30 else "ok"


@router.get("/dsc")
async def list_dsc(user=Depends(ANY)):
    f = firm_of(user)
    c = await _clients(f)
    rows = []
    for d in await db.prac_dsc.find({"firm_id": f}, NO_ID).sort("valid_to", 1).to_list(3000):
        days, st = _dsc_status(d["valid_to"])
        rows.append({**clean(d), "client_name": c.get(d["client_id"], ""), "days_left": days, "status": st})
    return rows


@router.post("/dsc")
async def add_dsc(body: DscIn, user=Depends(FIRM_WRITE)):
    f = firm_of(user)
    await _check(f, body.client_id)
    if body.valid_from and body.valid_from > body.valid_to:
        raise HTTPException(400, "Valid from cannot be after valid to")
    doc = {**body.model_dump(), "pan": body.pan.upper(), "id": new_id(), "firm_id": f, "business_id": f, "created_at": now_iso()}
    await db.prac_dsc.insert_one({**doc})
    return clean(doc)


@router.put("/dsc/{did}")
async def edit_dsc(did: str, body: DscIn, user=Depends(FIRM_WRITE)):
    f = firm_of(user)
    if not await db.prac_dsc.find_one({"id": did, "firm_id": f}):
        raise HTTPException(404, "DSC not found")
    await _check(f, body.client_id)
    if body.valid_from and body.valid_from > body.valid_to:
        raise HTTPException(400, "Valid from cannot be after valid to")
    await db.prac_dsc.update_one({"id": did}, {"$set": {**body.model_dump(), "pan": body.pan.upper()}})
    return {"id": did, **body.model_dump()}


@router.get("/summary")
async def summary(user=Depends(ANY)):
    f = firm_of(user)
    today = date.today().isoformat()
    soon = (date.today() + timedelta(days=7)).isoformat()
    open_q = {"firm_id": f, "status": {"$ne": "done"}}
    dsc = await list_dsc(user)
    return {"open_tasks": await db.prac_tasks.count_documents(open_q), "overdue": await db.prac_tasks.count_documents({**open_q, "due_date": {"$lt": today}}),
            "due_this_week": await db.prac_tasks.count_documents({**open_q, "due_date": {"$gte": today, "$lte": soon}}),
            "my_open": await db.prac_tasks.count_documents({**open_q, "assigned_to": user["id"]}),
            "dsc_expiring": sum(d["status"] == "expiring" for d in dsc), "dsc_expired": sum(d["status"] == "expired" for d in dsc),
            "fees_due": r2(sum(x["due"] for x in await fees_due(user)))}


def _admin(user):
    if role_of(user) != "admin":
        raise HTTPException(403, "Only the firm's Admin can delete practice records")


async def _delete(coll, what, oid, user, guard=None):
    _admin(user)
    f = firm_of(user)
    d = await db[coll].find_one({"id": oid, "firm_id": f}, NO_ID)
    if not d:
        raise HTTPException(404, f"{what} not found")
    if guard:
        guard(d)
    await db[coll].delete_one({"id": oid, "firm_id": f})
    await audit(f"practice_{what.lower().replace(' ', '_')}", oid, "delete", {**user, "business_id": f}, before=clean(d))
    return {"ok": True}


def _not_billed(t):
    if t.get("billed"):
        raise HTTPException(400, f"This task is billed in {t.get('bill_voucher_no', 'a fee bill')} and cannot be deleted")


@router.delete("/tasks/{tid}")
async def delete_task(tid: str, user=Depends(ANY)):
    t = await db.prac_tasks.find_one({"id": tid, "firm_id": firm_of(user)}, NO_ID) or {}
    res = await _delete("prac_tasks", "Task", tid, user, _not_billed)
    await db.prac_time.update_many({"firm_id": firm_of(user), "task_id": tid}, {"$set": {"task_title": f"{t.get('title', '')} (deleted task)"}})
    return res


@router.delete("/time/{eid}")
async def delete_time(eid: str, user=Depends(ANY)):
    x = await db.prac_time.find_one({"id": eid, "firm_id": firm_of(user)}, NO_ID)
    if x and x.get("task_id") and (await db.prac_tasks.find_one({"id": x["task_id"], "billed": True})):
        raise HTTPException(400, "This time is on a billed task and cannot be deleted")
    return await _delete("prac_time", "Time entry", eid, user)


@router.delete("/dsc/{did}")
async def delete_dsc(did: str, user=Depends(ANY)):
    return await _delete("prac_dsc", "DSC", did, user)
