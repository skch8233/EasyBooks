"""Round 37 Phase 4 part 2: HR - employees (the payroll staff list), attendance (the site-attendance store), leave, PF/ESI payroll with challan/ECR files, salary slips, employee self-service."""
import calendar
import io
from datetime import date, timedelta
from typing import List, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, EmailStr, Field

from accounting import Entry, VoucherIn
from auth import ANY, ADMIN_WRITE, WRITE, hash_password
from db import db, NO_ID, new_id, now_iso, audit, clean
from industry import sys_ledger, _cash_bank
from modules import module_gate
from routes_vouchers import create_voucher

router = APIRouter(prefix="/api/hr", dependencies=[Depends(module_gate)])
r2 = lambda x: round(float(x or 0) + 1e-9, 2)
DATE = r"^\d{4}-\d{2}-\d{2}$"
HR_ATT = "__hr__"  # attendance rows share the site-attendance collection under this project key
PF_CEIL, ESI_LIMIT = 15000, 21000
QUOTA = {"CL": 12, "SL": 12, "EL": 15}
Mark = Literal["P", "A", "H", "L", "WO"]


class EmpIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    emp_code: str = Field("", max_length=20)
    designation: str = Field("", max_length=80)
    department: str = Field("", max_length=60)
    phone: str = Field("", max_length=20)
    email: str = Field("", max_length=120)
    join_date: str = Field("", pattern=r"^(\d{4}-\d{2}-\d{2})?$")
    pan: str = Field("", max_length=10)
    uan: str = Field("", pattern=r"^(\d{12})?$")
    esic_no: str = Field("", pattern=r"^(\d{10}|\d{17})?$")
    basic: float = Field(0, ge=0)
    allowances: float = Field(0, ge=0)
    deductions: float = Field(0, ge=0)
    pf: bool = False
    esi: bool = False
    active: bool = True


async def _emp(bid, sid):
    e = await db.staff.find_one({"id": sid, "business_id": bid}, NO_ID)
    if not e:
        raise HTTPException(404, "Employee not found")
    return e


def _check_emp(b: EmpIn):
    if b.pf and not b.uan:
        raise HTTPException(400, "Enter the 12-digit UAN for PF")
    if b.esi and not b.esic_no:
        raise HTTPException(400, "Enter the ESIC IP number for ESI")


@router.get("/employees")
async def list_emps(user=Depends(WRITE)):
    rows = await db.staff.find({"business_id": user["business_id"]}, NO_ID).sort("name", 1).to_list(3000)
    logins = {u["staff_id"]: u["email"] for u in await db.users.find({"business_id": user["business_id"], "role": "employee", "active": True}, {"_id": 0, "staff_id": 1, "email": 1}).to_list(3000)}
    return [{**clean(e), "ess_email": logins.get(e["id"], "")} for e in rows]


@router.post("/employees")
async def add_emp(body: EmpIn, user=Depends(WRITE)):
    _check_emp(body)
    doc = {**body.model_dump(), "pan": body.pan.upper(), "id": new_id(), "business_id": user["business_id"], "created_at": now_iso()}
    await db.staff.insert_one({**doc})
    await audit("employee", doc["id"], "create", user, note=body.name)
    return clean(doc)


@router.put("/employees/{sid}")
async def edit_emp(sid: str, body: EmpIn, user=Depends(WRITE)):
    e = await _emp(user["business_id"], sid)
    _check_emp(body)
    await db.staff.update_one({"id": sid}, {"$set": {**body.model_dump(), "pan": body.pan.upper()}})
    # deactivating switches the login off; reactivating does not switch it back on (Admin gives the login again)
    upd = {"name": body.name, **({} if body.active else {"active": False})}
    await db.users.update_many({"business_id": user["business_id"], "role": "employee", "staff_id": sid}, {"$set": upd, **({} if body.active else {"$inc": {"pw_version": 1}})})
    await audit("employee", sid, "update", user, before=clean(e), after=body.model_dump())
    return {**clean(e), **body.model_dump()}


class EssIn(BaseModel):
    email: EmailStr
    password: str


@router.post("/employees/{sid}/login")
async def make_login(sid: str, body: EssIn, user=Depends(ADMIN_WRITE)):
    """Employee self-service login: sees only own salary slips and leave. Does not use a plan user seat."""
    bid = user["business_id"]
    e = await _emp(bid, sid)
    if not e.get("active", True):
        raise HTTPException(400, "Make the employee active before giving a login")
    import regsec
    regsec.check_password(body.password)
    email = body.email.lower()
    cur = await db.users.find_one({"business_id": bid, "role": "employee", "staff_id": sid}, NO_ID)
    other = await db.users.find_one({"email": email}, NO_ID)
    if other and (not cur or other["id"] != cur["id"]):
        raise HTTPException(400, "A user with this email already exists")
    if cur:
        await db.users.update_one({"id": cur["id"]}, {"$set": {"email": email, "password_hash": hash_password(body.password), "active": True, "name": e["name"]}, "$inc": {"pw_version": 1}})
    else:
        await db.users.insert_one({"id": new_id(), "business_id": bid, "name": e["name"], "email": email, "role": "employee", "staff_id": sid, "active": True,
                                   "password_hash": hash_password(body.password), "created_at": now_iso()})
    await audit("employee", sid, "ess_login", user, note=email)
    return {"ok": True, "email": email}


# ---------- attendance ----------
class AttRow(BaseModel):
    staff_id: str
    mark: Mark


class AttIn(BaseModel):
    date: str = Field(pattern=DATE)
    rows: List[AttRow] = Field(min_length=1)


async def _month_locked(bid, d: str):
    if await db.payroll_runs.find_one({"business_id": bid, "month": d[:7]}):
        raise HTTPException(400, f"Salary for {d[:7]} is already posted, so its attendance and leave are locked")


@router.get("/attendance")
async def get_att(month: str, user=Depends(WRITE)):
    bid = user["business_id"]
    rows = await db.con_attendance.find({"business_id": bid, "project_id": HR_ATT, "date": {"$regex": f"^{month}"}}, NO_ID).to_list(100000)
    out = {}
    for a in rows:
        out.setdefault(a["worker_id"], {})[a["date"]] = a["mark"]
    return out


@router.post("/attendance")
async def mark_att(body: AttIn, user=Depends(WRITE)):
    bid = user["business_id"]
    if body.date > date.today().isoformat():
        raise HTTPException(400, "Attendance cannot be marked for a future date")
    await _month_locked(bid, body.date)
    ids = {e["id"] for e in await db.staff.find({"business_id": bid}, {"_id": 0, "id": 1}).to_list(5000)}
    for r in body.rows:
        if r.staff_id not in ids:
            raise HTTPException(400, "Unknown employee")
        await db.con_attendance.update_one({"business_id": bid, "project_id": HR_ATT, "worker_id": r.staff_id, "date": body.date},
                                           {"$set": {"mark": r.mark, "by": user["name"], "at": now_iso()}, "$setOnInsert": {"id": new_id(), "wage_run_id": None}}, upsert=True)
    return {"ok": True, "count": len(body.rows)}


# ---------- leave ----------
class LeaveIn(BaseModel):
    staff_id: str = ""
    leave_type: Literal["CL", "SL", "EL", "LOP"]
    from_date: str = Field(pattern=DATE)
    to_date: str = Field(pattern=DATE)
    reason: str = Field("", max_length=200)


def _days(a, b):
    return (date.fromisoformat(b) - date.fromisoformat(a)).days + 1


def _fy(d: date) -> tuple:
    y = d.year if d.month >= 4 else d.year - 1
    return f"{y}-04-01", f"{y + 1}-03-31"


async def _balance(bid, sid, on: Optional[str] = None) -> dict:
    a, b = _fy(date.fromisoformat(on) if on else date.today())
    used = {}
    for l in await db.hr_leaves.find({"business_id": bid, "staff_id": sid, "status": "approved", "from_date": {"$lte": b}, "to_date": {"$gte": a}}, NO_ID).to_list(1000):
        used[l["leave_type"]] = used.get(l["leave_type"], 0) + _days(max(a, l["from_date"]), min(b, l["to_date"]))
    marks = await db.con_attendance.find({"business_id": bid, "project_id": HR_ATT, "worker_id": sid, "date": {"$gte": a, "$lte": b}, "mark": {"$in": ["A", "H"]}}, {"_id": 0, "mark": 1}).to_list(5000)
    absent = sum(1 if m["mark"] == "A" else 0.5 for m in marks)
    return {k: {"quota": q, "used": used.get(k, 0), "left": q - used.get(k, 0)} for k, q in QUOTA.items()} | {"LOP": {"quota": 0, "used": used.get("LOP", 0) + absent, "left": 0, "absent_days": absent}}


async def _apply(bid, sid, body: LeaveIn, by, save=True):
    if body.to_date < body.from_date:
        raise HTTPException(400, "The leave end date cannot be before the start date")
    if _days(body.from_date, body.to_date) > 60:
        raise HTTPException(400, "One leave request can be for 60 days at most")
    fy_end = _fy(date.fromisoformat(body.from_date))[1]
    if body.to_date > fy_end:
        # leave across 31 March: one request per financial year, each against its own year's balance
        nxt = (date.fromisoformat(fy_end) + timedelta(days=1)).isoformat()
        if body.leave_type != "LOP":
            for a, b in ((body.from_date, fy_end), (nxt, body.to_date)):
                if (await _balance(bid, sid, a))[body.leave_type]["left"] < _days(a, b):
                    raise HTTPException(400, f"Not enough {body.leave_type} left for {a[:4]}-{int(a[:4]) % 100 + 1:02d} if this leave is split at 31 March. Apply as LOP instead.")
        parts = [await _apply(bid, sid, body.model_copy(update={"to_date": fy_end}), by, save=False),
                 await _apply(bid, sid, body.model_copy(update={"from_date": nxt}), by, save=False)]
        await db.hr_leaves.insert_many([{**p} for p in parts])
        return {**clean(parts[1]), "split": clean(parts)}
    days = _days(body.from_date, body.to_date)
    if await db.hr_leaves.find_one({"business_id": bid, "staff_id": sid, "status": {"$in": ["pending", "approved"]}, "from_date": {"$lte": body.to_date}, "to_date": {"$gte": body.from_date}}):
        raise HTTPException(400, "Leave already applied for some of these dates")
    if body.leave_type != "LOP" and (await _balance(bid, sid, body.from_date))[body.leave_type]["left"] < days:
        raise HTTPException(400, f"Not enough {body.leave_type} left for {days} day(s). Apply as LOP (leave without pay) instead.")
    e = await _emp(bid, sid)
    doc = {**body.model_dump(), "staff_id": sid, "staff_name": e["name"], "days": days, "id": new_id(), "business_id": bid, "status": "pending", "applied_by": by, "created_at": now_iso()}
    if save:
        await db.hr_leaves.insert_one({**doc})
    return clean(doc) if save else doc


@router.get("/leaves")
async def list_leaves(status: str = "", user=Depends(WRITE)):
    q = {"business_id": user["business_id"], **({"status": status} if status else {})}
    return clean(await db.hr_leaves.find(q, NO_ID).sort("from_date", -1).to_list(3000))


@router.post("/leaves")
async def add_leave(body: LeaveIn, user=Depends(WRITE)):
    return await _apply(user["business_id"], body.staff_id, body, user["name"])


class DecideIn(BaseModel):
    decision: Literal["approved", "rejected"]


@router.post("/leaves/{lid}/decide")
async def decide(lid: str, body: DecideIn, user=Depends(WRITE)):
    bid = user["business_id"]
    l = await db.hr_leaves.find_one({"id": lid, "business_id": bid}, NO_ID)
    if not l:
        raise HTTPException(404, "Leave request not found")
    if l["status"] != "pending":
        raise HTTPException(400, f"This leave is already {l['status']}")
    if body.decision == "approved":
        await _month_locked(bid, l["from_date"])
        await _month_locked(bid, l["to_date"])
        if l["leave_type"] != "LOP" and (await _balance(bid, l["staff_id"], l["from_date"]))[l["leave_type"]]["left"] < l["days"]:
            raise HTTPException(400, f"Not enough {l['leave_type']} left now")
    res = await db.hr_leaves.update_one({"id": lid, "status": "pending"}, {"$set": {"status": body.decision, "decided_by": user["name"], "decided_at": now_iso()}})
    if not res.modified_count:
        raise HTTPException(409, "Someone else decided this leave just now")
    if body.decision == "approved":
        d = date.fromisoformat(l["from_date"])
        while d <= date.fromisoformat(l["to_date"]):
            await db.con_attendance.update_one({"business_id": bid, "project_id": HR_ATT, "worker_id": l["staff_id"], "date": d.isoformat()},
                                               {"$set": {"mark": "L", "leave_type": l["leave_type"], "by": user["name"], "at": now_iso()}, "$setOnInsert": {"id": new_id(), "wage_run_id": None}}, upsert=True)
            d += timedelta(days=1)
    await audit("leave", lid, body.decision, user, note=f"{l['staff_name']} {l['leave_type']} {l['days']}d")
    return {"ok": True, "status": body.decision}


# ---------- payroll with PF / ESI ----------
def slip_for(e: dict, month: str, marks: dict) -> dict:
    y, m = map(int, month.split("-"))
    dim = calendar.monthrange(y, m)[1]
    lop = sum(1 for v in marks.values() if v["mark"] == "A" or (v["mark"] == "L" and v.get("leave_type") == "LOP")) + 0.5 * sum(1 for v in marks.values() if v["mark"] == "H")
    paid = max(0, dim - lop)
    f = paid / dim
    basic, allow = r2(e["basic"] * f), r2(e["allowances"] * f)
    gross = r2(basic + allow)
    pfw = min(basic, PF_CEIL) if e.get("pf") else 0
    pf_ee = round(pfw * 0.12) if pfw else 0
    eps = round(pfw * 0.0833) if pfw else 0
    esi_ok = e.get("esi") and (e["basic"] + e["allowances"]) <= ESI_LIMIT
    esi_ee = r2(-(-gross * 0.0075 // 1)) if esi_ok and gross else 0
    esi_er = r2(-(-gross * 0.0325 // 1)) if esi_ok and gross else 0
    other = r2(e.get("deductions", 0)) if gross else 0
    return {"staff_id": e["id"], "name": e["name"], "emp_code": e.get("emp_code", ""), "designation": e.get("designation", ""), "uan": e.get("uan", ""), "esic_no": e.get("esic_no", ""),
            "pan": e.get("pan", ""), "days_in_month": dim, "lop_days": lop, "paid_days": paid, "basic": basic, "allowances": allow, "gross": gross,
            "pf_wages": pfw, "pf_employee": pf_ee, "eps_employer": eps, "epf_employer": pf_ee - eps, "esi_wages": gross if esi_ok else 0, "esi_employee": esi_ee, "esi_employer": esi_er,
            "other_deductions": other, "total_deductions": r2(pf_ee + esi_ee + other), "net": r2(gross - pf_ee - esi_ee - other)}


async def _slips(bid, month):
    emps = await db.staff.find({"business_id": bid, "active": True}, NO_ID).to_list(3000)
    att = {}
    for a in await db.con_attendance.find({"business_id": bid, "project_id": HR_ATT, "date": {"$regex": f"^{month}"}}, NO_ID).to_list(100000):
        att.setdefault(a["worker_id"], {})[a["date"]] = a
    return [s for s in (slip_for(e, month, att.get(e["id"], {})) for e in emps if e["basic"] + e["allowances"] > 0)]


@router.get("/payroll/preview")
async def preview(month: str, user=Depends(WRITE)):
    slips = await _slips(user["business_id"], month)
    return {"month": month, "slips": slips, "totals": _tot(slips)}


def _tot(slips):
    k = ["gross", "pf_employee", "eps_employer", "epf_employer", "esi_employee", "esi_employer", "other_deductions", "net"]
    return {x: r2(sum(s[x] for s in slips)) for x in k}


class RunIn(BaseModel):
    month: str = Field(pattern=r"^\d{4}-(0[1-9]|1[0-2])$")
    date: str = Field(pattern=DATE)
    ledger_id: str


@router.post("/payroll/run")
async def run(body: RunIn, user=Depends(WRITE)):
    bid = user["business_id"]
    if body.month > date.today().isoformat()[:7]:
        raise HTTPException(400, "Salary cannot be posted for a future month")
    await _cash_bank(bid, body.ledger_id)
    slips = [s for s in await _slips(bid, body.month) if s["gross"] > 0]
    if not slips:
        raise HTTPException(400, "Add active employees with a salary first")
    neg = [s["name"] for s in slips if s["net"] < 0]
    if neg:
        raise HTTPException(400, f"Net pay is below zero for {', '.join(neg)}. Reduce their other deductions for this month.")
    t = _tot(slips)
    claim = {"id": new_id(), "business_id": bid, "month": body.month, "kind": "hr", "status": "posting", "created_at": now_iso()}
    try:
        await db.payroll_runs.insert_one({**claim})
    except Exception:
        raise HTTPException(400, f"Salary for {body.month} is already posted")
    if await db.payroll_runs.count_documents({"business_id": bid, "month": body.month}) > 1:
        await db.payroll_runs.delete_one({"id": claim["id"]})
        raise HTTPException(400, f"Salary for {body.month} is already posted")
    try:
        er = r2(t["eps_employer"] + t["epf_employer"] + t["esi_employer"])
        pf_total = r2(t["pf_employee"] + t["eps_employer"] + t["epf_employer"])
        esi_total = r2(t["esi_employee"] + t["esi_employer"])
        e = [Entry(ledger_id=await sys_ledger(bid, "salary_expense", "Staff Salary", "indirect_expense"), debit=t["gross"]),
             Entry(ledger_id=body.ledger_id, credit=t["net"])]
        if er:
            e.append(Entry(ledger_id=await sys_ledger(bid, "employer_pf_esi", "Employer PF & ESI Contribution", "indirect_expense"), debit=er))
        if pf_total:
            e.append(Entry(ledger_id=await sys_ledger(bid, "pf_payable", "PF Payable", "current_liabilities"), credit=pf_total))
        if esi_total:
            e.append(Entry(ledger_id=await sys_ledger(bid, "esi_payable", "ESI Payable", "current_liabilities"), credit=esi_total))
        if t["other_deductions"]:
            e.append(Entry(ledger_id=await sys_ledger(bid, "salary_deductions", "Salary Deductions Payable (PF/ESI/TDS)", "current_liabilities"), credit=t["other_deductions"]))
        v = await create_voucher(VoucherIn(voucher_type="payment", date=body.date, reference_no=f"PAY-{body.month}", entries=e,
                                           narration=f"Salary for {body.month} ({len(slips)} employees) with PF/ESI"), user=user)
    except Exception:
        await db.payroll_runs.delete_one({"id": claim["id"]})
        raise
    doc = {"date": body.date, "slips": slips, "gross": t["gross"], "deductions": r2(t["gross"] - t["net"]), "net": t["net"], "totals": t, "status": "posted",
           "voucher_id": v["id"], "voucher_no": v["voucher_no"]}
    await db.payroll_runs.update_one({"id": claim["id"]}, {"$set": doc})
    await audit("payroll_run", claim["id"], "post", user, note=f"{body.month} {t['net']}")
    return {**claim, **doc}


@router.get("/payroll/runs")
async def runs(user=Depends(WRITE)):
    return clean(await db.payroll_runs.find({"business_id": user["business_id"], "status": {"$ne": "posting"}}, NO_ID).sort("month", -1).to_list(500))


async def _run(bid, rid):
    r = await db.payroll_runs.find_one({"id": rid, "business_id": bid}, NO_ID)
    if not r:
        raise HTTPException(404, "Salary run not found")
    return r


@router.get("/payroll/runs/{rid}/ecr")
async def ecr(rid: str, user=Depends(WRITE)):
    """EPFO ECR 2.0 text file (#~# separated) for upload on the EPFO portal."""
    r = await _run(user["business_id"], rid)
    lines = [f"{s['uan']}#~#{s['name'].upper()}#~#{round(s['gross'])}#~#{round(s['pf_wages'])}#~#{round(s['pf_wages'])}#~#{round(s['pf_wages'])}#~#"
             f"{s['pf_employee']}#~#{s['eps_employer']}#~#{s['epf_employer']}#~#{int(round(s['lop_days']))}#~#0" for s in r["slips"] if s.get("pf_wages")]
    if not lines:
        raise HTTPException(400, "No PF employees in this salary run")
    return Response("\n".join(lines), media_type="text/plain", headers={"Content-Disposition": f'attachment; filename="ECR_{r["month"]}.txt"'})


@router.get("/payroll/runs/{rid}/esi")
async def esi_file(rid: str, user=Depends(WRITE)):
    """ESIC monthly contribution upload sheet (IP Number, IP Name, No of Days, Total Monthly Wages, Reason Code, Last Working Day)."""
    from openpyxl import Workbook
    r = await _run(user["business_id"], rid)
    rows = [s for s in r["slips"] if s.get("esi_wages")]
    if not rows:
        raise HTTPException(400, "No ESI employees in this salary run")
    wb = Workbook()
    ws = wb.active
    ws.append(["IP Number", "IP Name", "No of Days for which wages paid/payable during the month", "Total Monthly Wages", "Reason Code for Zero workings days", "Last Working Day"])
    for s in rows:
        ws.append([s["esic_no"], s["name"], int(s["paid_days"]), round(s["esi_wages"], 2), "", ""])
    buf = io.BytesIO()
    wb.save(buf)
    return Response(buf.getvalue(), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", headers={"Content-Disposition": f'attachment; filename="ESI_{r["month"]}.xlsx"'})


@router.get("/payroll/challan")
async def challan(rid: str, user=Depends(WRITE)):
    """PF and ESI challan amounts for the month (EPFO A/c 1, 2, 10, 21, 22 and ESIC)."""
    r = await _run(user["business_id"], rid)
    s = r["slips"]
    pfw = sum(x.get("pf_wages", 0) for x in s)
    return {"month": r["month"], "pf": {"ac1_epf": r2(sum(x.get("pf_employee", 0) + x.get("epf_employer", 0) for x in s)), "ac10_eps": r2(sum(x.get("eps_employer", 0) for x in s)),
                                        "ac2_admin": max(500, round(pfw * 0.005)) if pfw else 0, "ac21_edli": round(pfw * 0.005) if pfw else 0, "ac22": 0},
            "esi": {"employee": r2(sum(x.get("esi_employee", 0) for x in s)), "employer": r2(sum(x.get("esi_employer", 0) for x in s))},
            "due": {"pf": "15th of the next month", "esi": "15th of the next month"}}


# ---------- employee self-service ----------
def _me(user):
    if user.get("role") != "employee" or not user.get("staff_id"):
        raise HTTPException(403, "This page is for employee logins")
    return user


@router.get("/me")
async def me(user=Depends(ANY)):
    _me(user)
    bid = user["business_id"]
    e = await _emp(bid, user["staff_id"])
    if not e.get("active", True):
        raise HTTPException(403, "Your employee record is inactive")
    slips = []
    for r in await db.payroll_runs.find({"business_id": bid, "status": {"$ne": "posting"}, "slips.staff_id": e["id"]}, {"_id": 0, "month": 1, "date": 1, "slips": 1}).sort("month", -1).to_list(120):
        slips += [{**x, "month": r["month"], "paid_on": r["date"]} for x in r["slips"] if x["staff_id"] == e["id"]]
    leaves = clean(await db.hr_leaves.find({"business_id": bid, "staff_id": e["id"]}, NO_ID).sort("from_date", -1).to_list(500))
    st = await db.settings.find_one({"business_id": bid}, {"_id": 0, "company_name": 1, "address": 1}) or {}
    return {"employee": {k: e.get(k, "") for k in ("name", "emp_code", "designation", "department", "join_date", "uan", "esic_no", "pan")}, "company": st,
            "slips": slips, "leaves": leaves, "balance": await _balance(bid, e["id"])}


@router.post("/me/leave")
async def me_leave(body: LeaveIn, user=Depends(ANY)):
    _me(user)
    return await _apply(user["business_id"], user["staff_id"], body, user["name"])
