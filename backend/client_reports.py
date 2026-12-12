"""Round 27B feature 4: CA client financial reports (day / week / month / custom), PDF/Excel, own email/WhatsApp sending, schedules, history."""
import asyncio
import re
import io
from pathlib import Path
import logging
import secrets
from calendar import monthrange
from datetime import date, datetime, timedelta, timezone
from typing import List, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, EmailStr, Field

from accounting import GROUP_MAP, GROUPS
from bank_stmt import client_ctx
from db import NO_ID, audit, clean, db, new_id, now_iso
from emailer import site_url
import msg_accounts as msg
import routes_reports as rr

router = APIRouter(prefix="/api")
log = logging.getLogger(__name__)
KINDS = {"pl": "Profit & Loss", "bs": "Balance Sheet", "tb": "Trial Balance", "ledger": "Ledger Statement", "receivables": "Receivables", "payables": "Payables"}
Kind = Literal["pl", "bs", "tb", "ledger", "receivables", "payables"]
Period = Literal["day", "week", "month", "custom"]
MIME = {"pdf": "application/pdf", "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"}
IST = timezone(timedelta(hours=5, minutes=30))


def _d(s: str, what: str) -> date:
    try:
        return date.fromisoformat((s or "")[:10])
    except ValueError:
        raise HTTPException(400, f"Enter a valid {what} date")


def period_range(period: str, on: str = "", frm: str = "", to: str = "") -> tuple:
    if period == "custom":
        a, b = _d(frm, "from"), _d(to, "to")
        if a > b:
            raise HTTPException(400, "The from date must be on or before the to date")
        if (b - a).days > 731:
            raise HTTPException(400, "Choose a range of up to 2 years")
    else:
        d = _d(on if len(on or "") != 7 else on + "-01", "report")
        if period == "day":
            a = b = d
        elif period == "week":
            a = d - timedelta(days=d.weekday())
            b = a + timedelta(days=6)
        else:
            a, b = d.replace(day=1), d.replace(day=monthrange(d.year, d.month)[1])
    return a.isoformat(), b.isoformat()


def _dmy(s):
    return "-".join(reversed(s.split("-"))) if s else ""


def _label(kind, frm, to):
    return f"As on {_dmy(to)}" if kind in ("bs", "tb", "receivables", "payables") else (f"{_dmy(frm)}" if frm == to else f"{_dmy(frm)} to {_dmy(to)}")


async def build(bid: str, kind: str, frm: str, to: str, ledger_id: str = "") -> dict:
    u = {"business_id": bid}
    s = await db.settings.find_one({"business_id": bid}, NO_ID) or {}
    A = lambda k, l: {"key": k, "label": l, "num": True}
    T = lambda k, l: {"key": k, "label": l}
    sec, title = [], KINDS[kind]
    if kind == "pl":
        r = await rr._pl(bid, frm, to)
        for g in GROUPS:
            rows = r["sections"].get(g["key"])
            if rows and g["nature"] in ("income", "expense"):
                sec.append({"title": g["name"], "columns": [T("ledger", "Ledger"), A("amount", "Amount")], "rows": rows,
                            "footer": {"ledger": "Total", "amount": r["totals"][g["key"]]}})
        sec.append({"title": "Result", "columns": [T("ledger", "Particulars"), A("amount", "Amount")],
                    "rows": [{"ledger": "Gross profit", "amount": r["gross_profit"]}, {"ledger": "Net profit" if r["net_profit"] >= 0 else "Net loss", "amount": r["net_profit"]}]})
    elif kind == "bs":
        r = await rr.balance_sheet(to_date=to, project_id=None, user=u)
        cols = [T("group", "Group"), T("ledger", "Ledger"), A("amount", "Amount")]
        li = [{"group": g["group"], **x} for g in r["liabilities"] for x in g["rows"]] + [{"group": "Profit & Loss A/c", "ledger": "Current period", "amount": r["profit_loss"]}]
        if abs(r["opening_difference"]) >= 0.005:
            li.append({"group": "Difference in opening balances", "ledger": "", "amount": r["opening_difference"]})
        sec = [{"title": "Liabilities", "columns": cols, "rows": li, "footer": {"group": "Total liabilities", "amount": r["total_liabilities"]}},
               {"title": "Assets", "columns": cols, "rows": [{"group": g["group"], **x} for g in r["assets"] for x in g["rows"]], "footer": {"group": "Total assets", "amount": r["total_assets"]}}]
    elif kind == "tb":
        r = await rr.trial_balance(to_date=to, project_id=None, user=u)
        sec = [{"title": "", "columns": [T("ledger", "Ledger"), T("group", "Group"), A("debit", "Debit"), A("credit", "Credit")], "rows": r["rows"],
                "footer": {"ledger": "Total", "debit": r["total_debit"], "credit": r["total_credit"]}}]
    elif kind == "ledger":
        if not ledger_id:
            raise HTTPException(400, "Choose a ledger for the ledger statement")
        r = await rr.ledger_statement(ledger_id=ledger_id, from_date=frm, to_date=to, user=u)
        title = f"Ledger Statement - {r['ledger']['name']}"
        rows = [{"date": _dmy(frm), "voucher_no": "", "voucher_type": "", "particulars": "Opening balance", "debit": max(r["opening"], 0), "credit": max(-r["opening"], 0), "balance": r["opening"]}]
        rows += [{**x, "date": _dmy(x["date"])} for x in r["rows"]]
        sec = [{"title": "", "columns": [T("date", "Date"), T("voucher_no", "Voucher"), T("voucher_type", "Type"), T("particulars", "Particulars"), A("debit", "Debit"),
                                          A("credit", "Credit"), A("balance", "Balance (Dr+ / Cr-)")], "rows": rows,
                "footer": {"particulars": "Total / closing", "debit": r["total_debit"], "credit": r["total_credit"], "balance": r["closing"]}}]
    else:
        r = await rr.outstanding(kind=kind, to_date=to, user=u)
        sec = [{"title": "", "columns": [T("ledger", "Party"), T("gstin", "GSTIN"), T("phone", "Phone"), A("amount", "Amount")], "rows": r["rows"],
                "footer": {"ledger": "Total", "amount": r["total"]}}]
    return {"kind": kind, "title": title, "company": s.get("company_name") or "", "subtitle": _label(kind, frm, to), "from_date": frm, "to_date": to, "sections": sec}


def _fmt(v):
    return f"{v:,.2f}" if isinstance(v, (int, float)) else str(v or "")


def to_pdf(rep: dict) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    wide = any(len(s["columns"]) > 5 for s in rep["sections"])
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4) if wide else A4, leftMargin=30, rightMargin=30, topMargin=30, bottomMargin=30, title=rep["title"])
    st = getSampleStyleSheet()
    out = [Paragraph(rep["company"] or "EASYTALLY BOOKS", st["Title"]), Paragraph(f"{rep['title']} &nbsp;|&nbsp; {rep['subtitle']} &nbsp;(Amounts in Rs.)", st["Normal"]), Spacer(1, 10)]
    for s in rep["sections"]:
        if s["title"]:
            out += [Paragraph(f"<b>{s['title']}</b>", st["Heading4"])]
        cols = s["columns"]
        data = [[c["label"] for c in cols]] + [[_fmt(r.get(c["key"])) if c.get("num") else str(r.get(c["key"]) or "") for c in cols] for r in s["rows"]]
        if s.get("footer"):
            data.append([_fmt(s["footer"].get(c["key"])) if c.get("num") and c["key"] in s["footer"] else str(s["footer"].get(c["key"]) or "") for c in cols])
        if len(data) == 1:
            data.append(["No entries"] + [""] * (len(cols) - 1))
        t = Table(data, repeatRows=1, hAlign="LEFT")
        style = [("FONTSIZE", (0, 0), (-1, -1), 8), ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e2e8f0")), ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#cbd5e1")),
                 ("VALIGN", (0, 0), (-1, -1), "MIDDLE")]
        style += [("ALIGN", (i, 0), (i, -1), "RIGHT") for i, c in enumerate(cols) if c.get("num")]
        if s.get("footer"):
            style.append(("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"))
        t.setStyle(TableStyle(style))
        out += [t, Spacer(1, 10)]
    from reportlab.platypus import Image
    gen = Paragraph(f"Generated by EASYTALLY BOOKS on {datetime.now(IST).strftime('%d-%m-%Y %H:%M')} IST", st["Italic"])
    logo = Path(__file__).parent / "assets" / "easytally-logo.png"
    out.append(Table([[Image(str(logo), width=26, height=26), gen]], colWidths=[32, None], hAlign="LEFT",
                     style=[("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LEFTPADDING", (0, 0), (-1, -1), 0)]) if logo.exists() else gen)
    doc.build(out)
    return buf.getvalue()


def to_xlsx(rep: dict) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Font
    wb = Workbook()
    ws = wb.active
    ws.title = "Report"
    ws.append([rep["company"] or "EASYTALLY BOOKS"])
    ws.append([f"{rep['title']} | {rep['subtitle']} (Amounts in Rs.)"])
    ws["A1"].font = Font(bold=True, size=14)
    for s in rep["sections"]:
        ws.append([])
        if s["title"]:
            ws.append([s["title"]])
            ws.cell(ws.max_row, 1).font = Font(bold=True)
        cols = s["columns"]
        ws.append([c["label"] for c in cols])
        for c in ws[ws.max_row]:
            c.font = Font(bold=True)
        for r in s["rows"]:
            ws.append([r.get(c["key"]) if c.get("num") else str(r.get(c["key"]) or "") for c in cols])
        if s.get("footer"):
            ws.append([s["footer"].get(c["key"], "") for c in cols])
            for c in ws[ws.max_row]:
                c.font = Font(bold=True)
    for col in "ABCDEFG":
        ws.column_dimensions[col].width = 22
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def file_name(rep: dict, fmt: str) -> str:
    base = f"{rep['company'] or 'Report'}_{KINDS[rep['kind']]}_{rep['from_date'] if rep['kind'] in ('pl', 'ledger') else ''}{'_' if rep['kind'] in ('pl', 'ledger') else ''}{rep['to_date']}"
    base = re.sub(r"\s*&\s*", " and ", base)
    return re.sub(r"_+", "_", "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in base)).strip("_")[:90] + "." + fmt


def render(rep: dict, fmt: str) -> bytes:
    return to_pdf(rep) if fmt == "pdf" else to_xlsx(rep)


async def make_link(bid: str, rep: dict, fmt: str, ledger_id: str = "") -> str:
    token = secrets.token_urlsafe(18)
    await db.report_links.insert_one({"token": token, "business_id": bid, "kind": rep["kind"], "from_date": rep["from_date"], "to_date": rep["to_date"], "ledger_id": ledger_id,
                                      "fmt": fmt, "expires_at": datetime.now(timezone.utc) + timedelta(days=15)})
    return f"{site_url()}/api/public/client-report/{token}/{file_name(rep, fmt)}"


@router.get("/public/client-report/{token}/{name}")
async def public_file(token: str, name: str):
    l = await db.report_links.find_one({"token": token}, NO_ID)
    if not l or l["expires_at"].replace(tzinfo=timezone.utc) < datetime.now(timezone.utc):
        raise HTTPException(404, "This report link has expired. Ask your accountant to share it again.")
    rep = await build(l["business_id"], l["kind"], l["from_date"], l["to_date"], l.get("ledger_id", ""))
    return Response(render(rep, l["fmt"]), media_type=MIME[l["fmt"]], headers={"Content-Disposition": f'inline; filename="{file_name(rep, l["fmt"])}"'})


def _write(ctx):
    if ctx["role"] == "viewer":
        raise HTTPException(403, "Viewers can look at reports but cannot send them")


@router.get("/ca/clients/{bid}/reports-meta")
async def meta(ctx=Depends(client_ctx)):
    s = await db.settings.find_one({"business_id": ctx["business_id"]}, NO_ID) or {}
    home = ctx["home_business_id"]
    hs = await db.settings.find_one({"business_id": home}, NO_ID) or {}
    leds = await db.ledgers.find({"business_id": ctx["business_id"], "active": True}, {"_id": 0, "id": 1, "name": 1, "group": 1}).sort("name", 1).to_list(5000)
    return {"kinds": KINDS, "client": {"name": s.get("company_name", ""), "email": s.get("email", ""), "phone": s.get("phone", "")},
            "sender": {"name": hs.get("company_name", ""), **await msg.connected(home)}, "role": ctx["role"],
            "ledgers": [{"id": l["id"], "name": l["name"], "group": GROUP_MAP.get(l["group"], {}).get("name", "")} for l in leds]}


@router.get("/ca/clients/{bid}/reports/{kind}")
async def view(kind: Kind, period: Period = "month", on: str = "", from_date: str = "", to_date: str = "", ledger_id: str = "", ctx=Depends(client_ctx)):
    frm, to = period_range(period, on or date.today().isoformat(), from_date, to_date)
    return await build(ctx["business_id"], kind, frm, to, ledger_id)


@router.get("/ca/clients/{bid}/reports/{kind}/file")
async def download(kind: Kind, fmt: Literal["pdf", "xlsx"] = "pdf", period: Period = "month", on: str = "", from_date: str = "", to_date: str = "", ledger_id: str = "",
                   ctx=Depends(client_ctx)):
    frm, to = period_range(period, on or date.today().isoformat(), from_date, to_date)
    rep = await build(ctx["business_id"], kind, frm, to, ledger_id)
    return Response(render(rep, fmt), media_type=MIME[fmt], headers={"Content-Disposition": f'attachment; filename="{file_name(rep, fmt)}"'})


class SendIn(BaseModel):
    kind: Kind
    period: Period = "month"
    on: str = ""
    from_date: str = ""
    to_date: str = ""
    ledger_id: str = ""
    fmt: Literal["pdf", "xlsx"] = "pdf"
    channel: Literal["email", "whatsapp"]
    to: str = Field(min_length=5, max_length=200)
    note: str = Field("", max_length=500)


def _text(rep, client, sender, note=""):
    return (f"Dear {client or 'Sir/Madam'},\n\nPlease find the {rep['title']} ({rep['subtitle']}) for {rep['company'] or 'your business'}."
            + (f"\n\n{note}" if note else "") + f"\n\nRegards,\n{sender or 'Your accountant'}")


async def _history(**kw):
    row = {"id": new_id(), "at": now_iso(), **kw}
    await db.report_history.insert_one({**row})
    return clean(row)


@router.post("/ca/clients/{bid}/reports/send")
async def send(body: SendIn, ctx=Depends(client_ctx)):
    _write(ctx)
    bid, home = ctx["business_id"], ctx["home_business_id"]
    frm, to = period_range(body.period, body.on or date.today().isoformat(), body.from_date, body.to_date)
    rep = await build(bid, body.kind, frm, to, body.ledger_id)
    hs = await db.settings.find_one({"business_id": home}, NO_ID) or {}
    cs = await db.settings.find_one({"business_id": bid}, NO_ID) or {}
    text = _text(rep, cs.get("company_name"), hs.get("company_name"), body.note)
    to_addr = body.to.strip()
    base = {"business_id": bid, "sender_business_id": home, "schedule_id": None, "kinds": [body.kind], "title": rep["title"], "period": rep["subtitle"],
            "from_date": frm, "to_date": to, "fmt": body.fmt, "channel": body.channel, "to": to_addr, "by": ctx["name"]}
    con = await msg.connected(home)
    link = await make_link(bid, rep, body.fmt, body.ledger_id)
    if not con[body.channel]:
        h = await _history(**base, status="one_tap", note="Shared with one tap (own account not connected)", link=link)
        await audit("client_report", bid, "share_one_tap", ctx, note=f"{rep['title']} {rep['subtitle']} by {body.channel} to {to_addr}")
        return {"mode": "one_tap", "link": link, "subject": f"{rep['title']} - {rep['subtitle']}", "text": f"{text}\n\nDownload: {link}", "history": h}
    try:
        if body.channel == "email":
            if "@" not in to_addr:
                raise msg.MsgError("Enter a valid email address")
            await msg.send_mail(home, [to_addr], f"{rep['title']} - {rep['subtitle']} - {rep['company']}", text, [(file_name(rep, body.fmt), render(rep, body.fmt), MIME[body.fmt])])
        else:
            await msg.send_wa(home, to_addr, text, [(link, file_name(rep, body.fmt))])
    except msg.MsgError as e:
        await _history(**base, status="failed", note=str(e), link=link)
        raise HTTPException(400, str(e))
    await audit("client_report", bid, "send", ctx, note=f"{rep['title']} {rep['subtitle']} by {body.channel} to {to_addr}")
    h = await _history(**base, status="sent", note="", link=link)
    return {"mode": "sent", "history": h, "message": f"{rep['title']} sent by {body.channel} to {to_addr}"}


@router.get("/ca/clients/{bid}/reports-history")
async def history(ctx=Depends(client_ctx)):
    return clean(await db.report_history.find({"business_id": ctx["business_id"]}, NO_ID).sort("at", -1).to_list(500))


class ScheduleIn(BaseModel):
    name: str = Field("", max_length=80)
    reports: List[Literal["pl", "bs", "tb", "receivables", "payables"]] = Field(min_length=1, max_length=5)
    frequency: Literal["daily", "weekly", "monthly"]
    hour: int = Field(8, ge=0, le=23)
    fmt: Literal["pdf", "xlsx"] = "pdf"
    emails: List[EmailStr] = Field([], max_length=5)
    phones: List[str] = Field([], max_length=5)
    active: bool = True


def next_run(freq: str, hour: int, after: datetime) -> str:
    """Next IST run time: daily every day, weekly on Monday, monthly on the 1st - at `hour`:00 IST."""
    a = after.astimezone(IST)
    d = a.date()
    for _ in range(40):
        cand = datetime(d.year, d.month, d.day, hour, tzinfo=IST)
        if cand > a and (freq == "daily" or (freq == "weekly" and d.weekday() == 0) or (freq == "monthly" and d.day == 1)):
            return cand.astimezone(timezone.utc).isoformat()
        d += timedelta(days=1)
    raise RuntimeError("no run date")


def sched_period(freq: str, run_at: datetime) -> tuple:
    """Daily: yesterday; weekly: last Mon-Sun; monthly: last month (IST)."""
    d = run_at.astimezone(IST).date()
    if freq == "daily":
        y = d - timedelta(days=1)
        return y.isoformat(), y.isoformat()
    if freq == "weekly":
        end = d - timedelta(days=d.weekday() + 1)
        return (end - timedelta(days=6)).isoformat(), end.isoformat()
    last = d.replace(day=1) - timedelta(days=1)
    return last.replace(day=1).isoformat(), last.isoformat()


def _sched_in(body: ScheduleIn):
    phones = []
    for p in body.phones:
        try:
            phones.append(msg.phone(p))
        except msg.MsgError as e:
            raise HTTPException(400, str(e))
    if not body.emails and not phones:
        raise HTTPException(400, "Add at least one email address or WhatsApp number")
    return {**body.model_dump(), "emails": [str(e) for e in body.emails], "phones": phones}


async def _sched_view(s, home):
    con = await msg.connected(home)
    warn = [f"Connect your {k} in Settings > Email & WhatsApp to send automatically." for k, has in (("email", s["emails"]), ("WhatsApp", s["phones"]))
            if has and not con["email" if k == "email" else "whatsapp"]]
    return {**clean(s), "warnings": warn}


@router.get("/ca/clients/{bid}/report-schedules")
async def schedules(ctx=Depends(client_ctx)):
    rows = await db.report_schedules.find({"business_id": ctx["business_id"]}, NO_ID).sort("created_at", 1).to_list(100)
    return [await _sched_view(s, s["sender_business_id"]) for s in rows]


@router.post("/ca/clients/{bid}/report-schedules")
async def add_schedule(body: ScheduleIn, ctx=Depends(client_ctx)):
    _write(ctx)
    if await db.report_schedules.count_documents({"business_id": ctx["business_id"]}) >= 20:
        raise HTTPException(400, "Up to 20 schedules per client")
    s = {"id": new_id(), "business_id": ctx["business_id"], "sender_business_id": ctx["home_business_id"], **_sched_in(body), "created_by": ctx["name"], "created_at": now_iso(),
         "last_run": None, "last_status": ""}
    s["next_run"] = next_run(s["frequency"], s["hour"], datetime.now(timezone.utc))
    await db.report_schedules.insert_one({**s})
    await audit("report_schedule", s["id"], "create", ctx, after=clean(s))
    return await _sched_view(s, s["sender_business_id"])


@router.put("/ca/clients/{bid}/report-schedules/{sid}")
async def edit_schedule(sid: str, body: ScheduleIn, ctx=Depends(client_ctx)):
    _write(ctx)
    old = await db.report_schedules.find_one({"id": sid, "business_id": ctx["business_id"]}, NO_ID)
    if not old:
        raise HTTPException(404, "Schedule not found")
    upd = {**_sched_in(body), "next_run": next_run(body.frequency, body.hour, datetime.now(timezone.utc))}
    await db.report_schedules.update_one({"id": sid}, {"$set": upd})
    await audit("report_schedule", sid, "update", ctx, before=old, after=upd)
    return await _sched_view({**old, **upd}, old["sender_business_id"])


@router.delete("/ca/clients/{bid}/report-schedules/{sid}")
async def del_schedule(sid: str, ctx=Depends(client_ctx)):
    _write(ctx)
    r = await db.report_schedules.delete_one({"id": sid, "business_id": ctx["business_id"]})
    if not r.deleted_count:
        raise HTTPException(404, "Schedule not found")
    await audit("report_schedule", sid, "delete", ctx)
    return {"ok": True}


async def deliver(s: dict, run_at: datetime, by: str) -> dict:
    bid, home = s["business_id"], s["sender_business_id"]
    frm, to = sched_period(s["frequency"], run_at)
    reps = [await build(bid, k, frm, to) for k in s["reports"]]
    hs = await db.settings.find_one({"business_id": home}, NO_ID) or {}
    cs = await db.settings.find_one({"business_id": bid}, NO_ID) or {}
    con = await msg.connected(home)
    names = ", ".join(r["title"] for r in reps)
    period = f"{_dmy(frm)}" if frm == to else f"{_dmy(frm)} to {_dmy(to)}"
    text = (f"Dear {cs.get('company_name') or 'Sir/Madam'},\n\nYour {s['frequency']} reports for {period}: {names}.\n\nRegards,\n{hs.get('company_name') or 'Your accountant'}")
    base = {"business_id": bid, "sender_business_id": home, "schedule_id": s["id"], "kinds": s["reports"], "title": names, "period": period, "from_date": frm, "to_date": to,
            "fmt": s["fmt"], "by": by}
    counts = {"sent": 0, "failed": 0, "not_connected": 0}
    files = None
    links = [(await make_link(bid, r, s["fmt"]), file_name(r, s["fmt"])) for r in reps]
    base["links"] = [{"url": u, "name": n} for u, n in links]
    for ch, targets in (("email", s["emails"]), ("whatsapp", s["phones"])):
        for t in targets:
            if not con[ch]:
                await _history(**base, channel=ch, to=t, status="not_connected", note=f"Connect your {'email' if ch == 'email' else 'WhatsApp'} in Settings > Email & WhatsApp to send automatically.")
                counts["not_connected"] += 1
                continue
            try:
                if ch == "email":
                    files = files or [(file_name(r, s["fmt"]), render(r, s["fmt"]), MIME[s["fmt"]]) for r in reps]
                    await msg.send_mail(home, [t], f"{s['frequency'].title()} reports {period} - {cs.get('company_name', '')}", text, files)
                else:
                    await msg.send_wa(home, t, text, links)
                await _history(**base, channel=ch, to=t, status="sent", note="")
                counts["sent"] += 1
            except msg.MsgError as e:
                await _history(**base, channel=ch, to=t, status="failed", note=str(e))
                counts["failed"] += 1
    status = ", ".join(f"{v} {k.replace('_', ' ')}" for k, v in counts.items() if v) or "nothing to send"
    await db.report_schedules.update_one({"id": s["id"]}, {"$set": {"last_run": run_at.isoformat(), "last_status": status}})
    return {"status": status, **counts, "from_date": frm, "to_date": to}


@router.post("/ca/clients/{bid}/report-schedules/{sid}/run")
async def run_now(sid: str, ctx=Depends(client_ctx)):
    _write(ctx)
    s = await db.report_schedules.find_one({"id": sid, "business_id": ctx["business_id"]}, NO_ID)
    if not s:
        raise HTTPException(404, "Schedule not found")
    return await deliver(s, datetime.now(timezone.utc), ctx["name"])


async def run_due():
    now = datetime.now(timezone.utc)
    for s in await db.report_schedules.find({"active": True, "next_run": {"$lte": now.isoformat()}}, NO_ID).to_list(200):
        claim = await db.report_schedules.update_one({"id": s["id"], "next_run": s["next_run"]}, {"$set": {"next_run": next_run(s["frequency"], s["hour"], now)}})
        if claim.modified_count:
            try:
                await deliver(s, now, "Scheduler")
            except Exception as e:
                log.error("report schedule %s: %s", s["id"], e)
                await db.report_schedules.update_one({"id": s["id"]}, {"$set": {"last_run": now.isoformat(), "last_status": f"error: {type(e).__name__}"}})


async def scheduler():
    while True:
        try:
            await run_due()
        except Exception as e:
            log.error("report scheduler: %s", e)
        await asyncio.sleep(60)
