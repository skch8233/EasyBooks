"""Round 37 Phase 5 Part 2: advance tax estimate, instalment schedule, interest u/s 234B / 234C and reminders before each due date."""
import asyncio
import logging
import re
from datetime import date, datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from pymongo.errors import DuplicateKeyError

from auth import ANY, WRITE
from db import NO_ID, audit, db, now_iso
from modules import module_gate

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api/advance-tax", dependencies=[Depends(module_gate)])
EPAY = "https://eportal.incometax.gov.in/iec/foservices/#/e-pay-tax-prelogin/user-details"
CUM = [("06-15", 15), ("09-15", 45), ("12-15", 75), ("03-15", 100)]


def r0(x):
    return int(round(float(x or 0)))


def fy_of(d: date) -> str:
    y = d.year if d.month >= 4 else d.year - 1
    return f"{y}-{str(y + 1)[2:]}"


def due_dates(fy: str, presumptive: bool) -> list:
    y = int(fy[:4])
    rows = [("03-15", 100)] if presumptive else CUM
    return [{"due": date(y + (1 if md.startswith("03") else 0), int(md[:2]), 15).isoformat(), "cum_pct": pct} for md, pct in rows]


def months_between(a: date, b: date) -> int:
    """Months or part of a month from a to b (both inclusive of the start month), as the Act counts them."""
    if b < a:
        return 0
    return (b.year - a.year) * 12 + b.month - a.month + 1


def interest(tax: float, paid: list, fy: str, presumptive: bool, filing: date) -> dict:
    """234C on each instalment shortfall and 234B on shortfall below 90% of assessed tax. paid = [(date, amount)]."""
    tax = max(r0(tax), 0)
    y = int(fy[:4])
    rows, c234 = [], 0
    if tax >= 10000:
        for i, d in enumerate(due_dates(fy, presumptive)):
            due = date.fromisoformat(d["due"])
            by_due = sum(a for dt, a in paid if dt <= due)
            need = tax * d["cum_pct"] / 100
            safe = {15: 12, 45: 36}.get(d["cum_pct"])  # paying 12% / 36% by June / September avoids 234C for that instalment
            short = 0 if (safe and by_due >= tax * safe / 100) else max(need - by_due, 0)
            mon = 1 if d["cum_pct"] == 100 else 3
            amt = r0(int(short / 100) * 100 * 0.01 * mon)
            c234 += amt
            rows.append({**d, "needed": r0(need), "paid_by_due": r0(by_due), "shortfall": r0(short), "months": mon, "interest_234c": amt})
    paid_by_march = sum(a for dt, a in paid if dt <= date(y + 1, 3, 31))
    b234, mon_b = 0, 0
    if tax >= 10000 and paid_by_march < tax * 0.9:
        short_b = tax - paid_by_march
        mon_b = months_between(date(y + 1, 4, 1), filing)
        b234 = r0(int(short_b / 100) * 100 * 0.01 * mon_b)
    return {"rows": rows, "interest_234c": c234, "interest_234b": b234, "months_234b": mon_b, "paid_by_march": r0(paid_by_march),
            "applies": tax >= 10000}


class SettingsIn(BaseModel):
    estimated_income: Optional[float] = Field(None, ge=0)
    presumptive: bool = False
    expected_tds: Optional[float] = Field(None, ge=0)  # blank = TDS from the books; 0 is a real override
    reminders: bool = True
    filing_date: Optional[str] = None


async def _ledger_payments(bid: str, fy: str) -> list:
    """Advance tax actually paid: debits to any 'Advance tax' ledger in the year (and up to 31 March)."""
    y = int(fy[:4])
    ids = [l["id"] for l in await db.ledgers.find({"business_id": bid, "name": {"$regex": r"advance (income )?tax", "$options": "i"}}, {"id": 1}).to_list(50)]
    if not ids:
        return []
    out = []
    async for v in db.vouchers.find({"business_id": bid, "status": {"$ne": "cancelled"}, "date": {"$gte": f"{y}-04-01", "$lte": f"{y + 1}-03-31"}, "entries.ledger_id": {"$in": ids}},
                                    {"_id": 0, "date": 1, "voucher_no": 1, "entries": 1, "narration": 1}):
        amt = sum(e.get("debit", 0) - e.get("credit", 0) for e in v["entries"] if e["ledger_id"] in ids)
        if amt:
            out.append({"date": v["date"], "amount": r0(amt), "voucher_no": v["voucher_no"], "narration": v.get("narration", "")})
    return sorted(out, key=lambda x: x["date"])


async def estimate(bid: str, fy: Optional[str] = None) -> dict:
    import itr
    today = datetime.now(timezone.utc).date()
    fy = fy or fy_of(today)
    if not re.fullmatch(r"\d{4}-\d{2}", fy):
        raise HTTPException(400, "Financial year must look like 2026-27")
    y = int(fy[:4])
    st = await db.advance_tax_settings.find_one({"business_id": bid, "fy": fy}, NO_ID) or {}
    prof = await itr._profile(bid)
    b = await itr.books(bid, fy)
    end = min(today, date(y + 1, 3, 31))
    months = max(months_between(date(y, 4, 1), end), 1) if end >= date(y, 4, 1) else 1
    ytd = b["pbt"] + prof.get("add_back", 0) - prof.get("deductions", 0)
    projected = r0(ytd * 12 / min(months, 12))
    income = r0(st["estimated_income"]) if st.get("estimated_income") is not None else projected
    tax = itr.tax_for(prof["status"], income)
    tds = r0(st["expected_tds"]) if st.get("expected_tds") is not None else b["tds"]
    net = max(tax["total"] - tds, 0)
    pays = await _ledger_payments(bid, fy)
    filing = date.fromisoformat(st["filing_date"]) if st.get("filing_date") else max(today, date(y + 1, 7, 31))
    i = interest(net, [(date.fromisoformat(p["date"]), p["amount"]) for p in pays], fy, bool(st.get("presumptive")), filing)
    for r in i["rows"]:
        r["projected"] = date.fromisoformat(r["due"]) >= today  # not due yet: interest shown only if nothing more is paid
    i["projected_234b"] = filing > today
    nxt = next((r for r in (i["rows"] or due_dates(fy, bool(st.get("presumptive")))) if date.fromisoformat(r["due"]) >= today), None)
    paid = sum(p["amount"] for p in pays)
    if nxt:
        nxt = {**nxt, "pay_now": max(r0(net * nxt["cum_pct"] / 100) - paid, 0), "days_left": (date.fromisoformat(nxt["due"]) - today).days}
    return {"fy": fy, "status": prof["status"], "ytd_income": r0(ytd), "months_in_books": min(months, 12), "projected_income": projected, "income": income,
            "estimated_by_user": st.get("estimated_income") is not None, "tax": tax, "tds": tds, "net_tax": net, "payments": pays, "paid": r0(paid),
            "settings": {"estimated_income": st.get("estimated_income"), "presumptive": bool(st.get("presumptive")), "expected_tds": st.get("expected_tds"),
                         "reminders": st.get("reminders", True), "filing_date": filing.isoformat()},
            "next": nxt, **i, "total_interest": i["interest_234b"] + i["interest_234c"]}


@router.get("")
async def get_estimate(fy: Optional[str] = None, user=Depends(ANY)):
    return await estimate(user["business_id"], fy)


@router.put("/settings")
async def save_settings(body: SettingsIn, fy: Optional[str] = None, user=Depends(WRITE)):
    fy = fy or fy_of(datetime.now(timezone.utc).date())
    if body.filing_date:
        try:
            date.fromisoformat(body.filing_date)
        except ValueError:
            raise HTTPException(400, "Enter the filing date as YYYY-MM-DD")
    await db.advance_tax_settings.update_one({"business_id": user["business_id"], "fy": fy}, {"$set": {**body.model_dump(), "updated_at": now_iso()}}, upsert=True)
    await audit("advance_tax", user["business_id"], "settings", user, note=fy)
    return await estimate(user["business_id"], fy)


async def _remind_one(bid: str, today: date):
    from modules import effective
    if not (await effective(bid)).get("advance_tax", {}).get("on"):
        return
    e = await estimate(bid)
    n = e.get("next")
    if not (e["applies"] and e["settings"]["reminders"] and n and n["pay_now"] > 0 and n["days_left"] in (7, 1)):
        return
    key = {"business_id": bid, "fy": e["fy"], "due": n["due"], "days": n["days_left"]}
    await db.advance_tax_reminders.create_index([("business_id", 1), ("fy", 1), ("due", 1), ("days", 1)], unique=True)
    try:  # one-time claim: the unique index lets only one worker send this reminder
        await db.advance_tax_reminders.insert_one({**key, "status": "sending", "claimed_at": now_iso()})
    except DuplicateKeyError:
        return
    from emailer import send_email
    biz = await db.businesses.find_one({"id": bid}, {"_id": 0, "name": 1})
    sent = 0
    for u in await db.users.find({"business_id": bid, "role": "admin", "active": {"$ne": False}}, {"_id": 0, "email": 1}).to_list(5):
        try:
            await send_email(to=u["email"], subject=f"Advance tax due on {n['due']}: Rs {n['pay_now']:,}",
                             html=f"<p>{(biz or {}).get('name', 'Your business')}: advance tax instalment ({n['cum_pct']}% of the year's tax) is due on <b>{n['due']}</b>.</p>"
                                  f"<p>Estimated amount to pay now: <b>Rs {n['pay_now']:,}</b>. Paying late adds interest u/s 234C.</p>"
                                  f"<p><a href=\"{EPAY}\">Pay now on the Income Tax e-Pay Tax page</a> (challan ITNS 280, minor head 100 - advance tax).</p><p>EASYTALLY BOOKS</p>")
            sent += 1
        except Exception as ex:
            log.warning("advance tax reminder %s: %s", bid, ex)
    if sent:
        await db.advance_tax_reminders.update_one(key, {"$set": {"status": "sent", "sent_at": now_iso()}})
    else:
        await db.advance_tax_reminders.delete_one(key)  # nothing went out: try again on the next run


async def run_reminders():
    today = datetime.now(timezone.utc).date()
    ids = await db.module_settings.distinct("business_id", {"modules.advance_tax": True})
    for bid in ids:
        try:
            await _remind_one(bid, today)
        except Exception as ex:
            log.warning("advance tax reminder %s: %s", bid, ex)


async def scheduler():
    while True:
        await asyncio.sleep(300)
        try:
            await run_reminders()
        except Exception as ex:
            log.error("advance tax scheduler: %s", ex)
        await asyncio.sleep(3600 * 6)

