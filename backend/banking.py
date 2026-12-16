"""Round 37 Phase 5 Part 4: banking - loan & EMI tracker, bulk NEFT/RTGS payment file. (UPI QR matching lives in bank_stmt.py.)"""
import csv
import io
import re
from datetime import date
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field

from accounting import Entry, VoucherIn
from auth import ANY, WRITE
from db import NO_ID, audit, db, new_id, now_iso
from modules import module_gate

router = APIRouter(prefix="/api/banking", dependencies=[Depends(module_gate)])
IFSC_RE = re.compile(r"[A-Z]{4}0[A-Z0-9]{6}")
RTGS_MIN = 200000


def r2(x):
    return round(float(x) + 1e-9, 2)


def add_months(d: date, n: int) -> date:
    m = d.month - 1 + n
    y, m = d.year + m // 12, m % 12 + 1
    last = [31, 29 if y % 4 == 0 and (y % 100 or y % 400 == 0) else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][m - 1]
    return date(y, m, min(d.day, last))


def emi_of(principal: float, rate: float, months: int) -> float:
    i = rate / 1200
    return r2(principal / months) if i == 0 else r2(principal * i * (1 + i) ** months / ((1 + i) ** months - 1))


def schedule(principal: float, rate: float, months: int, first: date, emi: float) -> list:
    """Reducing-balance amortisation; the last EMI absorbs rounding so the loan closes at exactly zero."""
    bal, rows = r2(principal), []
    for n in range(1, months + 1):
        interest = r2(bal * rate / 1200)
        prin = r2(bal) if n == months else min(r2(emi - interest), r2(bal))
        bal = r2(bal - prin)
        rows.append({"n": n, "due": add_months(first, n - 1).isoformat(), "emi": r2(prin + interest), "interest": interest, "principal": prin, "balance": bal})
    return rows


class LoanIn(BaseModel):
    lender: str = Field(..., min_length=1, max_length=100)
    principal: float = Field(..., gt=0)
    rate: float = Field(..., ge=0, le=60)
    months: int = Field(..., ge=1, le=480)
    first_emi: str
    loan_ledger_id: Optional[str] = None
    interest_ledger_id: Optional[str] = None
    account_no: str = Field("", max_length=30)


async def _ledger(bid, lid, groups):
    l = await db.ledgers.find_one({"business_id": bid, "id": lid}, NO_ID) if lid else None
    if lid and (not l or l["group"] not in groups):
        raise HTTPException(400, "Pick a ledger from the right group")
    return l


async def _auto_ledger(user, name, group):
    l = await db.ledgers.find_one({"business_id": user["business_id"], "name_lower": name.lower()}, NO_ID)
    if l:
        return l
    from routes_ledgers import LedgerIn, create_ledger
    return await create_ledger(LedgerIn(name=name, group=group), user)


def _view(l: dict) -> dict:
    today = date.today().isoformat()
    paid = {p["n"]: p for p in l.get("payments", [])}
    rows = [{**r, "paid": r["n"] in paid, "voucher_no": paid.get(r["n"], {}).get("voucher_no", ""), "overdue": r["n"] not in paid and r["due"] < today} for r in l["schedule"]]
    pend = [r for r in rows if not r["paid"]]
    last_paid = max((r for r in rows if r["paid"]), key=lambda r: r["n"], default=None)
    return {**{k: v for k, v in l.items() if k != "payments"}, "schedule": rows, "outstanding": last_paid["balance"] if last_paid else r2(l["principal"]),
            "next": pend[0] if pend else None, "overdue_count": sum(r["overdue"] for r in rows), "interest_total": r2(sum(r["interest"] for r in rows)),
            "paid_count": len(paid), "closed": not pend}


@router.get("/loans")
async def loans(user=Depends(ANY)):
    return [_view(x) for x in await db.loans.find({"business_id": user["business_id"]}, NO_ID).sort("created_at", -1).to_list(200)]


@router.post("/loans")
async def add_loan(body: LoanIn, user=Depends(WRITE)):
    bid = user["business_id"]
    try:
        first = date.fromisoformat(body.first_emi)
    except ValueError:
        raise HTTPException(400, "Enter the first EMI date as YYYY-MM-DD")
    loan = await _ledger(bid, body.loan_ledger_id, ("loans",)) or await _auto_ledger(user, f"Loan - {body.lender.strip()}", "loans")
    intl = await _ledger(bid, body.interest_ledger_id, ("indirect_expense", "direct_expense")) or await _auto_ledger(user, "Interest on Loans", "indirect_expense")
    emi = emi_of(body.principal, body.rate, body.months)
    doc = {"id": new_id(), "business_id": bid, **body.model_dump(), "loan_ledger_id": loan["id"], "loan_ledger": loan["name"], "interest_ledger_id": intl["id"],
           "emi": emi, "schedule": schedule(body.principal, body.rate, body.months, first, emi), "payments": [], "created_at": now_iso()}
    await db.loans.insert_one({**doc})
    await audit("loan", doc["id"], "create", user, note=f"{body.lender} {body.principal}")
    return _view(doc)


class PayEmiIn(BaseModel):
    date: str
    bank_ledger_id: str


@router.post("/loans/{lid}/emis/{n}/pay")
async def pay_emi(lid: str, n: int, body: PayEmiIn, user=Depends(WRITE)):
    bid = user["business_id"]
    l = await db.loans.find_one({"business_id": bid, "id": lid}, NO_ID)
    if not l:
        raise HTTPException(404, "Loan not found")
    row = next((r for r in l["schedule"] if r["n"] == n), None)
    if not row:
        raise HTTPException(404, "No such EMI")
    if any(r["n"] < n and r["n"] not in {p["n"] for p in l["payments"]} for r in l["schedule"]):
        raise HTTPException(400, "Pay the earlier EMIs first")
    await _ledger(bid, body.bank_ledger_id, ("bank", "cash"))
    # claim the EMI first so a double click cannot post it twice
    res = await db.loans.update_one({"id": lid, "payments.n": {"$ne": n}}, {"$push": {"payments": {"n": n, "voucher_no": "", "at": now_iso()}}})
    if not res.modified_count:
        raise HTTPException(400, f"EMI {n} is already paid")
    from routes_vouchers import create_voucher
    ents = [Entry(ledger_id=l["loan_ledger_id"], debit=row["principal"], credit=0), Entry(ledger_id=body.bank_ledger_id, debit=0, credit=row["emi"])]
    if row["interest"] > 0:
        ents.insert(1, Entry(ledger_id=l["interest_ledger_id"], debit=row["interest"], credit=0))
    try:
        v = await create_voucher(VoucherIn(voucher_type="payment", date=body.date, entries=ents, narration=f"EMI {n}/{l['months']} - {l['lender']} (principal {row['principal']}, interest {row['interest']})"), user)
    except Exception:
        await db.loans.update_one({"id": lid}, {"$pull": {"payments": {"n": n}}})
        raise
    await db.loans.update_one({"id": lid, "payments.n": n}, {"$set": {"payments.$.voucher_no": v["voucher_no"], "payments.$.voucher_id": v["id"]}})
    await audit("loan", lid, "emi", user, note=f"EMI {n} {v['voucher_no']}")
    return _view(await db.loans.find_one({"id": lid}, NO_ID))


@router.delete("/loans/{lid}")
async def delete_loan(lid: str, user=Depends(WRITE)):
    l = await db.loans.find_one({"business_id": user["business_id"], "id": lid}, NO_ID)
    if not l:
        raise HTTPException(404, "Loan not found")
    if l["payments"]:
        raise HTTPException(400, "EMIs are already posted for this loan, so it cannot be deleted")
    await db.loans.delete_one({"id": lid})
    await audit("loan", lid, "delete", user)
    return {"ok": True}


class PayeeIn(BaseModel):
    ledger_id: str
    beneficiary: str = Field(..., min_length=1, max_length=70)
    account_no: str = Field(..., min_length=6, max_length=20)
    ifsc: str
    email: str = Field("", max_length=100)


@router.get("/payees")
async def payees(user=Depends(ANY)):
    bid = user["business_id"]
    saved = {p["ledger_id"]: p for p in await db.bank_payees.find({"business_id": bid}, NO_ID).to_list(5000)}
    from routes_reports import closing_signed
    ledgers, bal = await closing_signed(bid, date.today().isoformat())
    return [{"ledger_id": lid, "name": l["name"], "payable": r2(-bal[lid]), **{k: saved.get(lid, {}).get(k, "") for k in ("beneficiary", "account_no", "ifsc", "email")}}
            for lid, l in ledgers.items() if l["group"] == "sundry_creditors"]


@router.put("/payees")
async def save_payee(body: PayeeIn, user=Depends(WRITE)):
    bid = user["business_id"]
    await _ledger(bid, body.ledger_id, ("sundry_creditors",))
    d = body.model_dump()
    d["ifsc"], d["account_no"] = d["ifsc"].strip().upper(), re.sub(r"\s", "", d["account_no"])
    if not IFSC_RE.fullmatch(d["ifsc"]):
        raise HTTPException(400, "IFSC must be 11 characters like HDFC0001234 (5th character is zero)")
    if not d["account_no"].isdigit():
        raise HTTPException(400, "Account number should have digits only")
    await db.bank_payees.update_one({"business_id": bid, "ledger_id": body.ledger_id}, {"$set": {**d, "business_id": bid, "updated_at": now_iso()}}, upsert=True)
    return {"ok": True}


class Line(BaseModel):
    ledger_id: str
    amount: float = Field(..., gt=0)
    remarks: str = Field("", max_length=30)


class BatchIn(BaseModel):
    debit_account: str = Field(..., min_length=6, max_length=20)
    value_date: str
    layout: Literal["generic", "hdfc", "icici", "sbi"] = "generic"
    lines: list[Line] = Field(..., min_length=1, max_length=500)


async def _batch_rows(bid, body: BatchIn):
    try:
        vd = date.fromisoformat(body.value_date)
    except ValueError:
        raise HTTPException(400, "Enter the value date as YYYY-MM-DD")
    saved = {p["ledger_id"]: p for p in await db.bank_payees.find({"business_id": bid}, NO_ID).to_list(5000)}
    missing = [ln.ledger_id for ln in body.lines if ln.ledger_id not in saved]
    if missing:
        names = [l["name"] for l in await db.ledgers.find({"business_id": bid, "id": {"$in": missing}}, {"_id": 0, "name": 1}).to_list(50)]
        raise HTTPException(400, f"Add bank details (account no. and IFSC) for: {', '.join(names) or 'unknown supplier'}")
    out = []
    for ln in body.lines:
        p = saved[ln.ledger_id]
        mode = "RTGS" if ln.amount >= RTGS_MIN else "NEFT"
        out.append({**p, "amount": r2(ln.amount), "mode": mode, "remarks": re.sub(r"[^A-Za-z0-9 ]", "", ln.remarks or "Payment")[:30], "value_date": vd})
    return out


LAYOUTS = {
    "generic": (["Payment Type", "Beneficiary Name", "Beneficiary Account No", "IFSC", "Amount", "Debit Account No", "Value Date", "Remarks", "Beneficiary Email"],
                lambda r, d: [r["mode"], r["beneficiary"], r["account_no"], r["ifsc"], f"{r['amount']:.2f}", d, r["value_date"].strftime("%d/%m/%Y"), r["remarks"], r["email"]]),
    "hdfc": (["Transaction Type", "Beneficiary Code", "Beneficiary Account Number", "Instrument Amount", "Beneficiary Name", "Customer Reference Number", "Value Date", "IFSC Code", "Beneficiary Email ID"],
             lambda r, d: ["R" if r["mode"] == "RTGS" else "N", r["ledger_id"][:13], r["account_no"], f"{r['amount']:.2f}", r["beneficiary"], r["remarks"], r["value_date"].strftime("%d/%m/%Y"), r["ifsc"], r["email"]]),
    "icici": (["Debit Ac No", "Beneficiary Ac No", "Beneficiary Name", "Amt", "Pay Mod", "Date", "IFSC", "Payable Location", "Print Location", "Bene Mobile No", "Bene Email", "Remarks"],
              lambda r, d: [d, r["account_no"], r["beneficiary"], f"{r['amount']:.2f}", "RTG" if r["mode"] == "RTGS" else "NFT", r["value_date"].strftime("%d-%b-%Y"), r["ifsc"], "", "", "", r["email"], r["remarks"]]),
    "sbi": (["Beneficiary Name", "Beneficiary Account Number", "IFSC", "Transaction Type", "Debit Account Number", "Transaction Amount", "Value Date", "Remarks"],
            lambda r, d: [r["beneficiary"], r["account_no"], r["ifsc"], r["mode"], d, f"{r['amount']:.2f}", r["value_date"].strftime("%d/%m/%Y"), r["remarks"]]),
}


@router.post("/bulk-file")
async def bulk_file(body: BatchIn, user=Depends(WRITE)):
    bid = user["business_id"]
    rows = await _batch_rows(bid, body)
    head, fn = LAYOUTS[body.layout]
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(head)
    for r in rows:
        w.writerow(fn(r, body.debit_account))
    bid_no = new_id()
    await db.bank_batches.insert_one({"id": bid_no, "business_id": bid, "layout": body.layout, "value_date": body.value_date, "debit_account": body.debit_account,
                                      "lines": [{"ledger_id": r["ledger_id"], "beneficiary": r["beneficiary"], "amount": r["amount"], "mode": r["mode"]} for r in rows],
                                      "total": r2(sum(r["amount"] for r in rows)), "posted": False, "created_at": now_iso(), "created_by": user["name"]})
    await audit("bank_batch", bid_no, "file", user, note=f"{len(rows)} payments {body.layout}")
    return Response(buf.getvalue(), media_type="text/csv", headers={"Content-Disposition": f'attachment; filename="bulk_{body.layout}_{body.value_date}.csv"', "X-Batch-Id": bid_no,
                                                                    "Access-Control-Expose-Headers": "X-Batch-Id"})


@router.get("/batches")
async def batches(user=Depends(ANY)):
    rows = await db.bank_batches.find({"business_id": user["business_id"]}, NO_ID).sort("created_at", -1).to_list(100)
    return [{k: v for k, v in r.items() if k != "_id"} for r in rows]


class PostBatchIn(BaseModel):
    bank_ledger_id: str
    date: str


@router.post("/batches/{bno}/post")
async def post_batch(bno: str, body: PostBatchIn, user=Depends(WRITE)):
    """After the bank confirms the payments, post one payment voucher per supplier."""
    bid = user["business_id"]
    await _ledger(bid, body.bank_ledger_id, ("bank",))
    b = await db.bank_batches.find_one_and_update({"business_id": bid, "id": bno, "posted": False}, {"$set": {"posted": "posting"}})
    if not b:
        raise HTTPException(400, "This batch is already posted")
    from routes_vouchers import create_voucher
    nos = list(b.get("partial_vouchers") or [])
    done = set(b.get("posted_lines") or [])  # lines posted by an earlier run that stopped half-way are not posted again
    try:
        for i, ln in enumerate(b["lines"]):
            if i in done:
                continue
            v = await create_voucher(VoucherIn(voucher_type="payment", date=body.date, narration=f"{ln['mode']} bulk payment to {ln['beneficiary']}",
                                               entries=[Entry(ledger_id=ln["ledger_id"], debit=ln["amount"], credit=0), Entry(ledger_id=body.bank_ledger_id, debit=0, credit=ln["amount"])]), user)
            nos.append(v["voucher_no"])
            await db.bank_batches.update_one({"id": bno}, {"$addToSet": {"posted_lines": i}, "$set": {"partial_vouchers": nos}})
    except Exception:
        await db.bank_batches.update_one({"id": bno}, {"$set": {"posted": False, "partial_vouchers": nos}})
        raise
    await db.bank_batches.update_one({"id": bno}, {"$set": {"posted": True, "voucher_nos": nos, "posted_at": now_iso()}})
    await audit("bank_batch", bno, "post", user, note=", ".join(nos))
    return {"ok": True, "voucher_nos": nos}
