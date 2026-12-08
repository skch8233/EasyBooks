import os
import re
from datetime import datetime, timezone, timedelta
from typing import Literal, Optional

import bcrypt
import jwt
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, EmailStr

from db import db, NO_ID, new_id, now_iso, audit, clean
from business import get_business, status_of, create_business

ALG = "HS256"
Role = Literal["admin", "accountant", "project_manager", "data_entry", "viewer"]
router = APIRouter(prefix="/api/auth")
users_router = APIRouter(prefix="/api/users")


def hash_password(p: str) -> str:
    return bcrypt.hashpw(p.encode(), bcrypt.gensalt()).decode()


def verify_password(p: str, h: str) -> bool:
    return bcrypt.checkpw(p.encode(), h.encode())


def create_token(user: dict, bid: Optional[str] = None, support: bool = False) -> str:
    payload = {"sub": user["id"], "email": user["email"], "type": "access",
               "exp": datetime.now(timezone.utc) + timedelta(hours=2 if support else 12)}
    if bid:
        payload["bid"] = bid
    if support:
        payload["sv"] = True
    return jwt.encode(payload, os.environ["JWT_SECRET"], algorithm=ALG)


async def get_current_user(request: Request) -> dict:
    header = request.headers.get("Authorization", "")
    token = header[7:] if header.startswith("Bearer ") else request.cookies.get("access_token")
    if not token:
        raise HTTPException(401, "Not authenticated")
    try:
        payload = jwt.decode(token, os.environ["JWT_SECRET"], algorithms=[ALG])
    except jwt.ExpiredSignatureError:
        raise HTTPException(401, "Session expired, please login again")
    except jwt.InvalidTokenError:
        raise HTTPException(401, "Invalid token")
    user = await db.users.find_one({"id": payload["sub"]}, {**NO_ID, "password_hash": 0})
    if not user or not user.get("active", True):
        raise HTTPException(401, "User not found or disabled")
    bid = payload.get("bid")
    if bid and bid != user["business_id"]:
        m = await db.memberships.find_one({"user_id": user["id"], "business_id": bid}, NO_ID)
        if not m and not (payload.get("sv") and user.get("is_superadmin")):
            raise HTTPException(401, "Your access to that client business was removed. Please sign in again.")
        user = {**user, "home_business_id": user["business_id"], "home_role": user["role"], "business_id": bid,
                "role": m["role"] if m else "viewer", **({} if m else {"support_view": True})}
    if not user.get("is_superadmin") and request.url.path not in UNLOCKED_PATHS:
        st = status_of(await get_business(user["business_id"]) or {})
        if st.get("locked"):
            msg = "This account is suspended - Contact Support" if st["status"] == "suspended" else "Subscription Expired - Contact Support to Renew"
            raise HTTPException(423, msg)
    return user


UNLOCKED_PATHS = {"/api/auth/me", "/api/financial-years", "/api/billing/status", "/api/billing/plans", "/api/billing/order",
                  "/api/billing/verify", "/api/billing/payments", "/api/licences", "/api/settings", "/api/industry", "/api/ca/businesses", "/api/ca/switch"}


def require_roles(*roles, write=False):
    async def dep(user=Depends(get_current_user)):
        if user["role"] not in roles:
            raise HTTPException(403, "You do not have permission for this action")
        if write and status_of(await get_business(user["business_id"]))["status"] == "expired":
            raise HTTPException(402, "Your free trial / subscription has expired. Books are read-only until you renew from Subscription.")
        return user
    return dep


async def super_admin(user=Depends(get_current_user)):
    if not user.get("is_superadmin"):
        raise HTTPException(403, "Platform admin only")
    return user


ANY = get_current_user
WRITE = require_roles("admin", "accountant", write=True)
ADMIN = require_roles("admin")
ADMIN_WRITE = require_roles("admin", write=True)
SUPER = super_admin


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class UserIn(BaseModel):
    name: str
    email: EmailStr
    password: str
    role: Role = "accountant"


class UserUpdate(BaseModel):
    name: Optional[str] = None
    role: Optional[Role] = None
    active: Optional[bool] = None
    password: Optional[str] = None


class SignupIn(BaseModel):
    business_name: str
    name: str
    email: EmailStr
    password: str
    phone: str = ""
    state: str = ""
    gstin: str = ""
    industry_type: Literal["retail", "college", "hospital", "wholesale", "services", "construction", "manufacturing"]
    industry_mode: Literal["billing", "complete"] = "complete"


class PasswordChange(BaseModel):
    current_password: str
    new_password: str


@router.post("/login")
async def login(body: LoginIn, request: Request):
    email = body.email.lower()
    ident = email
    att = await db.login_attempts.find_one({"identifier": ident})
    if att and att.get("count", 0) >= 5 and att.get("locked_until", "") > now_iso():
        raise HTTPException(429, "Too many failed attempts. Try again in 15 minutes.")
    user = await db.users.find_one({"email": email}, NO_ID)
    if not user or not verify_password(body.password, user["password_hash"]) or not user.get("active", True):
        count = (att.get("count", 0) if att else 0) + 1
        locked = (datetime.now(timezone.utc) + timedelta(minutes=15)).isoformat()
        await db.login_attempts.update_one({"identifier": ident}, {"$set": {"count": count, "locked_until": locked}}, upsert=True)
        raise HTTPException(401, "Invalid email or password")
    await db.login_attempts.delete_many({"identifier": ident})
    return {"token": create_token(user), "user": clean(user)}


@router.post("/signup")
async def signup(body: SignupIn):
    email = body.email.lower()
    if not body.business_name.strip() or not body.name.strip():
        raise HTTPException(400, "Business name and your name are required")
    if len(body.password) < 6:
        raise HTTPException(400, "Password must be at least 6 characters")
    if await db.users.find_one({"email": email}):
        raise HTTPException(400, "An account with this email already exists. Please sign in.")
    if os.environ.get("OFFLINE_MODE") == "1" and await db.users.count_documents({}):
        raise HTTPException(403, "This offline installation is already set up. Ask the admin to add users.")
    if body.gstin.strip() and not re.match(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$", body.gstin.strip().upper()):
        raise HTTPException(400, "Invalid GSTIN format")
    biz = await create_business(body.business_name, email, body.phone, body.state, body.gstin.strip().upper(), body.industry_type, body.industry_mode)
    import ca_membership
    no_trial = os.environ.get("OFFLINE_MODE") != "1" and await ca_membership.used_trial(email)
    if no_trial:
        await db.businesses.update_one({"id": biz["id"]}, {"$set": {"trial_ends": now_iso(), "trial_blocked": "email already used a CA trial"}})
    user = {"id": new_id(), "business_id": biz["id"], "name": body.name.strip(), "email": email, "role": "admin",
            "active": True, "password_hash": hash_password(body.password), "created_at": now_iso()}
    await db.users.insert_one(user)
    user = clean(user)
    await audit("business", biz["id"], "signup", user, note="No new trial: this email already used a CA trial" if no_trial else "30-day free trial started")
    return {"token": create_token(user), "user": user}


@router.get("/me")
async def me(user=Depends(ANY)):
    return clean(user)


@router.post("/logout")
async def logout(user=Depends(ANY)):
    return {"ok": True}


@router.post("/change-password")
async def change_password(body: PasswordChange, user=Depends(ANY)):
    doc = await db.users.find_one({"id": user["id"]})
    if not verify_password(body.current_password, doc["password_hash"]):
        raise HTTPException(400, "Current password is incorrect")
    if len(body.new_password) < 6:
        raise HTTPException(400, "Password must be at least 6 characters")
    await db.users.update_one({"id": user["id"]}, {"$set": {"password_hash": hash_password(body.new_password)}})
    return {"ok": True}


@users_router.get("")
async def list_users(user=Depends(ADMIN)):
    users = await db.users.find({"business_id": user["business_id"]}, {**NO_ID, "password_hash": 0}).sort("created_at", 1).to_list(500)
    return clean(users)


@users_router.post("")
async def create_user(body: UserIn, user=Depends(ADMIN_WRITE)):
    email = body.email.lower()
    if await db.users.find_one({"email": email}):
        raise HTTPException(400, "A user with this email already exists")
    if len(body.password) < 6:
        raise HTTPException(400, "Password must be at least 6 characters")
    await check_user_limit(user["business_id"])
    doc = {"id": new_id(), "business_id": user["business_id"], "name": body.name, "email": email, "role": body.role, "active": True,
           "password_hash": hash_password(body.password), "created_at": now_iso()}
    await db.users.insert_one(doc)
    await audit("user", doc["id"], "create", user, after={"email": email, "role": body.role})
    return clean(doc)


@users_router.put("/{uid}")
async def update_user(uid: str, body: UserUpdate, user=Depends(ADMIN_WRITE)):
    target = await db.users.find_one({"id": uid, "business_id": user["business_id"]}, {**NO_ID, "password_hash": 0})
    if not target:
        raise HTTPException(404, "User not found")
    if uid == user["id"] and (body.role not in (None, "admin") or body.active is False):
        raise HTTPException(400, "You cannot demote or disable your own account")
    if body.active and not target.get("active", True):
        await check_user_limit(user["business_id"])
    upd = {k: v for k, v in body.model_dump().items() if v is not None and k != "password"}
    if body.password:
        if len(body.password) < 6:
            raise HTTPException(400, "Password must be at least 6 characters")
        upd["password_hash"] = hash_password(body.password)
    await db.users.update_one({"id": uid}, {"$set": upd})
    await audit("user", uid, "update", user, before=target, after={k: v for k, v in upd.items() if k != "password_hash"})
    updated = await db.users.find_one({"id": uid}, {**NO_ID, "password_hash": 0})
    return clean(updated)


async def check_user_limit(bid: str):
    limit = status_of(await get_business(bid))["max_users"]
    if await db.users.count_documents({"business_id": bid, "active": True}) >= limit:
        raise HTTPException(400, f"Your plan allows {limit} active users. Upgrade your plan to add more users.")


async def seed_admin():
    email = os.environ["ADMIN_EMAIL"].lower()
    if not await db.users.find_one({"email": email}):
        biz = await create_business("EASYTALLY BOOKS Demo", email)
        await db.users.insert_one({"id": new_id(), "business_id": biz["id"], "name": "Admin", "email": email, "role": "admin",
                                   "active": True, "is_superadmin": True,
                                   "password_hash": hash_password(os.environ["ADMIN_PASSWORD"]), "created_at": now_iso()})
    await db.users.update_one({"email": email}, {"$set": {"is_superadmin": True}})
