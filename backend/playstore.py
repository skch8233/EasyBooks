"""Round 48: Play Store (TWA) support: Digital Asset Links, account deletion requests."""
import json
import re
from pathlib import Path
from typing import Literal, Optional

import requests
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, EmailStr, Field
from starlette.concurrency import run_in_threadpool

from db import NO_ID, audit, db, new_id, now_iso
from emailer import site_url
from regsec import LIMITS, _limit, client_ip
from superadmin import SUPER

router = APIRouter(prefix="/api")
PACKAGE = "com.hannusoft.easytallybooks"
FP_RE = re.compile(r"^([0-9A-F]{2}:){31}[0-9A-F]{2}$")
STATIC = Path(__file__).resolve().parents[1] / "frontend" / "public" / ".well-known" / "assetlinks.json"
LIMITS.setdefault("delete_req_ip", (5, 3600))


def assetlinks(fps: list) -> list:
    return [{"relation": ["delegate_permission/common.handle_all_urls"],
             "target": {"namespace": "android_app", "package_name": PACKAGE, "sha256_cert_fingerprints": fps}}]


async def _fps() -> list:
    return ((await db.platform_settings.find_one({"_id": "play_store"})) or {}).get("sha256", [])


@router.get("/public/assetlinks.json")
async def public_assetlinks():
    return assetlinks(await _fps())


class PlayIn(BaseModel):
    sha256: list[str] = Field(default_factory=list, max_length=4)


def _write_static(fps: list) -> bool:
    if not STATIC.parent.is_dir():
        return False
    STATIC.write_text(json.dumps(assetlinks(fps), indent=2) + "\n")
    return True


def _live() -> dict:
    url = site_url().rstrip("/") + "/.well-known/assetlinks.json"
    try:
        r = requests.get(url, timeout=10)
        data = r.json()
        return {"url": url, "ok": True, "fingerprints": data[0]["target"]["sha256_cert_fingerprints"]}
    except Exception:
        return {"url": url, "ok": False, "fingerprints": []}


@router.get("/platform/play-store")
async def get_play(user=Depends(SUPER)):
    return {"package": PACKAGE, "sha256": await _fps(), "live": await run_in_threadpool(_live)}


@router.put("/platform/play-store")
async def put_play(body: PlayIn, user=Depends(SUPER)):
    fps = []
    for f in body.sha256:
        f = f.strip().upper().replace(" ", "")
        if not f:
            continue
        if not FP_RE.fullmatch(f):
            raise HTTPException(400, "Fingerprint must be 32 pairs like AB:CD:...:EF (copy 'SHA-256 certificate fingerprint' from Play Console > App integrity)")
        fps.append(f)
    await db.platform_settings.update_one({"_id": "play_store"}, {"$set": {"sha256": fps, "updated_at": now_iso()}}, upsert=True)
    written = await run_in_threadpool(_write_static, fps)
    await audit("platform", "", "play_store", user, note=f"{len(fps)} signing fingerprint(s) saved")
    return {"package": PACKAGE, "sha256": fps, "file_updated": written}


class DeleteReqIn(BaseModel):
    name: str = Field(..., min_length=2, max_length=100)
    email: EmailStr
    phone: str = Field("", max_length=20)
    business_name: str = Field("", max_length=150)
    scope: Literal["account", "account_and_data"] = "account_and_data"
    reason: str = Field("", max_length=1000)


@router.post("/public/delete-account-request")
async def delete_request(body: DeleteReqIn, request: Request):
    await _limit("delete_req_ip", client_ip(request))
    email = body.email.lower()
    if await db.account_deletion_requests.find_one({"email": email, "status": "pending"}):
        return {"ok": True, "already": True}
    doc = {"id": new_id(), **body.model_dump(), "email": email, "status": "pending", "created_at": now_iso(),
           "has_account": bool(await db.users.find_one({"email": email}, {"_id": 1}))}
    await db.account_deletion_requests.insert_one({**doc})
    try:
        from emailer import send_email
        await send_email(to=email, subject="We received your account deletion request - EASYTALLY BOOKS",
                         html=f"<p>Dear {body.name},</p><p>We have received your request to delete your EASYTALLY BOOKS account. Our team will verify it with you and complete it within 30 days.</p>"
                              "<p>Accounting records (vouchers, invoices, ledgers) are kept for 8 years as required by Indian law (Companies Act s.128, CGST Act s.36, Income Tax Act). They are not used for any other purpose and are erased after that period.</p>"
                              "<p>If you did not ask for this, reply to this email or write to support@hannusoft.com.</p><p>Team Hannusoft</p>")
    except Exception:
        pass
    return {"ok": True}


@router.get("/platform/account-deletions")
async def list_deletions(status: Optional[str] = None, user=Depends(SUPER)):
    q = {"status": status} if status else {}
    rows = await db.account_deletion_requests.find(q, NO_ID).sort("created_at", -1).to_list(300)
    return [{k: v for k, v in r.items() if k != "_id"} for r in rows]


class DeletionAct(BaseModel):
    status: Literal["done", "rejected", "pending"]
    note: str = Field("", max_length=500)


@router.post("/platform/account-deletions/{rid}")
async def act_deletion(rid: str, body: DeletionAct, user=Depends(SUPER)):
    r = await db.account_deletion_requests.find_one_and_update({"id": rid}, {"$set": {"status": body.status, "note": body.note, "handled_by": user["email"], "handled_at": now_iso()}}, projection=NO_ID)
    if not r:
        raise HTTPException(404, "Request not found")
    await audit("platform", "", "account_deletion", user, note=f"{r['email']} -> {body.status}")
    return {"ok": True}
