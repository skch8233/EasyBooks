"""Round 32 Phase B: one CA membership = one 30-day trial and one subscription for the CA firm and all its clients.
Trial history is permanent. 5-year free plan: CA applies with a valid ICAI membership number, Super Admin verifies and grants
(one benefit per number). Super Admin can create offline-only memberships and issue 5-year offline keys from the record."""
import logging
import math
import re
from datetime import datetime, timedelta, timezone
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, EmailStr, Field
from pymongo import ReturnDocument

from auth import ANY, SUPER
from business import PLANS, TRIAL_DAYS, industry_of, parse_dt, status_of
from db import NO_ID, audit, clean, db, new_id, now_iso

router = APIRouter(prefix="/api")
log = logging.getLogger(__name__)
ICAI_RE = r"^\d{6}$"
FREE_YEARS = 5


def _iso(d: datetime) -> str:
    return d.isoformat()


def _add_years(d: datetime, n: int) -> datetime:
    try:
        return d.replace(year=d.year + n)
    except ValueError:
        return d.replace(year=d.year + n, day=28)


async def _number() -> str:
    c = await db.counters.find_one_and_update({"_id": "ca_membership"}, {"$inc": {"seq": 1}}, upsert=True, return_document=ReturnDocument.AFTER)
    return f"CAM-{c['seq']:06d}"


async def _history(m: dict, event: str, by: str = "system", note: str = ""):
    await db.ca_trial_history.insert_one({"id": new_id(), "membership_id": m["id"], "membership_no": m["number"], "registered_email": m["registered_email"],
                                          "icai_no": m.get("icai_no"), "trial_start": m.get("trial_start"), "trial_ends": m.get("trial_ends"),
                                          "event": event, "by": by, "note": note, "at": now_iso()})


async def members(mid: str) -> list:
    return await db.businesses.find({"membership_id": mid}, NO_ID).to_list(5000)


async def sync(mid: str):
    """Every business of the membership gets the single trial and the membership subscription. A longer paid subscription is never shortened."""
    m = await db.ca_memberships.find_one({"id": mid}, NO_ID)
    if not m:
        return
    msub = parse_dt(m.get("subscription_ends"))
    for b in await members(mid):
        upd = {"trial_ends": m["trial_ends"]}
        bsub = parse_dt(b.get("subscription_ends"))
        if msub and (not bsub or msub > bsub):
            ind, mode = industry_of(b)
            own = f"{ind}_{mode}"
            upd.update(subscription_ends=m["subscription_ends"], plan=own if own in PLANS else m["plan"])
        elif not bsub:
            upd["plan"] = "trial"
        if m.get("five_year", {}).get("status") == "granted":
            upd["five_year_free"] = True
        await db.businesses.update_one({"id": b["id"]}, {"$set": upd})


async def _create_for_home(home: dict, owner: dict, source: str) -> dict:
    trial_ends = home.get("trial_ends") or _iso(datetime.now(timezone.utc) + timedelta(days=TRIAL_DAYS))
    start = parse_dt(trial_ends) - timedelta(days=TRIAL_DAYS)
    m = {"id": new_id(), "number": await _number(), "owner_user_id": owner["id"], "home_business_id": home["id"], "firm_name": home.get("name", ""),
         "registered_email": owner["email"].lower(), "phone": owner.get("mobile") or home.get("phone", ""), "icai_no": owner.get("icai_no"), "trial_start": _iso(start), "trial_ends": trial_ends,
         "plan": home.get("plan") if parse_dt(home.get("subscription_ends")) else "trial", "subscription_ends": home.get("subscription_ends"),
         "five_year": {"status": "none"}, "offline_only": False, "source": source, "created_at": now_iso()}
    try:
        await db.ca_memberships.insert_one({**m})
    except Exception:
        return await db.ca_memberships.find_one({"home_business_id": home["id"]}, NO_ID)
    await db.businesses.update_one({"id": home["id"]}, {"$set": {"membership_id": m["id"]}})
    await _history(m, "trial_started" if source == "auto" else "migrated")
    return m


async def ensure_membership(user: dict) -> dict:
    home = user.get("home_business_id") or user["business_id"]
    m = await db.ca_memberships.find_one({"home_business_id": home}, NO_ID)
    if m:
        return m
    hb = await db.businesses.find_one({"id": home}, NO_ID)
    owner = await db.users.find_one({"id": user["id"]}, NO_ID) or user
    return await _create_for_home(hb, owner, "auto")


async def attach_client(user: dict, bid: str):
    """A new client joins the CA membership: no new trial, same subscription."""
    m = await ensure_membership(user)
    await db.businesses.update_one({"id": bid}, {"$set": {"membership_id": m["id"]}})
    await sync(m["id"])
    await _history(m, "client_added", user["email"], note=f"client {bid} uses the membership trial/subscription")


async def extend_membership(mid: str, plan: str, days: int) -> dict:
    m = await db.ca_memberships.find_one({"id": mid}, NO_ID)
    now = datetime.now(timezone.utc)
    ends = _iso(max(now, parse_dt(m.get("subscription_ends")) or now) + timedelta(days=days))
    await db.ca_memberships.update_one({"id": mid}, {"$set": {"plan": plan, "subscription_ends": ends}})
    await sync(mid)
    return {"subscription_ends": ends, "plan": plan, "membership": m["number"]}


async def extend_trial(mid: str, days: int) -> str:
    m = await db.ca_memberships.find_one({"id": mid}, NO_ID)
    now = datetime.now(timezone.utc)
    ends = _iso(max(now, parse_dt(m["trial_ends"]) or now) + timedelta(days=days))
    await db.ca_memberships.update_one({"id": mid}, {"$set": {"trial_ends": ends}})
    await sync(mid)
    await _history({**m, "trial_ends": ends}, "trial_extended", note=f"+{days} days by Super Admin")
    return ends


async def used_trial(email: str) -> bool:
    e = email.lower()
    return bool(await db.ca_trial_history.find_one({"registered_email": e}) or await db.ca_memberships.find_one({"registered_email": e}))


async def migrate_existing():
    """Existing CAs: one membership each; the earliest trial among the firm and its clients applies to all. Paid subscriptions are not shortened."""
    adders = await db.memberships.distinct("added_by", {"role": "admin"})
    done = 0
    for uid in adders:
        u = await db.users.find_one({"id": uid}, NO_ID)
        if not u or await db.ca_memberships.find_one({"home_business_id": u["business_id"]}):
            continue
        cl = [m["business_id"] for m in await db.memberships.find({"added_by": uid, "user_id": uid}, NO_ID).to_list(5000) if m["business_id"] != u["business_id"]]
        if not cl:
            continue
        home = await db.businesses.find_one({"id": u["business_id"]}, NO_ID)
        if not home:
            continue
        bs = [home] + await db.businesses.find({"id": {"$in": cl}, "membership_id": {"$exists": False}}, NO_ID).to_list(5000)
        trials = [b["trial_ends"] for b in bs if b.get("trial_ends")]
        earliest = min(trials, key=lambda t: parse_dt(t)) if trials else home.get("trial_ends")
        now = datetime.now(timezone.utc)
        paid = [b for b in bs if (parse_dt(b.get("subscription_ends")) or now) > now]
        best = max(paid, key=lambda b: parse_dt(b["subscription_ends"])) if paid else None
        m = await _create_for_home({**home, "trial_ends": earliest, "subscription_ends": best["subscription_ends"] if best else home.get("subscription_ends"),
                                    "plan": best["plan"] if best else home.get("plan")}, u, "migration")
        await db.businesses.update_many({"id": {"$in": [b["id"] for b in bs]}}, {"$set": {"membership_id": m["id"]}})
        await sync(m["id"])
        await audit("ca_membership", m["id"], "migrated", {**u, "business_id": home["id"]}, note=f"{len(bs)} businesses share trial ending {earliest[:10] if earliest else '-'}")
        done += 1
    if done:
        log.info(f"CA membership migration: {done} memberships created")


def _state(m: dict, n_clients: int = 0) -> dict:
    now = datetime.now(timezone.utc)
    sub, tr = parse_dt(m.get("subscription_ends")), parse_dt(m.get("trial_ends"))
    fy = m.get("five_year") or {"status": "none"}
    if sub and sub > now:
        st = "free5y" if fy.get("status") == "granted" and m.get("subscription_ends") == fy.get("ends") else "paid"
    elif tr and tr > now and not m.get("subscription_ends"):
        st = "trial"
    elif m.get("offline_only"):
        st = "free5y" if fy.get("status") == "granted" else "offline"
    else:
        st = "trial_expired" if not m.get("subscription_ends") else "expired"
    end = sub if st in ("paid", "free5y") else tr if st == "trial" else None
    return {**clean(m), "state": st, "clients": n_clients, "days_left": max(0, math.ceil((end - now).total_seconds() / 86400)) if end else 0}


async def _view(m: dict) -> dict:
    n = await db.businesses.count_documents({"membership_id": m["id"], "id": {"$ne": m.get("home_business_id")}})
    return _state(m, n)


@router.get("/ca/membership")
async def my_membership(user=Depends(ANY)):
    home = user.get("home_business_id") or user["business_id"]
    m = await db.ca_memberships.find_one({"home_business_id": home}, NO_ID)
    if not m:
        has = await db.memberships.find_one({"user_id": user["id"], "added_by": user["id"], "business_id": {"$ne": home}})
        if not has:
            return {"membership": None}
        m = await ensure_membership(user)
    return {"membership": await _view(m)}


class ApplyIn(BaseModel):
    icai_no: str = Field(pattern=ICAI_RE)


async def _icai_free(icai: str, mid: str):
    other = await db.ca_memberships.find_one({"icai_no": icai, "id": {"$ne": mid}}, NO_ID)
    if other:
        raise HTTPException(400, f"ICAI membership no. {icai} is already registered with another CA account ({other['number']}). Each number can be used once.")
    if await db.ca_free_claims.find_one({"icai_no": icai, "membership_id": {"$ne": mid}}):
        raise HTTPException(400, f"The 5-year free plan was already given for ICAI membership no. {icai}")
    u = await db.users.find_one({"icai_no": icai}, {"_id": 0, "id": 1})
    if u and not (mid and await db.ca_memberships.find_one({"id": mid, "owner_user_id": u["id"]})):
        raise HTTPException(400, f"ICAI membership no. {icai} is already registered with another account. Each number can be used once.")


@router.post("/ca/membership/five-year-apply")
async def apply_five_year(body: ApplyIn, user=Depends(ANY)):
    if (user.get("home_role") or user["role"]) != "admin":
        raise HTTPException(403, "Only the CA firm admin can apply")
    import ca
    await ca.require_service_firm(user)
    m = await ensure_membership(user)
    if (m.get("five_year") or {}).get("status") in ("applied", "granted"):
        raise HTTPException(400, "You have already applied" if m["five_year"]["status"] == "applied" else "The 5-year free plan is already active")
    await _icai_free(body.icai_no, m["id"])
    fy = {"status": "applied", "icai_no": body.icai_no, "applied_at": now_iso(), "applied_by": user["email"]}
    try:
        await db.ca_memberships.update_one({"id": m["id"]}, {"$set": {"five_year": fy, "icai_no": body.icai_no}})
    except Exception:
        raise HTTPException(400, f"ICAI membership no. {body.icai_no} is already registered with another CA account")
    await db.settings.update_one({"business_id": m["home_business_id"]}, {"$set": {"ca_membership_no": body.icai_no}})
    await audit("ca_membership", m["id"], "five_year_applied", user, note=f"ICAI {body.icai_no}")
    return await _view(await db.ca_memberships.find_one({"id": m["id"]}, NO_ID))


# ---------- Super Admin ----------
@router.get("/super/memberships")
async def list_memberships(q: str = "", state: str = "", user=Depends(SUPER)):
    ms = await db.ca_memberships.find({}, NO_ID).sort("created_at", -1).to_list(5000)
    counts = {}
    for c in await db.businesses.aggregate([{"$match": {"membership_id": {"$exists": True}}}, {"$group": {"_id": "$membership_id", "n": {"$sum": 1}}}]).to_list(None):
        counts[c["_id"]] = c["n"]
    rows = [_state(m, max(0, counts.get(m["id"], 0) - (0 if m.get("offline_only") else 1))) for m in ms]
    tally = {k: sum(r["state"] == k for r in rows) for k in ("trial", "trial_expired", "paid", "free5y", "expired", "offline")}
    tally["applied"] = sum((r.get("five_year") or {}).get("status") == "applied" for r in rows)
    if q:
        rx = re.compile(re.escape(q.strip()), re.I)
        rows = [r for r in rows if rx.search(f"{r['number']} {r['firm_name']} {r['registered_email']} {r.get('icai_no') or ''} {r.get('phone') or ''}")]
    if state == "applied":
        rows = [r for r in rows if (r.get("five_year") or {}).get("status") == "applied"]
    elif state:
        rows = [r for r in rows if r["state"] == state]
    return {"rows": rows, "counts": tally, "total": len(ms)}


async def _m(mid):
    m = await db.ca_memberships.find_one({"id": mid}, NO_ID)
    if not m:
        raise HTTPException(404, "Membership not found")
    return clean(m)


@router.get("/super/memberships/{mid}")
async def membership_detail(mid: str, user=Depends(SUPER)):
    m = await _m(mid)
    bs = await members(mid)
    hist = await db.ca_trial_history.find({"membership_id": mid}, NO_ID).sort("at", -1).to_list(500)
    logs = await db.audit_logs.find({"entity": "ca_membership", "entity_id": mid}, NO_ID).sort("timestamp", -1).to_list(200)
    return {**await _view(m), "businesses": [{"id": b["id"], "name": b["name"], "home": b["id"] == m.get("home_business_id"), **{k: status_of(b)[k] for k in ("status", "ends_at")}}
                                             for b in bs], "history": clean(hist), "audit": clean(logs)}


class NoteIn(BaseModel):
    note: str = Field("", max_length=300)
    icai_no: Optional[str] = Field(None, pattern=ICAI_RE)


@router.post("/super/memberships/{mid}/five-year/grant")
async def grant(mid: str, body: NoteIn, user=Depends(SUPER)):
    m = await _m(mid)
    fy = m.get("five_year") or {}
    icai = body.icai_no or fy.get("icai_no") or m.get("icai_no")
    if not icai:
        raise HTTPException(400, "Enter the verified ICAI membership number")
    if fy.get("status") == "granted":
        raise HTTPException(400, "The 5-year free plan is already active")
    await _icai_free(icai, mid)
    try:
        await db.ca_free_claims.insert_one({"icai_no": icai, "membership_id": mid, "at": now_iso(), "by": user["email"]})
    except Exception:
        raise HTTPException(400, f"The 5-year free plan was already given for ICAI membership no. {icai}")
    now = datetime.now(timezone.utc)
    ends = _iso(_add_years(now, FREE_YEARS))
    plan = m.get("plan") if m.get("plan") not in (None, "trial") else None
    if not plan and m.get("home_business_id"):
        hb = await db.businesses.find_one({"id": m["home_business_id"]}, NO_ID) or {}
        ind, mode = industry_of(hb)
        plan = f"{ind}_{mode}"
    plan = plan or "services_complete"
    new = {**fy, "status": "granted", "icai_no": icai, "granted_at": now_iso(), "granted_by": user["email"], "ends": ends, "note": body.note.strip(),
           "prev_plan": m.get("plan"), "prev_sub_ends": m.get("subscription_ends")}
    await db.ca_memberships.update_one({"id": mid}, {"$set": {"five_year": new, "icai_no": icai, "plan": plan, "subscription_ends": ends}})
    await sync(mid)
    await db.subscription_ledger.insert_one({"id": new_id(), "business_id": m.get("home_business_id"), "org": m["firm_name"], "plan": plan, "plan_name": "CA 5-year free",
                                             "period": "days", "days": (parse_dt(ends) - now).days, "amount": 0, "method": "None", "reference": icai, "note": body.note,
                                             "new_expiry": ends, "by": user["email"], "date": now_iso(), "source": "ca_free_5y"})
    await audit("ca_membership", mid, "five_year_granted", {**user, "business_id": m.get("home_business_id") or ""}, note=f"ICAI {icai} until {ends[:10]} {body.note}".strip())
    return await _view(await _m(mid))


@router.post("/super/memberships/{mid}/five-year/reject")
async def reject(mid: str, body: NoteIn, user=Depends(SUPER)):
    m = await _m(mid)
    if (m.get("five_year") or {}).get("status") != "applied":
        raise HTTPException(400, "There is no pending application")
    if len(body.note.strip()) < 3:
        raise HTTPException(400, "Give a reason")
    await db.ca_memberships.update_one({"id": mid}, {"$set": {"five_year.status": "rejected", "five_year.note": body.note.strip(), "five_year.decided_by": user["email"],
                                                              "five_year.decided_at": now_iso()}, "$unset": {"icai_no": ""}})
    await audit("ca_membership", mid, "five_year_rejected", {**user, "business_id": m.get("home_business_id") or ""}, note=body.note)
    return await _view(await _m(mid))


@router.post("/super/memberships/{mid}/five-year/revoke")
async def revoke(mid: str, body: NoteIn, user=Depends(SUPER)):
    m = await _m(mid)
    fy = m.get("five_year") or {}
    if fy.get("status") != "granted":
        raise HTTPException(400, "The 5-year free plan is not active")
    if len(body.note.strip()) < 3:
        raise HTTPException(400, "Give a reason")
    prev_plan, prev_end = fy.get("prev_plan") or "trial", fy.get("prev_sub_ends")
    await db.ca_memberships.update_one({"id": mid}, {"$set": {"five_year.status": "revoked", "five_year.revoked_by": user["email"], "five_year.revoked_at": now_iso(),
                                                              "five_year.note": body.note.strip(), "plan": prev_plan, "subscription_ends": prev_end}})
    await db.businesses.update_many({"membership_id": mid, "subscription_ends": fy["ends"]}, {"$set": {"plan": prev_plan, "subscription_ends": prev_end}, "$unset": {"five_year_free": ""}})
    await sync(mid)
    if m.get("offline_key"):
        today = datetime.now(timezone.utc).date().isoformat()
        await db.offline_licences.update_one({"key": m["offline_key"], "ca_membership_id": mid},
                                             {"$set": {"expires": today}, "$push": {"history": {"plan": "revoked", "issued": now_iso(), "expires": today, "source": "ca_free_5y_revoked"}}})
    await audit("ca_membership", mid, "five_year_revoked", {**user, "business_id": m.get("home_business_id") or ""}, note=body.note)
    return await _view(await _m(mid))


class TrialIn(BaseModel):
    days: int = Field(ge=1, le=60)


@router.post("/super/memberships/{mid}/extend-trial")
async def super_extend_trial(mid: str, body: TrialIn, user=Depends(SUPER)):
    m = await _m(mid)
    if m.get("subscription_ends"):
        raise HTTPException(400, "This membership has a plan - extend the plan instead")
    ends = await extend_trial(mid, body.days)
    await audit("ca_membership", mid, "trial_extended", {**user, "business_id": m.get("home_business_id") or ""}, note=f"+{body.days} days to {ends[:10]}")
    return await _view(await _m(mid))


class ManualIn(BaseModel):
    firm_name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    phone: str = Field("", max_length=15)
    icai_no: str = Field(pattern=ICAI_RE)


@router.post("/super/memberships")
async def create_manual(body: ManualIn, user=Depends(SUPER)):
    """Offline-only CA membership (no online books), used to issue 5-year offline keys."""
    email = body.email.lower()
    if await db.ca_memberships.find_one({"registered_email": email}):
        raise HTTPException(400, "A CA membership with this email already exists")
    await _icai_free(body.icai_no, "")
    import regsec
    mobile = regsec.norm_mobile(body.phone)
    if mobile and not regsec.MOBILE_RE.match(mobile):
        raise HTTPException(400, "Enter a valid 10-digit Indian mobile number")
    await regsec.assert_unique(email, mobile, body.icai_no)
    m = {"id": new_id(), "number": await _number(), "owner_user_id": None, "home_business_id": None, "firm_name": body.firm_name.strip(), "registered_email": email,
         "phone": mobile, "icai_no": body.icai_no, "trial_start": None, "trial_ends": None, "plan": "offline", "subscription_ends": None,
         "five_year": {"status": "applied", "icai_no": body.icai_no, "applied_at": now_iso(), "applied_by": user["email"]}, "offline_only": True, "source": "manual",
         "created_by": user["email"], "created_at": now_iso()}
    try:
        await db.ca_memberships.insert_one({**m})
    except Exception:
        raise HTTPException(400, "This email or ICAI membership number is already registered")
    await _history(m, "manual_created", user["email"])
    await audit("ca_membership", m["id"], "manual_create", {**user, "business_id": ""}, note=f"{m['number']} {body.firm_name} ICAI {body.icai_no}")
    return await _view(m)


class KeyIn(BaseModel):
    tier: Literal["single", "multi"] = "single"


@router.post("/super/memberships/{mid}/offline-key")
async def offline_key(mid: str, body: KeyIn, user=Depends(SUPER)):
    m = await _m(mid)
    fy = m.get("five_year") or {}
    if fy.get("status") != "granted":
        raise HTTPException(400, "Grant the 5-year free plan first")
    if m.get("offline_key"):
        raise HTTPException(400, f"An offline key was already issued: {m['offline_key']}")
    from billing import new_key
    plan = "offline_multi_first" if body.tier == "multi" else "offline_first"
    key, exp = new_key(), fy["ends"][:10]
    entry = {"plan": plan, "issued": now_iso(), "expires": exp, "source": "ca_free_5y", "payment_id": ""}
    await db.offline_licences.insert_one({"id": new_id(), "key": key, "name": m["firm_name"], "email": m["registered_email"], "phone": m.get("phone", ""), "gstin": "",
                                          "business_name": m["firm_name"], "plan": plan, "tier": body.tier, "max_pcs": 8 if body.tier == "multi" else 1, "expires": exp,
                                          "machines": [], "history": [entry], "ca_membership_id": mid, "created_at": now_iso()})
    await db.ca_memberships.update_one({"id": mid}, {"$set": {"offline_key": key, "offline_key_tier": body.tier}})
    await audit("ca_membership", mid, "offline_key_issued", {**user, "business_id": m.get("home_business_id") or ""}, note=f"{key} ({body.tier}) until {exp}")
    return {"key": key, "expires": exp, "tier": body.tier}
