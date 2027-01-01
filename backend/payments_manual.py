"""Round 46: company payment details, manual UPI/NEFT payments verified by Super Admin, launch offer for the first paid users."""
import re
from typing import Literal, Optional

import secrets

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import Response
from starlette.concurrency import run_in_threadpool
from pydantic import BaseModel, EmailStr, Field

from auth import ANY, ADMIN
from business import OFFLINE_PLANS, PLANS
from db import NO_ID, audit, db, new_id, now_iso
from regsec import _limit, client_ip
from superadmin import SUPER

router = APIRouter(prefix="/api")
GST = 0.18
DETAILS = {"holder": "Hannusoft Private Limited", "bank": "YES BANK Ltd.", "branch": "Indirapuram: GR FLR, BG 16,17, Aditya City Center, Plot No 3, Vaibhav Khand, Indirapuram, Ghaziabad, Uttar Pradesh 201012",
           "account_type": "Current", "account_no": "012761900008406", "ifsc": "YESB0000127", "upi_id": "yespay.bizsbiz328266@yesbankltd"}
OLD_UPI = ("yespay.mabs0127619IKIT8406@yesbankltd",)
QR_PATH = "/pay/yesbank-upi-qr.jpg"
OFFER = {"enabled": True, "limit": 2000, "year": 4000, "two_year": 6000, "multi_year": 6000, "multi_two_year": 9000}


async def details() -> dict:
    d = await db.platform_settings.find_one({"_id": "payment_details"}) or {}
    return {**DETAILS, **{k: v for k, v in d.items() if k != "_id"}}


async def offer() -> dict:
    o = {**OFFER, **{k: v for k, v in (await db.platform_settings.find_one({"_id": "launch_offer"}) or {}).items() if k != "_id"}}
    online = await db.subscription_ledger.distinct("business_id", {"amount": {"$gt": 0}})
    offline = await db.manual_payments.distinct("email", {"kind": "offline", "status": "approved"})
    used = len(online) + len(offline)
    o.update(used=used, left=max(o["limit"] - used, 0))
    o["active"] = bool(o["enabled"]) and o["left"] > 0
    return o


async def migrate_upi() -> int:
    r = await db.platform_settings.update_one({"_id": "payment_details", "upi_id": {"$in": list(OLD_UPI)}}, {"$set": {"upi_id": DETAILS["upi_id"]}})
    return r.modified_count


def _pay_block(d: dict) -> str:
    from html import escape
    from emailer import site_url
    base = site_url()
    img = f'<p><img src="{base}{QR_PATH}" alt="YES BANK UPI QR" width="220" style="width:220px;height:auto"></p>' if base.startswith("https://") else ""
    return (f"<p><b>Pay to {escape(d['holder'])}</b><br>UPI ID: <b>{escape(d['upi_id'])}</b><br>{escape(d['bank'])}, A/c {escape(d['account_no'])}, IFSC {escape(d['ifsc'])}</p>{img}")


@router.get("/public/payment-details")
async def public_details():
    return {**(await details()), "offer": await offer()}


class DetailsIn(BaseModel):
    holder: str = Field(..., min_length=2, max_length=120)
    bank: str = Field(..., min_length=2, max_length=80)
    branch: str = Field("", max_length=300)
    account_type: str = Field("Current", max_length=30)
    account_no: str = Field(..., min_length=6, max_length=20)
    ifsc: str
    upi_id: str = Field(..., max_length=80)


@router.put("/platform/payment-details")
async def save_details(body: DetailsIn, user=Depends(SUPER)):
    d = body.model_dump()
    d["ifsc"] = d["ifsc"].strip().upper()
    errs = []
    if not re.fullmatch(r"[A-Z]{4}0[A-Z0-9]{6}", d["ifsc"]):
        errs.append("IFSC must be 11 characters like YESB0000127")
    if not d["account_no"].isdigit():
        errs.append("Account number should have digits only")
    if not re.fullmatch(r"[A-Za-z0-9._-]{2,}@[A-Za-z0-9.-]{2,}", d["upi_id"].strip()):
        errs.append("UPI ID must look like name@bank")
    if errs:
        raise HTTPException(400, "; ".join(errs))
    await db.platform_settings.update_one({"_id": "payment_details"}, {"$set": d}, upsert=True)
    await audit("platform", "payment_details", "update", user)
    return await details()


class OfferIn(BaseModel):
    enabled: bool
    limit: int = Field(..., ge=0, le=1000000)


@router.put("/platform/launch-offer")
async def save_offer(body: OfferIn, user=Depends(SUPER)):
    await db.platform_settings.update_one({"_id": "launch_offer"}, {"$set": body.model_dump()}, upsert=True)
    await audit("platform", "launch_offer", "update", user, note=str(body.model_dump()))
    return await offer()


async def offer_plan(p: dict) -> dict:
    o = await offer()
    if not (o["active"] and p.get("industry") and p.get("mode") not in ("billing", "addon")):
        return p
    base = o["multi_year" if p.get("tier") == "multi" else "year"]
    gst = round(base * 0.18, 2)
    return {**p, "price": base, "gst": gst, "total": round(base + gst, 2), "launch_offer": True, "regular_price": p["price"]}


async def quote(kind: str, plan: str, years: int) -> dict:
    if kind == "ai_credits":
        from voice import settings as voice_settings
        p = next((x for x in (await voice_settings())["packs"] if x["key"] == plan), None)
        if not p:
            raise HTTPException(400, "Choose an AI credit pack")
        gst = round(p["price"] * GST)
        return {"plan": plan, "name": f"{p['credits']:,} AI credits (Voice Accounting)", "base": p["price"], "gst": gst, "total": p["price"] + gst, "years": 1, "credits": p["credits"]}
    if kind == "offline":
        p = OFFLINE_PLANS.get(plan)
        if not p:
            raise HTTPException(400, "Choose an offline plan")
        base, name = p["price"], p["name"]
    else:
        p = PLANS.get(plan)
        if not p or not p.get("industry") or p.get("mode") == "addon":
            raise HTTPException(400, "Choose one of the industry plans")
        o = await offer()
        if o["active"] and p["mode"] != "billing":
            multi = p["tier"] == "multi"
            base = o[("multi_" if multi else "") + ("two_year" if years == 2 else "year")]
            name = f"{p['name']} - launch offer, {years} year{'s' if years > 1 else ''}"
        else:
            base, name = p["price"] * years, f"{p['name']} - {years} year{'s' if years > 1 else ''}"
    gst = round(base * GST)
    return {"plan": plan, "name": name, "base": base, "gst": gst, "total": base + gst, "years": years}


@router.get("/public/quote")
async def public_quote(kind: Literal["online", "offline", "ai_credits"], plan: str, years: int = Query(1, ge=1, le=2)):
    return await quote(kind, plan, 1 if kind == "offline" else years)


class ManualIn(BaseModel):
    kind: Literal["online", "offline", "ai_credits"]
    plan: str = Field(..., max_length=60)
    years: Literal[1, 2] = 1
    method: Literal["UPI", "NEFT", "RTGS", "IMPS"] = "UPI"
    utr: str = Field(..., max_length=30)
    paid_on: str = ""
    name: str = Field("", max_length=120)
    email: Optional[EmailStr] = None
    phone: str = Field("", max_length=15)
    business_name: str = Field("", max_length=120)
    gstin: str = Field("", max_length=15)
    licence_key: str = Field("", max_length=30)


async def _create(body: ManualIn, bid: str = "", user_email: str = "") -> dict:
    utr = re.sub(r"\s", "", body.utr).upper()
    if not re.fullmatch(r"[A-Z0-9]{6,22}", utr):
        raise HTTPException(400, "Enter the UTR / UPI reference exactly as in your bank app (6 to 22 letters or digits)")
    if await db.manual_payments.find_one({"utr": utr, "status": {"$ne": "rejected"}}):
        raise HTTPException(400, "This UTR is already submitted. We will verify it shortly")
    q = await quote(body.kind, body.plan, 1 if body.kind == "offline" else body.years)
    p = OFFLINE_PLANS.get(body.plan) if body.kind == "offline" else None
    if p and p["renewal"]:
        from business import LIFETIME
        from shop import _existing, _tier
        if not (body.licence_key or "").strip():
            raise HTTPException(400, "Enter the licence key you want to renew or update")
        lic = await _existing(body.licence_key)
        if p.get("updates") and lic["expires"] != LIFETIME:
            raise HTTPException(400, "The update plan is for lifetime keys. For an annual key, buy the annual renewal.")
        if not p.get("updates") and lic["expires"] == LIFETIME:
            raise HTTPException(400, "This is a lifetime key and never expires. Buy the yearly update plan to get new versions.")
        if not p.get("updates") and _tier(lic) != p["tier"]:
            raise HTTPException(400, f"This key is a {_tier(lic).title()}-PC key. Choose the matching renewal.")
    email = (body.email or user_email or "").lower()
    if not email:
        raise HTTPException(400, "Enter your email so we can send the licence and invoice")
    doc = {"id": new_id(), **body.model_dump(), "proof_token": secrets.token_urlsafe(16), "utr": utr, "email": email, "business_id": bid, "quote": q, "status": "pending", "created_at": now_iso()}
    await db.manual_payments.insert_one({**doc})
    doc.pop("_id", None)
    return doc


@router.post("/payments/manual")
async def submit_logged_in(body: ManualIn, user=Depends(ADMIN)):
    if body.kind == "offline":
        raise HTTPException(400, "Use the offline Buy page for offline keys")
    bid = user["business_id"] if body.kind == "ai_credits" else user.get("home_business_id") or user["business_id"]
    return await _create(body, bid, user["email"])


@router.post("/public/payments/manual")
async def submit_public(body: ManualIn, request: Request):
    await _limit("manual_pay_ip", client_ip(request))
    if body.kind != "offline":
        raise HTTPException(400, "Sign in to pay for an online plan")
    if not body.name.strip():
        raise HTTPException(400, "Enter your name")
    return await _create(body)


PROOF_TYPES = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp", "application/pdf": "pdf"}


@router.post("/public/payments/manual/{pid}/proof")
async def upload_proof(pid: str, request: Request, token: str = Form(...), file: UploadFile = File(...)):
    await _limit("manual_proof_ip", client_ip(request))
    r = await db.manual_payments.find_one({"id": pid}, NO_ID)
    if not r or not secrets.compare_digest(r.get("proof_token") or "-", token) or r["status"] != "pending":
        raise HTTPException(404, "Payment request not found")
    if file.content_type not in PROOF_TYPES:
        raise HTTPException(400, "Upload a JPG, PNG, WEBP image or a PDF")
    data = await file.read()
    if len(data) > 5 * 1024 * 1024:
        raise HTTPException(400, "Screenshot is too large (max 5 MB)")
    from routes_admin import APP_NAME, _storage
    path = f"{APP_NAME}/payment-proofs/{pid}-{new_id()}.{PROOF_TYPES[file.content_type]}"
    try:
        await run_in_threadpool(_storage, "PUT", path, data=data, headers={"Content-Type": file.content_type})
    except Exception:
        raise HTTPException(502, "Could not save the screenshot. Please try again")
    await db.manual_payments.update_one({"id": pid}, {"$set": {"proof": {"path": path, "type": file.content_type, "size": len(data), "at": now_iso()}}})
    return {"ok": True}


@router.get("/platform/manual-payments/{pid}/proof")
async def get_proof(pid: str, user=Depends(SUPER)):
    r = await db.manual_payments.find_one({"id": pid}, NO_ID)
    if not r or not r.get("proof"):
        raise HTTPException(404, "No screenshot")
    from routes_admin import _storage
    res = await run_in_threadpool(_storage, "GET", r["proof"]["path"])
    return Response(content=res.content, media_type=r["proof"]["type"], headers={"Cache-Control": "private, max-age=3600"})


@router.get("/payments/manual/mine")
async def mine(user=Depends(ANY)):
    rows = await db.manual_payments.find({"business_id": user.get("home_business_id") or user["business_id"]}, NO_ID).sort("created_at", -1).to_list(20)
    return [{k: v for k, v in r.items() if k not in ("_id", "proof_token")} for r in rows]


@router.get("/platform/manual-payments")
async def list_requests(status: Optional[str] = None, user=Depends(SUPER)):
    q = {"status": status} if status else {}
    rows = await db.manual_payments.find(q, NO_ID).sort("created_at", -1).to_list(300)
    return [{k: v for k, v in r.items() if k not in ("_id", "proof_token")} for r in rows]


class DecideIn(BaseModel):
    note: str = Field("", max_length=200)


@router.post("/platform/manual-payments/{pid}/approve")
async def approve(pid: str, body: DecideIn, user=Depends(SUPER)):
    r = await db.manual_payments.find_one_and_update({"id": pid, "status": "pending"}, {"$set": {"status": "approving", "by": user["email"]}})
    if not r:
        raise HTTPException(400, "This request is already handled")
    try:
        if r["kind"] == "online":
            import superadmin
            res = await superadmin.extend(r["business_id"], superadmin.ExtendIn(period="days", days=365 * r["years"], plan=r["plan"], amount=r["quote"]["total"],
                                                                                 method="UPI" if r["method"] == "UPI" else "NEFT", reference=r["utr"], note=f"Manual payment {pid}"), user)
            out = {"new_expiry": res.get("new_expiry") or res.get("subscription_ends")}
        elif r["kind"] == "ai_credits":
            from ai_acct import _balance, _credit, wallet_key
            key = await wallet_key(r["business_id"])
            await _credit(key, r["quote"]["credits"], "topup", user, f"Voice Accounting pack {r['quote']['credits']} AI credits (UPI/NEFT {r['utr']})", ref=pid)
            out = {"ai_credits": r["quote"]["credits"], "ai_balance": await _balance(key)}
        else:
            from shop import Buyer, issue_offline
            res = await issue_offline(Buyer(plan=r["plan"], name=r["name"], email=r["email"], phone=r["phone"], business_name=r["business_name"], licence_key=r["licence_key"],
                                            gstin=r["gstin"]), "manual", r["utr"])
            out = {"licence_key": res["key"], "expires": res["expires"]}
    except Exception:
        await db.manual_payments.update_one({"id": pid}, {"$set": {"status": "pending"}})
        raise
    await db.manual_payments.update_one({"id": pid}, {"$set": {"status": "approved", "result": out, "decided_at": now_iso(), "note": body.note}})
    await _mail(r, True, body.note, out)
    await audit("manual_payment", pid, "approve", user, note=r["utr"])
    return {"ok": True, **out}


@router.post("/platform/manual-payments/{pid}/reject")
async def reject(pid: str, body: DecideIn, user=Depends(SUPER)):
    if not body.note.strip():
        raise HTTPException(400, "Write the reason, it is emailed to the customer")
    r = await db.manual_payments.find_one_and_update({"id": pid, "status": "pending"}, {"$set": {"status": "rejected", "note": body.note, "decided_at": now_iso(), "by": user["email"]}})
    if not r:
        raise HTTPException(400, "This request is already handled")
    await _mail(r, False, body.note, {})
    await audit("manual_payment", pid, "reject", user, note=body.note)
    return {"ok": True}


async def _mail(r: dict, ok: bool, note: str, out: dict):
    from emailer import send_email
    q = r["quote"]
    if ok:
        extra = f"<p>Licence key: <b>{out['licence_key']}</b></p>" if out.get("licence_key") else f"<p>{out['ai_credits']:,} AI credits are added. AI credit balance: {out['ai_balance']:,g}.</p>" if out.get("ai_credits") else f"<p>Your plan is active till {str(out.get('new_expiry') or '')[:10]}.</p>"
        html = f"<p>Hello,</p><p>We received your payment of Rs {q['total']:,} (UTR {r['utr']}) for {q['name']}. Thank you.</p>{extra}<p>For renewals and top-ups, scan our official UPI QR:</p>{_pay_block(await details())}<p>EASYTALLY BOOKS - Hannusoft</p>"
        subject = "Payment received - EASYTALLY BOOKS"
    else:
        html = f"<p>Hello,</p><p>We could not verify your payment with UTR {r['utr']} for {q['name']}.</p><p>Reason: {note}</p><p>Please reply to this email or submit the correct UTR.</p>{_pay_block(await details())}<p>EASYTALLY BOOKS - Hannusoft</p>"
        subject = "Payment not verified - EASYTALLY BOOKS"
    try:
        await send_email(to=r["email"], subject=subject, html=html)
    except Exception:
        pass
