"""Round 37 Phase 5 Part 1: ITR-3/4/5/6 JSON (official CBDT schema, AY 2026-27) prepared from the books, plus tax audit data. No live filing."""
import json
import os
import re
from datetime import date, datetime, timezone
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field

import itr_schema as S
from auth import ANY, WRITE
from db import NO_ID, audit, db, now_iso
from modules import module_gate

router = APIRouter(prefix="/api/itr", dependencies=[Depends(module_gate)])
FY = "2025-26"  # AY 2026-27: the only year whose official schemas are bundled
AY = "2026"
STATUS = Literal["individual", "huf", "firm", "llp", "aop", "boi", "company", "trust", "society", "institution", "political_party"]
ITR7 = {"trust": ("5", "5v", "Public charitable / religious trust", "139(4A)"), "society": ("5", "5i", "Registered society / NGO", "139(4A)"),
        "institution": ("5", "5i", "College / educational institution", "139(4C)"), "political_party": ("5", "5vii", "Political party", "139(4B)")}
FROM_BTYPE = {"proprietorship": "individual", "partnership": "firm", "llp": "llp", "company": "company"}
STATE_ITD = {"35": "01", "37": "02", "12": "03", "18": "04", "10": "05", "04": "06", "22": "07", "26": "08", "07": "09", "30": "11", "24": "12", "06": "13",
             "02": "14", "01": "15", "20": "16", "29": "17", "32": "18", "31": "19", "23": "20", "27": "21", "14": "22", "17": "23", "15": "24", "13": "25",
             "21": "26", "34": "27", "03": "28", "08": "29", "11": "30", "33": "31", "16": "32", "09": "33", "05": "34", "19": "35", "36": "36", "38": "37"}


def r0(x):
    return int(round(float(x or 0)))


class Vehicle(BaseModel):
    reg_no: str = Field(..., min_length=1, max_length=11)
    tonnage: int = Field(0, ge=0, le=100)
    months: int = Field(12, ge=1, le=12)
    ownership: Literal["OWN", "LEASE", "HIRED"] = "OWN"


def income_44ae(vehicles: list) -> list:
    """44AE: Rs 1,000 per ton per month for heavy goods vehicles (over 12,000 kg), else Rs 7,500 per vehicle per month."""
    return [{**v, "income": (1000 * v["tonnage"] if v["tonnage"] > 12 else 7500) * v["months"]} for v in vehicles]


PAN_4TH = {"individual": "P", "huf": "H", "firm": "F", "llp": "F", "aop": "A", "boi": "B", "company": "C", "trust": "T", "society": "AT", "institution": "ATG", "political_party": "AT"}


class ProfileIn(BaseModel):
    status: Optional[STATUS] = None
    pan: str = Field("", max_length=10)
    name: str = Field("", max_length=125)
    first_name: str = Field("", max_length=25)
    dob: str = ""  # date of birth (individual/HUF) or date of formation/incorporation
    father_name: str = Field("", max_length=125)
    flat: str = Field("", max_length=50)
    area: str = Field("", max_length=50)
    city: str = Field("", max_length=50)
    pincode: str = Field("", max_length=6)
    email: str = Field("", max_length=125)
    mobile: str = Field("", max_length=10)
    verifier_name: str = Field("", max_length=125)
    verifier_pan: str = Field("", max_length=10)
    place: str = Field("", max_length=50)
    add_back: float = Field(0, ge=0)
    deductions: float = Field(0, ge=0)
    cash_le_5pct: bool = False
    profession: bool = False
    vehicles: list[Vehicle] = Field(default_factory=list, max_length=10)
    cash_receipts: Optional[float] = Field(None, ge=0)  # 44AD: turnover received in cash; blank = from the books


async def _profile(bid: str) -> dict:
    s = await db.settings.find_one({"business_id": bid}, NO_ID) or {}
    p = await db.itr_profiles.find_one({"business_id": bid}, NO_ID) or {}
    g = (s.get("gstin") or "").upper()
    from business import get_business, industry_of
    biz = await get_business(bid) or {}
    default = "institution" if biz and industry_of(biz)[0] == "college" else FROM_BTYPE.get(s.get("business_type") or "proprietorship", "individual")
    base = {"status": default, "pan": g[2:12] if len(g) == 15 else "",
            "name": s.get("company_name", ""), "email": s.get("email", ""), "mobile": re.sub(r"\D", "", s.get("phone", ""))[-10:],
            "state_code": (s.get("state") or g[:2])[:2], "city": "", "area": s.get("address", "")[:50], "add_back": 0, "deductions": 0}
    return {**base, **{k: v for k, v in p.items() if v not in (None, "") and k != "business_id"}}


@router.get("/profile")
async def get_profile(user=Depends(ANY)):
    return await _profile(user["business_id"])


@router.put("/profile")
async def save_profile(body: ProfileIn, user=Depends(WRITE)):
    d = body.model_dump()
    d["pan"], d["verifier_pan"] = d["pan"].strip().upper(), d["verifier_pan"].strip().upper()
    for k in ("pan", "verifier_pan"):
        if d[k] and not re.fullmatch(r"[A-Z]{5}[0-9]{4}[A-Z]", d[k]):
            raise HTTPException(400, "PAN must look like ABCDE1234F")
    if d["dob"]:
        try:
            date.fromisoformat(d["dob"])
        except ValueError:
            raise HTTPException(400, "Enter the date as YYYY-MM-DD")
    if d["pincode"] and not re.fullmatch(r"[1-9]\d{5}", d["pincode"]):
        raise HTTPException(400, "PIN code must be 6 digits")
    if d["mobile"] and not re.fullmatch(r"[6-9]\d{9}", d["mobile"]):
        raise HTTPException(400, "Enter a valid 10-digit mobile number")
    await db.itr_profiles.update_one({"business_id": user["business_id"]}, {"$set": {**d, "updated_at": now_iso()}}, upsert=True)
    await audit("itr", user["business_id"], "profile", user)
    return await _profile(user["business_id"])


def choose_form(status: str, presumptive: Optional[str], turnover: float, income: float, cash5: bool = False) -> tuple:
    """Pick the ITR by legal structure (CBDT rules for AY 2026-27); returns (form, reason, forms the law allows)."""
    if status in ITR7:
        lbl, sec = ITR7[status][2], ITR7[status][3]
        return "ITR-7", f"{lbl}: files ITR-7 under section {sec} (sections 139(4A) to 139(4D)).", ["ITR-7"]
    if status == "company":
        return "ITR-6", "Companies (other than those claiming exemption u/s 11) file ITR-6.", ["ITR-6"]
    lim44ad = 30000000 if cash5 else 20000000
    lim44ada = 7500000 if cash5 else 5000000
    pres_ok = (presumptive == "44AD" and turnover <= lim44ad) or (presumptive == "44ADA" and turnover <= lim44ada) or presumptive == "44AE"
    if status == "firm" and pres_ok and income <= 5000000:
        return "ITR-4", f"Partnership firm (not LLP) opting for presumptive tax u/s {presumptive}, income up to Rs 50 lakh: ITR-4 (Sugam).", ["ITR-5", "ITR-4"]
    if status in ("firm", "llp", "aop", "boi"):
        return "ITR-5", f"A {'partnership firm' if status == 'firm' else status.upper()} files ITR-5.", ["ITR-5"]
    allowed = ["ITR-3"]
    ok4 = status in ("individual", "huf") and income <= 5000000 and pres_ok and not (status == "huf" and presumptive == "44ADA")
    if ok4:
        allowed.append("ITR-4")
        return "ITR-4", f"{'Individual' if status == 'individual' else 'HUF'} opting for presumptive tax u/s {presumptive}, income up to Rs 50 lakh: ITR-4 (Sugam).", allowed
    why = "has business income from regular books" if not presumptive else (
        f"is not eligible for ITR-4 (turnover limit Rs {(lim44ad if presumptive == '44AD' else lim44ada) // 100000} lakh"
        f"{'' if cash5 else ' because cash is over 5%'}, or income over Rs 50 lakh)")
    return "ITR-3", f"{'Individual' if status == 'individual' else 'HUF'} that {why} files ITR-3.", allowed


def tax_audit(status: str, form: str, presumptive: Optional[str], turnover: float, cash5: bool, profession: bool) -> tuple:
    """Section 44AB in plain words (trusts are audited under 12A(1)(b) instead)."""
    if status in ITR7:
        return False, "Tax audit u/s 44AB does not apply. Trusts and institutions get their accounts audited u/s 12A(1)(b) / 10(23C) in Form 10B or 10BB."
    if presumptive == "44AE":
        return False, "Tax audit is not needed: income is declared at the presumptive rate u/s 44AE."
    if presumptive in ("44AD", "44ADA") and form == "ITR-4":
        return False, f"Tax audit is not needed: income is declared at or above the presumptive rate u/s {presumptive}."
    def lakh(x):
        if x >= 10000000:
            return f"Rs {x / 10000000:.2f}".rstrip("0").rstrip(".") + " crore"
        if x >= 100000:
            return f"Rs {x / 100000:.2f}".rstrip("0").rstrip(".") + " lakh"
        return f"Rs {x:,}"
    if profession or presumptive == "44ADA":
        lim = 7500000 if cash5 else 5000000
        sec = "44AB(b)"
        what, verb = "gross receipts from the profession", "are"
    else:
        lim = 100000000 if cash5 else 10000000
        sec = "44AB(a)"
        what, verb = "turnover", "is"
    cash = "cash receipts and payments are 5% or less, so the higher limit applies" if cash5 else "cash receipts or payments are over 5% (or not confirmed), so the basic limit applies"
    if turnover > lim:
        return True, f"Tax audit u/s {sec} is required: {what} of {lakh(r0(turnover))} {verb} above the {lakh(lim)} limit ({cash}). Due date 31 October 2026."
    return False, f"Tax audit u/s {sec} is not required: {what} of {lakh(r0(turnover))} {verb} within the {lakh(lim)} limit ({cash})."


def tax_for(status: str, income: float) -> dict:
    """Normal-rate tax for AY 2026-27. Individuals/HUF: new regime u/s 115BAC; company: 115BAA; firm/LLP/AOP: 30%."""
    ti = max(r0(income), 0)
    if status in ("individual", "huf"):
        slabs, tax, prev = [(400000, 0), (800000, .05), (1200000, .10), (1600000, .15), (2000000, .20), (2400000, .25), (10 ** 15, .30)], 0.0, 0
        for top, rate in slabs:
            if ti > prev:
                tax += (min(ti, top) - prev) * rate
            prev = top
        rebate = tax if status == "individual" and ti <= 1200000 else 0
        if status == "individual" and ti > 1200000 and tax > ti - 1200000:
            rebate = tax - (ti - 1200000)  # 87A marginal relief: tax cannot exceed the income above Rs 12 lakh
        tax -= rebate
        sc = .25 if ti > 20000000 else .15 if ti > 10000000 else .10 if ti > 5000000 else 0
        basis = "New tax regime u/s 115BAC (default)"
    elif status in ITR7:
        tax, rebate, sc, basis = ti * .30, 0, 0, "Taxable income after exempt application (maximum marginal rate)"
    elif status == "company":
        tax, rebate, sc, basis = ti * .22, 0, .10, "Domestic company u/s 115BAA (22% + 10% surcharge)"
    else:
        tax, rebate, sc = ti * .30, 0, (.12 if ti > 10000000 else 0)
        basis = "30% flat rate" + (" + 12% surcharge" if sc else "")
    surcharge = tax * sc
    cess = (tax + surcharge) * .04
    return {"basis": basis, "tax": r0(tax + rebate), "rebate": r0(rebate), "surcharge": r0(surcharge), "cess": r0(cess), "total": r0(tax + surcharge + cess)}


async def books(bid: str, fy: str = FY) -> dict:
    """Year figures from the books: P&L, balance sheet heads, TDS and advance tax."""
    from fa_tax import tax_basis
    from routes_reports import _pl, closing_signed
    y = int(fy[:4])
    f, t = f"{y}-04-01", f"{y + 1}-03-31"
    pl = await _pl(bid, f, t)
    base = await tax_basis(bid, f, t)
    ledgers, bal = await closing_signed(bid, t)
    by = {}
    tds = adv = 0.0
    for lid, l in ledgers.items():
        by[l["group"]] = by.get(l["group"], 0) + bal[lid]
        if re.search(r"tds receivable|tds deducted by", l["name"], re.I):
            tds += bal[lid]
        if re.search(r"advance (income )?tax", l["name"], re.I):
            adv += bal[lid]
    cash_ids = [lid for lid, l in ledgers.items() if l["group"] == "cash"]
    cash_r = 0.0
    if cash_ids:
        cust = {lid for lid, l in ledgers.items() if l["group"] in ("sundry_debtors", "sales", "direct_income")}
        async for v in db.vouchers.find({"business_id": bid, "status": {"$ne": "cancelled"}, "voucher_type": {"$in": ["sales", "receipt"]}, "date": {"$gte": f, "$lte": t},
                                         "entries.ledger_id": {"$in": cash_ids}}, {"_id": 0, "entries": 1}):
            # only cash that comes from sales or customers; loans or capital received in cash are left out
            from_cust = sum(e.get("credit", 0) for e in v["entries"] if e["ledger_id"] in cust)
            cash_r += min(sum(e.get("debit", 0) for e in v["entries"] if e["ledger_id"] in cash_ids), from_cust)
    try:
        from final_accounts import stock_value
        stock = await stock_value(bid, t)
    except Exception:
        stock = 0.0
    tot = pl["totals"]
    return {"from": f, "to": t, "turnover": r0(tot.get("sales", 0)), "other_income": r0(tot.get("indirect_income", 0) + tot.get("direct_income", 0)),
            "gross_profit": r0(pl["gross_profit"]), "pbt": r0(base["pbt"]), "capital": r0(-by.get("capital", 0)), "loans": r0(-by.get("loans", 0)),
            "fixed_assets": r0(by.get("fixed_assets", 0)), "debtors": r0(by.get("sundry_debtors", 0)), "cash": r0(by.get("cash", 0)), "bank": r0(by.get("bank", 0)),
            "creditors": r0(-by.get("sundry_creditors", 0)), "other_liab": r0(-by.get("current_liabilities", 0) - by.get("duties_taxes", 0)),
            "other_assets": r0(by.get("current_assets", 0) - tds - adv), "stock": r0(stock), "tds": r0(tds), "advance_tax": r0(adv), "cash_receipts": r0(cash_r)}


async def prepare(bid: str, form: Optional[str], presumptive: Optional[str]) -> dict:
    p = await _profile(bid)
    b = await books(bid)
    status = p["status"]
    income_books = b["pbt"] + p.get("add_back", 0) - p.get("deductions", 0)
    cash5 = bool(p.get("cash_le_5pct"))
    vehicles = income_44ae(p.get("vehicles") or [])
    if presumptive == "44AE" and not vehicles:
        raise HTTPException(400, "Add your goods vehicles in the ITR profile to use 44AE")
    split = None
    if presumptive == "44AD":
        cash_r = r0(p["cash_receipts"]) if p.get("cash_receipts") is not None else b["cash_receipts"]
        cash_r = min(max(cash_r, 0), b["turnover"])
        split = {"cash": cash_r, "digital": b["turnover"] - cash_r, "source": "profile" if p.get("cash_receipts") is not None else "books"}
        income = max(income_books, split["digital"] * .06 + split["cash"] * .08)  # 6% on bank / digital receipts, 8% on cash
    elif presumptive == "44ADA":
        income = max(income_books, b["turnover"] * .50)
    elif presumptive == "44AE":
        income = sum(v["income"] for v in vehicles)
    else:
        income = income_books
    auto, reason, allowed = choose_form(status, presumptive, b["turnover"], income, cash5)
    chosen = form or auto
    if chosen not in allowed:
        raise HTTPException(400, f"{chosen} cannot be used here. {reason}")
    if chosen != "ITR-4":
        income = income_books
    tax = tax_for(status, income)
    paid = b["tds"] + b["advance_tax"]
    audit_needed, audit_reason = tax_audit(status, chosen, presumptive, b["turnover"], cash5, bool(p.get("profession")))
    errors_pre = []
    pan = (p.get("pan") or "").upper()
    if len(pan) == 10 and pan[3] not in PAN_4TH.get(status, pan[3]):
        errors_pre.append({"field": "PAN", "message": f"PAN {pan}: the 4th letter '{pan[3]}' does not match the legal status (expected {' or '.join(PAN_4TH[status])}). Check the PAN or the legal status", "profile": True})
    s3cd = None
    if chosen not in ("ITR-4", "ITR-7"):
        import ca_tools
        try:
            s3cd = await ca_tools._auto(bid, FY)
        except Exception:
            s3cd = None
    calc = {"income": r0(income), "income_books": r0(income_books), **tax, "tds": b["tds"], "advance_tax": b["advance_tax"], "paid": r0(paid),
            "payable": max(tax["total"] - r0(paid), 0), "refund": max(r0(paid) - tax["total"], 0), "tax_audit": audit_needed, "tax_audit_reason": audit_reason, "vehicles": vehicles, "split_44ad": split}
    doc = build(chosen, p, b, calc, presumptive)
    errors = errors_pre + S.validate(chosen, doc)
    return {"fy": FY, "ay": "2026-27", "form": chosen, "auto_form": auto, "reason": reason, "allowed": allowed, "status": status, "presumptive": presumptive,
            "books": b, "calc": calc, "profile": p, "errors": errors, "valid": not errors, "tax_audit_data": s3cd,
            "software_id_set": bool(os.environ.get("ITR_SOFTWARE_ID")), "schema_version": S.VERSION[chosen], "draft_schema": chosen in S.DRAFT, "doc": doc}


def build(form: str, p: dict, b: dict, c: dict, presumptive: Optional[str]) -> dict:
    root = S.ROOT[form]
    sch = S.schema(form)
    doc = {"ITR": {root: S.skeleton(sch, S.node_at(sch, ["ITR", root]))}}
    org = form in ("ITR-5", "ITR-6", "ITR-7")
    sw = os.environ.get("ITR_SOFTWARE_ID") or "SW00000000"
    today = datetime.now(timezone.utc).date().isoformat()
    state = STATE_ITD.get(str(p.get("state_code") or "")[:2], "99")
    v = {
        "CreationInfo.SWVersionNo": "1.0", "CreationInfo.SWCreatedBy": sw, "CreationInfo.JSONCreatedBy": sw, "CreationInfo.JSONCreationDate": today,
        "CreationInfo.IntermediaryCity": (p.get("city") or "Delhi")[:25], "CreationInfo.Digest": "-",
        f"Form_{root}.FormName": form, f"Form_{root}.Description": f"For {'companies' if form == 'ITR-6' else 'persons'} - prepared by EASYTALLY BOOKS",
        f"Form_{root}.AssessmentYear": AY, f"Form_{root}.SchemaVer": "Ver1.0", f"Form_{root}.FormVer": "Ver1.0",
    }
    pi = "PersonalInfo" if form == "ITR-4" else ("PartA_GEN1.OrgFirmInfo" if org else "PartA_GEN1.PersonalInfo")
    v.update({f"{pi}.PAN": p.get("pan", ""), f"{pi}.AssesseeName.SurNameOrOrgName": (p.get("name") or "")[:75],
              f"{pi}.Address.ResidenceNo": p.get("flat") or "-", f"{pi}.Address.LocalityOrArea": p.get("area") or "-",
              f"{pi}.Address.CityOrTownOrDistrict": p.get("city") or "", f"{pi}.Address.StateCode": state, f"{pi}.Address.CountryCode": "91",
              f"{pi}.Address.PinCode": int(p["pincode"]) if p.get("pincode") else 0, f"{pi}.Address.EmailAddress": p.get("email", ""),
              f"{pi}.Address.MobileNo": int(p["mobile"]) if p.get("mobile") else 0, f"{pi}.Address.CountryCodeMobile": 91})
    if p.get("first_name") and not org:
        v[f"{pi}.AssesseeName.FirstName"] = p["first_name"]
    v[f"{pi}.{'DateOFFormOrIncorp' if org else 'DOB'}"] = p.get("dob", "")
    fs = "FilingStatus" if form == "ITR-4" else "PartA_GEN1.FilingStatus"
    v[f"{fs}.ReturnFileSec.IncomeTaxSec" if org else f"{fs}.ReturnFileSec"] = 11
    v.update({f"{fs}.ResidentialStatus": "RES", f"{fs}.SeventhProvisio139": "N",
              f"{fs}.ItrFilingDueDate": "2026-08-31" if form == "ITR-4" else ("2026-10-31" if c["tax_audit"] or form == "ITR-6" else "2026-08-31")})
    ver = "Verification"
    v.update({f"{ver}.Declaration.AssesseeVerName": p.get("verifier_name") or p.get("name", ""), f"{ver}.Declaration.FatherName": p.get("father_name", ""),
              f"{ver}.Declaration.AssesseeVerPAN": p.get("verifier_pan") or p.get("pan", ""), f"{ver}.Capacity": "S" if not org else "A"})
    if form == "ITR-7":
        code, sub = ITR7.get(p.get("status"), ITR7["trust"])[:2]
        v.update({f"{ver}.Place": p.get("place") or p.get("city", ""), f"{ver}.Date": today, f"{pi}.StatusOrCompanyType": code, f"{pi}.SubStatus": sub,
                  "PARTA_BS.SourcesOfFund.OwnFund.TotalFund": b["capital"], "PARTA_BS.SourcesOfFund.LongTermBorrowings.TotalLoanFund": b["loans"],
                  "PARTA_BS.ApplicationOfFunds.CurrentAssetsLoanAdv.CurrentAssets.CashNCashEquivalents.TotCashNCashEquivalents": b["cash"] + b["bank"],
                  "PartB_TI.GrossIncome": b["turnover"] + b["other_income"], "PartB_TI.TotalIncome": c["income"],
                  "PartB_TTI.ComputationOfTaxLiability.TaxPayableOnTI.TaxAtNormalRates": c["tax"], "PartB_TTI.ComputationOfTaxLiability.SurchargeOnTaxPayable": c["surcharge"],
                  "PartB_TTI.ComputationOfTaxLiability.EducationCess": c["cess"], "PartB_TTI.ComputationOfTaxLiability.GrossTaxLiability": c["total"],
                  "PartB_TTI.ComputationOfTaxLiability.NetTaxLiability": c["total"], "PartB_TTI.ComputationOfTaxLiability.AggregateTaxInterestLiability": c["total"],
                  "PartB_TTI.TaxPaid.TaxesPaid.AdvanceTax": c["advance_tax"], "PartB_TTI.TaxPaid.TaxesPaid.TDS": c["tds"], "PartB_TTI.TaxPaid.TaxesPaid.TotalTaxesPaid": c["paid"],
                  "PartB_TTI.TaxPaid.BalTaxPayable": c["payable"], "PartB_TTI.Refund.RefundDue": c["refund"]})
    elif form in ("ITR-5", "ITR-6"):
        v.update({f"{ver}.Declaration.Place": p.get("place") or p.get("city", ""), f"{ver}.Declaration.Date": today})
    else:
        v.update({f"{ver}.Place": p.get("place") or p.get("city", ""), f"{ver}.Date": today})
    if form == "ITR-7":
        pass
    elif form == "ITR-4":
        v["PersonalInfo.Status"] = {"individual": "I", "huf": "H", "firm": "F"}.get(p.get("status"), "I")
        if presumptive == "44AE":
            for i, x in enumerate(c["vehicles"]):
                for k, val in (("RegNumberGoodsCarriage", x["reg_no"]), ("OwnedLeasedHiredFlag", x["ownership"]), ("TonnageCapacity", x["tonnage"]),
                               ("HoldingPeriod", x["months"]), ("PresumptiveIncome", x["income"])):
                    v[f"ScheduleBP.GoodsDtlsUs44AE.{i}.{k}"] = val
            v.update({"ScheduleBP.PersumptiveInc44AE.TotPersumInc44AE": c["income"], "ScheduleBP.PersumptiveInc44AE.TotalPersumptiveInc": c["income"],
                      "ScheduleBP.PersumptiveInc44AE.IncChargeableUnderBus": c["income"]})
        elif presumptive == "44ADA":
            v["ScheduleBP.PersumptiveInc44ADA.GrsReceipt"] = b["turnover"]
        else:
            v.update({"ScheduleBP.PersumptiveInc44AD.GrsTotalTrnOver": b["turnover"], "ScheduleBP.PersumptiveInc44AD.GrsTrnOverAnyOthMode": b["turnover"]})
        v.update({"IncomeDeductions.IncomeFromBusinessProf": c["income"], "IncomeDeductions.GrossTotIncome": c["income"], "IncomeDeductions.TotalIncome": c["income"],
                  "TaxComputation.TotalTaxPayable": c["tax"], "TaxComputation.Rebate87A": c["rebate"], "TaxComputation.TaxPayableOnRebate": c["tax"] - c["rebate"],
                  "ScheduleBP.PersumptiveInc44AD.TotPersumptiveInc44AD": c["income"] if presumptive == "44AD" else 0,
                  "ScheduleBP.PersumptiveInc44ADA.TotPersumptiveInc44ADA": c["income"] if presumptive == "44ADA" else 0, "TaxComputation.EducationCess": c["cess"], "TaxComputation.GrossTaxLiability": c["total"],
                  "TaxComputation.NetTaxLiability": c["total"], "TaxComputation.TotTaxPlusIntrstPay": c["total"], "TaxPaid.TaxesPaid.TDS": c["tds"],
                  "TaxPaid.TaxesPaid.AdvanceTax": c["advance_tax"], "TaxPaid.TaxesPaid.TotalTaxesPaid": c["paid"], "TaxPaid.BalTaxPayable": c["payable"],
                  "Refund.RefundDue": c["refund"]})
    else:
        gen2 = "PartA_GEN2For6" if form == "ITR-6" else "PartA_GEN2"
        flag = "Y" if c["tax_audit"] else "N"
        aud = f"{gen2}.AuditInfo" if form == "ITR-3" else gen2
        v.update({f"{aud}.LiableSec44ABflg": flag, f"{aud}.LiableSec44AAflg": "Y", f"{aud}.IncDclrdUs": "N", f"{aud}.AccountAuditFlag": flag})
        dpl = "PARTA_PL.DebitsToPL" + ("" if form == "ITR-3" else ".DebitPlAcnt")
        v.update({"TradingAccount.SaleOfGoods": b["turnover"], "TradingAccount.SalesGrossReceiptsTotal": b["turnover"], "TradingAccount.TotRevenueFrmOperations": b["turnover"],
                  "TradingAccount.GrossProfitFrmBusProf": b["gross_profit"], "PARTA_PL.CreditsToPL.GrossProfitTrnsfFrmTrdAcc": b["gross_profit"], f"{dpl}.PBT": b["pbt"]})
        if form == "ITR-6":
            bs = "PARTA_BSFor6FrmAY13"
            v.update({f"{bs}.EquityAndLiablities.ShareHolderFund.ShareCapital.TotShareCapital": b["capital"], f"{bs}.Assets.CurrentAssets.TradeReceivables.TotalTradeReceivables": b["debtors"],
                      f"{bs}.Assets.NonCurrAssets.FixedAsset.Tangible.NetBlock": b["fixed_assets"]})
        else:
            fund = "PARTA_BS.FundSrc.PropFund.PropCap" if form == "ITR-3" else "PARTA_BS.FundSrc.PartnerOrMemberFund.PartnerOrMemberCap"
            ca = "PARTA_BS.FundApply.CurrAssetLoanAdv.CurrAsset"
            v.update({fund: b["capital"], "PARTA_BS.FundSrc.LoanFunds.TotLoanFund": b["loans"], "PARTA_BS.FundApply.FixedAsset.NetBlock": b["fixed_assets"],
                      f"{ca}.SndryDebtors": b["debtors"], f"{ca}.CashOrBankBal.CashinHand": b["cash"], f"{ca}.CashOrBankBal.BankBal": b["bank"],
                      "PARTA_BS.FundApply.CurrAssetLoanAdv.CurrLiabilitiesProv.CurrLiabilities.SundryCred": b["creditors"]})
        tti = "PartB_TTI.ComputationOfTaxLiability"
        v.update({"PartB-TI.ProfBusGain.TotProfBusGain": c["income"], "PartB-TI.GrossTotalIncome": c["income"], "PartB-TI.TotalIncome": c["income"],
                  f"{tti}.TaxPayableOnTI.EducationCess": c["cess"], f"{tti}.TaxPayableOnTI.GrossTaxLiability": c["total"], f"{tti}.GrossTaxPayable": c["total"],
                  f"{tti}.NetTaxLiability": c["total"], "PartB_TTI.TaxPaid.TaxesPaid.TDS": c["tds"], "PartB_TTI.TaxPaid.TaxesPaid.AdvanceTax": c["advance_tax"],
                  "PartB_TTI.TaxPaid.TaxesPaid.TotalTaxesPaid": c["paid"], "PartB_TTI.TaxPaid.BalTaxPayable": c["payable"], "PartB_TTI.Refund.RefundDue": c["refund"]})
        net = c["tax"] - c["rebate"]
        v.update({f"{tti}.TaxPayableOnTI.TaxAtNormalRatesOnAggrInc": c["tax"], f"{tti}.TaxPayableOnTI.TaxPayableOnTotInc": c["tax"],
                  f"{tti}.TaxPayableOnTI.Rebate87A": c["rebate"], f"{tti}.TaxPayableOnTI.TaxPayableOnRebate": net,
                  f"{tti}.TaxPayableOnTI.SurchargeOnTaxPayable": c["surcharge"], f"{tti}.TaxPayableOnTI.Surcharge25ofSI": c["surcharge"],
                  f"{tti}.TaxPayableOnTI.TotalSurcharge": c["surcharge"], f"{tti}.TaxPayAfterCreditUs115JD": c["total"],
                  f"{tti}.AggregateTaxInterestLiability": c["total"]})
    for path, val in v.items():
        S.put(sch, doc, f"ITR.{root}.{path}", val)
    return doc


@router.get("/prepare")
async def prepare_view(form: Optional[Literal["ITR-3", "ITR-4", "ITR-5", "ITR-6", "ITR-7"]] = None, presumptive: Optional[Literal["44AD", "44ADA", "44AE"]] = None, user=Depends(ANY)):
    r = await prepare(user["business_id"], form, presumptive)
    r.pop("doc")
    return r


@router.get("/json")
async def download(form: Optional[Literal["ITR-3", "ITR-4", "ITR-5", "ITR-6", "ITR-7"]] = None, presumptive: Optional[Literal["44AD", "44ADA", "44AE"]] = None, user=Depends(ANY)):
    r = await prepare(user["business_id"], form, presumptive)
    if r["errors"]:
        raise HTTPException(400, {"message": "Fix these before the JSON can be downloaded", "errors": r["errors"]})
    await audit("itr", user["business_id"], "json", user, note=f"{r['form']} AY 2026-27")
    name = f"{r['form']}_AY2026-27_{r['profile'].get('pan') or 'PAN'}.json"
    return Response(json.dumps(r["doc"], indent=1), media_type="application/json", headers={"Content-Disposition": f'attachment; filename="{name}"'})

