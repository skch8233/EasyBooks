import hashlib
import logging
import os
import secrets
from datetime import datetime, timezone, timedelta
from html import escape

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, EmailStr, Field

from auth import hash_password
from db import db, NO_ID, audit, now_iso
from emailer import send_email, site_url

router = APIRouter(prefix="/api/auth")
logger = logging.getLogger(__name__)
TTL_MIN = 60
OK_MSG = "If an account exists for this email, we have sent a reset link. Check your inbox and spam folder."


def _h(t: str) -> str:
    return hashlib.sha256(t.encode()).hexdigest()


class ForgotIn(BaseModel):
    email: EmailStr


class ResetIn(BaseModel):
    token: str = Field(min_length=20, max_length=200)
    new_password: str


def _html(name: str, link: str) -> str:
    return (f"<div style='font-family:Arial,sans-serif;max-width:520px'><h2>EASYTALLY BOOKS</h2><p>Hello {escape(name)},</p>"
            "<p>We received a request to reset the password for your EASYTALLY BOOKS account.</p>"
            f"<p><a href='{escape(link)}' style='display:inline-block;background:#059669;color:#fff;padding:12px 20px;border-radius:8px;text-decoration:none'>Set a new password</a></p>"
            f"<p>This link works once and expires in {TTL_MIN} minutes. If you did not ask for this, ignore this email; your password stays the same.</p>"
            "<p style='color:#64748b;font-size:12px'>A product of Hannusoft Private Limited</p></div>")


@router.post("/forgot-password")
async def forgot(body: ForgotIn):
    if os.environ.get("OFFLINE_MODE") == "1":
        raise HTTPException(404, "Not found")
    email = body.email.lower()
    user = await db.users.find_one({"email": email, "active": {"$ne": False}}, NO_ID)
    if not user or user.get("demo"):
        return {"ok": True, "message": OK_MSG}
    now = datetime.now(timezone.utc)
    if await db.password_reset_tokens.count_documents({"user_id": user["id"], "created_at": {"$gt": now - timedelta(hours=1)}}) >= 3:
        return {"ok": True, "message": OK_MSG}
    base = site_url()
    if not base:
        logger.error("PUBLIC_APP_URL not set; reset link for %s not sent", email)
        return {"ok": True, "message": OK_MSG}
    token = secrets.token_urlsafe(32)
    await db.password_reset_tokens.insert_one({"token_hash": _h(token), "user_id": user["id"], "used": False,
                                               "created_at": now, "expires_at": now + timedelta(minutes=TTL_MIN)})
    try:
        await send_email(to=email, subject="Reset your EASYTALLY BOOKS password", html=_html(user.get("name") or "there", f"{base}/reset-password?token={token}"))
    except HTTPException as exc:
        await db.password_reset_tokens.delete_one({"token_hash": _h(token)})
        logger.error("reset email failed for %s: %s", email, exc.detail)
    return {"ok": True, "message": OK_MSG}


@router.post("/reset-password")
async def reset(body: ResetIn):
    from regsec import check_password
    check_password(body.new_password)
    now = datetime.now(timezone.utc)
    doc = await db.password_reset_tokens.find_one_and_update(
        {"token_hash": _h(body.token), "used": False, "expires_at": {"$gt": now}}, {"$set": {"used": True, "used_at": now}})
    if not doc:
        raise HTTPException(400, "This reset link is invalid, already used or expired. Ask for a new one.")
    user = await db.users.find_one({"id": doc["user_id"]}, NO_ID)
    if not user or user.get("active") is False:
        raise HTTPException(400, "This account is disabled. Contact your admin.")
    await db.users.update_one({"id": user["id"]}, {"$set": {"password_hash": hash_password(body.new_password), "pw_changed_at": now_iso()}, "$inc": {"pw_version": 1}})
    await db.password_reset_tokens.update_many({"user_id": user["id"], "used": False}, {"$set": {"used": True}})
    await db.login_attempts.delete_many({"identifier": user["email"]})
    await audit("user", user["id"], "password_reset", {**user, "business_id": user["business_id"]}, note="Password reset by email link")
    return {"ok": True}
