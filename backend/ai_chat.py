"""Round 28 Phase 3 (free): Quick Answers - fixed questions answered from the books, no AI, every answer linked to its records."""
from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from auth import ANY
from db import db

router = APIRouter(prefix="/api/quick-answers")
TOOLS = {
    "profit": "profit & loss for a period (from, to)",
    "monthly_profit": "month-by-month sales, expenses and profit for a period (from, to)",
    "overdue_customers": "customers with overdue bills as of a date (to)",
    "payables": "suppliers to pay, bill-wise (to)",
    "gst_liability": "GST payable / ITC for a month (month YYYY-MM)",
    "stock_value": "stock on hand, value and low-stock items (to)",
    "item_profit": "item-wise sales, cost and gross profit; finds loss-making products (from, to)",
    "project_profit": "project-wise income, expense and profit (from, to)",
    "cash_bank": "cash and bank balances (to)",
    "top_expenses": "largest expense ledgers for a period (from, to)",
    "monthly_report": "monthly financial report pack: P&L, balance sheet totals, receivables, payables, cash (month YYYY-MM)",
}
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


def _fy_bounds(d: date):
    s = date(d.year if d.month >= 4 else d.year - 1, 4, 1)
    return s.isoformat(), date(s.year + 1, 3, 31).isoformat()


def _month(m: str, today: date):
    try:
        y, mm = int(m[:4]), int(m[5:7])
        a = date(y, mm, 1)
    except (ValueError, TypeError):
        a = today.replace(day=1)
    b = (a.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)
    return a.isoformat(), b.isoformat(), a.strftime("%Y-%m")


def _link(kind, label, to, **kw):
    return {"id": f"{kind}:{kw.get('ref') or to}", "label": label, "to": to}


async def run_tool(c: dict, user: dict) -> dict:
    import routes_reports as rr
    from billwise import bill_outstanding
    bid, today = user["business_id"], date.today()
    fs, fe = _fy_bounds(today)
    frm, to = (c.get("from") or fs)[:10], (c.get("to") or min(fe, today.isoformat()))[:10]
    try:
        date.fromisoformat(frm), date.fromisoformat(to)
    except ValueError:
        frm, to = fs, today.isoformat()
    t = c.get("tool")
    rq = f"from={frm}&to={to}"
    if t == "profit":
        r = await rr._pl(bid, frm, to)
        exp = sorted([x for k, v in r["sections"].items() if k.endswith("expense") or k == "purchase" for x in v], key=lambda x: -x["amount"])[:5]
        return {"data": {"from": frm, "to": to, "gross_profit": r["gross_profit"], "net_profit": r["net_profit"], "totals": r["totals"], "top_expenses": exp},
                "links": [_link("report", "Profit & Loss", f"/reports/profit-loss?{rq}")] + [_link("ledger", x["ledger"], f"/reports/ledger?ledger={x['ledger_id']}", ref=x["ledger_id"]) for x in exp]}
    if t == "monthly_profit":
        out, a = [], date.fromisoformat(frm).replace(day=1)
        while a.isoformat() <= to and len(out) < 24:
            b = (a.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)
            r = await rr._pl(bid, a.isoformat(), b.isoformat())
            tt = r["totals"]
            out.append({"month": f"{MONTHS[a.month - 1]} {a.year}", "sales": tt.get("sales", 0) + tt.get("direct_income", 0) + tt.get("indirect_income", 0),
                        "expenses": tt.get("purchase", 0) + tt.get("direct_expense", 0) + tt.get("indirect_expense", 0), "net_profit": r["net_profit"]})
            a = b + timedelta(days=1)
        return {"data": {"months": out}, "links": [_link("report", "Profit & Loss", f"/reports/profit-loss?{rq}")]}
    if t in ("overdue_customers", "payables"):
        r = await bill_outstanding(kind="receivable" if t == "overdue_customers" else "payable", to_date=to, user=user)
        rows = []
        for p in r["parties"]:
            od = [b for b in p["bills"] if b["overdue"]] if t == "overdue_customers" else p["bills"]
            amt = round(sum(b["pending"] for b in od), 2)
            if amt > 0:
                rows.append({"party": p["party"], "ledger_id": p["ledger_id"], "amount": amt, "oldest_days": max((b["days_overdue"] or 0) for b in od), "bills": len(od)})
        rows.sort(key=lambda x: -x["amount"])
        rep = "bills-receivable" if t == "overdue_customers" else "bills-payable"
        return {"data": {"as_of": to, "total": round(sum(x["amount"] for x in rows), 2), "parties": rows[:15], "ageing": r["buckets"]},
                "links": [_link("report", "Bill-wise " + ("receivables" if t == "overdue_customers" else "payables"), f"/reports/{rep}?to={to}")]
                + [_link("ledger", x["party"], f"/reports/ledger?ledger={x['ledger_id']}", ref=x["ledger_id"]) for x in rows[:6]]}
    if t == "gst_liability":
        from gst import gstr3b
        a, b, m = _month(c.get("month") or to[:7], today)
        r = await gstr3b(month=m, user=user)
        return {"data": {"month": m, "gstr3b": {k: v for k, v in r.items() if not isinstance(v, list) or len(v) < 20}}, "links": [_link("report", f"GSTR-3B {m}", f"/reports/gstr-3b?month={m}")]}
    if t == "stock_value":
        from stock import list_items
        r = await list_items(to_date=to, user=user)
        items = sorted(r["items"], key=lambda x: -x["value"])
        return {"data": {"as_of": to, "total_value": r["total_value"], "items": len(items), "top": [{k: i[k] for k in ("name", "on_hand", "unit", "avg_cost", "value")} for i in items[:10]],
                         "low_stock": [i["name"] for i in items if i["low"] or i["negative"]][:10]}, "links": [_link("page", "Stock", "/stock")]}
    if t == "item_profit":
        from stock import _moves
        mv = await _moves(bid, to_date=to)
        agg = await db.vouchers.aggregate([{"$match": {"business_id": bid, "status": "active", "voucher_type": "sales", "date": {"$gte": frm, "$lte": to}}}, {"$unwind": "$items"},
                                           {"$match": {"items.stock_item_id": {"$ne": None}}},
                                           {"$group": {"_id": "$items.stock_item_id", "qty": {"$sum": "$items.qty"}, "sales": {"$sum": "$items.amount"}}}]).to_list(None)
        names = {s["id"]: s for s in await db.stock_items.find({"business_id": bid}, {"_id": 0, "id": 1, "name": 1}).to_list(5000)}
        rows = []
        for a_ in agg:
            m = mv.get(a_["_id"]) or {}
            cost = (m.get("pur_amt", 0) / m["pur_qty"]) if m.get("pur_qty") else 0
            gp = round(a_["sales"] - cost * a_["qty"], 2)
            rows.append({"item": names.get(a_["_id"], {}).get("name", "?"), "qty": a_["qty"], "sales": round(a_["sales"], 2), "cost": round(cost * a_["qty"], 2), "gross_profit": gp,
                         "cost_known": bool(cost)})
        rows.sort(key=lambda x: x["gross_profit"])
        return {"data": {"from": frm, "to": to, "items": rows[:20], "loss_making": [r for r in rows if r["gross_profit"] < 0 and r["cost_known"]][:10]},
                "links": [_link("page", "Stock", "/stock"), _link("report", "Sales register", f"/reports/sales-register?{rq}")]}
    if t == "project_profit":
        from final_accounts import project_summary
        r = await project_summary(from_date=frm, to_date=to, user=user)
        rows = r.get("rows", r) if isinstance(r, dict) else r
        return {"data": {"from": frm, "to": to, "projects": rows[:20] if isinstance(rows, list) else rows}, "links": [_link("report", "Project P&L", f"/reports/project-pl?{rq}")]}
    if t == "cash_bank":
        ledgers, bal = await rr.closing_signed(bid, to)
        rows = [{"ledger": l["name"], "ledger_id": l["id"], "balance": round(bal[l["id"]], 2)} for l in ledgers.values() if l["group"] in ("cash", "bank")]
        return {"data": {"as_of": to, "accounts": rows, "total": round(sum(r["balance"] for r in rows), 2)},
                "links": [_link("ledger", r["ledger"], f"/reports/ledger?ledger={r['ledger_id']}", ref=r["ledger_id"]) for r in rows[:6]]}
    if t == "top_expenses":
        r = await rr._pl(bid, frm, to)
        exp = sorted([x for k, v in r["sections"].items() if "expense" in k or k == "purchase" for x in v], key=lambda x: -x["amount"])[:10]
        return {"data": {"from": frm, "to": to, "expenses": exp}, "links": [_link("ledger", x["ledger"], f"/reports/ledger?ledger={x['ledger_id']}", ref=x["ledger_id"]) for x in exp[:6]]}
    if t == "monthly_report":
        a, b, m = _month(c.get("month") or to[:7], today)
        pl = await rr._pl(bid, a, b)
        bs = await rr.balance_sheet(to_date=b, project_id=None, user=user)
        rec = await rr.outstanding(kind="receivables", to_date=b, user=user)
        pay = await rr.outstanding(kind="payables", to_date=b, user=user)
        cb = await run_tool({"tool": "cash_bank", "to": b}, user)
        return {"data": {"month": m, "sales_and_income": pl["totals"], "gross_profit": pl["gross_profit"], "net_profit": pl["net_profit"], "total_assets": bs["total_assets"],
                         "receivables": rec["total"], "payables": pay["total"], "cash_bank": cb["data"]["total"]},
                "links": [_link("report", "Profit & Loss", f"/reports/profit-loss?from={a}&to={b}"), _link("report", "Balance Sheet", f"/reports/balance-sheet?to={b}"),
                          _link("report", "Receivables", f"/reports/receivables?to={b}")]}
    return {"data": {"error": f"unknown tool {t}"}, "links": []}


QUICK = {
    "monthly_profit": ("Monthly profit", "monthly_profit"), "overdue_customers": ("Overdue customers", "overdue_customers"),
    "gst_liability": ("GST payable this month", "gst_liability"), "stock_value": ("Stock value", "stock_value"),
    "loss_making": ("Loss-making products", "item_profit"), "project_profit": ("Project profitability", "project_profit"),
    "monthly_report": ("Last month's report", "monthly_report"), "cash_bank": ("Cash & bank balances", "cash_bank"),
}


def R(n):
    n = float(n or 0)
    s = f"{abs(n):,.2f}"
    return ("-" if n < 0 else "") + "Rs " + s


def _text(key: str, d: dict) -> str:
    if key == "monthly_profit":
        ms = d["months"]
        if not ms:
            return "No entries in this financial year yet."
        best = max(ms, key=lambda m: m["net_profit"])
        return "\n".join([f"- **{m['month']}**: income {R(m['sales'])}, expenses {R(m['expenses'])}, net {'profit' if m['net_profit'] >= 0 else 'loss'} {R(m['net_profit'])}" for m in ms]
                         + [f"Total net {R(sum(m['net_profit'] for m in ms))}. Best month: {best['month']}."])
    if key == "overdue_customers":
        if not d["parties"]:
            return f"No customer has an overdue bill as on {d['as_of']}."
        return "\n".join([f"**{R(d['total'])}** is overdue from {len(d['parties'])} customer(s) as on {d['as_of']}:"]
                         + [f"- {p['party']}: {R(p['amount'])} ({p['bills']} bill(s), oldest {p['oldest_days']} days late)" for p in d["parties"][:10]])
    if key == "gst_liability":
        g = d["gstr3b"]
        cp = g.get("cash_payable") or {}
        return (f"GSTR-3B for **{d['month']}**: GST to pay in cash **{R(g.get('total_cash_payable'))}**"
                + (f" (IGST {R(cp.get('igst'))}, CGST {R(cp.get('cgst'))}, SGST {R(cp.get('sgst'))})" if cp else "") + ". ITC carried forward: "
                + ", ".join(f"{k.upper()} {R(v)}" for k, v in (g.get("itc_carry_forward") or {}).items()) + ".")
    if key == "stock_value":
        return "\n".join([f"Stock value as on {d['as_of']}: **{R(d['total_value'])}** across {d['items']} item(s)."]
                         + [f"- {i['name']}: {i['on_hand']:g} {i['unit'] or ''} = {R(i['value'])}" for i in d["top"][:6]]
                         + ([f"Low or negative stock: {', '.join(d['low_stock'])}"] if d["low_stock"] else []))
    if key == "loss_making":
        if not d["items"]:
            return f"No item-wise sales between {d['from']} and {d['to']}."
        loss = d["loss_making"]
        return "\n".join(([f"**{len(loss)}** product(s) sold below cost ({d['from']} to {d['to']}):"] + [f"- {r['item']}: sales {R(r['sales'])}, cost {R(r['cost'])}, loss {R(r['gross_profit'])}" for r in loss])
                         if loss else [f"No product sold below its average purchase cost ({d['from']} to {d['to']}). Lowest margins:"]
                         + [f"- {r['item']}: gross profit {R(r['gross_profit'])} on sales {R(r['sales'])}" for r in d["items"][:5]])
    if key == "project_profit":
        ps = sorted(d["projects"], key=lambda p: -p["net_profit"])
        if not ps:
            return "No project-wise entries in this period."
        return "\n".join([f"Project results {d['from']} to {d['to']}:"] + [f"- **{p['project']}**: revenue {R(p['revenue'])}, net {R(p['net_profit'])}" for p in ps[:10]])
    if key == "monthly_report":
        return (f"**{d['month']}**: net {'profit' if d['net_profit'] >= 0 else 'loss'} {R(d['net_profit'])} (gross profit {R(d['gross_profit'])}). "
                f"Receivables {R(d['receivables'])}, payables {R(d['payables'])}, cash & bank {R(d['cash_bank'])}, total assets {R(d['total_assets'])}.")
    if key == "cash_bank":
        return "\n".join([f"Cash & bank as on {d['as_of']}: **{R(d['total'])}**"] + [f"- {a['ledger']}: {R(a['balance'])}" for a in d["accounts"]])
    return ""


@router.get("")
async def quick_list(user=Depends(ANY)):
    return [{"key": k, "label": v[0]} for k, v in QUICK.items()]


class QuickIn(BaseModel):
    month: str = Field("", max_length=7)
    from_date: str = Field("", max_length=10)
    to_date: str = Field("", max_length=10)


@router.post("/{key}")
async def quick_answer(key: str, body: QuickIn, user=Depends(ANY)):
    """Free Quick Answers: fixed questions answered straight from the books (read-only), with links to the records."""
    if key not in QUICK:
        raise HTTPException(404, "Unknown quick answer")
    b = await db.businesses.find_one({"id": user["business_id"]}, {"_id": 0, "industry_mode": 1}) or {}
    if b.get("industry_mode") == "billing":
        raise HTTPException(403, "Quick Answers need full accounting")
    today = date.today()
    if key == "monthly_report" and not body.month:
        body.month = (today.replace(day=1) - timedelta(days=1)).strftime("%Y-%m")
    c = {"tool": QUICK[key][1], "from": body.from_date, "to": body.to_date, "month": body.month or today.strftime("%Y-%m")}
    r = await run_tool(c, user)
    return {"key": key, "label": QUICK[key][0], "answer": _text(key, r["data"]), "links": r["links"], "data": r["data"]}
