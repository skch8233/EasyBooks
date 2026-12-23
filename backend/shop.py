import os
import re
import secrets
from datetime import date, datetime, timedelta
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, EmailStr, Field, field_validator

from auth import ADMIN, SUPER, create_token, hash_password, verify_password
from billing import _rzp, new_key
from business import LIFETIME, OFFLINE_PLANS, create_business
from db import db, NO_ID, new_id, now_iso, audit, clean
from emailer import create_invoice, email_purchase
from licensing import OFFLINE, check_pc, offline_status, read_state, save_code, sign_code, trial_state, verify_code

router = APIRouter(prefix="/api")
OfflinePlan = Literal["offline_first", "offline_renewal", "offline_multi_first", "offline_multi_renewal", "offline_lifetime_single", "offline_lifetime_unlimited", "offline_updates"]
MACHINE_RE = re.compile(r"^[0-9A-F]{4}(-[0-9A-F]{4}){3}$")
GSTIN_RE = re.compile(r"^[0-3][0-9][A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")
KEY_RE = re.compile(r"^EB-[A-Z0-9]{4}-[A-Z0-9]{4}-[A-Z0-9]{4}-[A-Z0-9]{4}$")


class Buyer(BaseModel):
    plan: OfflinePlan
    name: str = Field(min_length=1, max_length=120)
    email: EmailStr
    phone: str = ""
    business_name: str = ""
    licence_key: str = ""
    gstin: str = Field(default="", max_length=15)
    referral_code: str = Field(default="", max_length=20)

    @field_validator("gstin")
    @classmethod
    def _gstin(cls, v: str) -> str:
        v = v.strip().upper()
        if v and not GSTIN_RE.match(v):
            raise ValueError("Enter a valid 15-character GSTIN (e.g. 27ABCDE1234F1Z5) or leave it blank")
        return v


class BindIn(BaseModel):
    key: str = Field(min_length=5, max_length=40)
    machine_id: str = Field(max_length=40)


class VerifyIn(BaseModel):
    razorpay_order_id: str
    razorpay_payment_id: str
    razorpay_signature: str


class DownloadIn(BaseModel):
    url: str = Field(min_length=8, max_length=2000)
    version: str = "1.0.0"
    size: str = ""
    notes: str = ""


class CodeIn(BaseModel):
    code: str


async def _existing(key: str, email: str = "") -> dict:
    lic = await db.offline_licences.find_one({"key": key.strip().upper()}, NO_ID)
    if not lic:
        raise HTTPException(404, "Offline licence key not found. Check the key from your first-year purchase.")
    return lic


def _pcs(lic: dict) -> list:
    if "machines" in lic:
        return lic["machines"] or []
    return [{"id": lic["machine_id"], "at": lic.get("bound_at")}] if lic.get("machine_id") else []


def _tier(lic: dict) -> str:
    return lic.get("tier") or OFFLINE_PLANS.get(lic.get("plan") or "offline_first", OFFLINE_PLANS["offline_first"])["tier"]


def _max_pcs(lic: dict) -> int:
    return lic.get("max_pcs") or (8 if _tier(lic) == "multi" else 1)


def _sign(lic: dict, mid: str | None) -> str | None:
    plan = lic.get("plan") or "offline_first"
    return sign_code({"k": lic["key"], "n": lic["name"], "b": lic["business_name"], "p": plan, "i": date.today().isoformat(), "e": lic["expires"],
                      "d": OFFLINE_PLANS[plan]["max_users"], "t": _tier(lic), "c": _max_pcs(lic), "m": mid}) if mid else None


def _single_code(lic: dict) -> str | None:
    pcs = _pcs(lic)
    return _sign(lic, pcs[0]["id"]) if len(pcs) == 1 else None


async def issue_offline(b: Buyer, source: str, payment_id: str = "") -> dict:
    today, plan = date.today(), OFFLINE_PLANS[b.plan]
    if plan.get("updates"):
        lic = await _existing(b.licence_key)
        if lic["expires"] != LIFETIME:
            raise HTTPException(400, "The update plan is for lifetime keys. For an annual key, buy the annual renewal.")
        start = max(today, date.fromisoformat(lic.get("updates_until") or today.isoformat()))
        upd = (start + timedelta(days=365)).isoformat()
        entry = {"plan": b.plan, "issued": now_iso(), "updates_until": upd, "source": source, "payment_id": payment_id}
        await db.offline_licences.update_one({"key": lic["key"]}, {"$set": {"updates_until": upd}, "$push": {"history": entry}})
    elif plan["renewal"] and (await _existing(b.licence_key))["expires"] == LIFETIME:
        raise HTTPException(400, "This is a lifetime key and never expires. Buy the yearly update plan to get new versions.")
    elif plan.get("lifetime"):
        upd = (today + timedelta(days=365)).isoformat()  # first year of updates is included
        entry = {"plan": b.plan, "issued": now_iso(), "expires": LIFETIME, "updates_until": upd, "source": source, "payment_id": payment_id}
        lic = {"key": new_key()}
        await db.offline_licences.insert_one({"id": new_id(), "key": lic["key"], "name": b.name, "email": b.email.lower(), "phone": b.phone, "gstin": b.gstin,
                                              "business_name": b.business_name or b.name, "plan": b.plan, "tier": plan["tier"], "max_pcs": plan["pcs"], "lifetime": True,
                                              "expires": LIFETIME, "updates_until": upd, "machines": [], "history": [entry], "created_at": now_iso()})
    if plan.get("updates") or plan.get("lifetime"):
        pass
    elif plan["renewal"]:
        lic = await _existing(b.licence_key)
        if _tier(lic) != plan["tier"]:
            want = "Multi-PC renewal" if _tier(lic) == "multi" else "Single-PC renewal"
            raise HTTPException(400, f"This key is a {_tier(lic).title()}-PC licence. Choose {want}.")
        start = max(today, date.fromisoformat(lic["expires"]))
        expires = (start + timedelta(days=365)).isoformat()
        entry = {"plan": b.plan, "issued": now_iso(), "expires": expires, "source": source, "payment_id": payment_id}
        await db.offline_licences.update_one({"key": lic["key"]}, {"$set": {"expires": expires, "plan": b.plan, "tier": plan["tier"], "max_pcs": plan["pcs"],
                                                                            "machines": _pcs(lic)}, "$push": {"history": entry}})
    else:
        entry = {"plan": b.plan, "issued": now_iso(), "expires": (today + timedelta(days=365)).isoformat(), "source": source, "payment_id": payment_id}
        lic = {"key": new_key()}
        await db.offline_licences.insert_one({"id": new_id(), "key": lic["key"], "name": b.name, "email": b.email.lower(), "phone": b.phone, "gstin": b.gstin,
                                              "business_name": b.business_name or b.name, "plan": b.plan, "tier": plan["tier"], "max_pcs": plan["pcs"],
                                              "expires": entry["expires"], "machines": [], "history": [entry], "created_at": now_iso()})
    lic = await _existing(lic["key"])
    code = _single_code(lic)
    inv = await create_invoice(buyer={"name": lic["name"], "business_name": lic["business_name"], "email": lic["email"], "phone": b.phone, "gstin": b.gstin or lic.get("gstin", "")},
                               item=plan["name"], base=plan["price"], licence_key=lic["key"], payment_id=payment_id, source=source)
    shown = "Lifetime (never expires)" if lic["expires"] == LIFETIME else lic["expires"]
    if lic.get("updates_until"):
        shown += f" - updates until {lic['updates_until']}"
    mail = await email_purchase(to=lic["email"], name=lic["name"], inv=inv, expires=shown, code=code, offline=True)
    await db.offline_licences.update_one({"key": lic["key"]}, {"$set": {"last_invoice": inv["number"], "last_email": mail}})
    pcs = _pcs(lic)
    return {"key": lic["key"], "code": code, "expires": lic["expires"], "lifetime": lic["expires"] == LIFETIME, "updates_until": lic.get("updates_until"), "plan": b.plan, "tier": plan["tier"], "max_pcs": plan["pcs"],
            "pcs_used": len(pcs), "name": lic["name"], "business_name": lic["business_name"], "machine_id": pcs[0]["id"] if len(pcs) == 1 else None,
            "invoice_no": inv["number"], "email_status": mail["status"], "email": lic["email"]}


@router.post("/shop/activate")
async def shop_activate(body: BindIn):
    mid = body.machine_id.strip().upper()
    if not MACHINE_RE.match(mid):
        raise HTTPException(400, "Enter the Machine ID exactly as shown on the Licence screen (XXXX-XXXX-XXXX-XXXX)")
    lic = await _existing(body.key)
    if lic["expires"] < date.today().isoformat():
        raise HTTPException(400, f"This licence expired on {lic['expires']}. Buy a renewal key first.")
    if "machines" not in lic:
        await db.offline_licences.update_one({"key": lic["key"], "machines": {"$exists": False}}, {"$set": {"machines": _pcs(lic)}})
    limit = _max_pcs(lic)
    if not any(p["id"] == mid for p in _pcs(lic)):
        res = await db.offline_licences.update_one(
            {"key": lic["key"], "machines.id": {"$ne": mid}, "$expr": {"$lt": [{"$size": "$machines"}, limit]}},
            {"$push": {"machines": {"id": mid, "at": now_iso()}}})
        lic = await _existing(body.key)
        if not res.modified_count and not any(p["id"] == mid for p in _pcs(lic)):
            msg = ("This licence is already activated on another computer. Each Single-PC key works on one PC only." if limit == 1
                   else f"This key is already active on all {limit} computers allowed.")
            raise HTTPException(409, msg + " Contact Hannusoft to move it to a new PC.")
    pcs = _pcs(lic)
    return {"key": lic["key"], "code": _sign(lic, mid), "expires": lic["expires"], "machine_id": mid, "name": lic["name"], "business_name": lic["business_name"],
            "tier": _tier(lic), "max_pcs": limit, "pcs_used": len(pcs)}


class ResetIn(BaseModel):
    machine_id: str = ""


@router.post("/platform/offline-licences/{key}/reset-pc")
async def reset_pc(key: str, body: ResetIn | None = None, user=Depends(SUPER)):
    lic = await _existing(key)
    mid = (body.machine_id if body else "").strip().upper()
    keep = [p for p in _pcs(lic) if mid and p["id"] != mid]
    await db.offline_licences.update_one({"key": lic["key"]}, {"$set": {"machines": keep, "machine_id": None, "code": None}})
    await audit("offline_licence", lic["key"], "reset_pc", user, note=f"removed {mid or 'all PCs'}")
    return {"ok": True, "pcs_used": len(keep)}


@router.post("/platform/offline-licences/{key}/resend")
async def resend(key: str, user=Depends(SUPER)):
    lic = await _existing(key)
    inv = await db.hs_invoices.find_one({"number": lic.get("last_invoice")}, NO_ID)
    if not inv:
        raise HTTPException(404, "No invoice found for this licence")
    mail = await email_purchase(to=lic["email"], name=lic["name"], inv=inv, expires=lic["expires"], code=_single_code(lic), offline=True)
    await db.offline_licences.update_one({"key": lic["key"]}, {"$set": {"last_email": mail}})
    if mail["status"] != "sent":
        raise HTTPException(502, "Email could not be sent. Try again later.")
    return mail


@router.post("/shop/order")
async def shop_order(b: Buyer):
    client, kid = _rzp()
    if not client:
        raise HTTPException(503, "Online payments are not enabled yet. Please contact Hannusoft to buy your key.")
    if OFFLINE_PLANS[b.plan]["renewal"]:
        if not KEY_RE.match(b.licence_key.strip().upper()):
            raise HTTPException(400, "Enter your existing offline licence key (EB-XXXX-XXXX-XXXX-XXXX)")
        await _existing(b.licence_key)
    plan = OFFLINE_PLANS[b.plan]
    try:
        order = client.order.create({"amount": int(round(plan["total"] * 100)), "currency": "INR",
                                     "receipt": f"ebo_{int(datetime.now().timestamp())}", "payment_capture": 1, "notes": {"plan": b.plan, "email": b.email}})
    except Exception as exc:
        raise HTTPException(502, f"Payment gateway error: {exc}")
    await db.shop_orders.insert_one({"id": new_id(), "order_id": order["id"], "buyer": b.model_dump(), "amount": plan["total"], "status": "created", "created_at": now_iso()})
    return {"order_id": order["id"], "amount": order["amount"], "currency": "INR", "key_id": kid, "plan": plan}


@router.post("/shop/verify")
async def shop_verify(body: VerifyIn):
    client, _ = _rzp()
    if not client:
        raise HTTPException(503, "Online payments are not enabled")
    o = await db.shop_orders.find_one({"order_id": body.razorpay_order_id}, NO_ID)
    if not o:
        raise HTTPException(404, "Order not found")
    if o["status"] == "paid":
        return o["result"]
    try:
        client.utility.verify_payment_signature(body.model_dump())
    except Exception:
        raise HTTPException(400, "Payment verification failed")
    res = await db.shop_orders.update_one({"order_id": body.razorpay_order_id, "status": "created"}, {"$set": {"status": "processing"}})
    if not res.modified_count:
        raise HTTPException(409, "Payment is being processed, refresh in a moment")
    try:
        result = await issue_offline(Buyer(**o["buyer"]), "payment", body.razorpay_payment_id)
    except Exception:
        await db.shop_orders.update_one({"order_id": body.razorpay_order_id}, {"$set": {"status": "created"}})
        raise HTTPException(500, "Payment received but the key could not be issued. Retry or contact Hannusoft with your payment ID.")
    await db.shop_orders.update_one({"order_id": body.razorpay_order_id}, {"$set": {"status": "paid", "payment_id": body.razorpay_payment_id, "result": result}})
    await _offline_referral(Buyer(**o["buyer"]), "offline payment", body.razorpay_payment_id, result["key"])
    return result


@router.get("/shop/download")
async def download_info():
    d = await db.app_releases.find_one({"id": "offline-windows"}, NO_ID)
    if d:
        return clean(d)
    url = os.environ.get("OFFLINE_DOWNLOAD_URL", "").strip()
    return {"url": url, "version": "Latest", "size": "", "notes": "Auto-built on GitHub", "updated_at": None} if url else {"url": None}


@router.put("/platform/download")
async def set_download(body: DownloadIn, user=Depends(SUPER)):
    if not body.url.startswith(("https://", "http://")):
        raise HTTPException(400, "Enter a full download link starting with https://")
    await db.app_releases.update_one({"id": "offline-windows"}, {"$set": {**body.model_dump(), "updated_at": now_iso()}}, upsert=True)
    return await download_info()


@router.get("/platform/offline-licences")
async def list_offline(user=Depends(SUPER)):
    rows = await db.offline_licences.find({}, {**NO_ID, "history": 0}).sort("created_at", -1).to_list(2000)
    return [{**clean(r), "machines": _pcs(r), "tier": _tier(r), "max_pcs": _max_pcs(r)} for r in rows]


@router.post("/platform/offline-licences")
async def manual_offline(b: Buyer, user=Depends(SUPER)):
    res = await issue_offline(b, "manual")
    await audit("offline_licence", res["key"], "issue", user, note=f"{b.plan} till {res['expires']}")
    await _offline_referral(b, "offline manual sale", res["key"], res["key"])
    return res


async def _offline_referral(b: Buyer, source: str, ref: str, key: str):
    """Only a brand-new customer's first offline purchase counts: no renewals, no existing online users or earlier licence holders."""
    import referrals
    email = b.email.lower()
    if OFFLINE_PLANS[b.plan]["renewal"] or await db.users.find_one({"email": email}) or await db.offline_licences.find_one({"email": email, "key": {"$ne": key}}):
        return
    if b.referral_code.strip():
        await referrals.attribute(b.referral_code, {"email": email, "name": b.name}, None, regsec_mobile(b.phone))
    await referrals.on_paid_offline(email, source, ref)


def regsec_mobile(p: str) -> str:
    from regsec import norm_mobile
    return norm_mobile(p)


# ---- endpoints used inside the installed offline app ----
@router.get("/offline/status")
async def offline_app_status():
    users = await db.users.count_documents({})
    return {"offline": OFFLINE, "has_users": users > 0, **(offline_status() if OFFLINE else {})}


LOCK_ID = "startup_password"


class UnlockIn(BaseModel):
    password: str = ""


class LockSetIn(BaseModel):
    current_password: str = ""
    new_password: str = ""


class LockResetIn(BaseModel):
    licence_key: str = ""
    recovery_code: str = Field(min_length=4, max_length=40)
    new_password: str = ""


def _recovery() -> str:
    a = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    return "-".join("".join(secrets.choice(a) for _ in range(4)) for _ in range(4))


def _norm(code: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", code.upper())


async def _lock() -> Optional[dict]:
    return await db.offline_lock.find_one({"id": LOCK_ID}, NO_ID)


async def _guard(lock: dict):
    if lock.get("wait_until", "") > datetime.now().isoformat():
        raise HTTPException(429, "Too many wrong tries. Wait one minute and try again.")


async def _failed(lock: dict, msg: str):
    n = lock.get("fails", 0) + 1
    upd = {"fails": 0, "wait_until": (datetime.now() + timedelta(minutes=1)).isoformat()} if n >= 5 else {"fails": n}
    await db.offline_lock.update_one({"id": LOCK_ID}, {"$set": upd})
    raise HTTPException(403, msg)


def _check_new(pw: str):
    if len(pw) < 4:
        raise HTTPException(400, "Password must be at least 4 characters")


async def _set_lock(pw: str) -> str:
    code = _recovery()
    await db.offline_lock.update_one({"id": LOCK_ID}, {"$set": {"id": LOCK_ID, "password_hash": hash_password(pw), "recovery_hash": hash_password(_norm(code)),
                                                              "set_at": now_iso(), "fails": 0, "wait_until": ""}}, upsert=True)
    return code


@router.post("/offline/session")
async def offline_session(body: Optional[UnlockIn] = None):
    """Offline app opens straight to the books unless the owner switched on a start-up password (127.0.0.1 only)."""
    if not OFFLINE:
        raise HTTPException(404, "Not found")
    lock = await _lock()
    if lock:
        await _guard(lock)
        if not body or not body.password:
            raise HTTPException(403, "PASSWORD_REQUIRED")
        if not verify_password(body.password, lock["password_hash"]):
            await _failed(lock, "Wrong password. Try again, or use Forgot password.")
        await db.offline_lock.update_one({"id": LOCK_ID}, {"$set": {"fails": 0}})
    user = await db.users.find_one({"active": True, "role": "admin"}, NO_ID, sort=[("created_at", 1)])
    if user:
        trial_state(has_data=True)
    else:
        email = "owner@easybooks.offline"
        biz = await create_business("My Business", email)
        user = {"id": new_id(), "business_id": biz["id"], "name": "Owner", "email": email, "role": "admin", "active": True,
                "password_hash": hash_password(secrets.token_urlsafe(24)), "created_at": now_iso()}
        await db.users.insert_one(user)
        trial_state()
    user = clean(user)
    return {"token": create_token(user), "user": user}


@router.get("/offline/password")
async def offline_lock_status():
    if not OFFLINE:
        raise HTTPException(404, "Not found")
    lock = await _lock()
    return {"enabled": bool(lock), "set_at": lock.get("set_at") if lock else None, "needs_licence_key": bool(read_state().get("code"))}


@router.post("/offline/password")
async def offline_lock_set(body: LockSetIn, user=Depends(ADMIN)):
    if not OFFLINE:
        raise HTTPException(404, "Not found")
    lock = await _lock()
    if lock:
        await _guard(lock)
        if not verify_password(body.current_password, lock["password_hash"]):
            await _failed(lock, "Current password is wrong")
    _check_new(body.new_password)
    code = await _set_lock(body.new_password)
    await audit("offline_lock", LOCK_ID, "change" if lock else "enable", user, note="Start-up password " + ("changed" if lock else "switched on"))
    return {"enabled": True, "recovery_code": code}


@router.post("/offline/password/off")
async def offline_lock_off(body: LockSetIn, user=Depends(ADMIN)):
    if not OFFLINE:
        raise HTTPException(404, "Not found")
    lock = await _lock()
    if not lock:
        return {"enabled": False}
    await _guard(lock)
    if not verify_password(body.current_password, lock["password_hash"]):
        await _failed(lock, "Current password is wrong")
    await db.offline_lock.delete_one({"id": LOCK_ID})
    await audit("offline_lock", LOCK_ID, "disable", user, note="Start-up password switched off")
    return {"enabled": False}


@router.post("/offline/password/reset")
async def offline_lock_reset(body: LockResetIn):
    """Forgot start-up password: licence key + one-time recovery code, no internet needed."""
    if not OFFLINE:
        raise HTTPException(404, "Not found")
    lock = await _lock()
    if not lock:
        raise HTTPException(400, "No start-up password is set on this computer")
    await _guard(lock)
    st = read_state()
    if st.get("code"):
        try:
            k = verify_code(st["code"]).get("k", "")
        except ValueError:
            k = ""
        if k and body.licence_key.strip().upper() != k.upper():
            await _failed(lock, "Licence key or recovery code is wrong")
    if not verify_password(_norm(body.recovery_code), lock["recovery_hash"]):
        await _failed(lock, "Licence key or recovery code is wrong")
    _check_new(body.new_password)
    code = await _set_lock(body.new_password)
    await audit("offline_lock", LOCK_ID, "reset", {"name": "Owner", "email": "offline"}, note="Start-up password reset with recovery code")
    return {"enabled": True, "recovery_code": code}


@router.post("/offline/licence")
async def offline_activate(body: CodeIn, user=Depends(ADMIN)):
    if not OFFLINE:
        raise HTTPException(400, "Only available in the offline version")
    try:
        p = verify_code(body.code)
    except ValueError:
        raise HTTPException(400, "Invalid activation code. Copy the full code starting with EBOL1.")
    try:
        check_pc(p)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    if p["e"] < (trial_state().get("effective_today") or date.today().isoformat()):
        raise HTTPException(400, f"This activation code expired on {p['e']}. Buy a renewal key.")
    save_code(body.code)
    await audit("offline_licence", p["k"], "activate", user, note=f"valid till {p['e']}")
    return offline_status()
