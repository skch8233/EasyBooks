from datetime import date as _date
from typing import List, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

from accounting import Entry, Item, VoucherIn
from auth import ANY, WRITE, require_roles

SITE = require_roles("admin", "accountant", "project_manager", "data_entry", write=True)
from db import db, NO_ID, new_id, now_iso, audit, clean
from industry import sys_ledger, _cash_bank
from routes_vouchers import create_voucher, cancel_voucher, CancelIn

router = APIRouter(prefix="/api/con")
r2 = lambda x: round(float(x) + 1e-9, 2)
q3 = lambda x: round(float(x) + 1e-12, 3)


async def _project(bid: str, pid: str) -> dict:
    p = await db.erp_projects.find_one({"id": pid, "business_id": bid}, NO_ID)
    if not p:
        raise HTTPException(404, "Project not found")
    return p


async def _client_ledger(bid: str, p: dict) -> str:
    c = await db.erp_parties.find_one({"id": p["client_id"], "business_id": bid}, NO_ID)
    if not c or not c.get("ledger_id"):
        raise HTTPException(400, "This project's client has no ledger. Open the client once in Client List and save it.")
    return c["ledger_id"]


async def _seq(bid: str, kind: str) -> int:
    c = await db.counters.find_one_and_update({"_id": f"con:{bid}:{kind}"}, {"$inc": {"seq": 1}}, upsert=True, return_document=ReturnDocument.AFTER)
    return c["seq"]


# ---------- BOQ ----------
class BoqIn(BaseModel):
    project_id: str
    code: str = Field("", max_length=30)
    description: str = Field(min_length=1, max_length=300)
    unit: str = Field("", max_length=20)
    qty: float = Field(gt=0)
    rate: float = Field(ge=0)
    gst_rate: float = Field(18, ge=0, le=28)
    hsn: str = Field("9954", max_length=12)


async def _qty_maps(bid: str, pid: str):
    meas, billed = {}, {}
    for m in await db.con_measurements.find({"business_id": bid, "project_id": pid}, NO_ID).to_list(20000):
        meas[m["boq_id"]] = meas.get(m["boq_id"], 0) + m["qty"]
        if m.get("ra_status") == "certified":
            billed[m["boq_id"]] = billed.get(m["boq_id"], 0) + m["qty"]
    return meas, billed


@router.get("/boq")
async def list_boq(project_id: str, user=Depends(ANY)):
    bid = user["business_id"]
    meas, billed = await _qty_maps(bid, project_id)
    rows = []
    for b in await db.con_boq.find({"business_id": bid, "project_id": project_id}, NO_ID).sort("sort", 1).to_list(5000):
        m, bl = q3(meas.get(b["id"], 0)), q3(billed.get(b["id"], 0))
        rows.append({**clean(b), "amount": r2(b["qty"] * b["rate"]), "measured_qty": m, "billed_qty": bl, "balance_qty": q3(b["qty"] - m),
                     "billed_amount": r2(bl * b["rate"]), "progress": round(min(100, m / b["qty"] * 100), 1) if b["qty"] else 0, "excess": m > b["qty"] + 1e-9})
    return {"items": rows, "totals": {"boq_value": r2(sum(r["amount"] for r in rows)), "billed_value": r2(sum(r["billed_amount"] for r in rows)),
                                      "measured_value": r2(sum(r["measured_qty"] * r["rate"] for r in rows))}}


@router.post("/boq")
async def add_boq(body: BoqIn, user=Depends(WRITE)):
    bid = user["business_id"]
    await _project(bid, body.project_id)
    n = await db.con_boq.count_documents({"business_id": bid, "project_id": body.project_id})
    doc = {**body.model_dump(), "code": body.code.strip() or str(n + 1), "id": new_id(), "business_id": bid, "sort": n + 1, "created_at": now_iso()}
    await db.con_boq.insert_one({**doc})
    await audit("con_boq", doc["id"], "create", user, note=f"{doc['code']} {doc['description'][:60]}")
    return clean(doc)


@router.put("/boq/{iid}")
async def edit_boq(iid: str, body: BoqIn, user=Depends(WRITE)):
    bid = user["business_id"]
    b = await db.con_boq.find_one({"id": iid, "business_id": bid}, NO_ID)
    if not b:
        raise HTTPException(404, "BOQ item not found")
    billed = sum(m["qty"] for m in await db.con_measurements.find({"boq_id": iid, "ra_status": "certified"}, NO_ID).to_list(20000))
    if billed and (b["rate"] != body.rate or b["gst_rate"] != body.gst_rate or b.get("hsn", "") != body.hsn):
        raise HTTPException(400, "Rate, GST and HSN can't change after an RA bill is certified for this item. Add a new BOQ item (extra item) instead.")
    if body.qty + 1e-9 < billed:
        raise HTTPException(400, f"BOQ quantity can't be less than the {q3(billed)} {b['unit']} already billed")
    upd = {k: v for k, v in body.model_dump().items() if k != "project_id"}
    upd["code"] = upd["code"].strip() or b["code"]
    await db.con_boq.update_one({"id": iid}, {"$set": upd})
    await audit("con_boq", iid, "update", user, before=clean(b), after=upd)
    return {**clean(b), **upd}


@router.delete("/boq/{iid}")
async def del_boq(iid: str, user=Depends(WRITE)):
    bid = user["business_id"]
    if not await db.con_boq.find_one({"id": iid, "business_id": bid}):
        raise HTTPException(404, "BOQ item not found")
    if await db.con_measurements.find_one({"business_id": bid, "boq_id": iid}):
        raise HTTPException(400, "This item has measurements. Delete them first.")
    await db.con_boq.delete_one({"id": iid, "business_id": bid})
    await audit("con_boq", iid, "delete", user)
    return {"ok": True}


# ---------- measurement book ----------
class MeasureIn(BaseModel):
    boq_id: str
    date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    location: str = Field("", max_length=200)
    nos: Optional[float] = Field(None, gt=0)
    length: Optional[float] = Field(None, gt=0)
    breadth: Optional[float] = Field(None, gt=0)
    depth: Optional[float] = Field(None, gt=0)
    qty: Optional[float] = Field(None, gt=0)


@router.get("/measurements")
async def list_meas(project_id: str, user=Depends(ANY)):
    boq = {b["id"]: b for b in await db.con_boq.find({"business_id": user["business_id"], "project_id": project_id}, NO_ID).to_list(5000)}
    rows = await db.con_measurements.find({"business_id": user["business_id"], "project_id": project_id}, NO_ID).sort([("date", -1), ("created_at", -1)]).to_list(20000)
    return [{**clean(m), "boq_code": boq.get(m["boq_id"], {}).get("code", ""), "boq_description": boq.get(m["boq_id"], {}).get("description", ""),
             "unit": boq.get(m["boq_id"], {}).get("unit", "")} for m in rows]


@router.post("/measurements")
async def add_meas(body: MeasureIn, user=Depends(SITE)):
    bid = user["business_id"]
    b = await db.con_boq.find_one({"id": body.boq_id, "business_id": bid}, NO_ID)
    if not b:
        raise HTTPException(404, "BOQ item not found")
    dims = [body.nos, body.length, body.breadth, body.depth]
    if body.date > _date.today().isoformat():
        raise HTTPException(400, "Measurements can't be dated in the future")
    if body.qty is None and not any(dims):
        raise HTTPException(400, "Enter the measurements (Nos, L, B, D) or the quantity")
    qty = body.qty if body.qty is not None else 1.0
    if body.qty is None:
        for d in dims:
            qty *= d or 1
    doc = {**body.model_dump(), "qty": q3(qty), "id": new_id(), "business_id": bid, "project_id": b["project_id"], "ra_bill_id": None,
           "ra_status": None, "recorded_by": user["name"], "created_at": now_iso()}
    await db.con_measurements.insert_one({**doc})
    await audit("con_measurement", doc["id"], "create", user, note=f"{b['code']} qty {doc['qty']}")
    return clean(doc)


@router.delete("/measurements/{mid}")
async def del_meas(mid: str, user=Depends(SITE)):
    m = await db.con_measurements.find_one({"id": mid, "business_id": user["business_id"]}, NO_ID)
    if not m:
        raise HTTPException(404, "Measurement not found")
    if m.get("ra_bill_id"):
        raise HTTPException(400, "This measurement is in an RA bill. Delete the draft bill (or cancel the certified bill) first.")
    await db.con_measurements.delete_one({"id": mid})
    await audit("con_measurement", mid, "delete", user)
    return {"ok": True}


# ---------- RA (running account) bills ----------
class RaIn(BaseModel):
    project_id: str
    date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    upto_date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    gst_type: Literal["intra", "inter", "none"] = "intra"
    tds_pct: float = Field(2, ge=0, le=10)
    cess_pct: float = Field(1, ge=0, le=5)
    retention_pct: float = Field(0, ge=0, le=20)
    notes: str = Field("", max_length=500)


def _ra_totals(lines: list, gst_type: str, tds_pct: float, cess_pct: float, ret_pct: float) -> dict:
    gross = r2(sum(l["amount"] for l in lines))
    gst = 0.0 if gst_type == "none" else r2(sum(r2(l["amount"] * l["gst_rate"] / 100) for l in lines))
    tds, cess, ret = r2(gross * tds_pct / 100), r2(gross * cess_pct / 100), r2(gross * ret_pct / 100)
    return {"gross": gross, "gst": gst, "invoice_total": r2(gross + gst), "tds": tds, "cess": cess, "retention": ret,
            "deductions": r2(tds + cess + ret), "net_payable": r2(gross + gst - tds - cess - ret)}


@router.get("/ra-bills")
async def list_ra(project_id: Optional[str] = None, user=Depends(ANY)):
    q = {"business_id": user["business_id"], **({"project_id": project_id} if project_id else {})}
    return clean(await db.con_ra_bills.find(q, NO_ID).sort("created_at", -1).to_list(2000))


@router.get("/ra-bills/{rid}")
async def get_ra(rid: str, user=Depends(ANY)):
    r = await db.con_ra_bills.find_one({"id": rid, "business_id": user["business_id"]}, NO_ID)
    if not r:
        raise HTTPException(404, "RA bill not found")
    return clean(r)


@router.post("/ra-bills")
async def create_ra(body: RaIn, user=Depends(WRITE)):
    bid = user["business_id"]
    p = await _project(bid, body.project_id)
    if body.upto_date > body.date:
        raise HTTPException(400, "'Work measured up to' can't be after the bill date")
    if await db.con_ra_bills.find_one({"business_id": bid, "project_id": p["id"], "status": "draft"}):
        raise HTTPException(400, "This project already has a draft RA bill. Certify or delete it first.")
    meas = await db.con_measurements.find({"business_id": bid, "project_id": p["id"], "ra_bill_id": None, "date": {"$lte": body.upto_date}}, NO_ID).to_list(20000)
    if not meas:
        raise HTTPException(400, "No new measurements up to this date. Record work in the Measurement Book first.")
    boq = {b["id"]: b for b in await db.con_boq.find({"business_id": bid, "project_id": p["id"]}, NO_ID).to_list(5000)}
    _, billed = await _qty_maps(bid, p["id"])
    this = {}
    for m in meas:
        this[m["boq_id"]] = this.get(m["boq_id"], 0) + m["qty"]
    lines = []
    for b in sorted((boq[i] for i in this if i in boq), key=lambda x: x["sort"]):
        prev, now = q3(billed.get(b["id"], 0)), q3(this[b["id"]])
        lines.append({"boq_id": b["id"], "code": b["code"], "description": b["description"], "unit": b["unit"], "hsn": b.get("hsn", ""),
                      "boq_qty": b["qty"], "rate": b["rate"], "gst_rate": b["gst_rate"], "previous_qty": prev, "this_qty": now,
                      "cumulative_qty": q3(prev + now), "amount": r2(now * b["rate"]), "excess": prev + now > b["qty"] + 1e-9})
    n = await db.con_ra_bills.count_documents({"business_id": bid, "project_id": p["id"], "status": {"$ne": "deleted"}}) + 1
    prev_bills = await db.con_ra_bills.find({"business_id": bid, "project_id": p["id"], "status": "certified"}, NO_ID).to_list(500)
    doc = {**body.model_dump(), "id": new_id(), "business_id": bid, "ra_no": n, "number": None, "status": "draft",
           "project_code": p["code"], "project_name": p["name"], "client_name": p.get("client_name", ""), "lines": lines,
           "totals": _ra_totals(lines, body.gst_type, body.tds_pct, body.cess_pct, body.retention_pct),
           "previous_billed": r2(sum(b["totals"]["gross"] for b in prev_bills)), "contract_value": p.get("contract_value", 0),
           "voucher_ids": [], "created_by": user["name"], "created_at": now_iso()}
    try:
        await db.con_ra_bills.insert_one({**doc})
    except DuplicateKeyError:
        raise HTTPException(409, "An RA bill for this project was just created. Refresh to see it.")
    await db.con_measurements.update_many({"id": {"$in": [m["id"] for m in meas]}, "ra_bill_id": None}, {"$set": {"ra_bill_id": doc["id"], "ra_status": "draft"}})
    await audit("con_ra_bill", doc["id"], "create", user, note=f"RA {n} draft {doc['totals']['gross']}")
    return clean(doc)


@router.delete("/ra-bills/{rid}")
async def delete_ra(rid: str, user=Depends(WRITE)):
    r = await get_ra(rid, user)
    if r["status"] != "draft":
        raise HTTPException(400, "Only draft RA bills can be deleted. Cancel a certified bill instead.")
    await db.con_measurements.update_many({"ra_bill_id": rid}, {"$set": {"ra_bill_id": None, "ra_status": None}})
    await db.con_ra_bills.delete_one({"id": rid})
    await audit("con_ra_bill", rid, "delete", user)
    return {"ok": True}


@router.post("/ra-bills/{rid}/certify")
async def certify_ra(rid: str, user=Depends(WRITE)):
    bid = user["business_id"]
    r = await get_ra(rid, user)
    if r["status"] != "draft":
        raise HTTPException(400, "This RA bill is already certified or cancelled")
    if not await db.con_ra_bills.find_one_and_update({"id": rid, "status": "draft"}, {"$set": {"status": "certifying"}}):
        raise HTTPException(409, "This bill is being certified already")
    ids = []
    try:
        p = await _project(bid, r["project_id"])
        client = await _client_ledger(bid, p)
        number = f"RA/{p['code']}/{r['ra_no']:02d}"
        rev = await sys_ledger(bid, "contract_revenue", "Contract Revenue", "sales")
        v1 = await create_voucher(VoucherIn(voucher_type="sales", date=r["date"], reference_no=number, party_ledger_id=client, account_ledger_id=rev,
                                            gst_type=r["gst_type"], project_id=p["id"], invoice_format="service",
                                            narration=f"RA bill {r['ra_no']} · {p['code']} {p['name']}"[:250],
                                            items=[Item(description=f"{l['code']} {l['description']}"[:200], hsn=l["hsn"], unit=l["unit"], qty=l["this_qty"], rate=l["rate"],
                                                        gst_rate=l["gst_rate"] if r["gst_type"] != "none" else 0) for l in r["lines"] if l["this_qty"] > 0]), user)
        ids.append(v1["id"])
        t = r["totals"]
        dr = []
        if t["tds"]:
            dr.append(Entry(ledger_id=await sys_ledger(bid, "tds_receivable", "TDS Receivable (194C)", "current_assets"), debit=t["tds"]))
        if t["cess"]:
            dr.append(Entry(ledger_id=await sys_ledger(bid, "labour_cess", "Labour Welfare Cess", "indirect_expense"), debit=t["cess"]))
        if t["retention"]:
            dr.append(Entry(ledger_id=await sys_ledger(bid, "retention_receivable", "Retention Money Receivable", "current_assets"), debit=t["retention"]))
        if dr:
            v2 = await create_voucher(VoucherIn(voucher_type="journal", date=r["date"], reference_no=number, project_id=p["id"],
                                                narration=f"Deductions on {number}: TDS {r['tds_pct']}%, labour cess {r['cess_pct']}%, retention {r['retention_pct']}%",
                                                entries=dr + [Entry(ledger_id=client, credit=t["deductions"])]), user)
            ids.append(v2["id"])
    except Exception:
        for vid in ids:
            await cancel_voucher(vid, CancelIn(reason="RA bill certification failed - rolled back"), user)
        await db.con_ra_bills.update_one({"id": rid}, {"$set": {"status": "draft"}})
        raise
    await db.con_ra_bills.update_one({"id": rid}, {"$set": {"status": "certified", "number": number, "voucher_ids": ids, "certified_by": user["name"], "certified_at": now_iso()}})
    await db.con_measurements.update_many({"ra_bill_id": rid}, {"$set": {"ra_status": "certified"}})
    await audit("con_ra_bill", rid, "certify", user, note=f"{number} net {t['net_payable']}")
    return await get_ra(rid, user)


class ReasonIn(BaseModel):
    reason: str = Field(min_length=3, max_length=200)


@router.post("/ra-bills/{rid}/cancel")
async def cancel_ra(rid: str, body: ReasonIn, user=Depends(WRITE)):
    r = await get_ra(rid, user)
    if r["status"] != "certified":
        raise HTTPException(400, "Only certified RA bills can be cancelled")
    if await db.con_ra_bills.find_one({"business_id": user["business_id"], "project_id": r["project_id"], "status": {"$in": ["certified", "draft", "certifying"]}, "ra_no": {"$gt": r["ra_no"]}}):
        raise HTTPException(400, "Cancel (or delete the draft of) the later RA bills of this project first, so previous quantities stay correct")
    for vid in r["voucher_ids"]:
        await cancel_voucher(vid, CancelIn(reason=f"RA bill cancelled: {body.reason}"), user)
    await db.con_ra_bills.update_one({"id": rid}, {"$set": {"status": "cancelled", "cancel_reason": body.reason}})
    await db.con_measurements.update_many({"ra_bill_id": rid}, {"$set": {"ra_bill_id": None, "ra_status": None}})
    await audit("con_ra_bill", rid, "cancel", user, note=body.reason)
    return await get_ra(rid, user)


# ---------- site labour ----------
class WorkerIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    trade: str = Field("Helper", max_length=40)
    daily_wage: float = Field(gt=0)
    ot_rate: float = Field(0, ge=0)
    phone: str = Field("", max_length=20)
    gang: str = Field("", max_length=80)
    active: bool = True


@router.get("/workers")
async def list_workers(user=Depends(ANY)):
    return clean(await db.con_workers.find({"business_id": user["business_id"]}, NO_ID).sort("name", 1).to_list(5000))


@router.post("/workers")
async def add_worker(body: WorkerIn, user=Depends(WRITE)):
    doc = {**body.model_dump(), "id": new_id(), "business_id": user["business_id"], "created_at": now_iso()}
    await db.con_workers.insert_one({**doc})
    return clean(doc)


@router.put("/workers/{wid}")
async def edit_worker(wid: str, body: WorkerIn, user=Depends(WRITE)):
    res = await db.con_workers.update_one({"id": wid, "business_id": user["business_id"]}, {"$set": body.model_dump()})
    if not res.matched_count:
        raise HTTPException(404, "Worker not found")
    return {"id": wid, **body.model_dump()}


class AttRow(BaseModel):
    worker_id: str
    status: Literal["P", "H", "A"]
    ot_hours: float = Field(0, ge=0, le=16)


class AttIn(BaseModel):
    project_id: str
    date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    rows: List[AttRow]


@router.get("/attendance")
async def get_att(project_id: str, date: str, user=Depends(ANY)):
    bid = user["business_id"]
    marks = {a["worker_id"]: a for a in await db.con_attendance.find({"business_id": bid, "project_id": project_id, "date": date}, NO_ID).to_list(5000)}
    ws = await db.con_workers.find({"business_id": bid, "$or": [{"active": True}, {"id": {"$in": list(marks)}}]}, NO_ID).sort("name", 1).to_list(5000)
    return [{"worker_id": w["id"], "name": w["name"], "trade": w["trade"], "daily_wage": w["daily_wage"], "status": marks.get(w["id"], {}).get("status", ""),
             "ot_hours": marks.get(w["id"], {}).get("ot_hours", 0), "paid": bool(marks.get(w["id"], {}).get("wage_run_id"))} for w in ws]


@router.post("/attendance")
async def save_att(body: AttIn, user=Depends(SITE)):
    bid = user["business_id"]
    await _project(bid, body.project_id)
    if body.date > _date.today().isoformat():
        raise HTTPException(400, "Attendance can't be marked for a future date")
    saved = skipped = 0
    mine = {w["id"] for w in await db.con_workers.find({"business_id": bid, "id": {"$in": [r.worker_id for r in body.rows]}}, {"id": 1}).to_list(5000)}
    if len(mine) != len({r.worker_id for r in body.rows}):
        raise HTTPException(400, "One of the workers was not found. Refresh and try again.")
    for r in body.rows:
        cur = await db.con_attendance.find_one({"business_id": bid, "worker_id": r.worker_id, "date": body.date}, NO_ID)
        if cur and cur.get("wage_run_id"):
            skipped += 1
            continue
        if cur and cur["project_id"] != body.project_id:
            raise HTTPException(400, "A worker is already marked on another site for this date")
        q = {"business_id": bid, "worker_id": r.worker_id, "date": body.date, "wage_run_id": None}
        upd = {"$set": {"project_id": body.project_id, "status": r.status, "ot_hours": r.ot_hours, "marked_by": user["name"]}, "$setOnInsert": {"id": new_id()}}
        try:
            await db.con_attendance.update_one(q, upd, upsert=True)
        except DuplicateKeyError:
            await db.con_attendance.update_one(q, {"$set": upd["$set"]})
        saved += 1
    return {"saved": saved, "skipped_paid": skipped}


async def _wage_rows(bid: str, pid: str, frm: str, to: str):
    att = await db.con_attendance.find({"business_id": bid, "project_id": pid, "date": {"$gte": frm, "$lte": to}, "wage_run_id": None}, NO_ID).to_list(50000)
    ws = {w["id"]: w for w in await db.con_workers.find({"business_id": bid}, NO_ID).to_list(5000)}
    agg = {}
    for a in att:
        w = ws.get(a["worker_id"])
        if not w:
            continue
        g = agg.setdefault(w["id"], {"worker_id": w["id"], "name": w["name"], "trade": w["trade"], "daily_wage": w["daily_wage"], "ot_rate": w["ot_rate"],
                                     "present": 0, "half": 0, "absent": 0, "days": 0.0, "ot_hours": 0.0})
        g["present" if a["status"] == "P" else "half" if a["status"] == "H" else "absent"] += 1
        g["days"] += 1 if a["status"] == "P" else 0.5 if a["status"] == "H" else 0
        g["ot_hours"] += a.get("ot_hours", 0) if a["status"] != "A" else 0
    rows = sorted(agg.values(), key=lambda x: x["name"])
    for g in rows:
        g["wages"] = r2(g["days"] * g["daily_wage"])
        g["ot_amount"] = r2(g["ot_hours"] * g["ot_rate"])
        g["total"] = r2(g["wages"] + g["ot_amount"])
    return rows, [a["id"] for a in att]


@router.get("/wages")
async def wages(project_id: str, from_date: str, to_date: str, user=Depends(ANY)):
    rows, _ = await _wage_rows(user["business_id"], project_id, from_date, to_date)
    runs = await db.con_wage_runs.find({"business_id": user["business_id"], "project_id": project_id}, NO_ID).sort("created_at", -1).to_list(500)
    return {"rows": rows, "total": r2(sum(r["total"] for r in rows)), "runs": clean(runs)}


class PayIn(BaseModel):
    project_id: str
    from_date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    to_date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    pay_date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    ledger_id: str


@router.post("/wages/pay")
async def pay_wages(body: PayIn, user=Depends(WRITE)):
    bid = user["business_id"]
    p = await _project(bid, body.project_id)
    await _cash_bank(bid, body.ledger_id)
    rows, att_ids = await _wage_rows(bid, p["id"], body.from_date, body.to_date)
    total = r2(sum(r["total"] for r in rows))
    if total <= 0:
        raise HTTPException(400, "No unpaid wages for this site and period")
    run_id = new_id()
    claimed = await db.con_attendance.update_many({"id": {"$in": att_ids}, "wage_run_id": None}, {"$set": {"wage_run_id": run_id}})
    if claimed.modified_count != len(att_ids):
        await db.con_attendance.update_many({"wage_run_id": run_id}, {"$set": {"wage_run_id": None}})
        raise HTTPException(409, "Wages for some of these days were just paid. Refresh and try again.")
    try:
        led = await sys_ledger(bid, "site_wages", "Site Labour Wages", "direct_expense")
        v = await create_voucher(VoucherIn(voucher_type="payment", date=body.pay_date, project_id=p["id"], reference_no=f"WAGES {body.from_date}..{body.to_date}",
                                           narration=f"Site labour wages {p['code']} {body.from_date} to {body.to_date} ({len(rows)} workers)",
                                           entries=[Entry(ledger_id=led, debit=total), Entry(ledger_id=body.ledger_id, credit=total)]), user)
    except Exception:
        await db.con_attendance.update_many({"wage_run_id": run_id}, {"$set": {"wage_run_id": None}})
        raise
    run = {"id": run_id, "business_id": bid, "project_id": p["id"], "from_date": body.from_date, "to_date": body.to_date, "pay_date": body.pay_date,
           "rows": rows, "total": total, "voucher_id": v["id"], "voucher_no": v["voucher_no"], "created_by": user["name"], "created_at": now_iso()}
    await db.con_wage_runs.insert_one({**run})
    await audit("con_wages", run_id, "pay", user, note=f"{p['code']} {total}")
    return clean(run)


# ---------- sub-contractor bills (TDS 194C deducted by us) ----------
class SubBillIn(BaseModel):
    project_id: str
    vendor_ledger_id: str
    date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    bill_no: str = Field(min_length=1, max_length=40)
    description: str = Field("Sub-contract work", max_length=200)
    amount: float = Field(gt=0)
    gst_rate: float = Field(18, ge=0, le=28)
    gst_type: Literal["intra", "inter", "none"] = "intra"
    tds_pct: float = Field(2, ge=0, le=10)


@router.get("/sub-bills")
async def list_sub(project_id: Optional[str] = None, user=Depends(ANY)):
    q = {"business_id": user["business_id"], **({"project_id": project_id} if project_id else {})}
    return clean(await db.con_sub_bills.find(q, NO_ID).sort("created_at", -1).to_list(2000))


@router.post("/sub-bills")
async def add_sub(body: SubBillIn, user=Depends(WRITE)):
    bid = user["business_id"]
    p = await _project(bid, body.project_id)
    ven = await db.ledgers.find_one({"id": body.vendor_ledger_id, "business_id": bid, "active": True}, NO_ID)
    if not ven or ven["group"] != "sundry_creditors":
        raise HTTPException(400, "Choose the sub-contractor from Sundry Creditors (Suppliers)")
    if await db.con_sub_bills.find_one({"business_id": bid, "vendor_ledger_id": ven["id"], "bill_no": body.bill_no.strip()}):
        raise HTTPException(400, f"Bill {body.bill_no} of {ven['name']} is already entered")
    exp = await sys_ledger(bid, "subcontract", "Sub-contract Charges", "purchase")
    v1 = await create_voucher(VoucherIn(voucher_type="purchase", date=body.date, reference_no=body.bill_no.strip(), party_ledger_id=ven["id"], account_ledger_id=exp,
                                        gst_type=body.gst_type, project_id=p["id"], invoice_format="service", narration=f"Sub-contract bill {body.bill_no} · {p['code']}",
                                        items=[Item(description=body.description, hsn="9954", qty=1, rate=body.amount, gst_rate=body.gst_rate if body.gst_type != "none" else 0)]), user)
    tds = r2(body.amount * body.tds_pct / 100)
    ids = [v1["id"]]
    if tds:
        tp = await sys_ledger(bid, "tds_payable_194c", "TDS Payable (194C)", "duties_taxes")
        v2 = await create_voucher(VoucherIn(voucher_type="journal", date=body.date, reference_no=body.bill_no.strip(), project_id=p["id"],
                                            narration=f"TDS 194C {body.tds_pct}% on {ven['name']} bill {body.bill_no}",
                                            entries=[Entry(ledger_id=ven["id"], debit=tds), Entry(ledger_id=tp, credit=tds)]), user)
        ids.append(v2["id"])
    gst = v1["totals"].get("total", body.amount) - body.amount
    doc = {**body.model_dump(), "bill_no": body.bill_no.strip(), "id": new_id(), "business_id": bid, "vendor_name": ven["name"], "project_code": p["code"],
           "gst": r2(gst), "total": r2(body.amount + gst), "tds": tds, "net_payable": r2(body.amount + gst - tds), "voucher_ids": ids,
           "created_by": user["name"], "created_at": now_iso()}
    await db.con_sub_bills.insert_one({**doc})
    await audit("con_sub_bill", doc["id"], "create", user, note=f"{ven['name']} {body.bill_no} TDS {tds}")
    return clean(doc)


@router.get("/tds-summary")
async def tds_summary(from_date: str, to_date: str, user=Depends(ANY)):
    bid = user["business_id"]
    ra = await db.con_ra_bills.find({"business_id": bid, "status": "certified", "date": {"$gte": from_date, "$lte": to_date}}, NO_ID).to_list(5000)
    sb = await db.con_sub_bills.find({"business_id": bid, "date": {"$gte": from_date, "$lte": to_date}}, NO_ID).to_list(5000)
    return {"receivable": [{"date": r["date"], "number": r["number"], "client": r["client_name"], "gross": r["totals"]["gross"], "tds": r["totals"]["tds"],
                            "cess": r["totals"]["cess"]} for r in ra],
            "payable": [{"date": s["date"], "bill_no": s["bill_no"], "vendor": s["vendor_name"], "amount": s["amount"], "tds": s["tds"]} for s in sb],
            "totals": {"tds_receivable": r2(sum(r["totals"]["tds"] for r in ra)), "cess": r2(sum(r["totals"]["cess"] for r in ra)),
                       "tds_payable": r2(sum(s["tds"] for s in sb))}}
