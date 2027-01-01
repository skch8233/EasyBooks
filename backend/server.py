from pathlib import Path
from dotenv import load_dotenv

load_dotenv(Path(__file__).parent / ".env")

import logging
import os
from urllib.parse import urlparse
from fastapi import FastAPI
from fastapi.responses import JSONResponse
import jwt
from pymongo import ASCENDING, DESCENDING
from starlette.middleware.cors import CORSMiddleware

import re
from db import TEST_RUN, db, client
from emailer import REQUEST_ORIGIN
import auth
import routes_ledgers
import routes_vouchers
import routes_reports
import routes_admin
import billing
import gst
import public
import stock
import reminders
import shop
import business
import erp_core
import erp_sales
import erp_purchase
import erp_reports
import final_accounts
import fa_tax
import gstin
import ca
import industry
import superadmin
import bank_stmt
import pwreset
import construction
import events
import hotel
import practice
import hr
import mfg
import analysis
import ai_acct
import tds
import msg_accounts
import client_reports
import ledger_groups
import billwise
import approvals
import yearend
import search_prefs
import gst_recon
import stock_locations
import client_deletion
import ca_membership
import migration
import regsec
import referrals
import modules
import payables_alerts
import asyncio
import importlib

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)
OFFLINE = os.environ.get("OFFLINE_MODE") == "1"
# Feature modules load one by one, so a missing library in one of them can never stop the server (offline bundle) from starting.
OPTIONAL = ("eway", "help", "ai_chat", "ca_tools", "itr", "advance_tax", "roc", "banking", "payments_manual", "playstore", "voice")
ONLINE_ONLY = {"payments_manual", "playstore", "voice"}
LOAD_ERRORS = {}
FEATURES = {}
for _name in OPTIONAL:
    try:
        FEATURES[_name] = importlib.import_module(_name)
    except Exception as _exc:
        LOAD_ERRORS[_name] = f"{type(_exc).__name__}: {_exc}"
        logger.exception("feature module %s could not load and is switched off", _name)

app = FastAPI(title="EASYTALLY BOOKS Accounting")
for r in (auth.router, auth.users_router, routes_ledgers.router, routes_vouchers.router, routes_reports.router, routes_admin.router,
          billing.router, gst.router, public.router, stock.router, reminders.router, shop.router, erp_core.router, erp_sales.router,
          erp_purchase.router, erp_reports.router, final_accounts.router, fa_tax.router, gstin.router, ca.router,
          industry.router, superadmin.router, bank_stmt.router, pwreset.router, construction.router, mfg.router, analysis.router, ai_acct.router, tds.router, msg_accounts.router, client_reports.router, ledger_groups.router, billwise.router, approvals.router, yearend.router, search_prefs.router, gst_recon.router, stock_locations.router, client_deletion.router, ca_membership.router, migration.router, regsec.router, referrals.router, modules.router, payables_alerts.router, events.router, hotel.router, practice.router, hr.router):
    app.include_router(r)
for _name, _mod in FEATURES.items():
    if not (OFFLINE and _name in ONLINE_ONLY):
        app.include_router(_mod.router)


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.get("/api/health")
async def api_health():
    return {"status": "ok", **({"disabled_features": LOAD_ERRORS} if LOAD_ERRORS else {})}


@app.get("/api/")
async def root():
    return {"message": "EASYTALLY BOOKS API"}


BILLING_BLOCK = ("/api/reports/", "/api/depreciation", "/api/tax-provision", "/api/audit-logs", "/api/ca/")


@app.middleware("http")
async def billing_only_guard(request, call_next):
    o = urlparse(request.headers.get("origin") or request.headers.get("referer") or "")
    REQUEST_ORIGIN.set(f"{o.scheme}://{o.netloc}" if o.scheme == "https" and o.netloc and o.hostname not in ("localhost", "127.0.0.1") else "")
    tr = request.headers.get("x-test-run", "")
    TEST_RUN.set(tr if re.fullmatch(r"[a-z0-9]{12,40}", tr) else "")
    p = request.url.path
    sales_reg = p == "/api/reports/register" and request.query_params.get("voucher_type", "sales") == "sales"
    if p.startswith(BILLING_BLOCK) and not sales_reg and p != "/api/reports/dashboard":
        h = request.headers.get("authorization", "")
        if h.startswith("Bearer "):
            try:
                pl = jwt.decode(h[7:], os.environ["JWT_SECRET"], algorithms=["HS256"])
                bid = pl.get("bid") or (await db.users.find_one({"id": pl["sub"]}, {"_id": 0, "business_id": 1}) or {}).get("business_id")
                b = await db.businesses.find_one({"id": bid}, {"_id": 0, "industry_type": 1, "industry_mode": 1}) if bid else None
                if b and b.get("industry_type") in ("wholesale", "services") and b.get("industry_mode") == "billing":
                    msg = "This report is part of the Complete Accounting & Billing set. Switch the plan in Settings > Industry."
                    return JSONResponse({"detail": msg}, status_code=403)
            except jwt.PyJWTError:
                pass
    return await call_next(request)


app.add_middleware(
    CORSMiddleware,
    allow_credentials=False,
    allow_origins=os.environ.get("CORS_ORIGINS", "*").split(","),
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
async def startup():
    try:
        await db.users.create_index("email", unique=True)
        await regsec.ensure_indexes()
        await referrals.ensure_indexes()
        await db.users.create_index("id", unique=True)
        await db.login_attempts.create_index("identifier")
        await db.password_reset_tokens.create_index("expires_at", expireAfterSeconds=0)
        await db.password_reset_tokens.create_index("token_hash")
        await db.con_ra_bills.create_index([("business_id", 1), ("project_id", 1)], unique=True, name="one_draft_per_project",
                                           partialFilterExpression={"status": "draft"})
        await db.con_ra_bills.create_index([("business_id", 1), ("project_id", 1), ("ra_no", 1)], unique=True, name="ra_no_unique")
        await db.stock_moves.create_index([("business_id", 1), ("item_id", 1), ("date", 1)])
        await db.con_attendance.create_index([("business_id", 1), ("worker_id", 1), ("date", 1)], unique=True, name="one_mark_per_day")
        await db.ledgers.create_index("id", unique=True)
        await db.ledgers.create_index("name_lower")
        await db.vouchers.create_index("id", unique=True)
        await db.vouchers.create_index([("date", DESCENDING), ("created_at", DESCENDING)])
        await db.vouchers.create_index([("status", ASCENDING), ("date", ASCENDING)])
        await db.vouchers.create_index("entries.ledger_id")
        await db.vouchers.create_index([("voucher_type", ASCENDING), ("date", ASCENDING)])
        await db.audit_logs.create_index([("entity_id", ASCENDING), ("timestamp", ASCENDING)])
        await db.audit_logs.create_index([("timestamp", DESCENDING)])
        await db.financial_years.create_index("id", unique=True)
        await db.businesses.create_index("id", unique=True)
        await db.users.create_index("business_id")
        for c in ("ledgers", "vouchers", "financial_years", "audit_logs", "settings", "payments", "licences"):
            await db[c].create_index("business_id")
        await superadmin.load_plan_overrides()
        await db.bank_txns.create_index([("business_id", ASCENDING), ("hash", ASCENDING)])
        await db.bank_txns.create_index([("statement_id", ASCENDING), ("seq", ASCENDING)])
        await db.bank_mappings.create_index([("business_id", ASCENDING), ("pattern", ASCENDING)], unique=True)
        await db.payroll_runs.create_index([("business_id", ASCENDING), ("month", ASCENDING)], unique=True)
        await db.vouchers.create_index([("business_id", ASCENDING), ("status", ASCENDING), ("date", ASCENDING)])
        await db.licences.create_index("key", unique=True)
        await db.vouchers.create_index("share_token", sparse=True)
        await db.stock_items.create_index([("business_id", ASCENDING), ("name_lower", ASCENDING)])
        await db.vouchers.create_index([("business_id", ASCENDING), ("items.item_id", ASCENDING)])
        await db.reminders.create_index("token")
        await db.reminders.create_index([("business_id", ASCENDING), ("ledger_id", ASCENDING)])
        await db.payments.create_index("order_id")
        await db.offline_licences.create_index("key", unique=True)
        await db.shop_orders.create_index("order_id")
        await db.erp_projects.create_index([("business_id", ASCENDING), ("code", ASCENDING)], unique=True)
        await db.erp_invoices.create_index([("business_id", ASCENDING), ("number", ASCENDING)], unique=True,
                                          partialFilterExpression={"number": {"$type": "string"}})
        await db.erp_used_numbers.create_index([("business_id", ASCENDING), ("number", ASCENDING)], unique=True)
        await db.erp_quotations.create_index([("business_id", ASCENDING), ("number", ASCENDING)], unique=True)
        await db.erp_parties.create_index([("business_id", ASCENDING), ("kind", ASCENDING)])
        for c in ("erp_prs", "erp_rfqs", "erp_pos", "erp_grns", "erp_bills", "erp_expenses"):
            await db[c].create_index([("business_id", ASCENDING), ("number", ASCENDING)], unique=True)
        await db.memberships.create_index([("user_id", ASCENDING), ("business_id", ASCENDING)], unique=True)
        await db.memberships.create_index("business_id")
        for c in ("students", "fee_receipts", "staff", "payroll_runs", "patients", "medicines", "hospital_bills", "recurring_bills", "tds_entries"):
            await db[c].create_index("business_id")
        await db.payroll_runs.create_index([("business_id", ASCENDING), ("month", ASCENDING)], unique=True)
        await db.erp_vendor_quotes.create_index([("rfq_id", ASCENDING), ("vendor_id", ASCENDING)], unique=True)
        await db.report_links.create_index("token", unique=True)
        if "expires_at_1" in await db.report_links.index_information():
            await db.report_links.drop_index("expires_at_1")
        await db.report_history.create_index([("business_id", ASCENDING), ("at", DESCENDING)])
        await db.report_schedules.create_index([("active", ASCENDING), ("next_run", ASCENDING)])
        await db.user_prefs.create_index([("user_id", ASCENDING), ("business_id", ASCENDING), ("key", ASCENDING)], unique=True)
        await db.voucher_drafts.create_index([("business_id", ASCENDING), ("status", ASCENDING)])
        await db.msg_accounts.create_index([("business_id", ASCENDING), ("kind", ASCENDING)], unique=True)
        await db.gst_recon_runs.create_index([("business_id", ASCENDING), ("uploaded_at", DESCENDING)])
        await db.stock_locations.create_index([("business_id", ASCENDING), ("name_lower", ASCENDING)], unique=True)
        await db.stock_transfers.create_index([("business_id", ASCENDING), ("date", DESCENDING)])
        await db.stock_moves.create_index([("business_id", ASCENDING), ("transfer_id", ASCENDING)])
        await db.ca_memberships.create_index("id", unique=True)
        await db.ca_memberships.create_index("home_business_id", unique=True, partialFilterExpression={"home_business_id": {"$type": "string"}})
        await db.ca_memberships.create_index("registered_email", unique=True)
        await db.ca_memberships.create_index("icai_no", unique=True, partialFilterExpression={"icai_no": {"$type": "string"}})
        await db.ca_free_claims.create_index("icai_no", unique=True)
        await db.ca_trial_history.create_index([("registered_email", ASCENDING)])
        await db.businesses.create_index("membership_id", sparse=True)
        await ca_membership.migrate_existing()
        await db.migration_data.create_index([("migration_id", ASCENDING), ("part", ASCENDING)])
        await db.migrations.create_index([("business_id", ASCENDING), ("created_at", DESCENDING)])
        await db.client_deletion_requests.create_index([("client_id", ASCENDING), ("status", ASCENDING)])
        await db.archive_records.create_index([("archive_id", ASCENDING), ("collection", ASCENDING)])
        await db.gst_recon_flags.create_index([("business_id", ASCENDING), ("gstin", ASCENDING)], unique=True)
    except Exception as exc:
        logger.error("index creation: %s", exc)
    try:
        await business.migrate_legacy()
    except Exception as exc:  # old books must never stop the app from opening
        logger.exception("legacy migration failed: %s", exc)
    try:
        import erp_sales
        if (n := await erp_sales.migrate_debit_notes()):
            logger.info("marked %s older ERP debit notes as debit notes", n)
    except Exception as exc:
        logger.exception("debit note migration failed: %s", exc)
    if not OFFLINE:
        try:
            import payments_manual
            if await payments_manual.migrate_upi():
                logger.info("updated saved UPI ID to the new YES BANK ID")
        except Exception as exc:
            logger.exception("UPI migration failed: %s", exc)
    if OFFLINE:
        return
    try:
        await ai_acct.migrate_client_credits()
    except Exception as exc:
        logger.error("AI credit migration: %s", exc)
    await auth.seed_admin()
    asyncio.create_task(client_reports.scheduler())
    for _name in ("advance_tax", "roc"):
        if _name in FEATURES:
            asyncio.create_task(FEATURES[_name].scheduler())
    try:
        routes_admin.init_storage()
    except Exception as exc:
        logger.error("storage init failed: %s", exc)


@app.on_event("shutdown")
async def shutdown():
    client.close()
