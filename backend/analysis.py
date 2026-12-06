from datetime import date, timedelta
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query

from auth import ANY
from db import db
from final_accounts import stock_value
from routes_reports import _ledgers, _moves, _open, GROUP_MAP

router = APIRouter(prefix="/api/reports")
r2 = lambda x: round(float(x) + 1e-9, 2)
DATE = r"^\d{4}-\d{2}-\d{2}$"
CA_GROUPS = ("cash", "bank", "sundry_debtors", "current_assets")
CL_GROUPS = ("sundry_creditors", "duties_taxes", "current_liabilities")


def _d(s: str) -> date:
    return date.fromisoformat(s)


def _prev(s: str) -> str:
    return (_d(s) - timedelta(days=1)).isoformat()


async def _position(bid: str, on: str, ledgers: dict) -> dict:
    mv = await _moves(bid, to_date=on)
    g = {}
    for lid, l in ledgers.items():
        dr, cr = mv.get(lid, (0, 0))
        g[l["group"]] = g.get(l["group"], 0) + _open(l, None) + dr - cr
    dr_ = lambda k: g.get(k, 0)
    stock = await stock_value(bid, on)
    cash, debtors, other_ca = dr_("cash") + dr_("bank"), dr_("sundry_debtors"), dr_("current_assets")
    creditors, duties, other_cl = -dr_("sundry_creditors"), -dr_("duties_taxes"), -dr_("current_liabilities")
    fixed, loans, capital = dr_("fixed_assets"), -dr_("loans"), -dr_("capital")
    ca = cash + debtors + other_ca + stock
    cl = creditors + duties + other_cl
    assets = ca + fixed
    reserves = assets - cl - loans - capital
    nw = capital + reserves
    return {k: r2(v) for k, v in {"cash_bank": cash, "debtors": debtors, "inventory": stock, "other_current_assets": other_ca, "current_assets": ca,
                                   "creditors": creditors, "duties_taxes": duties, "other_current_liabilities": other_cl, "current_liabilities": cl,
                                   "working_capital": ca - cl, "fixed_assets": fixed, "loans": loans, "capital": capital, "reserves": reserves,
                                   "net_worth": nw, "capital_employed": nw + loans, "total_assets": assets}.items()}


async def _flows(bid: str, frm: str, to: str, ledgers: dict) -> dict:
    grp = lambda lid: ledgers.get(lid, {}).get("group")
    nat = lambda lid: GROUP_MAP.get(grp(lid), {}).get("nature")
    kind = lambda lid: ledgers.get(lid, {}).get("expense_kind") or (ledgers.get(lid, {}).get("system_key") if ledgers.get(lid, {}).get("system_key") in ("depreciation", "interest") else "")
    vs = await db.vouchers.find({"business_id": bid, "status": "active", "date": {"$gte": frm, "$lte": to}}, {"_id": 0, "entries": 1}).to_list(None)
    f = {"depreciation": 0.0, "interest_accrued": 0.0, "loans_taken": 0.0, "loans_repaid": 0.0, "capital_introduced": 0.0, "drawings": 0.0, "fa_bought": 0.0}
    dep_l, int_l = set(), set()
    for v in vs:
        es = v.get("entries") or []
        fa_cr = sum(e.get("credit") or 0 for e in es if grp(e["ledger_id"]) == "fixed_assets")
        has_loan = any(grp(e["ledger_id"]) == "loans" for e in es)
        exp = [e for e in es if nat(e["ledger_id"]) == "expense"]
        if fa_cr:
            amt = min(fa_cr, sum((e.get("debit") or 0) for e in exp))
            f["depreciation"] += amt
            dep_l |= {e["ledger_id"] for e in exp if e.get("debit")}
        else:
            f["depreciation"] += sum((e.get("debit") or 0) - (e.get("credit") or 0) for e in exp if kind(e["ledger_id"]) == "depreciation")
        if has_loan:
            int_l |= {e["ledger_id"] for e in exp if e.get("debit")}
        for e in es:
            g, dr, cr = grp(e["ledger_id"]), e.get("debit") or 0, e.get("credit") or 0
            if g == "loans":
                f["loans_taken"] += cr; f["loans_repaid"] += dr
            elif g == "capital":
                f["capital_introduced"] += cr; f["drawings"] += dr
            elif g == "fixed_assets":
                f["fa_bought"] += dr
    int_l = {lid for lid in int_l if kind(lid) != "depreciation" and lid not in dep_l} | {lid for lid, l in ledgers.items() if kind(lid) == "interest"}
    for v in vs:
        es = v.get("entries") or []
        if any(grp(e["ledger_id"]) in ("cash", "bank") for e in es):
            continue
        loan_cr = sum(e.get("credit") or 0 for e in es if grp(e["ledger_id"]) == "loans")
        f["interest_accrued"] += min(loan_cr, sum(e.get("debit") or 0 for e in es if e["ledger_id"] in int_l))
    return f, int_l


async def _profit(bid: str, frm: str, to: str, ledgers: dict) -> dict:
    mv = await _moves(bid, from_date=frm, to_date=to, exclude_closing=True)
    fl, int_l = await _flows(bid, frm, to, ledgers)
    t = {}
    interest = tax = 0.0
    dep = fl["depreciation"]
    for lid, l in ledgers.items():
        nat = GROUP_MAP.get(l["group"], {}).get("nature")
        if nat not in ("income", "expense"):
            continue
        dr, cr = mv.get(lid, (0, 0))
        amt = cr - dr if nat == "income" else dr - cr
        t[l["group"]] = t.get(l["group"], 0) + amt
        if nat == "expense":
            if lid in int_l:
                interest += amt
            elif l.get("system_key") == "income_tax":
                tax += amt
    g = lambda k: t.get(k, 0)
    opening, closing = await stock_value(bid, _prev(frm)), await stock_value(bid, to)
    revenue = g("sales") + g("direct_income")
    cogs = opening + g("purchase") + g("direct_expense") - closing
    gp = revenue - cogs
    np_ = gp + g("indirect_income") - g("indirect_expense")
    ebit = np_ + interest + tax
    operating = ebit - g("indirect_income")
    return {k: r2(v) for k, v in {"revenue": revenue, "purchases": g("purchase"), "direct_expenses": g("direct_expense"), "opening_stock": opening,
                                   "closing_stock": closing, "cogs": cogs, "gross_profit": gp, "other_income": g("indirect_income"),
                                   "indirect_expenses": g("indirect_expense"), "depreciation": dep, "interest": interest, "tax": tax,
                                   "operating_profit": operating, "ebit": ebit, "net_profit": np_, **{k: v for k, v in fl.items() if k != "depreciation"}}.items()}


def _div(a, b, pct=False):
    if not b:
        return None
    return r2(a / b * (100 if pct else 1))


def _ratios(p: dict, op: dict, cl: dict, days: int) -> list:
    avg = lambda k: (op[k] + cl[k]) / 2
    inv_t, deb_t, cred_t = _div(p["cogs"], avg("inventory")), _div(p["revenue"], avg("debtors")), _div(p["purchases"] + p["direct_expenses"], avg("creditors"))
    day = lambda x: r2(days / x) if x else None
    R = lambda key, name, value, unit, formula, good: {"key": key, "name": name, "value": value, "unit": unit, "formula": formula, "hint": good}
    return [
        R("current", "Current Ratio", _div(cl["current_assets"], cl["current_liabilities"]), "times", "Current assets ÷ Current liabilities", "About 2 is comfortable; below 1 means bills due exceed liquid assets"),
        R("quick", "Quick Ratio", _div(cl["current_assets"] - cl["inventory"], cl["current_liabilities"]), "times", "(Current assets − Inventory) ÷ Current liabilities", "1 or more is healthy"),
        R("debt_equity", "Debt-Equity Ratio", _div(cl["loans"], cl["net_worth"]), "times", "Loans ÷ Net worth (capital + reserves)", "Below 2 is usually safe for lenders"),
        R("gross_profit", "Gross Profit Ratio", _div(p["gross_profit"], p["revenue"], True), "%", "Gross profit ÷ Sales × 100", "Higher is better; compare month to month"),
        R("net_profit", "Net Profit Ratio", _div(p["net_profit"], p["revenue"], True), "%", "Net profit ÷ Sales × 100", "Higher is better"),
        R("operating_profit", "Operating Profit Ratio", _div(p["operating_profit"], p["revenue"], True), "%", "(Net profit + interest + tax − other income) ÷ Sales × 100", "Profit from the core business"),
        R("inventory_turnover", "Inventory Turnover Ratio", inv_t, "times", f"Cost of goods sold ÷ Average inventory (≈ {day(inv_t) or '—'} days of stock)", "Higher means stock moves faster"),
        R("debtor_turnover", "Debtor Turnover Ratio", deb_t, "times", f"Sales ÷ Average debtors (≈ {day(deb_t) or '—'} days to collect)", "Higher means customers pay faster"),
        R("creditor_turnover", "Creditor Turnover Ratio", cred_t, "times", f"Purchases & direct expenses ÷ Average creditors (≈ {day(cred_t) or '—'} days to pay)", "Lower means you take longer to pay"),
        R("roce", "Return on Capital Employed (ROCE)", _div(p["ebit"], cl["capital_employed"], True), "%", "Profit before interest & tax ÷ (Net worth + Loans) × 100", "Should beat the interest rate on loans"),
        R("roi", "Return on Investment (ROI)", _div(p["net_profit"], cl["net_worth"], True), "%", "Net profit ÷ Net worth (owners' investment) × 100", "Return earned on the owners' money"),
    ], {"inventory_days": day(inv_t), "debtor_days": day(deb_t), "creditor_days": day(cred_t),
        "cash_cycle_days": r2((day(inv_t) or 0) + (day(deb_t) or 0) - (day(cred_t) or 0))}


def _cash_flow(p: dict, op: dict, cl: dict) -> dict:
    ch = lambda k: cl[k] - op[k]
    wc = [("Decrease / (increase) in debtors", -ch("debtors")), ("Decrease / (increase) in inventory", -ch("inventory")),
          ("Decrease / (increase) in other current assets", -ch("other_current_assets")), ("Increase / (decrease) in creditors", ch("creditors")),
          ("Increase / (decrease) in duties & taxes", ch("duties_taxes")), ("Increase / (decrease) in other current liabilities", ch("other_current_liabilities"))]
    operating = p["net_profit"] + p["depreciation"] + p["interest"] + sum(v for _, v in wc)
    bought, sold = _fa(p, ch)
    investing = sold - bought
    acc = p["interest_accrued"]
    fin = [("Loans taken", p["loans_taken"] - acc), ("Loans repaid", -p["loans_repaid"]), ("Capital introduced", p["capital_introduced"]),
           ("Drawings / capital withdrawn", -p["drawings"]), ("Interest paid", -(p["interest"] - acc))]
    financing = sum(v for _, v in fin)
    net = operating + investing + financing
    rows = lambda xs: [{"label": a, "amount": r2(b)} for a, b in xs if abs(b) >= 0.005]
    return {"operating": {"rows": rows([("Net profit", p["net_profit"]), ("Add: depreciation & asset write-offs (non-cash)", p["depreciation"]), ("Add: interest (shown under financing)", p["interest"])] + wc), "total": r2(operating)},
            "investing": {"rows": rows([("Purchase of fixed assets", -bought), ("Sale of fixed assets", sold)]), "total": r2(investing)},
            "financing": {"rows": rows(fin), "total": r2(financing)},
            "net_change": r2(net), "opening_cash": op["cash_bank"], "closing_cash": cl["cash_bank"], "difference": r2(cl["cash_bank"] - op["cash_bank"] - net)}


def _fa(p: dict, ch) -> tuple:
    bought = p["fa_bought"]
    sold = bought - ch("fixed_assets") - p["depreciation"]
    return (bought, sold) if sold >= 0 else (bought - sold, 0.0)


def _fund_flow(p: dict, op: dict, cl: dict) -> dict:
    items = [("Cash & bank", "cash_bank", 1), ("Debtors", "debtors", 1), ("Inventory", "inventory", 1), ("Other current assets", "other_current_assets", 1),
             ("Creditors", "creditors", -1), ("Duties & taxes", "duties_taxes", -1), ("Other current liabilities", "other_current_liabilities", -1)]
    sched = []
    for label, k, sign in items:
        eff = (cl[k] - op[k]) * sign
        sched.append({"item": label, "kind": "Current asset" if sign > 0 else "Current liability", "opening": op[k], "closing": cl[k],
                      "increase_wc": r2(max(eff, 0)), "decrease_wc": r2(max(-eff, 0))})
    ffo = p["net_profit"] + p["depreciation"]
    ch = lambda k: cl[k] - op[k]
    bought, sold = _fa(p, ch)
    src, app = [], []
    (src if ffo >= 0 else app).append({"label": "Funds from operations (net profit + depreciation)" if ffo >= 0 else "Funds lost in operations", "amount": r2(abs(ffo))})
    for side, label, v in ((src, "Loans raised", p["loans_taken"]), (src, "Capital introduced", p["capital_introduced"]), (src, "Sale of fixed assets", sold),
                           (app, "Loans repaid", p["loans_repaid"]), (app, "Drawings / capital withdrawn", p["drawings"]), (app, "Purchase of fixed assets", bought)):
        if abs(v) >= 0.005:
            side.append({"label": label, "amount": r2(v)})
    ts, ta = sum(x["amount"] for x in src), sum(x["amount"] for x in app)
    return {"schedule": sched, "wc_opening": op["working_capital"], "wc_closing": cl["working_capital"], "wc_change": r2(ch("working_capital")),
            "sources": src, "applications": app, "total_sources": r2(ts), "total_applications": r2(ta), "funds_from_operations": r2(ffo),
            "net_increase_wc": r2(ts - ta), "difference": r2(ts - ta - ch("working_capital"))}


async def _analyse(bid: str, frm: str, to: str, ledgers: dict) -> dict:
    op, cl = await _position(bid, _prev(frm), ledgers), await _position(bid, to, ledgers)
    p = await _profit(bid, frm, to, ledgers)
    ratios, cycle = _ratios(p, op, cl, (_d(to) - _d(frm)).days + 1)
    return {"from_date": frm, "to_date": to, "profit": p, "opening": op, "closing": cl, "ratios": ratios, "cycle": cycle,
            "cash_flow": _cash_flow(p, op, cl), "fund_flow": _fund_flow(p, op, cl)}


def _periods(frm: str, to: str, period: str) -> list:
    if period == "year":
        return [(frm, to, "Full period")]
    step = 1 if period == "month" else 3
    out, cur, end = [], _d(frm).replace(day=1), _d(to)
    while cur <= end:
        m = cur.month - 1 + step
        nxt = date(cur.year + m // 12, m % 12 + 1, 1)
        a, b = max(cur, _d(frm)), min(nxt - timedelta(days=1), end)
        label = cur.strftime("%b %Y") if step == 1 else f"{cur.strftime('%b')}–{(nxt - timedelta(days=1)).strftime('%b %Y')}"
        out.append((a.isoformat(), b.isoformat(), label))
        cur = nxt
    return out


def _shift_year(s: str) -> str:
    d = _d(s)
    try:
        return d.replace(year=d.year - 1).isoformat()
    except ValueError:
        return d.replace(year=d.year - 1, day=28).isoformat()


@router.get("/analysis")
async def analysis(from_date: str = Query(pattern=DATE), to_date: str = Query(pattern=DATE), period: Literal["month", "quarter", "year"] = "year",
                   compare: bool = False, user=Depends(ANY)):
    if to_date < from_date:
        raise HTTPException(400, "The end date can't be before the start date")
    if (_d(to_date) - _d(from_date)).days > 731:
        raise HTTPException(400, "Choose a period of up to two years")
    bid = user["business_id"]
    ledgers = await _ledgers(bid)
    whole = await _analyse(bid, from_date, to_date, ledgers)
    out = {**whole, "period": period, "periods": []}
    if period != "year":
        for a, b, label in _periods(from_date, to_date, period):
            x = await _analyse(bid, a, b, ledgers)
            out["periods"].append({"label": label, "from_date": a, "to_date": b, "profit": x["profit"], "closing": x["closing"],
                                   "ratios": {r["key"]: r["value"] for r in x["ratios"]}, "net_cash_flow": x["cash_flow"]["net_change"],
                                   "operating_cash_flow": x["cash_flow"]["operating"]["total"]})
    if compare:
        pf, pt = _shift_year(from_date), _shift_year(to_date)
        pv = await _analyse(bid, pf, pt, ledgers)
        out["previous"] = {"from_date": pf, "to_date": pt, "profit": pv["profit"], "closing": pv["closing"], "ratios": {r["key"]: r["value"] for r in pv["ratios"]},
                           "cash_flow": {k: pv["cash_flow"][k]["total"] for k in ("operating", "investing", "financing")} | {"net_change": pv["cash_flow"]["net_change"]},
                           "cycle": pv["cycle"]}
    return out
