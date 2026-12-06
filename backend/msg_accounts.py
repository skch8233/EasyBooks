"""Round 27B: each business connects its OWN email (SMTP) and WhatsApp (Twilio / Meta Cloud API). Credentials encrypted per business."""
import asyncio
import base64
import hashlib
import json
import logging
import os
import re
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formataddr
from typing import List, Literal, Optional

import httpx
from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, EmailStr, Field

from auth import ADMIN, ANY
from db import audit, db, now_iso

router = APIRouter(prefix="/api/messaging")
def _fernet():
    """Key = HKDF(JWT_SECRET, fixed salt/label), so production needs no extra secret. MSG_ENCRYPTION_KEY is an optional override."""
    override = os.environ.get("MSG_ENCRYPTION_KEY", "").strip()
    if override:
        return Fernet(base64.urlsafe_b64encode(hashlib.sha256(override.encode()).digest())) if len(override) >= 32 else None
    base = os.environ.get("JWT_SECRET", "").strip()
    if len(base) < 16:
        return None
    key = HKDF(algorithm=hashes.SHA256(), length=32, salt=b"easytally-books/msg-accounts/v1", info=b"messaging-credentials").derive(base.encode())
    return Fernet(base64.urlsafe_b64encode(key))


_box = _fernet()
NO_KEY = ("Email & WhatsApp connections are switched off on this server because no encryption key is available "
          "(JWT_SECRET missing, or MSG_ENCRYPTION_KEY shorter than 32 characters). Sharing still works with one tap.")
if not _box:
    logging.getLogger(__name__).error(NO_KEY)


def _need_key():
    if not _box:
        raise HTTPException(503, NO_KEY)


class MsgError(Exception):
    pass


class EmailIn(BaseModel):
    provider: Literal["gmail", "outlook", "zoho", "other"] = "other"
    host: str = Field(min_length=3, max_length=120)
    port: int = Field(587, ge=1, le=65535)
    security: Literal["starttls", "ssl"] = "starttls"
    username: str = Field(min_length=3, max_length=200)
    password: str = Field("", max_length=300)
    from_email: EmailStr
    from_name: str = Field("", max_length=80)


class WaIn(BaseModel):
    provider: Literal["twilio", "meta"]
    account_sid: str = Field("", max_length=64)
    auth_token: str = Field("", max_length=300)
    from_number: str = Field("", max_length=20)
    phone_number_id: str = Field("", max_length=40)
    access_token: str = Field("", max_length=600)
    graph_version: str = Field("v21.0", pattern=r"^v\d{1,2}\.\d$")


class TestIn(BaseModel):
    to: str = Field(min_length=5, max_length=200)


def _mask(s: str, keep: int = 4) -> str:
    return ("•" * 6 + s[-keep:]) if s else ""


def phone(p: str) -> str:
    d = re.sub(r"\D", "", p or "").lstrip("0")
    if len(d) == 10:
        d = "91" + d
    if not 11 <= len(d) <= 15:
        raise MsgError(f"'{p}' is not a valid mobile number. Use 10 digits or +country code.")
    return "+" + d


def _view(kind: str, c: dict) -> dict:
    if kind == "email":
        return {"provider": c["provider"], "host": c["host"], "port": c["port"], "security": c["security"], "username": c["username"],
                "from_email": c["from_email"], "from_name": c.get("from_name", ""), "password": _mask(c.get("password", ""), 2)}
    if c["provider"] == "twilio":
        return {"provider": "twilio", "account_sid": _mask(c["account_sid"]), "from_number": c["from_number"], "auth_token": _mask(c["auth_token"], 2)}
    return {"provider": "meta", "phone_number_id": c["phone_number_id"], "graph_version": c["graph_version"], "access_token": _mask(c["access_token"], 4)}


async def _load(bid: str, kind: str) -> Optional[dict]:
    row = await db.msg_accounts.find_one({"business_id": bid, "kind": kind}, {"_id": 0})
    if not row or not _box:
        return None
    try:
        return json.loads(_box.decrypt(row["cipher"].encode()))
    except InvalidToken:
        return None


async def connected(bid: str) -> dict:
    """Connected only when the saved credentials can be decrypted with this server's key."""
    return {k: (await _load(bid, k)) is not None for k in ("email", "whatsapp")}


def _smtp_send(c: dict, msg: EmailMessage):
    ctx = ssl.create_default_context()
    try:
        if c["security"] == "ssl":
            with smtplib.SMTP_SSL(c["host"], c["port"], context=ctx, timeout=25) as s:
                s.login(c["username"], c["password"])
                s.send_message(msg)
        else:
            with smtplib.SMTP(c["host"], c["port"], timeout=25) as s:
                s.starttls(context=ctx)
                s.login(c["username"], c["password"])
                s.send_message(msg)
    except smtplib.SMTPAuthenticationError:
        raise MsgError("Your email account rejected the login. Check the username and app password (not your normal password).")
    except smtplib.SMTPRecipientsRefused:
        raise MsgError("Your email server refused the recipient address.")
    except smtplib.SMTPException as e:
        raise MsgError(f"Your email server refused the message ({type(e).__name__}).")
    except (OSError, TimeoutError):
        raise MsgError(f"Could not reach {c['host']}:{c['port']}. Check the server name, port and security setting.")


async def send_mail(bid: str, to: List[str], subject: str, text: str, attachments: list = ()):
    c = await _load(bid, "email")
    if not c:
        raise MsgError("Connect your email account in Settings > Email & WhatsApp to send automatically.")
    msg = EmailMessage()
    msg["From"] = formataddr((c.get("from_name") or "", c["from_email"]))
    msg["To"] = ", ".join(to)
    msg["Subject"] = subject
    msg.set_content(text)
    for name, data, mime in attachments:
        main, sub = mime.split("/", 1)
        msg.add_attachment(data, maintype=main, subtype=sub, filename=name)
    await asyncio.to_thread(_smtp_send, c, msg)


async def _wa_post(c: dict, to: str, text: str = "", media_url: str = "", filename: str = ""):
    async with httpx.AsyncClient(timeout=25) as x:
        if c["provider"] == "twilio":
            data = {"From": f"whatsapp:{c['from_number']}", "To": f"whatsapp:{to}"}
            if media_url:
                data["MediaUrl"] = media_url
            if text:
                data["Body"] = text
            r = await x.post(f"https://api.twilio.com/2010-04-01/Accounts/{c['account_sid']}/Messages.json", data=data, auth=(c["account_sid"], c["auth_token"]))
            err = (r.json().get("message") if r.headers.get("content-type", "").startswith("application/json") else "") if r.is_error else ""
        else:
            body = {"messaging_product": "whatsapp", "recipient_type": "individual", "to": to.lstrip("+")}
            if media_url:
                body.update(type="document", document={"link": media_url, "filename": filename or "report", **({"caption": text} if text else {})})
            else:
                body.update(type="text", text={"preview_url": True, "body": text})
            r = await x.post(f"https://graph.facebook.com/{c['graph_version']}/{c['phone_number_id']}/messages", json=body,
                             headers={"Authorization": f"Bearer {c['access_token']}"})
            err = ((r.json().get("error") or {}).get("message") if r.headers.get("content-type", "").startswith("application/json") else "") if r.is_error else ""
    if r.is_error:
        who = "Twilio" if c["provider"] == "twilio" else "Meta WhatsApp"
        raise MsgError(f"{who} refused the message (HTTP {r.status_code}){': ' + err[:200] if err else ''}")


async def send_wa(bid: str, to: str, text: str, docs: list = ()):
    """docs: [(public_url, filename)]. Twilio ignores the body on media, so text goes first."""
    c = await _load(bid, "whatsapp")
    if not c:
        raise MsgError("Connect your WhatsApp account in Settings > Email & WhatsApp to send automatically.")
    to = phone(to)
    try:
        if text:
            await _wa_post(c, to, text=text)
        for url, name in docs:
            await _wa_post(c, to, media_url=url, filename=name)
    except httpx.HTTPError:
        raise MsgError("Could not reach the WhatsApp service. Try again in a minute.")


@router.get("/accounts")
async def accounts(user=Depends(ANY)):
    rows = await db.msg_accounts.find({"business_id": user["business_id"]}, {"_id": 0, "cipher": 0}).to_list(5)
    by = {r["kind"]: r for r in rows}
    ok = await connected(user["business_id"])
    for k, r in by.items():
        r["needs_reconnect"] = not ok[k]
    return {"can_edit": user["role"] == "admin", "available": bool(_box), "notice": "" if _box else NO_KEY, **{k: by.get(k) for k in ("email", "whatsapp")}}


async def _save(user: dict, kind: str, c: dict):
    _need_key()
    await db.msg_accounts.update_one({"business_id": user["business_id"], "kind": kind},
                                     {"$set": {"business_id": user["business_id"], "kind": kind, "cipher": _box.encrypt(json.dumps(c).encode()).decode(),
                                               "view": _view(kind, c), "updated_at": now_iso(), "updated_by": user["name"]}}, upsert=True)
    await audit("msg_account", user["business_id"], f"save_{kind}", user, after=_view(kind, c))
    return await accounts(user)


@router.put("/email")
async def put_email(body: EmailIn, user=Depends(ADMIN)):
    _need_key()
    c = body.model_dump()
    c["password"] = re.sub(r"\s", "", c["password"]) or ((await _load(user["business_id"], "email")) or {}).get("password", "")
    if not c["password"]:
        raise HTTPException(400, "Enter the app password for this email account")
    return await _save(user, "email", c)


@router.put("/whatsapp")
async def put_wa(body: WaIn, user=Depends(ADMIN)):
    _need_key()
    c = body.model_dump()
    old = (await _load(user["business_id"], "whatsapp")) or {}
    same = old.get("provider") == c["provider"]
    if c["provider"] == "twilio":
        c["auth_token"] = c["auth_token"].strip() or (old.get("auth_token", "") if same else "")
        c["account_sid"] = c["account_sid"].strip() or (old.get("account_sid", "") if same else "")
        if not re.fullmatch(r"AC[0-9a-fA-F]{32}", c["account_sid"]):
            raise HTTPException(400, "Twilio Account SID starts with AC followed by 32 letters/digits")
        if not c["auth_token"]:
            raise HTTPException(400, "Enter the Twilio Auth Token")
        try:
            c["from_number"] = phone(c["from_number"])
        except MsgError as e:
            raise HTTPException(400, f"WhatsApp sender number: {e}")
        c = {k: c[k] for k in ("provider", "account_sid", "auth_token", "from_number")}
    else:
        c["access_token"] = c["access_token"].strip() or (old.get("access_token", "") if same else "")
        if not re.fullmatch(r"\d{6,20}", c["phone_number_id"].strip()):
            raise HTTPException(400, "Meta Phone Number ID is a number (WhatsApp Manager > API setup)")
        if not c["access_token"]:
            raise HTTPException(400, "Enter the Meta access token")
        c = {k: c[k].strip() for k in ("provider", "phone_number_id", "access_token", "graph_version")}
    return await _save(user, "whatsapp", c)


@router.delete("/{kind}")
async def disconnect(kind: Literal["email", "whatsapp"], user=Depends(ADMIN)):
    await db.msg_accounts.delete_one({"business_id": user["business_id"], "kind": kind})
    await audit("msg_account", user["business_id"], f"remove_{kind}", user)
    return await accounts(user)


@router.post("/{kind}/test")
async def test_send(kind: Literal["email", "whatsapp"], body: TestIn, user=Depends(ADMIN)):
    _need_key()
    bid = user["business_id"]
    s = await db.settings.find_one({"business_id": bid}, {"_id": 0, "company_name": 1}) or {}
    name = s.get("company_name") or "your business"
    try:
        if kind == "email":
            if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", body.to.strip()):
                raise MsgError("Enter a valid email address")
            await send_mail(bid, [body.to.strip()], f"Test email from {name}", f"This is a test email from EASYTALLY BOOKS.\nYour email account is connected for {name}.")
        else:
            await send_wa(bid, body.to, f"Test message from EASYTALLY BOOKS: WhatsApp is connected for {name}.")
        ok, err = True, ""
    except MsgError as e:
        ok, err = False, str(e)
    await db.msg_accounts.update_one({"business_id": bid, "kind": kind}, {"$set": {"last_test": {"ok": ok, "error": err, "to": body.to, "at": now_iso()}}})
    if not ok:
        raise HTTPException(400, err)
    return {"ok": True, "message": f"Test {'email' if kind == 'email' else 'message'} sent to {body.to}"}


class ShareIn(BaseModel):
    channel: Literal["whatsapp", "email"] = "whatsapp"
    to: str = Field("", max_length=200)


async def share(bid: str, body: Optional[ShareIn], phone_: str, email_: str, subject: str, text: str) -> dict:
    """Send from the business's own account when connected; otherwise return what the browser needs for one-tap sharing."""
    body = body or ShareIn()
    to = (body.to or (phone_ if body.channel == "whatsapp" else email_) or "").strip()
    out = {"channel": body.channel, "to": to, "phone": phone_, "email": email_, "subject": subject, "text": text}
    if not (await connected(bid))[body.channel] or not to:
        return {**out, "mode": "one_tap"}
    try:
        if body.channel == "email":
            if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", to):
                raise MsgError("Enter a valid email address")
            await send_mail(bid, [to], subject, text.replace("*", ""))
        else:
            await send_wa(bid, to, text)
    except MsgError as e:
        raise HTTPException(400, str(e))
    return {**out, "mode": "sent"}
