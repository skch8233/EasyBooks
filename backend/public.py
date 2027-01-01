import secrets

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response

from typing import Optional

from auth import ANY
from emailer import site_url
import msg_accounts as msg
from billing import _rzp
from business import PLANS, OFFLINE_PLANS, TRIAL_DAYS, TRIAL_USERS
from db import db, NO_ID, clean
from routes_admin import _storage

router = APIRouter(prefix="/api")
COMPANY_FIELDS = ("company_name", "address", "state", "gstin", "phone", "email", "upi_id", "bank_name", "bank_account", "bank_ifsc", "invoice_terms", "pan")
PARTY_FIELDS = ("name", "gstin", "state", "address", "phone")
VOUCHER_FIELDS = ("voucher_type", "doc_kind", "voucher_no", "invoice_no", "date", "party_name", "party_ledger_id", "gst_type", "items", "totals", "amount", "narration", "reference_no", "status", "entries", "invoice_format", "gst_meta", "project_code", "project_name")


@router.get("/public/plans")
async def public_plans():
    _, kid = _rzp()
    from payments_manual import offer_plan
    return {"plans": [await offer_plan(p) for p in PLANS.values() if not p.get("legacy")], "offline_plans": list(OFFLINE_PLANS.values()), "trial_days": TRIAL_DAYS, "trial_users": TRIAL_USERS, "payments_enabled": bool(kid)}


@router.post("/vouchers/{vid}/share")
async def share_voucher(vid: str, body: Optional[msg.ShareIn] = None, user=Depends(ANY)):
    v = await db.vouchers.find_one({"id": vid, "business_id": user["business_id"]}, NO_ID)
    if not v:
        raise HTTPException(404, "Voucher not found")
    if v["voucher_type"] not in ("sales", "credit_note", "debit_note") or v.get("status") == "cancelled":
        raise HTTPException(400, "Only active sales invoices, credit notes and debit notes can be shared")
    word = {"credit_note": "credit note", "debit_note": "debit note"}.get(v.get("doc_kind") or v["voucher_type"], "invoice")
    token = v.get("share_token") or secrets.token_urlsafe(16)
    if not v.get("share_token"):
        await db.vouchers.update_one({"id": vid}, {"$set": {"share_token": token}})
    party = await db.ledgers.find_one({"id": v["party_ledger_id"], "business_id": user["business_id"]}, NO_ID) or {}
    s = await db.settings.find_one({"business_id": user["business_id"]}, NO_ID) or {}
    total = f"{(v.get('totals') or {}).get('total') or v.get('amount') or 0:,.2f}"
    lines = [f"Dear {v.get('party_name') or 'Customer'},", f"Please find your {word} *{v.get('invoice_no') or v['voucher_no']}* dated {'-'.join(reversed(v['date'].split('-')))} from *{s.get('company_name', '')}*.",
             f"Amount: *₹{total}*", f"View / download: {site_url()}/i/{token}", f"Pay by UPI: {s['upi_id']}" if s.get("upi_id") else "", "Thank you for your business!" if word == "invoice" else ""]
    r = await msg.share(user["business_id"], body, party.get("phone", ""), party.get("email", ""), f"{word.title()} {v.get('invoice_no') or v['voucher_no']} from {s.get('company_name', '')}",
                        "\n".join(l for l in lines if l))
    return {"token": token, **r}


async def _shared(token: str) -> dict:
    v = await db.vouchers.find_one({"share_token": token}, NO_ID) if token else None
    if not v:
        raise HTTPException(404, "Invoice not found")
    return v


@router.get("/public/invoice/{token}")
async def public_invoice(token: str):
    v = await _shared(token)
    s = await db.settings.find_one({"business_id": v["business_id"]}, NO_ID) or {}
    p = await db.ledgers.find_one({"id": v["party_ledger_id"], "business_id": v["business_id"]}, NO_ID) or {}
    return {"voucher": clean({k: v.get(k) for k in VOUCHER_FIELDS if k not in ("entries", "party_ledger_id")}),
            "settings": {**{k: s.get(k, "") for k in COMPANY_FIELDS}, "has_logo": bool(s.get("logo_path"))},
            "party": {k: p.get(k, "") for k in PARTY_FIELDS}}


@router.get("/public/invoice/{token}/logo")
async def public_logo(token: str):
    v = await _shared(token)
    s = await db.settings.find_one({"business_id": v["business_id"]}, NO_ID) or {}
    if not s.get("logo_path"):
        raise HTTPException(404, "No logo")
    try:
        r = _storage("GET", s["logo_path"])
    except Exception:
        raise HTTPException(404, "Logo not available")
    return Response(content=r.content, media_type=s.get("logo_type", "image/png"))
