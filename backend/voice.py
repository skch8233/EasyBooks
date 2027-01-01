"""Round 50: Voice Accounting. Speak -> transcript -> AI proposal -> preview -> approve -> existing voucher engine. Paid AI credits."""
import difflib
import json
import os
import re
import tempfile
from datetime import date
from typing import List, Literal, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field

from accounting import GROUP_MAP, GROUPS, CASH_BANK, Entry, Item, VoucherIn, compute_items
from ai_acct import _balance, _credit, wallet_key
from auth import ANY
from db import NO_ID, audit, db, new_id, now_iso
from superadmin import SUPER

router = APIRouter(prefix="/api")
MODEL = ("anthropic", "claude-sonnet-5-5")
DEFAULTS = {"per_command": 1, "free_credits": 10, "packs": [{"key": "ai500", "credits": 500, "price": 499}, {"key": "ai2000", "credits": 2000, "price": 1499}]}
PREPARE = ("admin", "accountant", "data_entry", "project_manager")
POST = ("admin", "accountant")
TYPES = ["sales", "purchase", "payment", "receipt", "journal", "contra"]
GROUP_KEYS = [g["key"] for g in GROUPS]


async def settings() -> dict:
    s = await db.platform_settings.find_one({"_id": "voice_ai"}) or {}
    return {k: s.get(k, v) for k, v in DEFAULTS.items()}


async def _module_on(bid: str) -> bool:
    from modules import effective
    m = (await effective(bid)).get("voice")
    return bool(m and m["on"])


async def _owner_key(bid: str) -> str:
    """Free credits are tied to the owner's email (or the CA firm), so deleting and re-creating a business does not repeat them."""
    from ai_acct import firms_of
    firms = await firms_of(bid)
    b = await db.businesses.find_one({"id": bid}, {"_id": 0, "owner_email": 1, "name": 1}) or {}
    if firms:
        st = await db.settings.find_one({"business_id": bid}, {"_id": 0, "gstin": 1}) or {}
        return f"firm:{sorted(f['id'] for f in firms)[0]}:{(st.get('gstin') or b.get('name') or bid).strip().lower()}"
    return f"email:{(b.get('owner_email') or bid).lower()}"


async def _free_grant(bid: str, user: dict):
    s = await settings()
    if s["free_credits"] <= 0:
        return
    key = await _owner_key(bid)
    try:
        await db.voice_free_grants.insert_one({"_id": key, "business_id": bid, "credits": s["free_credits"], "at": now_iso()})
    except Exception:
        return  # already given (or being given) to this owner / firm
    try:
        await _credit(await wallet_key(bid), s["free_credits"], "free", user, f"Welcome gift: {s['free_credits']:g} free AI credits for Voice Accounting")
    except Exception:
        await db.voice_free_grants.delete_one({"_id": key})  # credit failed: release the claim so it is retried next time
        raise
    await db.voice_free_grants.update_one({"_id": key}, {"$set": {"done": True}})


async def _charge(bid: str, credits: float, user: dict, note: str, ref: str):
    key = await wallet_key(bid)
    if not await db.ai_wallets.find_one_and_update({"business_id": key, "balance": {"$gte": credits}}, {"$inc": {"balance": -credits}}):
        raise HTTPException(402, f"Not enough AI credits: this needs {credits:g} and your balance is {await _balance(key):g}. Buy AI credits to continue.")
    await db.ai_credit_log.insert_one({"id": new_id(), "business_id": key, "client_bid": bid, "kind": "usage", "credits": -credits, "note": note, "ref": ref,
                                       "by": user.get("name"), "at": now_iso()})


async def _refund(bid: str, credits: float, user: dict, note: str, ref: str):
    await _credit(await wallet_key(bid), credits, "refund", user, note, bid, ref=ref)


def _need(user, roles, what):
    if user["role"] not in roles:
        raise HTTPException(403, f"Your role ({user['role'].replace('_', ' ')}) cannot {what}")


async def _gate(user):
    if os.environ.get("REACT_APP_OFFLINE") == "1" or os.environ.get("EB_OFFLINE") == "1":
        raise HTTPException(403, "Voice Accounting works in the online app only")
    if not await _module_on(user["business_id"]):
        raise HTTPException(403, "Voice Accounting is switched off. The Admin can switch it on in Settings → Modules.")


@router.get("/voice/status")
async def status(user=Depends(ANY)):
    await _gate(user)
    await _free_grant(user["business_id"], user)
    s = await settings()
    key = await wallet_key(user["business_id"])
    log = await db.ai_credit_log.find({"business_id": key}, NO_ID).sort("at", -1).to_list(30)
    return {"balance": await _balance(key), "per_command": s["per_command"], "packs": s["packs"], "role": user["role"],
            "can_prepare": user["role"] in PREPARE, "can_post": user["role"] in POST, "log": [{k: v for k, v in r.items() if k != "_id"} for r in log]}


# ---------- speech ----------
@router.post("/voice/stt")
async def stt(audio: UploadFile = File(...), language: str = Form(""), user=Depends(ANY)):
    await _gate(user)
    s = await settings()
    if await _balance(await wallet_key(user["business_id"])) < s["per_command"]:
        raise HTTPException(402, "No AI credits left. Buy AI credits to use Voice Accounting.")
    data = await audio.read()
    if len(data) < 2048:
        return {"text": "", "reason": "too_short"}
    if len(data) > 10 * 1024 * 1024:
        raise HTTPException(413, "Recording is too long. Please keep it under a minute.")
    from emergentintegrations.llm.openai import OpenAISpeechToText
    stt_ = OpenAISpeechToText(api_key=os.environ["EMERGENT_LLM_KEY"])
    suffix = os.path.splitext(audio.filename or "")[1] or ".webm"
    try:
        with tempfile.NamedTemporaryFile(suffix=suffix, delete=True) as tmp:  # raw audio lives only for this request
            tmp.write(data)
            tmp.flush()
            with open(tmp.name, "rb") as f:
                r = await stt_.transcribe(file=f, model="whisper-1", response_format="verbose_json", language=language if language in ("hi", "en") else None,
                                          temperature=0, prompt="Accounting entry in Hindi or English: sales, purchase, payment, receipt, journal, contra, ledger, GST, rupees.")
    except Exception:
        raise HTTPException(502, "Could not hear that clearly. Please try again.")
    segs = getattr(r, "segments", None) or []
    fld = lambda x, n, d: x.get(n, d) if isinstance(x, dict) else getattr(x, n, d)
    if segs and all(fld(x, "no_speech_prob", 0) > 0.6 for x in segs):
        return {"text": "", "reason": "no_speech"}
    return {"text": (r.text or "").strip(), "reason": None}


# ---------- understanding ----------
SYSTEM = """You are the voice accounting assistant of EASYTALLY BOOKS, an Indian double-entry accounting app (Tally style).
The user speaks Hindi, English or Hinglish. Understand the request and reply ONLY with one JSON object, no prose, no markdown.

Schema:
{"intent": "entry" | "ledger" | "question" | "report" | "unclear",
 "language": "hi" | "en",                       // language the user spoke (Hinglish = "hi")
 "reply": "one short sentence to speak back, in the user's language",
 "entry": {                                     // intent = entry
   "voucher_type": "sales"|"purchase"|"payment"|"receipt"|"journal"|"contra",
   "date": "YYYY-MM-DD", "narration": "...", "reference_no": "",
   "party": "party ledger name or null",        // sales/purchase only
   "account": "sales or purchase ledger name",  // sales/purchase only
   "items": [{"description": "...", "qty": 1, "rate": 0, "gst_rate": 0, "hsn": ""}],   // sales/purchase only; rate is BEFORE GST
   "lines": [{"ledger": "name", "debit": 0, "credit": 0}],                            // payment/receipt/journal/contra only
   "new_ledgers": [{"name": "...", "group": "<group key>", "gstin": "", "state": ""}],
   "unclear": ["what is unclear or assumed, short"]},
 "ledger": {"name": "...", "group": "<group key>", "gstin": "", "state": "", "phone": "", "opening_balance": 0, "opening_type": "Dr"|"Cr"},
 "question": {"kind": "cash_balance"|"bank_balance"|"receivables"|"payables"|"profit"|"ledger_balance", "ledger": "name or null", "from_date": "YYYY-MM-DD or null", "to_date": "YYYY-MM-DD or null"},
 "report": {"kind": "trial_balance"|"profit_loss"|"balance_sheet", "from_date": "YYYY-MM-DD or null", "to_date": "YYYY-MM-DD or null"},
 "unclear": ["for intent unclear: what to ask the user"]}

Rules:
- Use EXISTING ledger names from the list exactly when they match. Only propose new_ledgers when nothing fits; give a correct group key.
- Expenses ("rent paid 5000 cash", "bijli ka bill 2000 bank se") are payment vouchers: Dr expense ledger, Cr cash/bank.
- Receipt: Dr cash/bank, Cr party/income. Payment: Dr party/expense, Cr cash/bank. Contra: only cash and bank ledgers. Journal for everything else.
- lines must balance: total debit = total credit. Amounts in rupees, numbers only ("5 hazaar" = 5000, "1.5 lakh" = 150000).
- If the user says the amount includes GST, work out the rate before GST.
- Default date is today; "kal" = yesterday. Cash = the Cash ledger. If a bank is not named and there is one bank ledger, use it.
- Never invent a GSTIN. Put every assumption in unclear.
- For entries and ledgers, "reply" says the entry is READY TO CHECK AND APPROVE. Never say it is saved or posted.
Group keys: """ + ", ".join(f"{g['key']} ({g['name']})" for g in GROUPS)


class AskIn(BaseModel):
    text: str = Field(..., min_length=2, max_length=1000)
    language: Literal["", "hi", "en"] = ""


def _json(text: str) -> dict:
    m = re.search(r"\{.*\}", text or "", re.S)
    if not m:
        raise ValueError("no json")
    return json.loads(m.group(0))


async def _ledgers(bid: str) -> list:
    return await db.ledgers.find({"business_id": bid, "active": True}, {"_id": 0, "id": 1, "name": 1, "group": 1, "gstin": 1, "state": 1, "system_key": 1, "blocked": 1}).to_list(5000)


def _match(name: str, leds: list) -> tuple:
    n = (name or "").strip().lower()
    if not n:
        return None, False
    for l in leds:
        if l["name"].lower() == n:
            return l, False
    close = difflib.get_close_matches(n, [l["name"].lower() for l in leds], n=1, cutoff=0.82)
    return (next(l for l in leds if l["name"].lower() == close[0]), True) if close else (None, False)


async def _company(bid: str) -> dict:
    return await db.settings.find_one({"business_id": bid}, {"_id": 0, "state": 1, "company_name": 1, "gstin": 1}) or {}


async def preview(bid: str, e: dict) -> dict:
    """Resolve names to ledgers, build the double-entry lines and list everything that needs a look. Nothing is saved."""
    leds = await _ledgers(bid)
    issues, new = [], {(x.get("name") or "").strip().lower(): x for x in e.get("new_ledgers") or [] if (x.get("name") or "").strip()}
    vt = e.get("voucher_type")
    if vt not in TYPES:
        return {**e, "lines": [], "issues": ["Choose the voucher type"], "balanced": False, "total_debit": 0, "total_credit": 0}

    def res(name, role):
        l, fuzzy = _match(name, leds)
        if l:
            if fuzzy:
                issues.append(f"'{name}' was matched to the existing ledger '{l['name']}'. Check it is right.")
            if l.get("blocked"):
                issues.append(f"Ledger '{l['name']}' is blocked")
            return {"ledger_id": l["id"], "ledger": l["name"], "group": l["group"], "new": False}
        nl = new.get((name or "").strip().lower())
        if not name:
            issues.append(f"Choose the {role}")
            return {"ledger_id": None, "ledger": "", "group": "", "new": False}
        grp = (nl or {}).get("group") if (nl or {}).get("group") in GROUP_KEYS else ""
        issues.append(f"New ledger '{name.strip()}' will be created{(' under ' + GROUP_MAP[grp]['name']) if grp else ' - choose its group'} when you approve")
        return {"ledger_id": None, "ledger": name.strip(), "group": grp, "new": True, "gstin": (nl or {}).get("gstin", ""), "state": (nl or {}).get("state", "")}

    out = {"voucher_type": vt, "date": e.get("date") or date.today().isoformat(), "narration": (e.get("narration") or "")[:500], "reference_no": (e.get("reference_no") or "")[:60],
           "unclear": [str(x)[:200] for x in e.get("unclear") or []][:8]}
    lines = []
    if vt in ("sales", "purchase"):
        party, acct = res(e.get("party"), "party"), res(e.get("account") or ("Sales" if vt == "sales" else "Purchase"), f"{vt} ledger")
        if acct["group"] and acct["group"] != vt:
            issues.append(f"'{acct['ledger']}' must be a {GROUP_MAP[vt]['name']} ledger")
        co = await _company(bid)
        pst = party.get("state") or next((l.get("state") for l in leds if l["id"] == party["ledger_id"]), "") or ""
        gst_type = "inter" if pst and co.get("state") and pst[:2] != co["state"][:2] else "intra"
        items = []
        for i in e.get("items") or []:
            try:
                items.append(Item(description=str(i.get("description") or "")[:200], qty=float(i.get("qty") or 1), rate=float(i.get("rate") or 0),
                                  gst_rate=float(i.get("gst_rate") or 0), hsn=str(i.get("hsn") or "")[:8]))
            except Exception:
                issues.append("One item line has a wrong quantity, rate or GST rate")
        if not items:
            issues.append("Add at least one item with quantity and rate")
        out.update(party=party, account=acct, gst_type=gst_type, items=[i.model_dump() for i in items])
        if items:
            v = VoucherIn(voucher_type=vt, date=out["date"], items=items, gst_type=gst_type)
            calc, t = compute_items(v)
            t = {k: float(x) for k, x in t.items()}
            out["items"] = calc
            dr = vt == "sales"
            lines = [{**party, "debit": t["total"] if dr else 0, "credit": 0 if dr else t["total"]},
                     {**acct, "debit": 0 if dr else t["taxable"], "credit": t["taxable"] if dr else 0}]
            gl = {l.get("system_key"): l for l in leds if l.get("system_key") in ("cgst", "sgst", "igst")}
            for k in ("cgst", "sgst", "igst"):
                if t[k] > 0:
                    g = gl.get(k) or {"id": None, "name": k.upper(), "group": "duties_taxes"}
                    if not gl.get(k):
                        issues.append(f"{k.upper()} ledger is missing. Create it under Duties & Taxes first.")
                    lines.append({"ledger_id": g["id"], "ledger": g["name"], "group": "duties_taxes", "new": False, "auto": True,
                                  "debit": 0 if dr else t[k], "credit": t[k] if dr else 0})
    else:
        for ln in e.get("lines") or []:
            d, c = round(float(ln.get("debit") or 0), 2), round(float(ln.get("credit") or 0), 2)
            r = res(ln.get("ledger"), "ledger")
            if (d > 0) == (c > 0):
                issues.append(f"Line '{r['ledger'] or '?'}' needs either a debit or a credit amount")
            lines.append({**r, "debit": d, "credit": c})
        g = [(x["group"], x) for x in lines]
        if vt == "contra" and any(k and k not in CASH_BANK for k, _ in g):
            issues.append("Contra can use only Cash and Bank ledgers")
        if vt == "payment" and not any(k in CASH_BANK and x["credit"] > 0 for k, x in g):
            issues.append("Payment must be credited to a Cash or Bank ledger")
        if vt == "receipt" and not any(k in CASH_BANK and x["debit"] > 0 for k, x in g):
            issues.append("Receipt must be debited to a Cash or Bank ledger")
        if len(lines) < 2:
            issues.append("A voucher needs at least one debit and one credit line")
    td, tc = round(sum(x["debit"] for x in lines), 2), round(sum(x["credit"] for x in lines), 2)
    if abs(td - tc) >= 0.01:
        issues.append(f"Debit {td:,.2f} and credit {tc:,.2f} do not match")
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", out["date"]):
        issues.append("Date is not valid")
    return {**out, "lines": lines, "total_debit": td, "total_credit": tc, "balanced": abs(td - tc) < 0.01 and td > 0, "issues": list(dict.fromkeys(issues))}


def _inr(x) -> str:
    return f"Rs {x:,.2f}"


async def answer(user: dict, intent: str, q: dict, lang: str) -> dict:
    import routes_reports as rr
    to = q.get("to_date") or date.today().isoformat()
    fy = await db.financial_years.find_one({"business_id": user["business_id"], "start_date": {"$lte": to}, "end_date": {"$gte": to}}, NO_ID) or {}
    fr = q.get("from_date") or fy.get("start_date")
    hi = lang == "hi"
    if intent == "report":
        k = q.get("kind")
        if k == "trial_balance":
            r = await rr.trial_balance(to_date=to, project_id=None, user=user)
            rows = [{"label": x["ledger"], "debit": x["debit"], "credit": x["credit"]} for x in r["rows"]][:40]
            say = (f"ट्रायल बैलेंस {to} तक: कुल डेबिट {_inr(r['total_debit'])}, कुल क्रेडिट {_inr(r['total_credit'])}." if hi else
                   f"Trial balance up to {to}: total debit {_inr(r['total_debit'])}, total credit {_inr(r['total_credit'])}{', balanced' if r['balanced'] else ', NOT balanced'}.")
            return {"title": "Trial Balance", "link": f"/reports/trial-balance?to={to}", "rows": rows, "figures": {"Total debit": r["total_debit"], "Total credit": r["total_credit"]}, "say": say}
        if k == "profit_loss":
            r = await rr.profit_loss(from_date=fr, to_date=to, project_id=None, user=user)
            say = (f"{fr} से {to} तक सकल लाभ {_inr(r['gross_profit'])} और शुद्ध लाभ {_inr(r['net_profit'])}." if hi else
                   f"From {fr} to {to}: gross profit {_inr(r['gross_profit'])}, net profit {_inr(r['net_profit'])}.")
            return {"title": "Profit & Loss", "link": "/reports/profit-loss", "figures": {"Sales": r["totals"].get("sales", 0), "Purchases": r["totals"].get("purchase", 0),
                    "Gross profit": r["gross_profit"], "Net profit": r["net_profit"]}, "say": say}
        if k == "balance_sheet":
            r = await rr.balance_sheet(to_date=to, project_id=None, user=user)
            say = (f"{to} तक कुल संपत्ति {_inr(r['total_assets'])} और कुल देनदारियाँ {_inr(r['total_liabilities'])}." if hi else
                   f"Balance sheet as on {to}: total assets {_inr(r['total_assets'])}, total liabilities {_inr(r['total_liabilities'])}.")
            return {"title": "Balance Sheet", "link": "/reports/balance-sheet", "rows": [{"label": g["group"], "amount": g["total"]} for g in r["assets"] + r["liabilities"]],
                    "figures": {"Total assets": r["total_assets"], "Total liabilities": r["total_liabilities"], "Profit / loss": r["profit_loss"]}, "say": say}
        raise ValueError("report")
    k = q.get("kind")
    if k in ("cash_balance", "bank_balance", "ledger_balance"):
        leds, bal = await rr.closing_signed(user["business_id"], to)
        if k == "ledger_balance":
            l, _ = _match(q.get("ledger") or "", list(leds.values()))
            pick = [l] if l else []
        else:
            pick = [l for l in leds.values() if l["group"] == ("cash" if k == "cash_balance" else "bank")]
        if not pick:
            return {"title": "Balance", "figures": {}, "say": "वह लेजर नहीं मिला." if hi else "I could not find that ledger."}
        fig = {l["name"]: round(bal[l["id"]], 2) for l in pick}
        tot = round(sum(fig.values()), 2)
        name = {"cash_balance": ("कैश", "Cash"), "bank_balance": ("बैंक", "Bank")}.get(k, (pick[0]["name"], pick[0]["name"]))
        say = f"{name[0]} बैलेंस {to} को {_inr(abs(tot))} {'डेबिट' if tot >= 0 else 'क्रेडिट'} है." if hi else f"{name[1]} balance on {to} is {_inr(abs(tot))} {'Dr' if tot >= 0 else 'Cr'}."
        lid = pick[0]["id"] if len(pick) == 1 else ""
        return {"title": f"{name[1]} balance", "figures": fig, "link": f"/reports/ledger?ledger={lid}" if lid else "/reports/trial-balance", "say": say}
    if k in ("receivables", "payables"):
        r = await rr.outstanding(kind=k, to_date=to, user=user)
        top = r["rows"][:5]
        word = ("लेना", "receivable") if k == "receivables" else ("देना", "payable")
        say = (f"कुल {word[0]} बाकी {_inr(r['total'])}." + (f" सबसे ज़्यादा {top[0]['ledger']}: {_inr(top[0]['amount'])}." if top else "")) if hi else \
              (f"Total {word[1]} is {_inr(r['total'])}." + (f" Highest is {top[0]['ledger']} at {_inr(top[0]['amount'])}." if top else ""))
        return {"title": "Outstanding " + word[1], "link": f"/reports/{k}", "rows": [{"label": x["ledger"], "amount": x["amount"]} for x in r["rows"][:20]],
                "figures": {"Total": r["total"]}, "say": say}
    if k == "profit":
        return await answer(user, "report", {**q, "kind": "profit_loss"}, lang)
    raise ValueError("question")


@router.post("/voice/ask")
async def ask(body: AskIn, user=Depends(ANY)):
    await _gate(user)
    bid = user["business_id"]
    s = await settings()
    sid = new_id()
    await _charge(bid, s["per_command"], user, f"Voice: {body.text[:60]}", sid)
    leds = await _ledgers(bid)
    co = await _company(bid)
    ctx = {"today": date.today().isoformat(), "company_state": co.get("state", ""), "ledgers": [[l["name"], l["group"]] for l in leds if not l.get("blocked")][:600]}
    try:
        from emergentintegrations.llm.chat import LlmChat, UserMessage
        chat = LlmChat(api_key=os.environ["EMERGENT_LLM_KEY"], session_id=f"voice-{sid}", system_message=SYSTEM).with_model(*MODEL)
        raw = await chat.send_message(UserMessage(text=f"Context: {json.dumps(ctx, ensure_ascii=False)}\n\nUser said: {body.text}"))
        ai = _json(raw if isinstance(raw, str) else str(raw))
    except Exception:
        await _refund(bid, s["per_command"], user, "Voice: AI could not answer, credit returned", sid)
        raise HTTPException(502, "The AI could not understand that right now. Your credit was returned. Please try again.")
    try:
        doc = json.loads(json.dumps(await _process(user, body, ai, sid, s), default=float))
    except Exception:
        await _refund(bid, s["per_command"], user, "Voice: could not prepare, credit returned", sid)
        raise HTTPException(502, "Could not prepare that. Your credit was returned. Please try again or say it another way.")
    await db.voice_sessions.insert_one({**doc})
    doc.pop("_id", None)
    doc["balance"] = await _balance(await wallet_key(bid))
    return doc


async def _process(user: dict, body: AskIn, ai: dict, sid: str, s: dict) -> dict:
    bid = user["business_id"]
    intent = ai.get("intent") if ai.get("intent") in ("entry", "ledger", "question", "report", "unclear") else "unclear"
    lang = body.language or (ai.get("language") if ai.get("language") in ("hi", "en") else "en")
    doc = {"id": sid, "business_id": bid, "user_id": user["id"], "user_name": user["name"], "role": user["role"], "transcript": body.text, "language": lang,
           "intent": intent, "ai": ai, "status": "answered", "credits": s["per_command"], "created_at": now_iso()}
    if intent in ("entry", "ledger"):
        if user["role"] not in PREPARE:
            doc.update(status="refused", reply="Viewers can only ask questions." if lang != "hi" else "व्यूअर केवल सवाल पूछ सकते हैं.")
        elif intent == "entry":
            doc.update(status="draft", proposal=await preview(bid, ai.get("entry") or {}),
                       reply="एंट्री तैयार है. कृपया जाँचकर अप्रूव करें." if lang == "hi" else "The entry is ready. Please check it and approve.")
        else:
            lg = ai.get("ledger") or {}
            doc.update(status="draft", ledger={k: lg.get(k, "") for k in ("name", "group", "gstin", "state", "phone")} | {"opening_balance": float(lg.get("opening_balance") or 0),
                       "opening_type": "Cr" if lg.get("opening_type") == "Cr" else "Dr"}, reply="नया लेजर तैयार है. कृपया जाँचकर अप्रूव करें." if lang == "hi" else "The new ledger is ready. Please check it and approve.")
    elif intent in ("question", "report"):
        try:
            doc["answer"] = await answer(user, intent, ai.get(intent) or {}, lang)
            doc["reply"] = doc["answer"]["say"]
        except Exception:
            doc.update(intent="unclear", reply="Sorry, I could not work that out. Try asking another way." if lang != "hi" else "माफ़ कीजिए, समझ नहीं पाया. दोबारा पूछिए.")
    else:
        doc["reply"] = ai.get("reply") or ("Please say it again with the amount and ledger." if lang != "hi" else "कृपया रकम और लेजर के साथ दोबारा बोलिए.")
        doc["unclear"] = [str(x)[:200] for x in ai.get("unclear") or []][:5]
    return doc


class PreviewIn(BaseModel):
    entry: dict


@router.post("/voice/sessions/{sid}/preview")
async def re_preview(sid: str, body: PreviewIn, user=Depends(ANY)):
    await _gate(user)
    if not await db.voice_sessions.find_one({"id": sid, "business_id": user["business_id"], "status": {"$in": ["draft", "awaiting_review"]}}, {"_id": 1}):
        raise HTTPException(404, "This voice entry is not open any more")
    return await preview(user["business_id"], _to_ai(body.entry))


def _to_ai(e: dict) -> dict:
    """The edited preview back into the proposal shape (ledger names + new ledger groups)."""
    lines = e.get("lines") or []
    # lines last: the group picked on the preview line wins over the party/account copy
    new = [{"name": x.get("ledger"), "group": x.get("group"), "gstin": x.get("gstin", ""), "state": x.get("state", "")} for x in [e.get("party") or {}, e.get("account") or {}] + lines if x.get("new")]
    return {"voucher_type": e.get("voucher_type"), "date": e.get("date"), "narration": e.get("narration"), "reference_no": e.get("reference_no"),
            "party": (e.get("party") or {}).get("ledger"), "account": (e.get("account") or {}).get("ledger"), "items": e.get("items") or [],
            "lines": [x for x in lines if not x.get("auto")], "new_ledgers": new, "unclear": e.get("unclear") or []}


async def _make_ledgers(user, p: dict, made: list) -> list:
    """Appends each ledger as soon as it exists, so the caller can roll back a partial run."""
    from routes_ledgers import LedgerIn, create_ledger
    seen = set()
    for x in [p.get("party") or {}, p.get("account") or {}] + p["lines"]:
        if x.get("new") and x["ledger"].lower() not in seen:
            seen.add(x["ledger"].lower())
            led = await create_ledger(LedgerIn(name=x["ledger"], group=x["group"], gstin=x.get("gstin") or "", state=x.get("state") or ""), user=user)
            made.append(led)
    return made


@router.post("/voice/sessions/{sid}/approve")
async def approve(sid: str, body: PreviewIn, user=Depends(ANY)):
    await _gate(user)
    bid = user["business_id"]
    sess = await db.voice_sessions.find_one({"id": sid, "business_id": bid}, NO_ID)
    if not sess or sess["status"] not in ("draft", "awaiting_review"):
        raise HTTPException(400, "This voice entry is already handled")
    _need(user, PREPARE, "prepare entries")
    if sess.get("ledger"):
        return await _approve_ledger(sess, body.entry, user)
    p = await preview(bid, _to_ai(body.entry))
    soft = lambda i: (i.startswith("New ledger") and not i.endswith("choose its group")) or "was matched to the existing ledger" in i
    blocking = [i for i in p["issues"] if not soft(i)]
    if not p["balanced"] or blocking:
        raise HTTPException(400, "Fix these first: " + "; ".join(blocking or ["Debit and credit must match"]))
    if user["role"] not in POST:
        await db.voice_sessions.update_one({"id": sid}, {"$set": {"status": "awaiting_review", "edited": p, "prepared_by": user["name"], "prepared_at": now_iso()}})
        await audit("voice", sid, "prepared", user, note=f"{p['voucher_type']} {p['total_debit']:,.2f} sent for review")
        return {"status": "awaiting_review", "message": "Sent to your Accountant or Admin to approve and post."}
    if not await db.voice_sessions.find_one_and_update({"id": sid, "status": {"$in": ["draft", "awaiting_review"]}}, {"$set": {"status": "posting"}}):
        raise HTTPException(400, "This voice entry is already handled")
    made = []
    try:
        await _make_ledgers(user, p, made)
        ids = {m["name"].lower(): m["id"] for m in made}
        fix = lambda x: x.get("ledger_id") or ids.get(x["ledger"].lower())
        narr = (p["narration"] or sess["transcript"])[:500]
        if p["voucher_type"] in ("sales", "purchase"):
            v = VoucherIn(voucher_type=p["voucher_type"], date=p["date"], narration=narr, reference_no=p["reference_no"], party_ledger_id=fix(p["party"]),
                          account_ledger_id=fix(p["account"]), gst_type=p["gst_type"],
                          items=[Item(**{k: i[k] for k in ("description", "qty", "rate", "gst_rate", "hsn", "unit") if k in i}) for i in p["items"]])
        else:
            v = VoucherIn(voucher_type=p["voucher_type"], date=p["date"], narration=narr, reference_no=p["reference_no"],
                          entries=[Entry(ledger_id=fix(x), debit=x["debit"], credit=x["credit"]) for x in p["lines"]])
        from routes_vouchers import create
        res = await create(v, user)
    except Exception:
        for m in made:
            await db.ledgers.delete_one({"id": m["id"], "business_id": bid})
        await db.voice_sessions.update_one({"id": sid}, {"$set": {"status": sess["status"]}})
        raise
    pending = bool(res.get("pending_approval"))
    st = "pending_approval" if pending else "posted"
    await db.voice_sessions.update_one({"id": sid}, {"$set": {"status": st, "edited": p, "approved_by": user["name"], "approved_at": now_iso(),
                                                               "voucher_id": res.get("id") or (res.get("draft") or {}).get("id"), "voucher_no": res.get("voucher_no"), "new_ledgers": [m["name"] for m in made]}})
    await audit("voice", sid, "approved", user, note=f"{p['voucher_type']} {p['total_debit']:,.2f} -> {res.get('voucher_no') or 'approval queue'}")
    return {"status": st, "voucher_id": res.get("id") or (res.get("draft") or {}).get("id"), "voucher_no": res.get("voucher_no"), "new_ledgers": [m["name"] for m in made],
            "message": "Sent to the approval queue (maker-checker is on)." if pending else f"Posted as {res.get('voucher_no')}."}


async def _approve_ledger(sess, e: dict, user):
    if user["role"] not in POST:
        raise HTTPException(403, "Only an Accountant or Admin can create ledgers")
    from routes_ledgers import LedgerIn, create_ledger
    if (e.get("group") or "") not in GROUP_KEYS:
        raise HTTPException(400, "Choose the ledger group")
    led = await create_ledger(LedgerIn(name=(e.get("name") or "").strip(), group=e["group"], gstin=e.get("gstin") or "", state=e.get("state") or "", phone=e.get("phone") or "",
                                       opening_balance=abs(float(e.get("opening_balance") or 0)), opening_type="Cr" if e.get("opening_type") == "Cr" else "Dr"), user=user)
    await db.voice_sessions.update_one({"id": sess["id"]}, {"$set": {"status": "posted", "edited_ledger": e, "approved_by": user["name"], "approved_at": now_iso(), "ledger_id": led["id"]}})
    await audit("voice", sess["id"], "ledger_created", user, note=led["name"])
    return {"status": "posted", "ledger_id": led["id"], "message": f"Ledger '{led['name']}' created."}


@router.post("/voice/sessions/{sid}/cancel")
async def cancel(sid: str, user=Depends(ANY)):
    await _gate(user)
    own = await db.voice_sessions.find_one({"id": sid, "business_id": user["business_id"]}, {"_id": 0, "user_id": 1})
    if own and own["user_id"] != user["id"] and user["role"] not in POST:
        raise HTTPException(403, "You can cancel only your own voice entries")
    r = await db.voice_sessions.find_one_and_update({"id": sid, "business_id": user["business_id"], "status": {"$in": ["draft", "awaiting_review"]}},
                                                    {"$set": {"status": "cancelled", "cancelled_by": user["name"], "cancelled_at": now_iso()}})
    if not r:
        raise HTTPException(400, "This voice entry is already handled")
    await audit("voice", sid, "cancelled", user)
    return {"ok": True}


@router.get("/voice/sessions")
async def sessions(status: Optional[str] = None, user=Depends(ANY)):
    await _gate(user)
    q = {"business_id": user["business_id"], **({"status": status} if status else {})}
    if user["role"] not in POST:
        q["user_id"] = user["id"]
    rows = await db.voice_sessions.find(q, NO_ID).sort("created_at", -1).to_list(100)
    return [{k: v for k, v in r.items() if k != "_id"} for r in rows]


class SpeakIn(BaseModel):
    session_id: str


@router.post("/voice/speak")
async def speak(body: SpeakIn, user=Depends(ANY)):
    """Speaks the stored reply of the user's own session (no free-form text, so it can't be used as a free TTS)."""
    await _gate(user)
    s = await db.voice_sessions.find_one({"id": body.session_id, "business_id": user["business_id"], "user_id": user["id"]}, {"_id": 0, "reply": 1, "language": 1, "spoken": 1})
    if not s or not s.get("reply"):
        raise HTTPException(404, "Nothing to speak")
    if (s.get("spoken") or 0) >= 3:
        raise HTTPException(429, "Already played")
    from emergentintegrations.llm.openai import OpenAITextToSpeech
    text = re.sub(r"\s+", " ", s["reply"].replace("Rs ", "Rupees " if s.get("language") != "hi" else "रुपये "))[:600]
    try:
        audio = await OpenAITextToSpeech(api_key=os.environ["EMERGENT_LLM_KEY"]).generate_speech(text=text, model="tts-1", voice="nova", response_format="mp3")
    except Exception:
        raise HTTPException(502, "Could not play the spoken reply")
    await db.voice_sessions.update_one({"id": body.session_id}, {"$inc": {"spoken": 1}})
    return Response(content=audio, media_type="audio/mpeg", headers={"Cache-Control": "no-store"})


# ---------- Super Admin ----------
class PackIn(BaseModel):
    key: str = Field(..., pattern=r"^[a-z0-9_]{2,20}$")
    credits: int = Field(..., ge=1, le=1000000)
    price: int = Field(..., ge=1, le=10000000)


class VoiceSettingsIn(BaseModel):
    per_command: float = Field(1, ge=0.1, le=100)
    free_credits: int = Field(10, ge=0, le=1000)
    packs: List[PackIn] = Field(..., min_length=1, max_length=6)


@router.get("/platform/voice-ai")
async def get_settings(user=Depends(SUPER)):
    used = await db.ai_credit_log.aggregate([{"$match": {"kind": {"$in": ["usage", "refund"]}, "note": {"$regex": "^Voice: "}}}, {"$group": {"_id": None, "n": {"$sum": "$credits"}}}]).to_list(1)
    net = used[0]["n"] if used else 0
    return {**await settings(), "voice_used": -round(net, 2), "sessions": await db.voice_sessions.count_documents({})}


@router.put("/platform/voice-ai")
async def put_settings(body: VoiceSettingsIn, user=Depends(SUPER)):
    await db.platform_settings.update_one({"_id": "voice_ai"}, {"$set": {**body.model_dump(), "updated_at": now_iso()}}, upsert=True)
    await audit("platform", "", "voice_ai", user, after=body.model_dump())
    return await settings()
