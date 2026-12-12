"""Round 37 Phase 3 part 1: Rule 37 (180-day ITC reversal) and MSME 45-day payment alerts from bill-wise payables."""
from datetime import date, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from auth import ADMIN, ANY
from billwise import bill_outstanding
from db import NO_ID, db
from modules import module_gate

router = APIRouter(prefix="/api/alerts/payables", dependencies=[Depends(module_gate)])
WARN_DAYS = 150


def r2(x):
    return round(float(x or 0), 2)


def fy_end(d: date) -> date:
    return date(d.year + (1 if d.month > 3 else 0), 3, 31)


async def _cfg(bid):
    s = await db.settings.find_one({"business_id": bid}, {"_id": 0, "msme_bank_rate": 1}) or {}
    return {"bank_rate": s.get("msme_bank_rate", 5.75)}


@router.get("")
async def payables_alerts(as_of: Optional[str] = None, user=Depends(ANY)):
    bid = user["business_id"]
    try:
        today = date.fromisoformat(as_of) if as_of else date.today()
    except ValueError:
        raise HTTPException(400, "Enter the date as YYYY-MM-DD")
    rep = await bill_outstanding(kind="payable", to_date=today.isoformat(), user=user)
    leds = {l["id"]: l for l in await db.ledgers.find({"business_id": bid, "group": "sundry_creditors"}, NO_ID).to_list(10000)}
    vids = [b["voucher_id"] for p in rep["parties"] for b in p["bills"] if b.get("voucher_id")]
    gst_ids = {l["id"] for l in await db.ledgers.find({"business_id": bid, "system_key": {"$in": ["cgst", "sgst", "igst", "cess"]}}, {"_id": 0, "id": 1}).to_list(None)}
    itc = {v["id"]: 0 if v.get("rcm") else sum(e.get("debit", 0) or 0 for e in v.get("entries", []) if e.get("ledger_id") in gst_ids)
           for v in await db.vouchers.find({"id": {"$in": vids}}, {"_id": 0, "id": 1, "entries": 1, "rcm": 1}).to_list(None)}
    cfg = await _cfg(bid)
    rule37, msme = [], []
    for p in rep["parties"]:
        led = leds.get(p["ledger_id"], {})
        is_msme = led.get("msme_category") in ("micro", "small")
        written = led.get("msme_written_agreement", led.get("msme_agreed_days") is not None)
        days = led.get("msme_agreed_days")
        limit = (45 if days is None else min(days, 45)) if written else 15
        for b in p["bills"]:
            if not b.get("date") or b["pending"] < 0.5:
                continue
            bd = date.fromisoformat(b["date"])
            age = (today - bd).days
            gst = itc.get(b.get("voucher_id"), 0)
            share = b["pending"] / b["amount"] if b.get("amount") else 1
            row = {"party": p["party"], "ledger_id": p["ledger_id"], "voucher_no": b["voucher_no"], "ref_no": b.get("ref_no"), "date": b["date"], "age_days": age,
                   "amount": r2(b["amount"]), "pending": r2(b["pending"])}
            if gst > 0 and age >= WARN_DAYS:
                deadline = bd + timedelta(days=180)
                rule37.append({**row, "itc_at_risk": r2(gst * share), "deadline": deadline.isoformat(), "days_left": (deadline - today).days,
                               "status": "reverse_itc" if age > 180 else "nearing"})
            if is_msme:
                due = bd + timedelta(days=limit)
                late = (today - due).days
                months = max(late, 0) / 30.0
                interest = b["pending"] * ((1 + 3 * cfg["bank_rate"] / 100 / 12) ** months - 1) if late > 0 else 0
                fe = fy_end(bd)
                msme.append({**row, "udyam": led.get("msme_udyam", ""), "category": led.get("msme_category"), "limit_days": limit, "written_agreement": written, "due_date": due.isoformat(),
                             "days_left": -late, "status": "overdue" if late > 0 else "due_soon" if late >= -7 else "ok", "interest_s16": r2(interest),
                             "disallow_43bh": r2(b["pending"]) if due <= fe and today > fe else 0, "fy_end": fe.isoformat()})
    rule37.sort(key=lambda x: x["days_left"])
    msme.sort(key=lambda x: x["days_left"])
    return {"as_of": today.isoformat(), "bank_rate": cfg["bank_rate"], "rule37": rule37, "msme": [m for m in msme if m["status"] != "ok"] + [m for m in msme if m["status"] == "ok"],
            "summary": {"rule37_bills": len(rule37), "itc_at_risk": r2(sum(x["itc_at_risk"] for x in rule37)), "itc_to_reverse": r2(sum(x["itc_at_risk"] for x in rule37 if x["status"] == "reverse_itc")),
                        "msme_overdue": sum(m["status"] == "overdue" for m in msme), "msme_due_soon": sum(m["status"] == "due_soon" for m in msme),
                        "msme_interest": r2(sum(m["interest_s16"] for m in msme)), "disallow_43bh": r2(sum(m["disallow_43bh"] for m in msme))}}


class RateIn(BaseModel):
    bank_rate: float = Field(ge=0, le=20)


@router.put("/bank-rate")
async def set_rate(body: RateIn, user=Depends(ADMIN)):
    if body.bank_rate <= 0:
        raise HTTPException(400, "Enter the RBI bank rate, e.g. 5.75")
    await db.settings.update_one({"business_id": user["business_id"]}, {"$set": {"msme_bank_rate": body.bank_rate}}, upsert=True)
    return await _cfg(user["business_id"])
