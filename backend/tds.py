from decimal import ROUND_HALF_UP, Decimal
from typing import List, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from accounting import CASH_BANK
from auth import ADMIN, ANY
from db import NO_ID, audit, clean, db, new_id, now_iso

router = APIRouter(prefix="/api/tds")
# Income-tax Act thresholds/rates as amended by Finance Act 2025 (editable per business).
DEFAULT_SECTIONS = [
    {"code": "194C", "name": "Payment to contractors / sub-contractors", "rate_individual": 1, "rate_other": 2, "single_limit": 30000, "annual_limit": 100000, "monthly_limit": 0},
    {"code": "194J(b)", "name": "Professional fees", "rate_individual": 10, "rate_other": 10, "single_limit": 0, "annual_limit": 50000, "monthly_limit": 0},
    {"code": "194J(a)", "name": "Technical services / royalty (film) / call centre", "rate_individual": 2, "rate_other": 2, "single_limit": 0, "annual_limit": 50000, "monthly_limit": 0},
    {"code": "194H", "name": "Commission or brokerage", "rate_individual": 2, "rate_other": 2, "single_limit": 0, "annual_limit": 20000, "monthly_limit": 0},
    {"code": "194I(a)", "name": "Rent - plant, machinery or equipment", "rate_individual": 2, "rate_other": 2, "single_limit": 0, "annual_limit": 0, "monthly_limit": 50000},
    {"code": "194I(b)", "name": "Rent - land, building or furniture", "rate_individual": 10, "rate_other": 10, "single_limit": 0, "annual_limit": 0, "monthly_limit": 50000},
    {"code": "194A", "name": "Interest other than on securities (non-bank)", "rate_individual": 10, "rate_other": 10, "single_limit": 0, "annual_limit": 10000, "monthly_limit": 0},
    {"code": "194Q", "name": "Purchase of goods (buyer turnover above Rs 10 crore)", "rate_individual": 0.1, "rate_other": 0.1, "single_limit": 0, "annual_limit": 5000000,
     "monthly_limit": 0, "on_excess": True},
]
NO_PAN_RATE = 20


class SectionIn(BaseModel):
    code: str = Field(min_length=3, max_length=12)
    name: str = Field(min_length=2, max_length=120)
    rate_individual: float = Field(ge=0, le=40)
    rate_other: float = Field(ge=0, le=40)
    single_limit: float = Field(0, ge=0)
    annual_limit: float = Field(0, ge=0)
    monthly_limit: float = Field(0, ge=0)
    on_excess: bool = False


class ConfigIn(BaseModel):
    sections: List[SectionIn] = Field(min_length=1, max_length=40)
    no_pan_rate: float = Field(NO_PAN_RATE, ge=0, le=40)


async def config(bid: str) -> dict:
    c = await db.tds_config.find_one({"business_id": bid}, NO_ID)
    return {"sections": c["sections"] if c else DEFAULT_SECTIONS, "no_pan_rate": c.get("no_pan_rate", NO_PAN_RATE) if c else NO_PAN_RATE, "custom": bool(c)}


@router.get("/config")
async def get_config(user=Depends(ANY)):
    return await config(user["business_id"])


@router.put("/config")
async def put_config(body: ConfigIn, user=Depends(ADMIN)):
    codes = [s.code for s in body.sections]
    if len(set(codes)) != len(codes):
        raise HTTPException(400, "Each TDS section code must be unique")
    before = await config(user["business_id"])
    await db.tds_config.update_one({"business_id": user["business_id"]}, {"$set": {"business_id": user["business_id"], **body.model_dump(), "updated_at": now_iso()}}, upsert=True)
    await audit("tds_config", user["business_id"], "update", user, before=before, after=body.model_dump())
    return await config(user["business_id"])


@router.delete("/config")
async def reset_config(user=Depends(ADMIN)):
    await db.tds_config.delete_one({"business_id": user["business_id"]})
    await audit("tds_config", user["business_id"], "reset", user)
    return await config(user["business_id"])


class LineIn(BaseModel):
    ledger_id: str
    debit: float = 0
    credit: float = 0


class CheckIn(BaseModel):
    date: str
    entries: List[LineIn]
    voucher_id: Optional[str] = None


def _r(x) -> float:
    return float(Decimal(str(x)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


async def tds_ledger(bid: str) -> dict:
    from industry import sys_ledger
    lid = await sys_ledger(bid, "tds_payable", "TDS Payable", "duties_taxes")
    return await db.ledgers.find_one({"id": lid}, {"_id": 0, "id": 1, "name": 1})


async def check(bid: str, body: CheckIn) -> dict:
    fy = await db.financial_years.find_one({"business_id": bid, "start_date": {"$lte": body.date}, "end_date": {"$gte": body.date}}, NO_ID)
    if not fy:
        raise HTTPException(400, "No financial year covers this date")
    ids = [e.ledger_id for e in body.entries if e.debit > 0]
    leds = {l["id"]: l for l in await db.ledgers.find({"business_id": bid, "id": {"$in": ids}}, NO_ID).to_list(50)}
    cfg = await config(bid)
    secs = {s["code"]: s for s in cfg["sections"]}
    below = None
    for e in body.entries:
        l = leds.get(e.ledger_id)
        if not l or e.debit <= 0 or l["group"] in CASH_BANK or not secs.get(l.get("tds_section") or ""):
            continue
        s = secs[l["tds_section"]]
        q = {"business_id": bid, "status": "active", "voucher_type": "payment", "entries": {"$elemMatch": {"ledger_id": l["id"], "debit": {"$gt": 0}}},
             **({"id": {"$ne": body.voucher_id}} if body.voucher_id else {})}
        async def paid(lo, hi):
            vs = await db.vouchers.find({**q, "date": {"$gte": lo, "$lte": hi}}, {"_id": 0, "entries": 1, "tds": 1}).to_list(5000)
            return sum(x["debit"] for v in vs for x in v["entries"] if x["ledger_id"] == l["id"]), any((v.get("tds") or {}).get("action") == "deduct" for v in vs)
        fy_paid, deducted_before = await paid(fy["start_date"], fy["end_date"])
        month_paid, _ = await paid(body.date[:8] + "01", body.date[:8] + "31")
        amt = e.debit
        reasons = []
        if s["single_limit"] and amt > s["single_limit"]:
            reasons.append(f"this payment Rs {amt:,.0f} is above the single-payment limit of Rs {s['single_limit']:,.0f}")
        if s["annual_limit"] and fy_paid + amt > s["annual_limit"]:
            reasons.append(f"payments this year Rs {fy_paid + amt:,.0f} cross the yearly limit of Rs {s['annual_limit']:,.0f}")
        if s.get("monthly_limit") and month_paid + amt > s["monthly_limit"]:
            reasons.append(f"payments this month Rs {month_paid + amt:,.0f} cross the monthly limit of Rs {s['monthly_limit']:,.0f}")
        if deducted_before and not reasons and (s["annual_limit"] or s["single_limit"]):
            reasons.append("TDS was already deducted for this party this year")
        if not reasons:
            below = below or {"applicable": False, "ledger_id": l["id"], "ledger_name": l["name"], "section": s["code"], "fy_paid": round(fy_paid, 2),
                              "message": f"{s['code']}: below the TDS limits so far (Rs {fy_paid + amt:,.0f} this year)"}
            continue
        pan = (l.get("pan") or "").strip() or ((l.get("gstin") or "")[2:12] if len(l.get("gstin") or "") == 15 else "")
        rate = s["rate_individual"] if l.get("deductee_type") in ("individual", "huf") else s["rate_other"]
        if not pan:
            rate = max(rate, cfg["no_pan_rate"])
        base = amt
        if s.get("on_excess") and s["annual_limit"]:
            base = min(amt, max(0, fy_paid + amt - s["annual_limit"]))
        tl = await tds_ledger(bid)
        tds = _r(base * rate / 100)
        return {"applicable": True, "ledger_id": l["id"], "ledger_name": l["name"], "section": s["code"], "section_name": s["name"], "rate": rate, "base": round(base, 2),
                "amount": amt, "tds": tds, "net": round(amt - tds, 2), "pan": pan, "pan_missing": not pan, "deductee_type": l.get("deductee_type") or "others",
                "fy_paid": round(fy_paid, 2), "reasons": reasons, "tds_ledger_id": tl["id"], "tds_ledger_name": tl["name"],
                "message": f"TDS under {s['code']} ({s['name']}) applies: " + "; ".join(reasons) + "." + (f" No PAN on record - {rate}% applies (section 206AA)." if not pan else "")}
    return below or {"applicable": False, "message": "No TDS section set on the ledgers in this payment"}


@router.post("/check")
async def check_route(body: CheckIn, user=Depends(ANY)):
    return await check(user["business_id"], body)


class TdsDecision(BaseModel):
    action: Literal["deduct", "skip"]
    section: str = ""
    rate: float = 0
    tds: float = 0
    reason: str = ""


async def record(v_doc: dict, d: dict, user: dict):
    """Called after a payment voucher is saved with a TDS decision."""
    status = "deducted" if d["action"] == "deduct" else ("approved" if user["role"] == "admin" else "pending_approval")
    rec = {"id": new_id(), "business_id": v_doc["business_id"], "voucher_id": v_doc["id"], "voucher_no": v_doc["voucher_no"], "date": v_doc["date"], "party": v_doc.get("party_name"),
           "amount": v_doc["amount"], **d, "status": status, "by": user["name"], "at": now_iso()}
    await db.tds_decisions.insert_one({**rec})
    await audit("tds", v_doc["id"], d["action"], user, note=f"{d.get('section')} {d['action']} {d.get('reason', '')}".strip())


async def validate(bid: str, d: dict, entries: list):
    if d["action"] == "skip" and len((d.get("reason") or "").strip()) < 5:
        raise HTTPException(400, "Give a reason for proceeding without TDS")
    if d["action"] == "skip":
        tl = await tds_ledger(bid)
        if any(e["ledger_id"] == tl["id"] and e["credit"] > 0 for e in entries):
            raise HTTPException(400, f"This payment credits {tl['name']}, so TDS is being deducted. Choose Deduct TDS, or remove the {tl['name']} line to proceed without TDS.")
    if d["action"] == "deduct":
        if (d.get("tds") or 0) <= 0:
            raise HTTPException(400, "TDS amount must be above zero")
        tl = await tds_ledger(bid)
        cr = round(sum(e["credit"] for e in entries if e["ledger_id"] == tl["id"]), 2)
        if abs(cr - round(d["tds"], 2)) > 0.01:
            raise HTTPException(400, f"TDS of Rs {d['tds']:,.2f} must be credited to {tl['name']} in this payment (found Rs {cr:,.2f})")


async def sync_on_edit(v_doc: dict, d: Optional[dict], user: dict):
    """After a payment is edited: refresh or remove its TDS decision."""
    if d:
        status = "deducted" if d["action"] == "deduct" else ("approved" if user["role"] == "admin" else "pending_approval")
        await db.tds_decisions.update_one({"voucher_id": v_doc["id"]}, {"$set": {**d, "amount": v_doc["amount"], "date": v_doc["date"], "party": v_doc.get("party_name"),
                                                                                "status": status, "by": user["name"], "at": now_iso()},
                                                                       "$setOnInsert": {"id": new_id(), "business_id": v_doc["business_id"], "voucher_id": v_doc["id"],
                                                                                        "voucher_no": v_doc["voucher_no"]}}, upsert=True)
    else:
        await db.tds_decisions.delete_many({"voucher_id": v_doc["id"]})


@router.get("/decisions")
async def decisions(status: str = "", user=Depends(ANY)):
    q = {"business_id": user["business_id"], **({"status": status} if status else {})}
    return [clean(x) for x in await db.tds_decisions.find(q, NO_ID).sort("at", -1).to_list(1000)]


@router.post("/decisions/{did}/approve")
async def approve(did: str, user=Depends(ADMIN)):
    r = await db.tds_decisions.update_one({"id": did, "business_id": user["business_id"], "status": "pending_approval"},
                                          {"$set": {"status": "approved", "approved_by": user["name"], "approved_at": now_iso()}})
    if not r.modified_count:
        raise HTTPException(400, "Nothing waiting for approval")
    await audit("tds", did, "approve_skip", user)
    return {"ok": True}
