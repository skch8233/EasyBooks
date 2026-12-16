"""Round 37 Phase 5 Part 3: ROC - AOC-4 and MGT-7 data from the books, and a due date tracker with reminders. No direct MCA filing."""
import asyncio
import io
import json
import logging
import re
from datetime import date, datetime, timedelta, timezone
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field
from pymongo.errors import DuplicateKeyError

from auth import ANY, WRITE
from db import NO_ID, audit, db, now_iso
from modules import module_gate

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api/roc", dependencies=[Depends(module_gate)])
CIN_RE = re.compile(r"[LU]\d{5}[A-Z]{2}\d{4}[A-Z]{3}\d{6}")
LLPIN_RE = re.compile(r"[A-Z]{3}-\d{4}")
DIN_RE = re.compile(r"\d{8}")
DAILY_FEE = ("AOC-4", "MGT-7", "MGT-7A", "LLP Form 8", "LLP Form 11")  # Rs 100 per day of delay


class Director(BaseModel):
    name: str = Field("", max_length=100)
    din: str = Field(..., max_length=8)
    designation: str = Field("Director", max_length=50)


class ProfileIn(BaseModel):
    entity: Literal["company", "llp"] = "company"
    cin: str = Field("", max_length=21)
    incorporated_on: str = ""
    registered_office: str = Field("", max_length=300)
    email: str = Field("", max_length=125)
    directors: list[Director] = Field(default_factory=list, max_length=30)
    shareholders: int = Field(0, ge=0)
    authorised_capital: float = Field(0, ge=0)
    paid_up_capital: float = Field(0, ge=0)
    board_meetings: int = Field(0, ge=0)
    agm_date: str = ""
    auditor_name: str = Field("", max_length=125)
    auditor_frn: str = Field("", max_length=10)
    small_company: bool = False


def _iso(s: str, what: str):
    if s:
        try:
            return date.fromisoformat(s)
        except ValueError:
            raise HTTPException(400, f"Enter the {what} as YYYY-MM-DD")
    return None


async def _profile(bid: str, fy: str) -> dict:
    p = await db.roc_profiles.find_one({"business_id": bid}, NO_ID) or {}
    s = await db.settings.find_one({"business_id": bid}, NO_ID) or {}
    agm = (p.get("agm") or {}).get(fy, "")
    return {"entity": "llp" if s.get("business_type") == "llp" else "company", "cin": s.get("cin", ""), "registered_office": s.get("address", ""), "email": s.get("email", ""),
            "directors": [], "shareholders": 0, "authorised_capital": 0, "paid_up_capital": 0, "board_meetings": 0, "auditor_name": "", "auditor_frn": "", "small_company": False,
            "incorporated_on": "", **{k: v for k, v in p.items() if k not in ("business_id", "agm", "filed")}, "agm_date": agm}


@router.get("/profile")
async def get_profile(fy: str, user=Depends(ANY)):
    return await _profile(user["business_id"], fy)


@router.put("/profile")
async def save_profile(fy: str, body: ProfileIn, user=Depends(WRITE)):
    d = body.model_dump()
    d["cin"] = d["cin"].strip().upper()
    errs = []  # collect every problem so the user can fix them in one go
    if d["cin"] and not (CIN_RE.fullmatch(d["cin"]) if d["entity"] == "company" else LLPIN_RE.fullmatch(d["cin"])):
        errs.append("CIN must look like U12345MH2020PTC123456" if d["entity"] == "company" else "LLPIN must look like AAB-1234")
    for i, x in enumerate(d["directors"], 1):
        if not x["name"].strip():
            errs.append(f"Enter the name of director {i}")
        if not DIN_RE.fullmatch(x["din"]):
            errs.append(f"DIN of director {i}{' (' + x['name'] + ')' if x['name'].strip() else ''} must be 8 digits")
    dates = {}
    for k, what in (("incorporated_on", "date of incorporation"), ("agm_date", "AGM date")):
        try:
            dates[k] = _iso(d[k], what)
        except HTTPException as e:
            errs.append(e.detail)
    agm = dates.get("agm_date")
    d.pop("agm_date")
    if agm and not (date(int(fy[:4]) + 1, 4, 1) <= agm <= date(int(fy[:4]) + 1, 12, 31)):
        errs.append(f"The AGM for FY {fy} must be held after 31 March {int(fy[:4]) + 1}")
    if errs:
        raise HTTPException(400, "; ".join(errs))
    await db.roc_profiles.update_one({"business_id": user["business_id"]}, {"$set": {**d, f"agm.{fy}": agm.isoformat() if agm else "", "updated_at": now_iso()}}, upsert=True)
    await audit("roc", user["business_id"], "profile", user, note=fy)
    return await _profile(user["business_id"], fy)


def due_list(fy: str, entity: str, agm: Optional[date], small: bool) -> list:
    """Statutory due dates for the year's ROC filings (Companies Act 2013 / LLP Act 2008)."""
    y = int(fy[:4]) + 1  # year in which the FY ends
    if entity == "llp":
        return [{"form": "LLP Form 11", "what": "Annual return", "due": date(y, 5, 30)},
                {"form": "LLP Form 8", "what": "Statement of account & solvency", "due": date(y, 10, 30)},
                {"form": "DIR-3 KYC", "what": "KYC of every designated partner (DPIN)", "due": date(y, 9, 30)}]
    a = agm or date(y, 9, 30)
    basis = "AGM date" if agm else "last date for the AGM (30 September)"
    return [{"form": "DPT-3", "what": "Return of deposits / outstanding loans", "due": date(y, 6, 30)},
            {"form": "MSME-1", "id": "H2", "what": "Half-yearly MSME dues (Oct-Mar)", "due": date(y, 4, 30)},
            {"form": "AGM", "what": "Annual general meeting", "due": date(y, 9, 30)},
            {"form": "DIR-3 KYC", "what": "KYC of every director (DIN)", "due": date(y, 9, 30)},
            {"form": "ADT-1", "what": "Auditor appointment (15 days from AGM)", "due": a + timedelta(days=15), "basis": basis},
            {"form": "AOC-4", "what": "Financial statements (30 days from AGM)", "due": a + timedelta(days=30), "basis": basis},
            {"form": "MSME-1", "id": "H1", "what": "Half-yearly MSME dues (Apr-Sep)", "due": date(y, 10, 31)},
            {"form": "MGT-7A" if small else "MGT-7", "what": "Annual return (60 days from AGM)", "due": a + timedelta(days=60), "basis": basis}]


async def tracker(bid: str, fy: str) -> list:
    p = await _profile(bid, fy)
    doc = await db.roc_profiles.find_one({"business_id": bid}, {"_id": 0, "filed": 1}) or {}
    filed = (doc.get("filed") or {}).get(fy, {})
    today = datetime.now(timezone.utc).date()
    out = []
    for r in due_list(fy, p["entity"], date.fromisoformat(p["agm_date"]) if p["agm_date"] else None, p["small_company"]):
        key = f"{r['form']}|{r.get('id') or r['what'][:20]}"  # explicit id keeps the two MSME-1 half-years apart
        f = filed.get(re.sub(r"[.$]", "_", key)) or {}
        days = (r["due"] - today).days
        status = "filed" if f.get("srn") else ("overdue" if days < 0 else "due_soon" if days <= 15 else "upcoming")
        # late fee for AOC-4 / MGT-7 / Form 8 / Form 11 is Rs 100 per day
        fee = 100 * -days if status == "overdue" and r["form"] in DAILY_FEE else 0
        out.append({**r, "due": r["due"].isoformat(), "key": key, "days_left": days, "status": status, "srn": f.get("srn", ""), "filed_on": f.get("filed_on", ""), "late_fee": fee})
    return sorted(out, key=lambda x: x["due"])


@router.get("/tracker")
async def get_tracker(fy: str, user=Depends(ANY)):
    return await tracker(user["business_id"], fy)


class FiledIn(BaseModel):
    key: str = Field(..., max_length=60)
    srn: str = Field("", max_length=20)
    filed_on: str = ""


@router.put("/tracker/filed")
async def mark_filed(fy: str, body: FiledIn, user=Depends(WRITE)):
    if body.srn and not re.fullmatch(r"[A-Z0-9]{8,12}", body.srn.strip().upper()):
        raise HTTPException(400, "SRN must be 8 to 12 letters or digits, as on the MCA challan")
    if body.srn and not body.filed_on:
        raise HTTPException(400, "Enter the date it was filed")
    _iso(body.filed_on, "filing date")
    if body.key not in {r["key"] for r in await tracker(user["business_id"], fy)}:
        raise HTTPException(404, "Unknown filing")
    k = re.sub(r"[.$]", "_", body.key)
    await db.roc_profiles.update_one({"business_id": user["business_id"]}, {"$set": {f"filed.{fy}.{k}": {"srn": body.srn.strip().upper(), "filed_on": body.filed_on}}}, upsert=True)
    await audit("roc", user["business_id"], "filed", user, note=f"{fy} {body.key} {body.srn}")
    return await tracker(user["business_id"], fy)


async def financials(bid: str, fy: str) -> dict:
    """Schedule III style heads from the books, used for AOC-4 and MGT-7."""
    import itr
    b = await itr.books(bid, fy)
    from fa_tax import tax_basis
    y = int(fy[:4])
    from routes_reports import _pl
    tb = await tax_basis(bid, f"{y}-04-01", f"{y + 1}-03-31")
    pat = itr.r0((await _pl(bid, f"{y}-04-01", f"{y + 1}-03-31"))["net_profit"] + tb["stock_adjustment"])
    tax = b["pbt"] - pat
    return {"equity": {"share_capital_and_reserves": b["capital"], "long_term_borrowings": b["loans"]},
            "current_liabilities": {"trade_payables": b["creditors"], "other_current_liabilities": b["other_liab"]},
            "non_current_assets": {"property_plant_equipment": b["fixed_assets"]},
            "current_assets": {"inventories": b["stock"], "trade_receivables": b["debtors"], "cash_and_bank": b["cash"] + b["bank"], "other_current_assets": b["other_assets"]},
            "profit_and_loss": {"revenue_from_operations": b["turnover"], "other_income": b["other_income"], "profit_before_tax": b["pbt"], "tax_expense": tax, "profit_after_tax": b["pbt"] - tax},
            "turnover": b["turnover"], "net_worth": b["capital"]}


async def forms(bid: str, fy: str) -> dict:
    p = await _profile(bid, fy)
    f = await financials(bid, fy)
    biz = await db.businesses.find_one({"id": bid}, {"_id": 0, "name": 1}) or {}
    missing = [lbl for k, lbl in (("cin", "CIN"), ("registered_office", "Registered office"), ("auditor_name", "Auditor name"), ("agm_date", "AGM date")) if not p.get(k)]
    if not p["directors"]:
        missing.append("At least one director with DIN")
    gen = {"cin": p["cin"], "company_name": biz.get("name", ""), "registered_office": p["registered_office"], "email": p["email"], "financial_year": fy,
           "fy_from": f"{fy[:4]}-04-01", "fy_to": f"{int(fy[:4]) + 1}-03-31", "agm_date": p["agm_date"]}
    aoc4 = {"form": "AOC-4", "general": gen, "auditor": {"name": p["auditor_name"], "frn": p["auditor_frn"]}, "balance_sheet": {k: f[k] for k in ("equity", "current_liabilities", "non_current_assets", "current_assets")},
            "profit_and_loss": f["profit_and_loss"], "directors_signing": [d for d in p["directors"]][:2]}
    mgt7 = {"form": "MGT-7A" if p["small_company"] else "MGT-7", "general": gen, "principal_business": {"turnover": f["turnover"], "net_worth": f["net_worth"]},
            "share_capital": {"authorised": p["authorised_capital"], "paid_up": p["paid_up_capital"]}, "members": {"shareholders": p["shareholders"]},
            "directors": p["directors"], "meetings": {"board_meetings": p["board_meetings"], "agm_held_on": p["agm_date"]},
            "auditor": {"name": p["auditor_name"], "frn": p["auditor_frn"]}}
    return {"entity": p["entity"], "aoc4": aoc4, "mgt7": mgt7, "missing": missing}


@router.get("/forms")
async def get_forms(fy: str, user=Depends(ANY)):
    return await forms(user["business_id"], fy)


def _flat(d: dict, prefix: str = "") -> list:
    rows = []
    for k, v in d.items():
        label = f"{prefix}{k.replace('_', ' ').capitalize()}"
        if isinstance(v, dict):
            rows += _flat(v, label + " > ")
        elif isinstance(v, list):
            for i, x in enumerate(v, 1):
                rows += _flat(x, f"{label} {i} > ") if isinstance(x, dict) else [(f"{label} {i}", x)]
        else:
            rows.append((label, v))
    return rows


@router.get("/export/{form}")
async def export(form: Literal["aoc4", "mgt7"], fy: str, fmt: Literal["xlsx", "json"] = "xlsx", user=Depends(ANY)):
    f = await forms(user["business_id"], fy)
    if f["entity"] != "company":
        raise HTTPException(400, "AOC-4 and MGT-7 are for companies. An LLP files Form 8 and Form 11")
    data = f[form]
    await audit("roc", user["business_id"], "export", user, note=f"{data['form']} {fy}")
    name = f"{data['form']}_FY{fy}"
    if fmt == "json":
        return Response(json.dumps(data, indent=1), media_type="application/json", headers={"Content-Disposition": f'attachment; filename="{name}.json"'})
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    ws.title = data["form"]
    ws.append([f"{data['form']} data for FY {fy} - from EASYTALLY BOOKS. Enter these in the MCA V3 web form."])
    ws.append(["Field", "Value"])
    for r in _flat({k: v for k, v in data.items() if k != "form"}):
        ws.append(list(r))
    ws.column_dimensions["A"].width = 60
    ws.column_dimensions["B"].width = 30
    buf = io.BytesIO()
    wb.save(buf)
    return Response(buf.getvalue(), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", headers={"Content-Disposition": f'attachment; filename="{name}.xlsx"'})


async def run_reminders():
    """Email admins 15, 7 and 1 days before each pending ROC due date (once each)."""
    from emailer import send_email
    today = datetime.now(timezone.utc).date()
    y0 = today.year - 1 if today.month >= 4 else today.year - 2  # start year of the last closed FY
    fys = {f"{y}-{str(y + 1)[2:]}" for y in (y0, y0 - 1)}
    await db.roc_reminders.create_index([("business_id", 1), ("fy", 1), ("form", 1), ("days", 1)], unique=True)
    for bid in await db.module_settings.distinct("business_id", {"modules.roc": True}):
        for y in fys:
            try:
                for r in await tracker(bid, y):
                    if r["status"] == "filed" or r["days_left"] not in (15, 7, 1):
                        continue
                    key = {"business_id": bid, "fy": y, "form": r["key"], "days": r["days_left"]}
                    try:  # one-time claim: the unique index lets only one worker send this reminder
                        await db.roc_reminders.insert_one({**key, "at": now_iso()})
                    except DuplicateKeyError:
                        continue
                    sent = 0
                    for u in await db.users.find({"business_id": bid, "role": "admin", "active": {"$ne": False}}, {"_id": 0, "email": 1}).to_list(5):
                        try:
                            await send_email(to=u["email"], subject=f"{r['form']} due on {r['due']} (FY {y})",
                                             html=f"<p><b>{r['form']}</b> - {r['what']} for FY {y} is due on <b>{r['due']}</b> ({r['days_left']} day(s) left).</p>" + (f"<p>Late filing of {r['form']} costs Rs 100 a day.</p>" if r["form"] in DAILY_FEE else "") + "<p>EASYTALLY BOOKS</p>")
                            sent += 1
                        except Exception as ex:
                            log.warning("roc reminder %s: %s", bid, ex)
                    if not sent:
                        await db.roc_reminders.delete_one(key)
            except Exception as ex:
                log.warning("roc reminders %s: %s", bid, ex)


async def scheduler():
    while True:
        await asyncio.sleep(420)
        try:
            await run_reminders()
        except Exception as ex:
            log.error("roc scheduler: %s", ex)
        await asyncio.sleep(3600 * 6)
