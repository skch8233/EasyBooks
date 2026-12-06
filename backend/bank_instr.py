"""Round 27B feature 3: instruction box before a bank statement upload - plain-English rules for identification, categorisation and reconciliation."""
import re

from accounting import GROUP_MAP
from db import now_iso

ALIAS = {"customer": "sundry_debtors", "customers": "sundry_debtors", "debtor": "sundry_debtors", "debtors": "sundry_debtors", "client": "sundry_debtors",
         "supplier": "sundry_creditors", "suppliers": "sundry_creditors", "vendor": "sundry_creditors", "vendors": "sundry_creditors", "creditor": "sundry_creditors",
         "creditors": "sundry_creditors", "expense": "indirect_expense", "expenses": "indirect_expense", "indirect expense": "indirect_expense",
         "direct expense": "direct_expense", "income": "indirect_income", "indirect income": "indirect_income", "direct income": "direct_income",
         "sales": "sales", "purchase": "purchase", "purchases": "purchase", "bank": "bank", "cash": "cash", "capital": "capital", "drawings": "capital",
         "loan": "loans", "loans": "loans", "tax": "duties_taxes", "taxes": "duties_taxes", "gst": "duties_taxes", "duties": "duties_taxes",
         "fixed asset": "fixed_assets", "fixed assets": "fixed_assets", "asset": "current_assets", "current asset": "current_assets", "liability": "current_liabilities",
         "current liability": "current_liabilities", "advance": "current_assets", "deposit": "current_assets"}
IN_RX = r"^(?:all\s+)?(?:receipts?|credits?|deposits?|money\s+in|inflows?|incoming)\s*(?:from|of|by|with|containing|having|for)?\s*"
OUT_RX = r"^(?:all\s+)?(?:payments?|debits?|withdrawals?|money\s+out|outflows?|outgoing|transfers?)\s*(?:to|of|for|with|containing|having)?\s*"
EXAMPLES = ["ZOMATO = Staff Welfare (expense)", "Receipts from Ramesh -> Ramesh Traders (customer)", "Treat SWIGGY as Staff Welfare",
            "Ignore SWEEP", "Match within 5 days"]


def _group(s: str):
    s = s.lower().strip()
    if s in ALIAS:
        return ALIAS[s]
    for k, g in GROUP_MAP.items():
        if s in (k, k.replace("_", " "), g["name"].lower()) or g["name"].lower().startswith(s):
            return k
    return None


def _target(t: str):
    t = t.strip().strip("'\".")
    m = re.match(r"^(.+?)\s*\(([^)]+)\)$", t) or re.match(r"^(.+?)\s+(?:under|in group|group)\s+(.+)$", t, re.I)
    if m and _group(m.group(2)):
        return m.group(1).strip().strip("'\""), _group(m.group(2))
    return t, None


def _kw(k: str):
    k = k.strip().strip("'\"")
    side = "both"
    for rx, s in ((IN_RX, "in"), (OUT_RX, "out")):
        m = re.match(rx, k, re.I)
        if m and m.end() and k[m.end():].strip():
            k, side = k[m.end():], s
            break
    k = re.sub(r"^(?:all\s+)?(?:entries|transactions|txns|rows|items)\s+(?:with|containing|having|of|for|from|to)\s+", "", k, flags=re.I)
    k = re.sub(r"^(?:with|containing|having|word|text)\s+", "", k, flags=re.I)
    return k.strip().strip("'\"").lower(), side


def parse(text: str) -> dict:
    """Returns {rules: [...], date_days: int|None, not_understood: [...]}."""
    rules, days, bad = [], None, []
    for i, raw in enumerate((text or "").splitlines()[:60]):
        line = re.sub(r"^\s*(?:[-*•]|\d+[.)])\s*", "", raw).strip()
        if not line or line.startswith("#"):
            continue
        m = re.search(r"\bwithin\s+(\d{1,2})\s+days?\b", line, re.I)
        if m and re.match(r"^(?:match|reconcile|book match|tolerance)", line, re.I):
            days = max(0, min(int(m.group(1)), 31))
            continue
        m = re.match(r"^(?:ignore|skip|exclude|reject|do\s*n[o']?t\s+post|leave\s+out)\s+(.+)$", line, re.I)
        if m:
            kw, side = _kw(m.group(1))
            if len(kw) >= 3:
                rules.append({"line": line, "keyword": kw, "side": side, "action": "ignore", "count": 0})
                continue
        m = (re.match(r"^(?:treat|post|book|put|map|classify|categori[sz]e|mark)\s+(.+?)\s+(?:as|to|under|into|in)\s+(.+)$", line, re.I)
             or re.match(r"^(.+?)\s*(?:=>|->|→|=|:)\s*(.+)$", line)
             or re.match(r"^(.+?)\s+(?:is|are|means|goes\s+to|go\s+to|should\s+go\s+to)\s+(.+)$", line, re.I))
        if m:
            kw, side = _kw(m.group(1))
            name, grp = _target(m.group(2))
            if len(kw) >= 3 and len(name) >= 2:
                rules.append({"line": line, "keyword": kw, "side": side, "action": "map", "ledger": name[:120], "group": grp, "count": 0})
                continue
        bad.append(line)
    return {"rules": rules, "date_days": days, "not_understood": bad}


def hit(rule: dict, desc: str, inflow: bool) -> bool:
    if rule["side"] != "both" and (rule["side"] == "in") != inflow:
        return False
    d = (desc or "").lower()
    return rule["keyword"] in d or (" " in rule["keyword"] and rule["keyword"].replace(" ", "") in re.sub(r"\s", "", d))


def apply(t: dict, rules: list, ledgers: list, find):
    """Override the suggestion of transaction t when an instruction matches. Returns the matched rule or None."""
    inflow = t["credit"] > 0
    for r in rules:
        if not hit(r, t["description"], inflow):
            continue
        r["count"] += 1
        if r["action"] == "ignore":
            t["status"], t["reject_reason"] = "rejected", f"Skipped by your instruction: {r['line']}"
            t["history"] = [{"at": now_iso(), "by": "Instruction box", "action": "reject", "reason": t["reject_reason"]}]
            t["suggestion"].update(reason=t["reject_reason"], instruction=True, ledger_id=None, new_ledger=None, match=None)
            return r
        led = find(ledgers, r["ledger"], [r["group"]] if r["group"] else None)[0]
        grp = r["group"] or ("indirect_income" if inflow else "indirect_expense")
        cat = "customer_receipt" if (led or {}).get("group", grp) == "sundry_debtors" else "supplier_payment" if (led or {}).get("group", grp) == "sundry_creditors" \
            else t["suggestion"]["category"]
        t["suggestion"].update(ledger_id=led["id"] if led else None, new_ledger=None if led else {"name": r["ledger"], "group": grp}, confidence=0.97,
                               category=cat, reason=f"Your instruction: {r['line']}", match=None, instruction=True)
        return r
    return None
