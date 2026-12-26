"""Round 37: optional module switchboard. Admin switches modules on/off per business; off = hidden from menu and screens, data kept."""
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from auth import ADMIN, ANY
from business import get_business, industry_of
from db import audit, db, now_iso

router = APIRouter(prefix="/api")

# id: (label, group, description, nav ids it controls, industries (None = all), default on)
MODULES = {
    "erp": ("Projects / ERP", "Sales & purchase", "Quotations, orders, invoices, purchase requisitions, GRN and project profit", ["erp"], None, True),
    "stock": ("Stock & locations", "Inventory", "Items, stock register, named locations and transfers", ["stock"], None, True),
    "reminders": ("Payment reminders", "Sales & purchase", "Outstanding bills and WhatsApp / email reminders", ["reminders"], None, True),
    "eway": ("E-way bill", "GST", "E-way bill JSON for the government portal", ["eway"], None, True),
    "gst_recon": ("GSTR-2A / 2B reconciliation", "GST", "Match purchase register with GSTR-2A / 2B downloads", ["gst-recon"], None, True),
    "tds_rules": ("TDS rules & warnings", "Tax", "TDS sections, thresholds and warnings on payments", ["tds-rules"], None, True),
    "year_end": ("Depreciation & tax", "Tax", "Depreciation (Companies Act / IT Act) and income tax working", ["year-end"], None, True),
    "analysis": ("Cash flow & ratios", "Reports", "Cash flow, fund flow and ratio analysis", ["analysis"], None, True),
    "groups_centres": ("Groups & cost centres", "Accounting", "Own ledger groups, cost centres and categories", ["groups-centres"], None, True),
    "approvals": ("Approvals", "Control", "Maker-checker approval of entries", ["approvals"], None, True),
    "year_closing": ("Year-end closing", "Accounting", "Close the year and carry balances forward", ["year-closing"], None, True),
    "smart_accounting": ("Smart Accounting", "Smart tools", "Read bills and statements with free OCR, Quick Answers", ["ai-books"], None, True),
    "voice": ("Voice Accounting", "Smart tools", "Speak entries, ledgers and questions in Hindi or English; AI prepares a preview you approve. Uses paid AI credits", ["voice"], None, True),
    "ca": ("CA clients", "CA tools", "Manage client businesses, profiles, bank statements", ["ca"], None, True),
    "migration": ("Import from Tally / others", "Connectivity", "Bring data from Tally, BUSY, Marg or Excel", ["migration"], None, True),
    "share_earn": ("Share & Earn", "Business", "Referral code, wallet and payouts", ["share-earn"], None, True),
    "ca_audit": ("Audit schedules (3CD & CARO)", "CA tools", "Form 3CD tax audit and CARO 2020 schedules filled from the books, with your remarks", ["ca-audit"], None, False),
    "ais_recon": ("26AS / AIS reconciliation", "CA tools", "Import the 26AS / AIS file from the portal and match TDS with the books", ["ca-26as"], None, False),
    "udin": ("UDIN register", "CA tools", "Register of UDINs generated on the ICAI portal for every report you sign", ["ca-udin"], None, False),
    "gstr9": ("GSTR-9 / 9C working", "CA tools", "Annual return tables from the books and the 9C turnover / ITC reconciliation", ["ca-gstr9"], None, False),
    "itr": ("ITR JSON & tax audit data", "Income tax & ROC", "ITR-3 / 4 / 5 / 6 / 7 JSON in the official e-filing schema, prepared from the books, with Form 3CD tax audit data", ["itr"], None, False),
    "advance_tax": ("Advance tax", "Income tax & ROC", "Advance tax estimate from the books, instalment due dates, interest u/s 234B / 234C and email reminders", ["advance-tax"], None, False),
    "roc": ("ROC filings", "Income tax & ROC", "AOC-4 and MGT-7 data from the books (Excel / JSON), ROC due date tracker with SRN and email reminders", ["roc"], None, False),
    "banking": ("Banking tools", "Banking", "Loan & EMI tracker with posting, bulk NEFT/RTGS payment file for suppliers, UPI QR on invoices matched in bank statement upload", ["banking"], None, False),
    "hardware": ("Counter hardware", "Billing", "Thermal printer 58/80 mm, barcode scanner and cash drawer for POS, restaurant and pharmacy billing", ["hardware"], None, False),
    "hr": ("HR & payroll", "Accounting", "Employees, attendance, leave, PF/ESI salary with ECR and ESI files, salary slips and employee self-service logins", ["hr"], None, False),
    "practice": ("Practice management", "CA tools", "Task allotment, staff timesheets, client fee billing, fee reminders and DSC expiry alerts for your CA clients", ["practice"], None, False),
    "payables_alerts": ("Rule 37 & MSME payment alerts", "GST", "Warn on supplier bills nearing 180 days unpaid (ITC reversal) and MSME 45-day limits with 43B(h) and interest", ["payables-alerts"], None, False),
    "pos": ("POS billing", "Industry", "Fast counter billing with barcode", ["pos"], ["retail"], True),
    "college": ("Students & fees", "Industry", "Student directory and fee collection", ["students"], ["college"], True),
    "payroll": ("Staff payroll", "Industry", "Monthly salary with payslips", ["payroll"], ["college"], True),
    "hospital": ("Patients & pharmacy", "Industry", "OPD/IPD/lab billing and pharmacy stock", ["patients", "pharmacy"], ["hospital"], True),
    "recurring": ("Recurring bills", "Industry", "Monthly retainer bills", ["recurring"], ["services"], True),
    "tds_receipts": ("Receipts & TDS", "Industry", "Receipts with TDS deducted by clients", ["tds"], ["services"], True),
    "construction": ("BOQ, RA bills & site labour", "Industry", "BOQ, measurement book, RA bills, labour", ["con-billing", "con-labour"], ["construction"], True),
    "events": ("Events, budgets & vendor bookings", "Industry", "Event-wise budgets, vendor bookings, client billing and profit", ["events"], ["events"], True),
    "hotel": ("Tables, kitchen orders & rooms", "Industry", "Table billing, kitchen order tickets, room check-in and room bills", ["hotel-tables", "hotel-kitchen", "hotel-rooms"], ["hotel"], True),
    "manufacturing": ("Manufacturing", "Industry", "BOM, planning, production orders, job work", ["mfg", "mfg-orders", "mfg-boms", "mfg-planning", "mfg-jobwork", "mfg-reports"], ["manufacturing"], True),
}


def _applies(m, ind: str) -> bool:
    return m[4] is None or ind in m[4]


FIRM_LEVEL = {"ca_audit", "ais_recon", "udin", "gstr9", "practice"}  # CA tools are switched on once by the CA firm and work for every client


async def _saved(bid):
    return (await db.module_settings.find_one({"business_id": bid}, {"_id": 0, "modules": 1}) or {}).get("modules", {})


async def effective(business_id: str, firm_id: str = "") -> dict:
    b = await get_business(business_id) or {}
    ind = industry_of(b)[0] if b else "wholesale"
    fid = firm_id or business_id
    saved, firm = await _saved(business_id), await _saved(fid)
    fb = b if fid == business_id else (await get_business(fid) or {})
    service = bool(fb) and industry_of(fb)[0] == "services"  # Round 44: CA features belong to Service Agencies firms only
    out = {k: {"label": m[0], "group": m[1], "description": m[2], "nav": m[3], "on": (firm if k in FIRM_LEVEL else saved).get(k, m[5])}
           for k, m in MODULES.items() if _applies(m, ind) and (service or k not in FIRM_LEVEL)}
    has = False
    if not service:
        uids = await db.users.distinct("id", {"business_id": fid})
        has = bool(uids) and bool(await db.memberships.find_one({"user_id": {"$in": uids}, "business_id": {"$ne": fid}}, {"_id": 1}))
    out["ca_clients"] = {"label": "CA Clients", "group": "", "description": "", "nav": ["ca"], "on": service or has, "fixed": True, "eligible": service}
    return out


@router.get("/modules")
async def get_modules(user=Depends(ANY)):
    return {"modules": await effective(user["business_id"], user.get("home_business_id") or "")}


class ModulesIn(BaseModel):
    modules: dict[str, bool]


@router.put("/modules")
async def set_modules(body: ModulesIn, user=Depends(ADMIN)):
    firm = user.get("home_business_id") or user["business_id"]
    current = await effective(user["business_id"], firm)
    bad = [k for k in body.modules if k not in current or current[k].get("fixed")]
    if bad:
        raise HTTPException(400, f"Unknown module for this business: {', '.join(bad)}")
    changed = {k: v for k, v in body.modules.items() if current[k]["on"] != v}
    for target, keys in ((user["business_id"], [k for k in changed if k not in FIRM_LEVEL]), (firm, [k for k in changed if k in FIRM_LEVEL])):
        if keys:
            await db.module_settings.update_one({"business_id": target},
                                                {"$set": {**{f"modules.{k}": changed[k] for k in keys}, "updated_at": now_iso(), "updated_by": user["email"]}}, upsert=True)
    if changed:
        await audit("settings", user["business_id"], "modules", user, note=", ".join(f"{MODULES[k][0]} {'on' if v else 'off'}" for k, v in changed.items()))
    return {"modules": await effective(user["business_id"], firm)}


GATED = (("/api/ca-tools/audit", "ca_audit"), ("/api/ca-tools/26as", "ais_recon"), ("/api/ca-tools/udin", "udin"), ("/api/ca-tools/gstr9", "gstr9"),
         ("/api/alerts/payables", "payables_alerts"), ("/api/eway-bills", "eway"), ("/api/gst-recon", "gst_recon"), ("/api/events", "events"), ("/api/hotel", "hotel"), ("/api/practice", "practice"), ("/api/hr", "hr"), ("/api/itr", "itr"), ("/api/advance-tax", "advance_tax"), ("/api/roc", "roc"), ("/api/banking", "banking"), ("/api/voice", "voice"))


async def module_gate(request: Request, user=Depends(ANY)):
    """Server-side block for switched-off modules (screens are hidden in the app as well)."""
    mid = next((m for p, m in GATED if request.url.path.startswith(p)), None)
    if not mid:
        return
    mods = await effective(user["business_id"], user.get("home_business_id") or "")
    if mid not in mods and mid in FIRM_LEVEL:
        raise HTTPException(403, f"{MODULES[mid][0]} is a Service Agencies feature")
    if mid not in mods and MODULES[mid][4] is not None:
        raise HTTPException(403, f"{MODULES[mid][0]} is not part of this business's industry")
    if mid in mods and not mods[mid]["on"]:
        raise HTTPException(403, f"{mods[mid]['label']} is switched off. The Admin can switch it on in Settings → Modules.")
