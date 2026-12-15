"""Round 40: help chat - free help-article bot first; Claude Haiku 5.5 fallback (online, Super Admin switch); Talk to support tickets."""
import os
import re
from datetime import datetime, timedelta, timezone
from typing import List, Literal, Optional

import jwt
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from auth import ALG, super_admin
from db import db, NO_ID, new_id, now_iso, clean
from regsec import client_ip

router = APIRouter(prefix="/api/help")
MODEL = ("anthropic", "claude-haiku-5-5")
AI_PER_HOUR = 20

# (id, title, path, keywords, steps)
A = [
    ("create-invoice", "Create a sales invoice", "/voucher/sales", "invoice bill sales sell tax invoice gst bill banao banaye banana make print create bikri", ["Click New > Sales (or press Alt+S).", "Choose the customer, add items with quantity, rate and GST %.", "Save. Print or share the PDF on WhatsApp from the voucher."]),
    ("purchase", "Enter a purchase bill", "/voucher/purchase", "purchase bill supplier kharid vendor bill input itc", ["Click New > Purchase (Alt+P).", "Pick the supplier, enter their bill number and items with GST.", "Save. GST input credit is posted automatically."]),
    ("receipt", "Record money received", "/voucher/receipt", "receipt payment received collect money customer paid jama", ["Click New > Receipt (Alt+R).", "Choose Cash or Bank and the customer, enter the amount.", "Save. The customer's balance reduces."]),
    ("payment", "Record a payment made", "/voucher/payment", "payment paid supplier expense pay out bhugtan", ["Click New > Payment (Alt+Y).", "Choose Cash or Bank and who you paid, enter the amount.", "Save."]),
    ("ledger", "Add a customer, supplier or ledger", "/ledgers", "ledger customer supplier party account add new khata gstin", ["Open Ledgers and click New ledger.", "Pick the group: Sundry Debtors for customers, Sundry Creditors for suppliers.", "Add GSTIN, state and opening balance, then Save."]),
    ("gst", "File GST returns (GSTR-1, GSTR-3B)", "/reports/gstr-3b", "gst return gstr1 gstr-1 gstr3b 3b json filing tax return", ["Open GST Returns and choose the month.", "Check the GSTR-1 and GSTR-3B summaries.", "Download the JSON / Excel and upload it on the GST portal."]),
    ("eway", "E-way bill JSON", "/eway", "eway e-way ewaybill transport vehicle json", ["Open E-way Bills and pick the invoice.", "Fill transporter, vehicle and distance.", "Download the JSON and upload it on the e-way bill portal."]),
    ("reports", "See Trial Balance, P&L and Balance Sheet", "/reports", "report trial balance profit loss balance sheet day book ledger report", ["Open Reports.", "Pick the report and the date range.", "Export to Excel or PDF from the top right."]),
    ("final-accounts", "Final accounts and year end", "/final-accounts", "final accounts closing stock depreciation year end", ["Open Final Accounts for the Trading, P&L and Balance Sheet.", "Use Year-end > Depreciation & Tax for depreciation.", "Close the year from Year-end Closing."]),
    ("stock", "Manage stock and items", "/stock", "stock item inventory godown location transfer batch expiry dekhe dekhna check", ["Open Stock to add items with unit, HSN and GST.", "Purchases add stock, sales reduce it.", "Use Stock Locations for godowns and transfers."]),
    ("tds", "Deduct and track TDS", "/tds", "tds tcs deduct section 194 challan 26q", ["Set TDS rules in Reports & year end > TDS rules.", "TDS is suggested on payments to parties above the limit.", "See TDS payable and challans on the TDS page."]),
    ("bank", "Import a bank statement", "/ai-books", "bank statement import pdf excel reconcile upload smart accounting", ["Open Smart Accounting > Bank statement.", "Pick your bank and upload the PDF or Excel.", "Review the suggested entries and post them."]),
    ("users", "Add users and roles", "/settings", "user staff login role admin accountant viewer add user", ["Open Settings > Users.", "Add the user with email, password and role (Admin, Accountant or Viewer).", "The plan decides how many users you can add."]),
    ("settings", "Company details, logo and invoice settings", "/settings", "company settings logo gstin address bank upi signature invoice format", ["Open Settings > Company.", "Fill name, GSTIN, address, bank and UPI.", "Upload the logo and signature, then Save."]),
    ("modules", "Switch modules on or off", "/settings", "module switch on off enable disable feature hide menu", ["Open Settings > Modules.", "Turn a module on or off. The menu updates at once.", "Switched-off modules are also blocked on the server."]),
    ("fy", "Change or add a financial year", "/settings", "financial year fy change year new year 2026-27", ["Use the Financial Year picker at the top.", "Add a new year in Settings > Financial years.", "Year-end Closing carries balances forward."]),
    ("backup", "Back up or restore your data", "/settings", "backup restore export data download safe", ["Open Settings > Backup.", "Download the backup file and keep it safe.", "Restore from the same screen when needed."]),
    ("subscription", "Buy, renew or upgrade a plan", "/subscription", "plan price buy renew upgrade subscription payment expired trial", ["Open Subscription.", "Pick the plan and number of users.", "Pay online; the plan starts at once."]),
    ("ca-clients", "CA: add and switch client businesses", "/ca", "ca client switch business firm chartered accountant multiple company", ["Open CA Clients and click Add client.", "Use Switch to work inside a client's books.", "Return to your firm from the top bar."]),
    ("practice", "CA practice management", "/practice", "practice task timesheet dsc fee reminder article staff", ["Switch on Practice management in Settings > Modules.", "Allot tasks, record time, bill fees and send reminders.", "The DSC register warns 30 days before expiry."]),
    ("hr", "HR, payroll, PF and ESI", "/hr", "hr payroll salary slip pf esi ecr attendance leave employee staff add employee", ["Switch on HR & payroll in Settings > Modules.", "Add employees with PF/ESI details, mark attendance and leave.", "Post salary; download the ECR and ESI files and print slips."]),
    ("pos", "Retail POS billing", "/pos", "pos counter retail billing barcode scan cash memo", ["Open POS.", "Scan or search items; the cart totals with GST.", "Take payment and print the bill."]),
    ("hotel", "Hotel & restaurant billing", "/hotel/tables", "hotel restaurant table kot kitchen room check in checkout", ["Open Tables & Billing, pick a table and send items as a KOT.", "The kitchen marks KOTs ready.", "Bill the table, or charge it to a room; check out from Rooms & Guests."]),
    ("events", "Event budgets and vendor bookings", "/events", "event wedding budget vendor booking caterer decor", ["Open Events and create the event with its budget.", "Book vendors and enter their bills.", "Invoice the client; profit updates live."]),
    ("ess", "Employee login: my salary slips and leave", "/", "my salary slip payslip apply leave leave balance employee login self service", ["Sign in with the login your employer gave you.", "Your page shows your salary slips (print with Slip) and leave balance.", "Apply leave with type and dates; your employer approves it."]),
    ("password", "Forgot or change password", "/forgot-password", "password forgot reset change login otp", ["On the login page click Forgot password.", "Enter your email and the code sent to it.", "Set a new password."]),
    ("offline", "Offline Windows software", "/download", "offline windows desktop install exe licence key activate", ["Download the setup from the Download page.", "Install and open it; enter your licence key once.", "It works without internet."]),
]
STOP = set("how to do i the a an in on of for is can my me what where kaise kare karna hai ka ki ke se mein me ko please plz".split())


def _tok(s: str) -> set:
    return {w for w in re.findall(r"[a-z0-9\-]+", s.lower()) if w not in STOP and len(w) > 1}


def search(q: str, n: int = 3) -> list:
    qt = _tok(q)
    out = []
    for aid, title, path, kw, steps in A:
        k = _tok(title) | _tok(kw)
        score = len(qt & k) * 2 + sum(1 for w in qt for x in k if len(w) > 3 and (w in x or x in w) and w != x)
        if score:
            out.append((score, {"id": aid, "title": title, "path": path, "steps": steps}))
    out.sort(key=lambda x: -x[0])
    return [dict(a, score=s) for s, a in out[:n]]


async def _cfg() -> dict:
    return await db.platform_settings.find_one({"_id": "help"}) or {"ai_enabled": True}


async def _who(request: Request) -> dict:
    h = request.headers.get("Authorization", "")
    if h.startswith("Bearer "):
        try:
            p = jwt.decode(h[7:], os.environ["JWT_SECRET"], algorithms=[ALG])
            u = await db.users.find_one({"id": p["sub"]}, {"_id": 0, "id": 1, "name": 1, "email": 1, "business_id": 1, "active": 1, "pw_version": 1})
            if u and (not u.get("active", True) or p.get("pv", 0) != u.get("pw_version", 0)):
                return {"blocked": True}
            if u:
                return {**u, "business_id": p.get("bid") or u["business_id"]}
        except jwt.InvalidTokenError:
            pass
    return {}


class Turn(BaseModel):
    role: Literal["user", "assistant"]
    text: str = Field(max_length=2000)


class AskIn(BaseModel):
    question: str = Field(min_length=2, max_length=500)
    history: List[Turn] = Field([], max_length=10)
    where: Literal["app", "web"] = "app"
    force_ai: bool = False


SYSTEM = ("You are the help assistant inside EASYTALLY BOOKS, an Indian GST accounting and billing software by Hannusoft Private Limited (online at hannusoft.com and as offline Windows software). "
          "Answer ONLY questions about using EASYTALLY BOOKS: vouchers, invoices, ledgers, GST returns, e-way bills, stock, reports, TDS, payroll, settings, plans and similar. "
          "Reply in the user's language (Hindi or English, Hinglish is fine). Keep it short: at most 6 numbered steps naming the exact menu. Plain text only, no markdown symbols like ** or #. "
          "If the question is not about EASYTALLY BOOKS, politely say you can only help with the software. Never give tax or legal opinions beyond how to record it in the software. "
          "If you are not sure the feature exists, say so and suggest the Talk to support button.")


async def _ai(q: str, history: List[Turn], ctx: list, sid: str) -> str:
    from emergentintegrations.llm.chat import LlmChat, StreamDone, TextDelta, UserMessage
    hints = "\n".join(f"- {a['title']} ({a['path']}): " + " ".join(a["steps"]) for a in ctx) or "- (no close article)"
    convo = "\n".join(f"{t.role}: {t.text}" for t in history[-6:])
    chat = LlmChat(api_key=os.environ["EMERGENT_LLM_KEY"], session_id=sid, system_message=SYSTEM).with_model(*MODEL)
    text = ""
    async for ev in chat.stream_message(UserMessage(text=f"Help articles that may be related:\n{hints}\n\nEarlier chat:\n{convo}\n\nUser question: {q}")):
        if isinstance(ev, TextDelta):
            text += ev.content
        elif isinstance(ev, StreamDone):
            break
    return text.strip()


@router.post("/ask")
async def ask(body: AskIn, request: Request):
    who = await _who(request)
    ip = client_ip(request)
    hits = search(body.question)
    base = {"articles": [{k: a[k] for k in ("id", "title", "path")} for a in hits]}
    log = {"id": new_id(), "at": now_iso(), "where": body.where, "user_id": who.get("id", ""), "business_id": who.get("business_id", ""), "ip": ip, "q": body.question[:300]}
    clear = hits and (hits[0]["score"] >= 4 or (hits[0]["score"] >= 2 and (len(hits) == 1 or hits[0]["score"] > hits[1]["score"])))
    if clear and not body.force_ai:
        await db.help_usage.insert_one({**log, "source": "help", "article": hits[0]["id"]})
        return {**base, "source": "help", "answer": hits[0]["title"], "steps": hits[0]["steps"], "path": hits[0]["path"]}
    cfg = await _cfg()
    offline = os.environ.get("OFFLINE_MODE") == "1"
    if offline or not cfg.get("ai_enabled", True):
        await db.help_usage.insert_one({**log, "source": "none"})
        return {**base, "source": "none", "answer": "I could not find this in the help articles. Try other words, or tap Talk to support and our team will reply."}
    since = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
    key = {"user_id": who["id"]} if who.get("id") else {"ip": ip}
    if await db.help_usage.count_documents({**key, "source": "ai", "at": {"$gte": since}}) >= AI_PER_HOUR:
        return {**base, "source": "none", "answer": "You have asked many AI questions this hour. Please try again later, or tap Talk to support."}
    try:
        ans = await _ai(body.question, body.history, hits, log["id"])
    except Exception:
        ans = ""
    if not ans:
        await db.help_usage.insert_one({**log, "source": "ai_error"})
        return {**base, "source": "none", "answer": "The AI helper is busy right now. Please try again, or tap Talk to support."}
    await db.help_usage.insert_one({**log, "source": "ai", "chars": len(ans)})
    return {**base, "source": "ai", "answer": ans}


class TicketIn(BaseModel):
    name: str = Field("", max_length=100)
    email: str = Field("", max_length=120)
    phone: str = Field("", max_length=20)
    message: str = Field(min_length=5, max_length=2000)
    transcript: List[Turn] = Field([], max_length=30)
    where: Literal["app", "web"] = "app"


@router.post("/ticket")
async def ticket(body: TicketIn, request: Request):
    who = await _who(request)
    if who.get("blocked"):
        raise HTTPException(401, "Your login is switched off. Please sign in again.")
    if not who and not (body.email or body.phone):
        raise HTTPException(400, "Enter your email or mobile so support can reply")
    ip = client_ip(request)
    since = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
    if await db.support_tickets.count_documents({**({"user_id": who["id"]} if who else {"ip": ip, "user_id": ""}), "created_at": {"$gte": since}}) >= 5:
        raise HTTPException(429, "Too many tickets from here. Please try again in an hour.")
    biz = await db.settings.find_one({"business_id": who.get("business_id")}, {"_id": 0, "company_name": 1}) if who else None
    n = (await db.counters.find_one_and_update({"_id": "help_ticket"}, {"$inc": {"seq": 1}}, upsert=True, return_document=True))["seq"]
    doc = {"id": new_id(), "number": f"HLP-{n:05d}", "status": "open", "name": body.name or who.get("name", ""), "email": body.email or who.get("email", ""), "phone": body.phone,
           "message": body.message, "transcript": [t.model_dump() for t in body.transcript], "where": body.where, "user_id": who.get("id", ""),
           "business_id": who.get("business_id", ""), "business_name": (biz or {}).get("company_name", ""), "ip": ip, "created_at": now_iso()}
    await db.support_tickets.insert_one({**doc})
    return {"number": doc["number"]}


# ---------- Super Admin ----------
@router.get("/admin")
async def admin_view(user=Depends(super_admin)):
    since = (datetime.now(timezone.utc) - timedelta(days=30)).isoformat()
    agg = await db.help_usage.aggregate([{"$match": {"at": {"$gte": since}}}, {"$group": {"_id": "$source", "n": {"$sum": 1}}}]).to_list(None)
    tickets = clean(await db.support_tickets.find({}, NO_ID).sort("created_at", -1).to_list(200))
    for t in tickets:
        t.pop("ip", None)
    return {"ai_enabled": (await _cfg()).get("ai_enabled", True), "usage_30d": {a["_id"]: a["n"] for a in agg}, "tickets": tickets}


class HelpCfgIn(BaseModel):
    ai_enabled: bool


@router.put("/admin/settings")
async def set_cfg(body: HelpCfgIn, user=Depends(super_admin)):
    await db.platform_settings.update_one({"_id": "help"}, {"$set": {"ai_enabled": body.ai_enabled, "updated_by": user["email"], "updated_at": now_iso()}}, upsert=True)
    return {"ai_enabled": body.ai_enabled}


class TicketStatusIn(BaseModel):
    status: Literal["open", "closed"]


@router.post("/admin/tickets/{tid}")
async def ticket_status(tid: str, body: TicketStatusIn, user=Depends(super_admin)):
    st = {"status": body.status, "updated_at": now_iso(), "closed_by": user["email"] if body.status == "closed" else ""}
    r = await db.support_tickets.update_one({"id": tid}, {"$set": st})
    if not r.matched_count:
        raise HTTPException(404, "Ticket not found")
    return {"ok": True}


class ReplyIn(BaseModel):
    text: str = Field(min_length=2, max_length=3000)
    close: bool = False


@router.post("/admin/tickets/{tid}/reply")
async def reply(tid: str, body: ReplyIn, user=Depends(super_admin)):
    """Support reply: saved on the ticket and emailed to the user (platform email)."""
    from html import escape
    from emailer import send_email
    t = await db.support_tickets.find_one({"id": tid}, NO_ID)
    if not t:
        raise HTTPException(404, "Ticket not found")
    sent = False
    if t.get("email"):
        html = (f"<p>Hi {escape(t.get('name') or 'there')},</p><p>About your help ticket {t['number']}:</p>"
                f"<blockquote style='border-left:3px solid #ccc;padding-left:8px;color:#555'>{escape(t['message'])}</blockquote>"
                f"<p>{escape(body.text).replace(chr(10), '<br>')}</p><p>EASYTALLY BOOKS Support · Hannusoft Private Limited</p>")
        try:
            sent = bool(await send_email(to=t["email"], subject=f"Re: your help ticket {t['number']}", html=html))
        except Exception:
            sent = False
    rep = {"text": body.text, "by": user["email"], "at": now_iso(), "emailed": sent}
    upd = {"updated_at": now_iso(), **({"status": "closed", "closed_by": user["email"]} if body.close else {})}
    await db.support_tickets.update_one({"id": tid}, {"$push": {"replies": rep}, "$set": upd})
    return {"ok": True, "emailed": sent, "reason": "" if sent else ("No email on this ticket" if not t.get("email") else "Email could not be sent; the reply is saved on the ticket")}


@router.get("/articles")
async def articles(q: Optional[str] = None):
    return search(q, 8) if q else [{"id": a[0], "title": a[1], "path": a[2]} for a in A]
