"""Round 34 Part 2: Share & Earn. Referral codes, attribution, 100-credit rewards on PAID activation only, wallet, redemption claims and Super Admin payouts.
Credits change only through server events (rewards, reversals, claim locks/releases). Bank details are Fernet-encrypted; only Super Admin sees them in full."""
import json
import logging
import re
import secrets
from datetime import datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from pymongo import ReturnDocument

from auth import ANY, SUPER
from business import get_business, status_of
from db import NO_ID, audit, clean, db, new_id, now_iso
from emailer import site_url

router = APIRouter(prefix="/api")
log = logging.getLogger(__name__)
REWARD, VALUE = 100, 10
CODE_CHARS = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
OPEN = ("submitted", "verification_pending", "under_review", "approved", "payment_processing", "payment_failed")
STATUSES = OPEN + ("paid", "rejected")
IFSC_RE = re.compile(r"^[A-Z]{4}0[A-Z0-9]{6}$")


def _now():
    return datetime.now(timezone.utc)


def _box():
    import msg_accounts
    if not msg_accounts._box:
        raise HTTPException(503, "Bank details can't be stored: no encryption key on this server")
    return msg_accounts._box


def _mask(acct: str) -> str:
    return "XXXX" + acct[-4:] if acct else ""


def _home(user):
    return user.get("home_business_id") or user["business_id"], user.get("home_role") or user["role"]


async def config() -> dict:
    c = await db.share_earn_config.find_one({"id": "config"}, NO_ID) or {}
    return {"min_redeem_credits": c.get("min_redeem_credits", 100), "reward_credits": REWARD, "credit_value": VALUE}


async def _eligibility(user) -> dict:
    home, role = _home(user)
    if user.get("demo") or user.get("support_view"):
        return {"eligible": False, "reason": "Not available in demo or support view"}
    if role != "admin":
        return {"eligible": False, "reason": "Only the account Admin can join Share & Earn"}
    st = status_of(await get_business(home) or {})
    if st["status"] != "active":
        return {"eligible": False, "reason": "Share & Earn opens once your account has an active paid subscription (or the CA 5-year free plan). Free trial users can't earn or redeem rewards."}
    return {"eligible": True, "reason": ""}


async def _member_no(user) -> str:
    home, _ = _home(user)
    m = await db.ca_memberships.find_one({"home_business_id": home}, {"_id": 0, "number": 1})
    return m["number"] if m else f"ACC-{home[:8].upper()}"


async def _code_for(user) -> dict:
    doc = await db.referral_codes.find_one({"user_id": user["id"]}, NO_ID)
    if doc:
        return doc
    for _ in range(10):
        code = "ET" + "".join(secrets.choice(CODE_CHARS) for _ in range(6))
        doc = {"code": code, "user_id": user["id"], "business_id": _home(user)[0], "email": user["email"], "created_at": now_iso()}
        try:
            await db.referral_codes.insert_one({**doc})
            return doc
        except Exception:  # noqa: BLE001 - duplicate code or concurrent create, retry / re-read
            if again := await db.referral_codes.find_one({"user_id": user["id"]}, NO_ID):
                return again
    raise HTTPException(500, "Could not create a referral code, please retry")


async def _balance(uid: str) -> int:
    r = await db.credit_txns.aggregate([{"$match": {"user_id": uid}}, {"$group": {"_id": None, "n": {"$sum": "$credits"}}}]).to_list(1)
    return int(r[0]["n"]) if r else 0


async def _txn(uid: str, kind: str, credits: int, ref: str, note: str, by: str = "system"):
    await db.credit_txns.insert_one({"id": new_id(), "user_id": uid, "kind": kind, "credits": credits, "ref": ref, "note": note, "by": by, "at": now_iso()})


# ---------- attribution (called from signup / offline purchase) ----------
async def attribute(code: str, new_user: dict, business_id: str, mobile: str = "", icai: str = "") -> str | None:
    """Link a brand-new membership to the referrer. Returns a note when the code is refused (self/duplicate), None when linked or no code."""
    code = (code or "").strip().upper()
    if not code:
        return None
    rc = await db.referral_codes.find_one({"code": code}, NO_ID)
    if not rc:
        return "Referral code not found"
    ref_user = await db.users.find_one({"id": rc["user_id"]}, {"_id": 0, "email": 1, "mobile": 1, "icai_no": 1, "business_id": 1})
    email = new_user["email"].lower()
    if not ref_user or email == ref_user["email"] or (mobile and mobile == ref_user.get("mobile")) or (icai and icai == ref_user.get("icai_no")):
        return "Self-referral is not allowed"
    if await db.referrals.find_one({"referred_email": email}):
        return "This email was already referred"
    try:
        await db.referrals.insert_one({"id": new_id(), "code": code, "referrer_user_id": rc["user_id"], "referrer_business_id": rc["business_id"],
                                       "referred_user_id": new_user.get("id"), "referred_business_id": business_id, "referred_email": email,
                                       "referred_name": new_user.get("name", ""), "channel": "online" if business_id else "offline",
                                       "status": "pending", "created_at": now_iso()})
    except Exception:  # noqa: BLE001 - unique index: already attributed
        return "This email was already referred"
    return None


async def _reward(ref: dict, source: str, payment_ref: str):
    r = await db.referrals.find_one_and_update({"id": ref["id"], "status": "pending"},
                                               {"$set": {"status": "converted", "converted_at": now_iso(), "conversion": {"source": source, "payment_ref": payment_ref}}},
                                               return_document=ReturnDocument.AFTER)
    if not r:
        return
    try:
        await db.credit_txns.insert_one({"id": new_id(), "user_id": r["referrer_user_id"], "kind": "referral_reward", "credits": REWARD, "ref": r["id"],
                                         "note": f"{r['referred_name'] or r['referred_email']} bought a paid plan ({source})", "by": "system", "at": now_iso()})
    except Exception:  # noqa: BLE001 - unique (kind, ref): reward already given
        return
    log.info("referral reward %s -> %s", r["id"], r["referrer_user_id"])


async def on_paid(business_id: str, source: str, payment_ref: str = ""):
    """A PAID subscription was activated for this business (Razorpay or a manual payment recorded by Super Admin). Trials and 5-year free never call this."""
    try:
        b = await get_business(business_id) or {}
        home = business_id
        if b.get("membership_id"):
            m = await db.ca_memberships.find_one({"id": b["membership_id"]}, {"_id": 0, "home_business_id": 1})
            home = (m or {}).get("home_business_id") or business_id
        ref = await db.referrals.find_one({"referred_business_id": home, "status": "pending"}, NO_ID)
        if ref:
            await _reward(ref, source, payment_ref)
    except Exception as e:  # noqa: BLE001 - a reward problem must never break the payment
        log.error("referral on_paid failed for %s: %s", business_id, e)


async def on_paid_offline(email: str, source: str, payment_ref: str = ""):
    try:
        ref = await db.referrals.find_one({"referred_email": email.lower(), "status": "pending"}, NO_ID)
        if ref:
            await _reward(ref, source, payment_ref)
    except Exception as e:  # noqa: BLE001
        log.error("referral on_paid_offline failed for %s: %s", email, e)


# ---------- member endpoints ----------
@router.get("/share-earn")
async def dashboard(user=Depends(ANY)):
    el = await _eligibility(user)
    cfg = await config()
    out = {**el, **cfg}
    if not el["eligible"]:
        return out
    rc = await _code_for(user)
    refs = await db.referrals.find({"referrer_user_id": user["id"]}, NO_ID).sort("created_at", -1).to_list(2000)
    txns = await db.credit_txns.find({"user_id": user["id"]}, NO_ID).sort("at", -1).to_list(2000)
    claims = await db.redemptions.find({"user_id": user["id"]}, {**NO_ID, "bank": 0}).sort("requested_at", -1).to_list(500)
    earned = sum(t["credits"] for t in txns if t["kind"] in ("referral_reward", "reward_reversal"))
    redeemed = sum(c["credits"] for c in claims if c["status"] == "paid")
    locked = sum(c["credits"] for c in claims if c["status"] in OPEN and not c.get("credits_restored"))
    bank = await db.payout_banks.find_one({"user_id": user["id"]}, {**NO_ID, "enc": 0})
    link = f"{site_url() or ''}/signup?ref={rc['code']}"
    return {**out, "code": rc["code"], "link": link, "member_no": await _member_no(user),
            "stats": {"total": len(refs), "successful": sum(r["status"] == "converted" for r in refs), "pending": sum(r["status"] == "pending" for r in refs),
                      "reversed": sum(r["status"] == "reversed" for r in refs), "earned_credits": earned, "earned_amount": earned * VALUE,
                      "redeemed_credits": redeemed, "locked_credits": locked, "available_credits": await _balance(user["id"])},
            "referrals": [{k: r.get(k) for k in ("referred_name", "referred_email", "channel", "status", "created_at", "converted_at")} for r in refs],
            "txns": clean(txns), "claims": [_claim_view(c, full=False) for c in claims], "bank": clean(bank) if bank else None}


class BankIn(BaseModel):
    holder: str = Field(min_length=2, max_length=100)
    bank_name: str = Field(min_length=2, max_length=100)
    account_no: str = Field(pattern=r"^\d{9,18}$")
    ifsc: str = Field(min_length=11, max_length=11)
    branch: str = Field("", max_length=100)
    upi_id: str = Field("", max_length=60, pattern=r"^$|^[\w.\-]{2,}@[a-zA-Z]{2,}$")


@router.put("/share-earn/bank")
async def save_bank(body: BankIn, user=Depends(ANY)):
    el = await _eligibility(user)
    if not el["eligible"]:
        raise HTTPException(403, el["reason"])
    ifsc = body.ifsc.upper()
    if not IFSC_RE.match(ifsc):
        raise HTTPException(400, "Enter a valid 11-character IFSC (e.g. SBIN0001234)")
    full = {**body.model_dump(), "ifsc": ifsc}
    enc = _box().encrypt(json.dumps(full).encode()).decode()
    doc = {"user_id": user["id"], "holder": body.holder.strip(), "bank_name": body.bank_name.strip(), "account_masked": _mask(body.account_no), "ifsc": ifsc,
           "branch": body.branch.strip(), "upi_masked": (body.upi_id[:2] + "***@" + body.upi_id.split("@")[1]) if body.upi_id else "", "enc": enc,
           "verification": "unverified", "updated_at": now_iso()}
    await db.payout_banks.update_one({"user_id": user["id"]}, {"$set": doc}, upsert=True)
    await audit("share_earn", user["id"], "bank_saved", user, note=f"{doc['bank_name']} {doc['account_masked']}")
    return {k: v for k, v in doc.items() if k != "enc"}


class RedeemIn(BaseModel):
    credits: int = Field(ge=1, le=1_000_000)


@router.post("/share-earn/redeem")
async def redeem(body: RedeemIn, user=Depends(ANY)):
    el = await _eligibility(user)
    if not el["eligible"]:
        raise HTTPException(403, el["reason"])
    cfg = await config()
    if body.credits < cfg["min_redeem_credits"]:
        raise HTTPException(400, f"The minimum you can redeem is {cfg['min_redeem_credits']} credits")
    bank = await db.payout_banks.find_one({"user_id": user["id"]}, NO_ID)
    if not bank:
        raise HTTPException(400, "Add your bank account first")
    stale = (_now() - timedelta(seconds=60)).isoformat()
    lock = await db.redeem_locks.find_one_and_update({"user_id": user["id"], "$or": [{"busy": {"$ne": True}}, {"at": {"$lt": stale}}]}, {"$set": {"busy": True, "at": now_iso()}})
    if lock is None:
        try:
            await db.redeem_locks.insert_one({"user_id": user["id"], "busy": True, "at": now_iso()})
        except Exception:  # noqa: BLE001
            raise HTTPException(409, "Another redemption is being created, please wait") from None
    try:
        avail = await _balance(user["id"])
        if body.credits > avail:
            raise HTTPException(400, f"You have {avail} credits available")
        c = await db.counters.find_one_and_update({"_id": "redemption"}, {"$inc": {"seq": 1}}, upsert=True, return_document=ReturnDocument.AFTER)
        now = _now()
        claim = {"id": new_id(), "number": f"RDM/{c['seq']:05d}", "user_id": user["id"], "user_name": user["name"], "email": user["email"],
                 "mobile": (await db.users.find_one({"id": user["id"]}, {"_id": 0, "mobile": 1}) or {}).get("mobile", ""), "member_no": await _member_no(user),
                 "available_at_request": avail, "credits": body.credits, "amount": body.credits * VALUE,
                 "bank": {k: bank[k] for k in ("holder", "bank_name", "account_masked", "ifsc", "branch", "upi_masked", "enc")}, "bank_verification": bank.get("verification", "unverified"),
                 "requested_at": now.isoformat(), "deadline": (now + timedelta(hours=48)).isoformat(), "status": "submitted",
                 "history": [{"status": "submitted", "by": user["email"], "at": now.isoformat(), "note": "Request submitted, credits locked"}]}
        await db.redemptions.insert_one({**claim})
        await _txn(user["id"], "redeem_lock", -body.credits, claim["id"], f"{claim['number']} locked for payout of ₹{claim['amount']:,}", user["email"])
    finally:
        await db.redeem_locks.update_one({"user_id": user["id"]}, {"$set": {"busy": False}})
    await audit("share_earn", user["id"], "redeem_requested", user, note=f"{claim['number']} {body.credits} credits")
    return _claim_view(claim, full=False)


def _claim_view(c: dict, full: bool) -> dict:
    v = {k: val for k, val in c.items() if k not in ("bank", "_id")}
    b = dict(c.get("bank") or {})
    enc = b.pop("enc", None)
    if full and enc:
        try:
            d = json.loads(_box().decrypt(enc.encode()))
            b.update(account_no=d["account_no"], upi_id=d.get("upi_id", ""))
        except Exception:  # noqa: BLE001
            b["account_no"] = "(cannot decrypt)"
    v["bank"] = b
    v["overdue"] = c["status"] in OPEN and c["status"] != "payment_failed" and c["deadline"] < now_iso()
    v["display_status"] = "overdue" if v["overdue"] else c["status"]
    return v


# ---------- Super Admin ----------
@router.get("/super/share-earn/claims")
async def claims(status: str = "", q: str = "", member: str = "", date_from: str = "", date_to: str = "", min_amount: float = 0, max_amount: float = 0,
                 user=Depends(SUPER)):
    f = {}
    if status and status != "overdue":
        f["status"] = status
    if date_from or date_to:
        f["requested_at"] = {**({"$gte": date_from} if date_from else {}), **({"$lte": date_to + "T23:59:59"} if date_to else {})}
    if min_amount or max_amount:
        f["amount"] = {**({"$gte": min_amount} if min_amount else {}), **({"$lte": max_amount} if max_amount else {})}
    rows = await db.redemptions.find(f, {"_id": 0, "history": 0}).sort("requested_at", -1).to_list(5000)
    if q:
        rx = re.compile(re.escape(q), re.I)
        rows = [r for r in rows if rx.search(f"{r['user_name']} {r['email']} {r.get('mobile', '')} {r['number']}")]
    if member:
        rows = [r for r in rows if member.lower() in r["member_no"].lower()]
    views = [_claim_view(r, full=False) for r in rows]
    if status == "overdue":
        views = [v for v in views if v["overdue"]]
    allv = [_claim_view(r, full=False) for r in await db.redemptions.find({"status": {"$in": list(OPEN)}}, {"_id": 0, "history": 0}).to_list(5000)]
    return {"claims": views, "overdue": sum(v["overdue"] for v in allv), "open": len(allv), **(await config())}


async def _claim(cid: str) -> dict:
    c = await db.redemptions.find_one({"id": cid}, NO_ID)
    if not c:
        raise HTTPException(404, "Claim not found")
    return c


@router.get("/super/share-earn/claims/{cid}")
async def claim_detail(cid: str, user=Depends(SUPER)):
    c = await _claim(cid)
    await audit("share_earn", c["user_id"], "bank_viewed", {**user, "business_id": ""}, note=c["number"])
    v = _claim_view(c, full=True)
    v["balance_now"] = await _balance(c["user_id"])
    v["user_history"] = [_claim_view(x, full=False) for x in await db.redemptions.find({"user_id": c["user_id"], "id": {"$ne": cid}}, {"_id": 0, "history": 0}).sort("requested_at", -1).to_list(100)]
    return v


Act = Literal["verify_bank", "bank_failed", "review", "approve", "reject", "initiate", "paid", "failed", "retry", "restore", "verification_pending"]
FLOW = {"verification_pending": ("submitted",), "review": ("submitted", "verification_pending"), "approve": ("submitted", "verification_pending", "under_review"),
        "reject": ("submitted", "verification_pending", "under_review", "approved"), "initiate": ("approved",), "paid": ("payment_processing",),
        "failed": ("payment_processing",), "retry": ("payment_failed",), "restore": ("payment_failed",), "verify_bank": OPEN, "bank_failed": OPEN}
TO = {"verification_pending": "verification_pending", "review": "under_review", "approve": "approved", "reject": "rejected", "initiate": "payment_processing",
      "paid": "paid", "failed": "payment_failed", "retry": "payment_processing", "restore": "rejected"}


class ActIn(BaseModel):
    action: Act
    note: str = Field("", max_length=300)
    utr: str = Field("", max_length=40)
    paid_on: str = Field("", max_length=10)


@router.post("/super/share-earn/claims/{cid}/action")
async def claim_action(cid: str, body: ActIn, user=Depends(SUPER)):
    c = await _claim(cid)
    if c["status"] not in FLOW[body.action]:
        raise HTTPException(400, f"Can't {body.action.replace('_', ' ')} a claim that is {c['status'].replace('_', ' ')}")
    note = body.note.strip()
    upd, now = {"handled_by": user["email"], "updated_at": now_iso()}, now_iso()
    if body.action in ("reject", "failed", "bank_failed") and len(note) < 3:
        raise HTTPException(400, "Give a reason")
    if body.action in ("verify_bank", "bank_failed"):
        ver = "verified" if body.action == "verify_bank" else "failed"
        upd["bank_verification"] = ver
        await db.payout_banks.update_one({"user_id": c["user_id"], "enc": c["bank"]["enc"]}, {"$set": {"verification": ver, "verified_by": user["email"], "verified_at": now}})
    else:
        if body.action in ("approve", "initiate") and c.get("bank_verification") != "verified":
            raise HTTPException(400, "Verify the bank details first")
        if body.action == "paid":
            if not re.match(r"^[A-Za-z0-9]{6,30}$", body.utr.strip()):
                raise HTTPException(400, "Enter the UTR / payment reference (6-30 letters or digits)")
            if not re.match(r"^\d{4}-\d{2}-\d{2}$", body.paid_on) or body.paid_on > now[:10]:
                raise HTTPException(400, "Enter the actual payment date (not in the future)")
            if await db.redemptions.find_one({"utr": body.utr.strip().upper(), "id": {"$ne": cid}}):
                raise HTTPException(400, "This UTR is already recorded on another claim")
            upd.update(utr=body.utr.strip().upper(), paid_on=body.paid_on, paid_by=user["email"])
        upd["status"] = TO[body.action]
        if body.action in ("reject", "restore"):
            upd.update(credits_restored=True, reject_reason=note)
    res = await db.redemptions.update_one({"id": cid, "status": c["status"]}, {"$set": upd, "$push": {"history": {"status": upd.get("status", c["status"]), "action": body.action,
                                                                                                                "by": user["email"], "at": now, "note": note or body.utr}}})
    if not res.modified_count:
        raise HTTPException(409, "This claim was just changed by someone else. Refresh.")
    if body.action in ("reject", "restore"):
        await _txn(c["user_id"], "redeem_release", c["credits"], cid, f"{c['number']} {'rejected' if body.action == 'reject' else 'payment failed'}: credits restored. {note}", user["email"])
    if body.action == "paid":
        await _txn(c["user_id"], "redeem_paid", 0, cid, f"{c['number']} paid ₹{c['amount']:,} UTR {upd['utr']} on {body.paid_on}", user["email"])
    await audit("share_earn", c["user_id"], f"claim_{body.action}", {**user, "business_id": ""}, note=f"{c['number']} {note} {body.utr}".strip())
    await _notify(c, body.action, note, upd)
    return _claim_view(await _claim(cid), full=False)


async def _notify(c, action, note, upd):
    msgs = {"approve": "was approved. Payment will be made to your bank account shortly.", "reject": f"was rejected ({note}). Your credits are back in your wallet.",
            "paid": f"was paid: ₹{c['amount']:,} sent on {upd.get('paid_on')} (UTR {upd.get('utr')}).", "restore": f"could not be paid ({note}). Your credits are back in your wallet.",
            "bank_failed": f"needs attention: we could not verify your bank details ({note}). Please update them in Share & Earn."}
    if action not in msgs:
        return
    try:
        from emailer import send_email
        await send_email(to=c["email"], subject=f"Share & Earn redemption {c['number']}", html=f"<p>Hello {c['user_name']},</p><p>Your redemption {c['number']} for {c['credits']} credits {msgs[action]}</p><p>EASYTALLY BOOKS</p>")
    except Exception as e:  # noqa: BLE001
        log.warning("share-earn notice failed: %s", e)


class ConfigIn(BaseModel):
    min_redeem_credits: int = Field(ge=1, le=100000)


@router.put("/super/share-earn/config")
async def set_config(body: ConfigIn, user=Depends(SUPER)):
    await db.share_earn_config.update_one({"id": "config"}, {"$set": {"min_redeem_credits": body.min_redeem_credits, "by": user["email"], "at": now_iso()}}, upsert=True)
    await audit("share_earn", "config", "min_redeem", {**user, "business_id": ""}, note=str(body.min_redeem_credits))
    return await config()


@router.get("/super/share-earn/referrals")
async def all_referrals(status: str = "", user=Depends(SUPER)):
    rows = await db.referrals.find({"status": status} if status else {}, NO_ID).sort("created_at", -1).to_list(5000)
    names = {u["id"]: u for u in await db.users.find({"id": {"$in": list({r["referrer_user_id"] for r in rows})}}, {"_id": 0, "id": 1, "name": 1, "email": 1}).to_list(None)}
    return [{**clean(r), "referrer": names.get(r["referrer_user_id"], {})} for r in rows]


class ReverseIn(BaseModel):
    reason: str = Field(min_length=3, max_length=300)


@router.post("/super/share-earn/referrals/{rid}/reverse")
async def reverse(rid: str, body: ReverseIn, user=Depends(SUPER)):
    """Refunded / disputed payment: take back the reward (wallet may go negative and is recovered from future rewards)."""
    r = await db.referrals.find_one_and_update({"id": rid, "status": "converted"}, {"$set": {"status": "reversed", "reversed": {"by": user["email"], "at": now_iso(), "reason": body.reason}}})
    if not r:
        raise HTTPException(400, "Only a rewarded referral can be reversed")
    await _txn(r["referrer_user_id"], "reward_reversal", -REWARD, rid, f"Reward reversed: {body.reason}", user["email"])
    await audit("share_earn", r["referrer_user_id"], "reward_reversed", {**user, "business_id": ""}, note=f"{r['referred_email']} {body.reason}")
    return {"ok": True}


async def ensure_indexes():
    await db.referral_codes.create_index("code", unique=True)
    await db.referral_codes.create_index("user_id", unique=True)
    await db.referrals.create_index("referred_email", unique=True)
    await db.referrals.create_index("referrer_user_id")
    await db.referrals.create_index("referred_business_id")
    await db.credit_txns.create_index("user_id")
    await db.credit_txns.create_index([("kind", 1), ("ref", 1)], unique=True, partialFilterExpression={"kind": "referral_reward"})
    await db.redemptions.create_index("user_id")
    await db.redemptions.create_index("id", unique=True)
    await db.redeem_locks.create_index("user_id", unique=True)
    await db.payout_banks.create_index("user_id", unique=True)
