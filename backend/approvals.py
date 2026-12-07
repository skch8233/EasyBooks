"""Round 28 Phase 2: maker-checker approval for accounting vouchers. Pending vouchers live in voucher_drafts and never touch the books
until an admin approves them; approval re-validates and posts through the normal voucher path."""
from typing import List, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from accounting import VoucherIn, VOUCHER_TYPES
from auth import ADMIN, ANY, WRITE
from db import NO_ID, audit, clean, db, new_id, now_iso

router = APIRouter(prefix="/api")


class ApprovalSettings(BaseModel):
    enabled: bool = False
    types: List[Literal[tuple(VOUCHER_TYPES)]] = Field(default_factory=lambda: list(VOUCHER_TYPES))
    min_amount: float = Field(0, ge=0)


async def _settings(bid) -> dict:
    s = await db.settings.find_one({"business_id": bid}, {"_id": 0, "voucher_approval": 1}) or {}
    return {**ApprovalSettings().model_dump(), **(s.get("voucher_approval") or {})}


async def needs_approval(user: dict, vtype: str, amount: float) -> bool:
    """Reversals by non-admins always need approval while approvals are on (they undo posted entries)."""
    if user["role"] == "admin":
        return False
    s = await _settings(user["business_id"])
    if vtype == "reversal":
        return s["enabled"]
    return s["enabled"] and vtype in s["types"] and amount >= s["min_amount"]


async def submit(user: dict, v: VoucherIn, data: dict, edit_of: Optional[dict] = None, reverse_of: Optional[dict] = None, extra: Optional[dict] = None) -> dict:
    if reverse_of and await db.voucher_drafts.find_one({"business_id": user["business_id"], "status": "pending", "reverse_of": reverse_of["id"]}):
        raise HTTPException(400, f"A reversal of {reverse_of['voucher_no']} is already waiting for approval")
    d = {"id": new_id(), **({"edit_of": edit_of["id"], "edit_of_no": edit_of["voucher_no"]} if edit_of else {}),
         **({"reverse_of": reverse_of["id"], "reverse_of_no": reverse_of["voucher_no"], "reason": v.narration} if reverse_of else {}), "business_id": user["business_id"], "status": "pending", "payload": v.model_dump(), "voucher_type": v.voucher_type,
         "date": v.date, "amount": data["amount"], "party_name": data["party_name"], "narration": data["narration"], "entries": data["entries"],
         "submitted_by": user["name"], "submitted_by_id": user["id"], "submitted_at": now_iso(), **(extra or {})}
    await db.voucher_drafts.insert_one({**d})
    await audit("voucher_draft", d["id"], "submit", user, note=f"{v.voucher_type} {data['amount']:,.2f} sent for approval")
    what = f"this change to {edit_of['voucher_no']}" if edit_of else f"the reversal of {reverse_of['voucher_no']}" if reverse_of else f"this {v.voucher_type}"
    return {"pending_approval": True, "draft": clean(d), "message": f"Sent for approval - an admin must approve {what} before it is posted"}


@router.get("/approval-settings")
async def get_settings(user=Depends(ANY)):
    return await _settings(user["business_id"])


@router.put("/approval-settings")
async def put_settings(body: ApprovalSettings, user=Depends(ADMIN)):
    old = await _settings(user["business_id"])
    await db.settings.update_one({"business_id": user["business_id"]}, {"$set": {"voucher_approval": body.model_dump()}}, upsert=True)
    await audit("settings", user["business_id"], "voucher_approval", user, before=old, after=body.model_dump())
    return body.model_dump()


@router.get("/approvals")
async def list_drafts(status: Optional[str] = "pending", user=Depends(ANY)):
    q = {"business_id": user["business_id"], **({"status": status} if status else {})}
    if user["role"] != "admin":
        q["submitted_by_id"] = user["id"]
    return clean(await db.voucher_drafts.find(q, {**NO_ID, "payload": 0}).sort("submitted_at", -1).to_list(500))


async def _draft(did, user):
    d = await db.voucher_drafts.find_one({"id": did, "business_id": user["business_id"]}, NO_ID)
    if not d:
        raise HTTPException(404, "Approval request not found")
    if d["status"] != "pending":
        raise HTTPException(400, f"This request is already {d['status']}")
    return d


class DecideIn(BaseModel):
    reason: str = Field("", max_length=300)


@router.post("/approvals/{did}/approve")
async def approve(did: str, user=Depends(ADMIN)):
    d = await _draft(did, user)
    claim = await db.voucher_drafts.update_one({"id": did, "status": "pending"}, {"$set": {"status": "approving"}})
    if not claim.modified_count:
        raise HTTPException(400, "This request is being processed")
    from routes_vouchers import create, update_voucher
    try:
        if d.get("reverse_of"):
            from routes_vouchers import ReverseIn, do_reverse
            doc = await do_reverse(d["reverse_of"], ReverseIn(date=d["date"], reason=(d.get("narration") or "approved reversal").split(": ", 1)[-1][:300] or "approved"), user, _approved=True)
            await db.vouchers.update_one({"id": doc["id"]}, {"$set": {"maker": d["submitted_by"], "approved_by": user["name"], "approved_at": now_iso()}})
        elif d.get("edit_of"):
            doc = await update_voucher(d["edit_of"], VoucherIn(**d["payload"]), user=user)
            await db.vouchers.update_one({"id": d["edit_of"]}, {"$set": {"maker": d["submitted_by"], "approved_by": user["name"], "approved_at": now_iso()}})
        else:
            doc = await create(VoucherIn(**d["payload"]), user, approved=True, extra={"maker": d["submitted_by"], "approved_by": user["name"], "approved_at": now_iso(),
                                                                                   "draft_id": did})
    except Exception:
        await db.voucher_drafts.update_one({"id": did}, {"$set": {"status": "pending"}})
        raise
    await db.voucher_drafts.update_one({"id": did}, {"$set": {"status": "approved", "decided_by": user["name"], "decided_at": now_iso(),
                                                              "voucher_id": doc["id"], "voucher_no": doc["voucher_no"]}})
    if d.get("source") == "gst_recon":
        import gst_recon
        await gst_recon.on_decided(d, "approved", doc["voucher_no"])
    await audit("voucher_draft", did, "approve", user, note=f"Posted as {doc['voucher_no']}")
    return doc


@router.post("/approvals/{did}/reject")
async def reject(did: str, body: DecideIn, user=Depends(ADMIN)):
    d = await _draft(did, user)
    if len(body.reason.strip()) < 3:
        raise HTTPException(400, "Give a reason for rejecting")
    await db.voucher_drafts.update_one({"id": did}, {"$set": {"status": "rejected", "decided_by": user["name"], "decided_at": now_iso(), "reason": body.reason.strip()}})
    if d.get("source") == "gst_recon":
        import gst_recon
        await gst_recon.on_decided(d, "rejected")
    await audit("voucher_draft", did, "reject", user, note=body.reason)
    return {"ok": True}


@router.post("/approvals/{did}/withdraw")
async def withdraw(did: str, user=Depends(WRITE)):
    d = await _draft(did, user)
    if d["submitted_by_id"] != user["id"] and user["role"] != "admin":
        raise HTTPException(403, "Only the person who submitted it can withdraw it")
    await db.voucher_drafts.update_one({"id": did}, {"$set": {"status": "withdrawn", "decided_at": now_iso()}})
    if d.get("source") == "gst_recon":
        import gst_recon
        await gst_recon.on_decided(d, "withdrawn")
    await audit("voucher_draft", did, "withdraw", user)
    return {"ok": True}


async def _client_admin(bid: str, user: dict) -> dict:
    from bank_stmt import client_ctx
    home = user.get("home_business_id") or user["business_id"]
    ctx = {**user, "home_business_id": home} if bid == user["business_id"] else await client_ctx(bid, user)
    if ctx["role"] != "admin":
        raise HTTPException(403, "Only an admin of this business can approve")
    return ctx


@router.get("/approvals/clients")
async def client_wise(user=Depends(ANY)):
    """Pending approvals grouped per business the user belongs to (CA view). 2A/2B items are tagged with source gst_recon."""
    ms = await db.memberships.find({"user_id": user["id"]}, NO_ID).to_list(1000)
    roles = {m["business_id"]: m["role"] for m in ms}
    roles.setdefault(user["business_id"], user["role"])
    bs = {b["id"]: b["name"] for b in await db.businesses.find({"id": {"$in": list(roles)}}, {"_id": 0, "id": 1, "name": 1}).to_list(1000)}
    ds = await db.voucher_drafts.find({"business_id": {"$in": list(roles)}, "status": "pending"}, {**NO_ID, "payload": 0}).sort("submitted_at", -1).to_list(2000)
    out = {}
    grp = lambda b: out.setdefault(b, {"business_id": b, "name": bs.get(b, ""), "role": roles[b], "own": b == user["business_id"], "gst_recon": 0, "drafts": []})
    for b in roles:
        if b != user["business_id"]:
            grp(b)
    for d in ds:
        g = grp(d["business_id"])
        g["drafts"].append(d)
        g["gst_recon"] += d.get("source") == "gst_recon"
    return clean(sorted(out.values(), key=lambda g: (not g["own"], g["name"].lower())))


@router.post("/approvals/clients/{bid}/{did}/approve")
async def client_approve(bid: str, did: str, user=Depends(ANY)):
    return await approve(did, user=await _client_admin(bid, user))


@router.post("/approvals/clients/{bid}/{did}/reject")
async def client_reject(bid: str, did: str, body: DecideIn, user=Depends(ANY)):
    return await reject(did, body, user=await _client_admin(bid, user))
