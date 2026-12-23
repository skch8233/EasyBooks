"""Round 34 Part 1: secure registration. Built-in image CAPTCHA, email OTP, rate limits, duplicate checks, strong passwords, registration audit."""
import asyncio
import base64
import hashlib
import hmac
import io
import logging
import os
import random
import re
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, HTTPException, Request
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from pydantic import BaseModel, EmailStr, Field

from db import db
from emailer import send_email

router = APIRouter(prefix="/api/auth")
log = logging.getLogger(__name__)
CHARS = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
OTP_TTL, TOKEN_TTL, CAPTCHA_TTL = 10, 30, 10
MOBILE_RE = re.compile(r"^[6-9]\d{9}$")
ICAI_RE = re.compile(r"^\d{6}$")
FONTS = ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf")
LIMITS = {"signup_ip": (10, 3600), "captcha": (60, 3600), "otp_ip": (15, 3600), "otp_email": (5, 3600), "verify_ip": (30, 3600), "manual_pay_ip": (10, 3600), "manual_proof_ip": (20, 3600)}


def _now():
    return datetime.now(timezone.utc)


def _h(*parts: str) -> str:
    return hmac.new(os.environ["JWT_SECRET"].encode(), ":".join(parts).encode(), hashlib.sha256).hexdigest()


def client_ip(request: Request) -> str:
    """Client-supplied X-Forwarded-For entries are ignored: take the hop just before our own proxies (Cloudflare + load balancer)."""
    if cf := request.headers.get("cf-connecting-ip"):
        return cf.strip()
    hops = [h.strip() for h in request.headers.get("x-forwarded-for", "").split(",") if h.strip()]
    n = int(os.environ.get("TRUSTED_PROXY_HOPS", "2"))
    if len(hops) > n:
        return hops[-n - 1]
    return hops[0] if hops else (request.client.host if request.client else "")


def device_of(ua: str) -> str:
    u = ua.lower()
    os_ = next((n for k, n in (("android", "Android"), ("iphone", "iPhone"), ("ipad", "iPad"), ("windows", "Windows"), ("mac os", "Mac"), ("linux", "Linux")) if k in u), "Other")
    br = next((n for k, n in (("edg/", "Edge"), ("chrome/", "Chrome"), ("firefox/", "Firefox"), ("safari/", "Safari")) if k in u), "Other")
    return f"{br} on {os_}{' (mobile)' if 'mobi' in u else ''}"


def password_problem(p: str) -> str | None:
    if len(p) < 8 or len(p) > 128:
        return "Password must be 8 to 128 characters"
    if not (re.search(r"[a-z]", p) and re.search(r"[A-Z]", p) and re.search(r"\d", p) and re.search(r"[^A-Za-z0-9]", p)):
        return "Password needs an uppercase letter, a lowercase letter, a number and a symbol (e.g. Easy@2026)"
    return None


def check_password(p: str):
    if msg := password_problem(p):
        raise HTTPException(400, msg)


def norm_mobile(m: str) -> str:
    d = re.sub(r"\D", "", m or "")
    return d[-10:] if len(d) in (11, 12) and d[:-10] in ("0", "91") else d


async def _limit(kind: str, key: str):
    n, win = LIMITS[kind]
    since = _now() - timedelta(seconds=win)
    if await db.reg_events.count_documents({"kind": kind, "key": key, "ts": {"$gt": since}}) >= n:
        raise HTTPException(429, "Too many attempts from your network. Please wait an hour and try again.")
    await db.reg_events.insert_one({"kind": kind, "key": key, "ts": _now()})


async def assert_unique(email: str = "", mobile: str = "", icai: str = "", own_membership: str = ""):
    """Duplicate checks shared by self sign-up and Super Admin manual memberships."""
    if email and (await db.users.find_one({"email": email}) or await db.ca_memberships.find_one({"registered_email": email, "id": {"$ne": own_membership}})):
        raise HTTPException(400, "An account with this email already exists. Please sign in or use Forgot password.")
    if mobile and (await db.users.find_one({"mobile": mobile}) or await db.ca_memberships.find_one({"phone": mobile, "id": {"$ne": own_membership}})):
        raise HTTPException(400, "This mobile number is already registered with another account")
    if icai and (await db.users.find_one({"icai_no": icai}) or await db.ca_memberships.find_one({"icai_no": icai, "id": {"$ne": own_membership}})
                 or await db.ca_free_claims.find_one({"icai_no": icai, "membership_id": {"$ne": own_membership}})):
        raise HTTPException(400, f"ICAI membership no. {icai} is already registered with another account. Each number can be used once.")


def _captcha_png(text: str) -> str:
    w, h = 200, 70
    img = Image.new("RGB", (w, h), (245, 247, 250))
    d = ImageDraw.Draw(img)
    rnd = random.SystemRandom()
    for _ in range(6):
        d.line([(rnd.randint(0, w), rnd.randint(0, h)), (rnd.randint(0, w), rnd.randint(0, h))], fill=tuple(rnd.randint(120, 200) for _ in range(3)), width=2)
    path = next((f for f in FONTS if os.path.exists(f)), None)
    font = ImageFont.truetype(path, 38) if path else ImageFont.load_default(size=38)
    for i, ch in enumerate(text):
        tile = Image.new("RGBA", (44, 60), (0, 0, 0, 0))
        ImageDraw.Draw(tile).text((6, 4), ch, font=font, fill=tuple(rnd.randint(10, 90) for _ in range(3)))
        tile = tile.rotate(rnd.randint(-28, 28), resample=Image.BICUBIC, expand=0)
        img.paste(tile, (8 + i * 37 + rnd.randint(-3, 3), rnd.randint(0, 10)), tile)
    for _ in range(250):
        d.point((rnd.randint(0, w - 1), rnd.randint(0, h - 1)), fill=tuple(rnd.randint(60, 180) for _ in range(3)))
    img = img.filter(ImageFilter.SMOOTH)
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


@router.get("/captcha")
async def captcha(request: Request):
    await _limit("captcha", client_ip(request))
    text = "".join(secrets.choice(CHARS) for _ in range(5))
    cid = secrets.token_urlsafe(16)
    await db.captchas.insert_one({"id": cid, "answer_hash": _h("cap", cid, text), "expires_at": _now() + timedelta(minutes=CAPTCHA_TTL)})
    return {"id": cid, "image": _captcha_png(text)}


async def _use_captcha(cid: str, answer: str):
    doc = await db.captchas.find_one_and_delete({"id": cid})
    if not doc or doc["expires_at"].replace(tzinfo=timezone.utc) < _now() or not hmac.compare_digest(doc["answer_hash"], _h("cap", cid, answer.strip().upper())):
        raise HTTPException(400, "The CAPTCHA text did not match. Please try the new image.")


class OtpSendIn(BaseModel):
    email: EmailStr
    mobile: str = Field("", max_length=16)
    icai_no: str = Field("", max_length=10)
    captcha_id: str = Field(min_length=8, max_length=64)
    captcha_answer: str = Field(min_length=1, max_length=10)


@router.post("/signup/send-otp")
async def send_otp(body: OtpSendIn, request: Request):
    if os.environ.get("OFFLINE_MODE") == "1":
        raise HTTPException(404, "Not found")
    email, ip = body.email.lower(), client_ip(request)
    await _use_captcha(body.captcha_id, body.captcha_answer)
    mobile = norm_mobile(body.mobile)
    if mobile and not MOBILE_RE.match(mobile):
        raise HTTPException(400, "Enter a valid 10-digit Indian mobile number")
    if body.icai_no.strip() and not ICAI_RE.match(body.icai_no.strip()):
        raise HTTPException(400, "ICAI membership number must be 6 digits")
    await assert_unique(email, mobile, body.icai_no.strip())
    last = await db.email_otps.find_one({"email": email}, sort=[("created_at", -1)])
    if last and last["created_at"].replace(tzinfo=timezone.utc) > _now() - timedelta(seconds=60):
        raise HTTPException(429, "Please wait a minute before asking for another code")
    await _limit("otp_ip", ip)
    await _limit("otp_email", email)
    otp = f"{secrets.randbelow(10 ** 6):06d}"
    await db.email_otps.delete_many({"email": email})
    await db.email_otps.insert_one({"email": email, "otp_hash": _h("otp", email, otp), "attempts": 0, "ip": ip, "created_at": _now(),
                                    "expires_at": _now() + timedelta(minutes=OTP_TTL)})
    html = ("<div style='font-family:Arial,sans-serif;max-width:520px'><h2>EASYTALLY BOOKS</h2><p>Your email verification code is:</p>"
            f"<p style='font-size:30px;font-weight:bold;letter-spacing:6px'>{otp}</p><p>Type it on the sign-up page. It expires in {OTP_TTL} minutes. "
            "If you did not start a sign-up, ignore this email.</p><p style='color:#64748b;font-size:12px'>A product of Hannusoft Private Limited</p></div>")
    try:
        await asyncio.wait_for(send_email(to=email, subject=f"{otp} is your EASYTALLY BOOKS verification code", html=html), timeout=15)
    except Exception as e:  # noqa: BLE001 - never let a mail problem reach the proxy as a 5xx (Cloudflare shows its own error page)
        await db.email_otps.delete_many({"email": email})
        log.error("OTP email failed for %s: %s", email, getattr(e, "detail", repr(e)))
        raise HTTPException(400, "Couldn't send the code to this email. Check the address and try again in a minute.") from None
    return {"ok": True, "expires_in": OTP_TTL * 60, "message": f"We sent a 6-digit code to {email}"}


class OtpVerifyIn(BaseModel):
    email: EmailStr
    otp: str = Field(pattern=r"^\d{6}$")


@router.post("/signup/verify-otp")
async def verify_otp(body: OtpVerifyIn, request: Request):
    email = body.email.lower()
    await _limit("verify_ip", client_ip(request))
    doc = await db.email_otps.find_one_and_update({"email": email, "attempts": {"$lt": 5}, "expires_at": {"$gt": _now()}}, {"$inc": {"attempts": 1}},
                                                  return_document=True)
    if not doc:
        if await db.email_otps.find_one({"email": email, "expires_at": {"$gt": _now()}}):
            raise HTTPException(429, "Too many wrong codes. Ask for a new one.")
        raise HTTPException(400, "The code has expired. Ask for a new one.")
    if not hmac.compare_digest(doc["otp_hash"], _h("otp", email, body.otp)):
        raise HTTPException(400, f"Wrong code. {5 - doc['attempts']} tries left." if doc["attempts"] < 5 else "Wrong code. Ask for a new one.")
    await db.email_otps.delete_many({"email": email})
    token = secrets.token_urlsafe(32)
    await db.email_verifications.insert_one({"token_hash": _h("ev", token), "email": email, "used": False, "verified_at": _now(),
                                             "expires_at": _now() + timedelta(minutes=TOKEN_TTL)})
    return {"ok": True, "email_token": token}


async def signup_limit(request: Request):
    """Round 35: direct sign-up (no CAPTCHA / email code); background limit of 10 new accounts per network per hour."""
    await _limit("signup_ip", client_ip(request))


async def use_email_token(token: str, email: str):
    doc = await db.email_verifications.find_one_and_update({"token_hash": _h("ev", token or ""), "email": email, "used": False, "expires_at": {"$gt": _now()}},
                                                           {"$set": {"used": True, "used_at": _now()}})
    if not doc:
        raise HTTPException(400, "Please verify your email with the code we send before creating the account")


async def ensure_indexes():
    await db.reg_events.create_index("ts", expireAfterSeconds=86400)
    await db.reg_events.create_index([("kind", 1), ("key", 1), ("ts", 1)])
    await db.captchas.create_index("expires_at", expireAfterSeconds=0)
    await db.captchas.create_index("id", unique=True)
    await db.email_otps.create_index("expires_at", expireAfterSeconds=0)
    await db.email_otps.create_index("email")
    await db.email_verifications.create_index("expires_at", expireAfterSeconds=86400)
    await db.email_verifications.create_index("token_hash", unique=True)
    await backfill_mobiles()
    for f in ("mobile", "icai_no"):
        try:
            await db.users.create_index(f, unique=True, name=f"{f}_unique", partialFilterExpression={f: {"$type": "string"}})
        except Exception as e:  # noqa: BLE001
            log.warning("unique index on users.%s not created (existing duplicates?): %s", f, e)


async def backfill_mobiles():
    """Users registered before Round 34: take the mobile from their own business so it counts as taken (first owner wins)."""
    if await db.migrations_done.find_one({"id": "r34_mobiles"}):
        return
    n = 0
    async for u in db.users.find({"mobile": {"$exists": False}, "role": "admin", "demo": {"$ne": True}}, {"_id": 0, "id": 1, "business_id": 1}).sort("created_at", 1):
        b = await db.businesses.find_one({"id": u["business_id"]}, {"_id": 0, "phone": 1})
        m = norm_mobile((b or {}).get("phone", ""))
        if MOBILE_RE.match(m) and not await db.users.find_one({"mobile": m}):
            await db.users.update_one({"id": u["id"]}, {"$set": {"mobile": m, "mobile_from": "business_phone"}})
            n += 1
    await db.migrations_done.insert_one({"id": "r34_mobiles", "at": _now(), "count": n})
    log.info("r34 mobile backfill: %d users", n)
