"""Round 32A/33: CA client deletion requests. Approved or rejected by the CA firm's own Admin with their login password; Super Admin is read-only.
The client stays fully accessible until approval. Permanent delete keeps a retention copy of every record (8 years, Companies Act s.128 /
GST s.36 72 months) in archive_records before removing live data. Audit logs are never deleted."""
import logging
import os
from datetime import datetime, timezone
from html import escape
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from pymongo import ReturnDocument

from auth import ANY, SUPER, verify_password
from db import NO_ID, audit, clean, db, new_id, now_iso

router = APIRouter(prefix="/api")
log = logging.getLogger(__name__)
RETENTION_YEARS = 8
KEEP = {"audit_logs", "client_deletion_requests", "archive_records", "deleted_clients"}
Action = Literal["archive", "delete"]
MAX_FAILS, FAIL_WINDOW = 5, 900


def _home(user):
    return user.get("home_business_id") or user["business_id"], user.get("home_role") or user["role"]


async def _notify(req: dict, subject: str, body: str):
    try:
        from emailer import send_email
        await send_email(to=req["requested_by"]["email"], subject=subject,
                         html=f"<p>Hello {escape(req['requested_by']['name'])},</p><p>{body}</p><p>Request {req['number']} · client {escape(req['client_name'])}</p><p>EASYTALLY BOOKS</p>")
        return True
    except Exception as e:
        log.warning(f"deletion notice email failed: {e}")
        return False


class RequestIn(BaseModel):
    reason: str = Field(min_length=10, max_length=500)
    action: Action = "archive"
    ca_membership_no: str = Field(min_length=4, max_length=20, pattern=r"^[A-Za-z0-9/\-]+$")


@router.post("/ca/clients/{bid}/deletion-request")
async def request_deletion(bid: str, body: RequestIn, user=Depends(ANY)):
    home, role = _home(user)
    if role == "viewer":
        raise HTTPException(403, "Viewers cannot request client deletion")
    if bid == home:
        raise HTTPException(400, "You can't delete your own firm here")
    m = await db.memberships.find_one({"user_id": user["id"], "business_id": bid}, NO_ID)
    if not m or m["role"] != "admin":
        raise HTTPException(403, "Only a CA with admin access to this client can request deletion")
    b = await db.businesses.find_one({"id": bid}, NO_ID)
    if not b or b.get("archived"):
        raise HTTPException(404, "Client not found")
    if await db.users.find_one({"business_id": bid}) or m.get("added_by") != user["id"]:
        raise HTTPException(400, "This client gave you access from their own account, so only the client can close it. You can ask them to remove your access.")
    if await db.client_deletion_requests.find_one({"client_id": bid, "status": "pending"}):
        raise HTTPException(400, "A deletion request for this client is already waiting for your firm Admin's approval")
    s = await db.settings.find_one({"business_id": bid}, NO_ID) or {}
    firm = await db.settings.find_one({"business_id": home}, NO_ID) or {}
    c = await db.counters.find_one_and_update({"_id": "client_deletion"}, {"$inc": {"seq": 1}}, upsert=True, return_document=ReturnDocument.AFTER)
    mno = body.ca_membership_no.strip().upper()
    req = {"id": new_id(), "number": f"DEL/{c['seq']:04d}", "client_id": bid, "client_name": s.get("company_name") or b["name"], "client_gstin": s.get("gstin", ""),
           "ca_business_id": home, "ca_firm_name": firm.get("company_name", ""), "ca_membership_no": mno, "action": body.action, "reason": body.reason.strip(),
           "requested_by": {"id": user["id"], "name": user["name"], "email": user["email"]}, "requested_at": now_iso(), "status": "pending",
           "vouchers": await db.vouchers.count_documents({"business_id": bid}), "decision": None}
    await db.client_deletion_requests.insert_one({**req})
    await db.settings.update_one({"business_id": home}, {"$set": {"ca_membership_no": mno}})
    await audit("business", bid, "deletion_requested", {**user, "business_id": bid}, note=f"{req['number']} ({body.action}): {req['reason']}")
    return clean(req)


@router.get("/ca/deletion-requests")
async def my_requests(user=Depends(ANY)):
    home, role = _home(user)
    firm = await db.settings.find_one({"business_id": home}, {"_id": 0, "ca_membership_no": 1}) or {}
    rs = await db.client_deletion_requests.find({"ca_business_id": home}, NO_ID).sort("requested_at", -1).to_list(500)
    return {"requests": clean(rs), "ca_membership_no": firm.get("ca_membership_no", ""), "can_decide": role == "admin" and not user.get("support_view")}


@router.post("/ca/deletion-requests/{rid}/withdraw")
async def withdraw(rid: str, user=Depends(ANY)):
    home, _ = _home(user)
    r = await db.client_deletion_requests.find_one_and_update({"id": rid, "ca_business_id": home, "status": "pending"},
                                                              {"$set": {"status": "withdrawn", "decision": {"by": user["name"], "email": user["email"], "at": now_iso(), "note": "Withdrawn by CA"}}},
                                                              projection=NO_ID, return_document=ReturnDocument.AFTER)
    if not r:
        raise HTTPException(400, "Only a pending request can be withdrawn")
    await audit("business", r["client_id"], "deletion_withdrawn", {**user, "business_id": r["client_id"]}, note=r["number"])
    return clean(r)


@router.get("/super/deletion-requests")
async def list_requests(status: Optional[str] = None, user=Depends(SUPER)):
    """Read-only audit list. Decisions are made by each CA firm's own Admin (Round 33)."""
    q = {"status": status} if status else {}
    rs = await db.client_deletion_requests.find(q, NO_ID).sort("requested_at", -1).to_list(2000)
    counts = {s: await db.client_deletion_requests.count_documents({"status": s}) for s in ("pending", "approved", "rejected", "withdrawn")}
    return {"requests": clean(rs), "counts": counts}


class DecideIn(BaseModel):
    password: str = Field(min_length=1, max_length=200)
    note: str = Field("", max_length=500)
    action: Optional[Action] = None


class PasswordIn(BaseModel):
    password: str = Field(min_length=1, max_length=200)


async def _admin_check(rid: str, user: dict, password: str, what: str) -> dict:
    """Only the Admin of the CA firm that owns the request, after re-entering their own login password."""
    home, role = _home(user)
    r = await db.client_deletion_requests.find_one({"id": rid, "ca_business_id": home}, NO_ID)
    if not r:
        raise HTTPException(404, "Request not found")
    if role != "admin" or user.get("support_view"):
        raise HTTPException(403, "Only the Admin of your firm's account can approve or reject client deletions")
    since = datetime.fromtimestamp(datetime.now(timezone.utc).timestamp() - FAIL_WINDOW, timezone.utc).isoformat()
    if await db.audit_logs.count_documents({"user_id": user["id"], "action": "deletion_password_failed", "timestamp": {"$gte": since}}) >= MAX_FAILS:
        raise HTTPException(429, "Too many wrong passwords. Please wait 15 minutes and try again.")
    if os.environ.get("OFFLINE_MODE") == "1":
        doc = await db.offline_lock.find_one({"id": "startup_password"}, {"_id": 0, "password_hash": 1})
        if not doc:
            raise HTTPException(400, "Switch on the start-up password on the Licence page first. Offline, it is the password that approves deletions.")
    else:
        doc = await db.users.find_one({"id": user["id"]}, {"_id": 0, "password_hash": 1})
    if not doc or not verify_password(password, doc["password_hash"]):
        await audit("business", r["client_id"], "deletion_password_failed", {**user, "business_id": r["client_id"]}, note=f"{r['number']} {what}")
        raise HTTPException(400, "Wrong password. Nothing was changed.")
    return r


def _pending(r):
    if r["status"] != "pending":
        raise HTTPException(400, f"This request is already {r['status']}")
    return r


async def _archive(r, admin) -> dict:
    bid = r["client_id"]
    ms = await db.memberships.find({"business_id": bid}, NO_ID).to_list(1000)
    await db.businesses.update_one({"id": bid}, {"$set": {"archived": {"at": now_iso(), "by": admin["email"], "request_id": r["id"], "memberships": clean(ms)}}})
    await db.memberships.delete_many({"business_id": bid})
    return {"memberships_removed": len(ms)}


async def _delete(r, admin) -> dict:
    """Copy every record of the client into archive_records (kept for the retention period), then remove live data."""
    bid, aid = r["client_id"], new_id()
    now = datetime.now(timezone.utc).date()
    until = (now.replace(year=now.year + RETENTION_YEARS) if not (now.month == 2 and now.day == 29) else now.replace(year=now.year + RETENTION_YEARS, day=28)).isoformat()
    counts = {}
    b = await db.businesses.find_one({"id": bid}, NO_ID)
    await db.archive_records.insert_one({"archive_id": aid, "client_id": bid, "collection": "businesses", "doc": b, "retain_until": until})
    for col in sorted(await db.list_collection_names()):
        if col in KEEP or col.startswith("system."):
            continue
        docs = await db[col].find({"business_id": bid}, {"_id": 0}).to_list(None)
        if not docs:
            continue
        for i in range(0, len(docs), 500):
            await db.archive_records.insert_many([{"archive_id": aid, "client_id": bid, "collection": col, "doc": d, "retain_until": until} for d in docs[i:i + 500]])
        counts[col] = len(docs)
    for col in counts:
        await db[col].delete_many({"business_id": bid})
    await db.businesses.delete_one({"id": bid})
    await db.deleted_clients.insert_one({"id": aid, "client_id": bid, "client_name": r["client_name"], "request_id": r["id"], "deleted_at": now_iso(),
                                         "deleted_by": admin["email"], "retain_until": until, "records": counts})
    return {"archive_id": aid, "retain_until": until, "records": sum(counts.values())}


@router.post("/ca/deletion-requests/{rid}/approve")
async def approve(rid: str, body: DecideIn, user=Depends(ANY)):
    r = _pending(await _admin_check(rid, user, body.password, "approve"))
    action = body.action or r["action"]
    lock = await db.client_deletion_requests.update_one({"id": rid, "status": "pending"}, {"$set": {"status": "processing"}})
    if not lock.modified_count:
        raise HTTPException(409, "This request is being processed")
    try:
        result = await (_archive if action == "archive" else _delete)(r, user)
    except Exception:
        await db.client_deletion_requests.update_one({"id": rid}, {"$set": {"status": "pending"}})
        raise
    dec = {"by": user["name"], "email": user["email"], "role": "firm_admin", "password_confirmed": True, "at": now_iso(), "note": body.note.strip(), "action_taken": action, **result}
    await db.client_deletion_requests.update_one({"id": rid}, {"$set": {"status": "approved", "decision": dec}})
    await audit("business", r["client_id"], f"deletion_approved_{action}", {**user, "business_id": r["client_id"]}, note=f"{r['number']} {body.note}".strip())
    what = "archived. Its data is kept but no longer accessible" if action == "archive" else f"permanently deleted. A retention copy is kept until {dmy(result['retain_until'])} as required by law"
    sent = await _notify(r, f"Client deletion approved: {r['client_name']}", f"Your request to remove {escape(r['client_name'])} was approved by {escape(user['name'])} (firm Admin). The client has been {what}."
                         + (f" Note: {escape(body.note.strip())}" if body.note.strip() else ""))
    await db.client_deletion_requests.update_one({"id": rid}, {"$set": {"decision.notified": sent}})
    return clean(await db.client_deletion_requests.find_one({"id": rid}, NO_ID))


@router.post("/ca/deletion-requests/{rid}/reject")
async def reject(rid: str, body: DecideIn, user=Depends(ANY)):
    if len(body.note.strip()) < 3:
        raise HTTPException(400, "Give a reason for rejecting")
    r = _pending(await _admin_check(rid, user, body.password, "reject"))
    dec = {"by": user["name"], "email": user["email"], "role": "firm_admin", "password_confirmed": True, "at": now_iso(), "note": body.note.strip(), "action_taken": None}
    upd = await db.client_deletion_requests.update_one({"id": rid, "status": "pending"}, {"$set": {"status": "rejected", "decision": dec}})
    if not upd.modified_count:
        raise HTTPException(409, "This request was just decided")
    await audit("business", r["client_id"], "deletion_rejected", {**user, "business_id": r["client_id"]}, note=f"{r['number']} {body.note}")
    sent = await _notify(r, f"Client deletion rejected: {r['client_name']}", f"Your request to remove {escape(r['client_name'])} was rejected by {escape(user['name'])} (firm Admin). Reason: {escape(body.note.strip())}. The client stays active in your CA Clients list.")
    await db.client_deletion_requests.update_one({"id": rid}, {"$set": {"decision.notified": sent}})
    return clean(await db.client_deletion_requests.find_one({"id": rid}, NO_ID))


@router.post("/ca/deletion-requests/{rid}/restore")
async def restore(rid: str, body: PasswordIn, user=Depends(ANY)):
    """Undo an archive: give the CA access back. Firm Admin with password."""
    r = await _admin_check(rid, user, body.password, "restore")
    b = await db.businesses.find_one({"id": r["client_id"], "archived.request_id": rid}, NO_ID) if r["status"] == "approved" and (r.get("decision") or {}).get("action_taken") == "archive" else None
    if not b:
        raise HTTPException(400, "Only an archived client can be restored")
    ms = b["archived"].get("memberships", [])
    for m in ms:
        await db.memberships.update_one({"user_id": m["user_id"], "business_id": m["business_id"]}, {"$setOnInsert": m}, upsert=True)
    await db.businesses.update_one({"id": b["id"]}, {"$unset": {"archived": ""}})
    await db.client_deletion_requests.update_one({"id": rid}, {"$set": {"restored": {"by": user["email"], "at": now_iso()}}})
    await audit("business", b["id"], "archive_restored", {**user, "business_id": b["id"]}, note=r["number"])
    await _notify(r, f"Client restored: {r['client_name']}", f"{escape(r['client_name'])} has been restored to your CA Clients list.")
    return {"ok": True, "memberships": len(ms)}


def dmy(d: str) -> str:
    return f"{d[8:10]}-{d[5:7]}-{d[:4]}"
