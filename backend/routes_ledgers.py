import re
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator

from accounting import GROUPS, GROUP_MAP
from auth import ADMIN, ANY, WRITE
from db import db, NO_ID, new_id, now_iso, audit, clean

router = APIRouter(prefix="/api")
UDYAM_RE = re.compile(r"UDYAM-[A-Z]{2}-\d{2}-\d{7}")


class LedgerIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    group: str
    opening_balance: float = Field(0, ge=0)
    opening_type: Literal["Dr", "Cr"] = "Dr"
    gstin: str = ""
    state: str = ""
    phone: str = ""
    email: str = ""
    address: str = ""
    credit_days: Optional[int] = Field(None, ge=0, le=365)
    dep_method: Literal["none", "wdv", "slm"] = "none"
    dep_rate: float = Field(0, ge=0, le=100)
    dep_cost: float = Field(0, ge=0)
    expense_kind: Literal["", "depreciation", "interest"] = ""
    pan: str = ""
    tds_section: str = ""
    deductee_type: Literal["individual", "huf", "company", "firm", "others"] = "others"
    subgroup_id: Optional[str] = None
    msme_udyam: str = ""
    msme_category: Literal["", "micro", "small", "medium"] = ""
    msme_written_agreement: bool = False
    msme_agreed_days: Optional[int] = None

    @field_validator("msme_udyam")
    @classmethod
    def _udyam(cls, v):
        v = (v or "").strip().upper()
        if v and not UDYAM_RE.fullmatch(v):
            raise ValueError("Udyam number should look like UDYAM-MH-01-0012345 (state code, 2-digit district, 7 digits)")
        return v

    @field_validator("msme_agreed_days")
    @classmethod
    def _days(cls, v):
        if v is not None and not 0 <= v <= 45:
            raise ValueError("MSME suppliers must be paid within 45 days at most (MSMED Act s.15). Enter 45 or fewer days.")
        return v


@router.get("/groups")
async def groups(user=Depends(ANY)):
    return GROUPS


async def ledger_balances(bid: str, to_date: Optional[str] = None) -> dict:
    match = {"business_id": bid, "status": "active"}
    if to_date:
        match["date"] = {"$lte": to_date}
    rows = await db.vouchers.aggregate([
        {"$match": match}, {"$unwind": "$entries"},
        {"$group": {"_id": "$entries.ledger_id", "dr": {"$sum": "$entries.debit"}, "cr": {"$sum": "$entries.credit"}}},
    ]).to_list(None)
    return {r["_id"]: round(r["dr"] - r["cr"], 2) for r in rows}


def opening_signed(led: dict) -> float:
    ob = led.get("opening_balance", 0) or 0
    return ob if led.get("opening_type", "Dr") == "Dr" else -ob


@router.get("/ledgers")
async def list_ledgers(group: Optional[str] = None, include_inactive: bool = False, user=Depends(ANY)):
    q = {"business_id": user["business_id"]} if include_inactive else {"business_id": user["business_id"], "active": True}
    if group:
        q["group"] = {"$in": group.split(",")}
    ledgers = await db.ledgers.find(q, NO_ID).sort("name", 1).to_list(5000)
    moves = await ledger_balances(user["business_id"])
    from ledger_groups import paths
    sub = await paths(user["business_id"])
    for led in ledgers:
        led["subgroup"] = sub.get(led.get("subgroup_id"), "")
        bal = round(opening_signed(led) + moves.get(led["id"], 0), 2)
        led["balance"] = abs(bal)
        led["balance_type"] = "Dr" if bal >= 0 else "Cr"
        led["group_name"] = GROUP_MAP.get(led["group"], {}).get("name", led["group"])
    return clean(ledgers)


async def _check(body: LedgerIn, bid: str, exclude_id: Optional[str] = None):
    if body.group not in GROUP_MAP:
        raise HTTPException(400, "Invalid ledger group")
    if body.gstin.strip():
        from gstin import parse as parse_gstin
        g = parse_gstin(body.gstin)
        if not g["valid"]:
            raise HTTPException(400, g["error"])
    body.pan = body.pan.strip().upper()
    if body.pan and not re.fullmatch(r"[A-Z]{5}[0-9]{4}[A-Z]", body.pan):
        raise HTTPException(400, "Invalid PAN format (e.g. ABCDE1234F)")
    q = {"business_id": bid, "name_lower": body.name.strip().lower(), "active": True}
    if exclude_id:
        q["id"] = {"$ne": exclude_id}
    if await db.ledgers.find_one(q):
        raise HTTPException(400, "A ledger with this name already exists")
    from ledger_groups import check_subgroup
    body.subgroup_id = await check_subgroup(bid, body.subgroup_id or None, body.group)


@router.post("/ledgers")
async def create_ledger(body: LedgerIn, user=Depends(WRITE)):
    await _check(body, user["business_id"])
    doc = {**body.model_dump(), "business_id": user["business_id"], "name": body.name.strip(), "name_lower": body.name.strip().lower(),
           "gstin": body.gstin.strip().upper(), "id": new_id(), "active": True, "system_key": None,
           "created_at": now_iso()}
    await db.ledgers.insert_one(doc)
    doc = clean(doc)
    await audit("ledger", doc["id"], "create", user, after=doc)
    return doc


@router.put("/ledgers/{lid}")
async def update_ledger(lid: str, body: LedgerIn, user=Depends(WRITE)):
    bid = user["business_id"]
    before = await db.ledgers.find_one({"id": lid, "business_id": bid}, NO_ID)
    if not before:
        raise HTTPException(404, "Ledger not found")
    if "subgroup_id" not in body.model_fields_set and body.group == before["group"]:
        body.subgroup_id = before.get("subgroup_id")
    await _check(body, bid, lid)
    if before.get("system_key") and body.group != before["group"]:
        raise HTTPException(400, "Group of a system ledger cannot be changed")
    upd = {**body.model_dump(), "name": body.name.strip(), "name_lower": body.name.strip().lower(),
           "gstin": body.gstin.strip().upper(), "updated_at": now_iso()}
    await db.ledgers.update_one({"id": lid}, {"$set": upd})
    await db.vouchers.update_many({"business_id": bid, "entries.ledger_id": lid}, {"$set": {"entries.$[e].ledger_name": upd["name"]}},
                                  array_filters=[{"e.ledger_id": lid}])
    await db.vouchers.update_many({"business_id": bid, "party_ledger_id": lid}, {"$set": {"party_name": upd["name"]}})
    after = await db.ledgers.find_one({"id": lid}, NO_ID)
    await audit("ledger", lid, "update", user, before=clean(before), after=clean(after))
    return clean(after)


@router.delete("/ledgers/{lid}")
async def deactivate_ledger(lid: str, user=Depends(WRITE)):
    led = await db.ledgers.find_one({"id": lid, "business_id": user["business_id"]}, NO_ID)
    if not led:
        raise HTTPException(404, "Ledger not found")
    if led.get("system_key"):
        raise HTTPException(400, "System ledgers cannot be removed")
    if await db.vouchers.find_one({"entries.ledger_id": lid}):
        raise HTTPException(400, "Ledger has transactions and cannot be removed")
    if led.get("opening_balance"):
        raise HTTPException(400, "Clear the opening balance before removing this ledger")
    await db.ledgers.update_one({"id": lid}, {"$set": {"active": False, "updated_at": now_iso()}})
    await audit("ledger", lid, "deactivate", user, before=clean(led))
    return {"ok": True}



# ---------- Round 27: party block / unblock ----------
PARTY_GROUPS = ("sundry_debtors", "sundry_creditors")


class BlockIn(BaseModel):
    reason: str = Field(min_length=3, max_length=300)


async def _party(lid: str, bid: str) -> dict:
    led = await db.ledgers.find_one({"id": lid, "business_id": bid, "active": True}, NO_ID)
    if not led:
        raise HTTPException(404, "Ledger not found")
    if led["group"] not in PARTY_GROUPS:
        raise HTTPException(400, "Only customer / supplier (Sundry Debtors / Creditors) ledgers can be blocked")
    return led


async def _block_log(led, action, reason, user):
    await db.party_block_log.insert_one({"id": new_id(), "business_id": led["business_id"], "ledger_id": led["id"], "ledger_name": led["name"], "action": action,
                                         "reason": reason, "by": user["name"], "by_email": user.get("email"), "at": now_iso()})
    await audit("ledger", led["id"], action, user, note=reason)


@router.post("/ledgers/{lid}/block")
async def block_party(lid: str, body: BlockIn, user=Depends(WRITE)):
    led = await _party(lid, user["business_id"])
    if led.get("blocked"):
        raise HTTPException(400, f"{led['name']} is already blocked")
    await db.ledgers.update_one({"id": lid}, {"$set": {"blocked": True, "block_reason": body.reason.strip(), "blocked_by": user["name"], "blocked_at": now_iso()}})
    await db.erp_parties.update_many({"business_id": user["business_id"], "ledger_id": lid}, {"$set": {"blocked": True}})
    await _block_log(led, "block", body.reason.strip(), user)
    return {"ok": True}


@router.post("/ledgers/{lid}/unblock")
async def unblock_party(lid: str, body: BlockIn, user=Depends(ADMIN)):
    led = await _party(lid, user["business_id"])
    if not led.get("blocked"):
        raise HTTPException(400, f"{led['name']} is not blocked")
    await db.ledgers.update_one({"id": lid}, {"$set": {"blocked": False}, "$unset": {"block_reason": "", "blocked_by": "", "blocked_at": ""}})
    await db.erp_parties.update_many({"business_id": user["business_id"], "ledger_id": lid}, {"$set": {"blocked": False}})
    await _block_log(led, "unblock", body.reason.strip(), user)
    return {"ok": True}


@router.get("/ledgers/{lid}/block-history")
async def block_history(lid: str, user=Depends(ANY)):
    return [clean(x) for x in await db.party_block_log.find({"business_id": user["business_id"], "ledger_id": lid}, NO_ID).sort("at", -1).to_list(200)]


async def ensure_not_blocked(bid: str, ledger_ids) -> None:
    ids = [i for i in set(ledger_ids) if i]
    if not ids:
        return
    bad = await db.ledgers.find({"business_id": bid, "id": {"$in": ids}, "blocked": True}, {"_id": 0, "name": 1, "block_reason": 1}).to_list(50)
    if bad:
        raise HTTPException(400, "Blocked part" + ("y" if len(bad) == 1 else "ies") + ": " + "; ".join(f"{b['name']} ({b.get('block_reason', '')})" for b in bad)
                            + ". Blocked parties cannot be used in new transactions - ask an admin to unblock.")
