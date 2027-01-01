# Easy Books Accounting — PRD

## Original problem
Read /app/memory/product/requirements.md: a simple, professional Tally Prime–like accounting app for Indian SMBs (dashboard, 8 voucher types, ledgers, double-entry engine with audit, 11 reports, FY management, export/print, backup/restore, roles, INR, DD-MM-YYYY, GST).

## User choices
JWT email/password; roles Admin / Accountant / Viewer; single company + FY management; clean professional light theme.

## Architecture
- Backend FastAPI + MongoDB: auth.py (JWT Bearer, bcrypt, lockout by email, users), accounting.py (groups, GST compute, Decimal validation), routes_ledgers.py, routes_vouchers.py (numbering via counters, edit/cancel + audit), routes_reports.py (TB, P&L, BS, statement, outstanding, registers, dashboard), routes_admin.py (settings, FY, audit logs, backup/restore with pre-restore snapshot, seed).
- Frontend React + shadcn: Dashboard, VoucherEntry (simple/multi-line/items-GST), Vouchers list + dialog (print/edit/cancel), Ledgers, Reports (11 tabs, Excel via xlsx, PDF via jspdf-autotable, print), Settings (company/GST rates, FY, users, backup, password), Audit Trail.

## Implemented (07-11-2026)
- All Phase 1 + listed features; testing iteration 1: the backend passed 94% and the frontend about 95%. All issues found were fixed afterwards and checked by hand (lockout, report race, next-number/dashboard validation, banner reset, decimal storage, restore snapshot).

## Round 2 (07-11-2026)
- Multi-business signup + 30-day trial (business.py), plans basic ₹6,500+GST (2 users) / pro ₹10,000+GST (8 users), read-only (402) when expired, Razorpay order/verify (billing.py), licence keys + public activate/validate, Platform admin, GSTR-1/3B (gst.py), branded invoices with logo (object storage) + UPI QR.
## Round 3 (07-11-2026)
- Hannusoft branding (SVG recreation in components/Hannusoft.jsx) + copyright on sidebar, footer, login/signup, landing, invoices.
- Public landing/pricing at /welcome (GET /api/public/plans); logged-out users redirected there.
- WhatsApp sharing: POST /api/vouchers/{id}/share -> token; public invoice page /i/:token (GET /api/public/invoice/{token}); buttons in list rows, dialog, post-save banner.
- Razorpay flow complete but DISABLED until RAZORPAY_KEY_ID/RAZORPAY_KEY_SECRET are added.
- Testing iteration 3: 48/48 backend, ~95% frontend; mobile invoice + minor fixes applied after.

## Round 4 (07-11-2026)
- Stock management (stock.py): stock items with HSN/unit/GST/rates/opening/reorder level; on hand = opening + purchases + credit notes - sales - debit notes (active vouchers); avg cost value, low/negative flags, movements ledger; ItemPicker in item vouchers with a shortage warning; Stock page, Stock Summary report, dashboard alert.
- Payment reminders (reminders.py): FIFO bill-wise outstanding, due = bill date + ledger credit_days (default from settings, 30); /reminders page with a WhatsApp Remind button (wa.me + /pay/<token> link); public /pay/:token page with a UPI deep link + QR, live dues; reminders logged + audit.
- Testing iteration 4: 66/66 backend, 100% frontend flows; minor design fixes applied.

## Round 5 (07-11-2026)
- Offline Windows product (standalone, no sync): OFFLINE_MODE backend (licence from a signed Ed25519 activation code, licensing.py; read-only without a valid code; local logo storage; first-run signup only), /app/offline (Electron shell + bundled mongod + PyInstaller server + packaging README).
- Offline plans: first year ₹12,000 + GST, compulsory renewal ₹6,500 + GST/yr (business.OFFLINE_PLANS). Website /buy (all plans, Razorpay checkout -> key + activation code + .lic download), /download page (link set in Platform Admin), Platform manual issue + list.
- Testing iteration 5: 81/81 online + 8/8 offline harness; fixes applied after.

- 2026-12-02 fixes (iteration_40): expense/asset/other-income bills post as journal (or payment/receipt when cash/bank) with GST lines and the bill's own GST; group checks before Ready (incl. name clashes with another group); ledgers created only if posting succeeds; third-party documents ask the CA; duplicate check = same amount + (same date & party via entries) or same ref; instruction credits 2-5; Top up only for the firm admin; refunds on failed instructions.

- 2026-12-04 prod bug fix: AI credits always land in the CA firm. Super Admin > AI credits lists CA firms (client count, balance); picking a client credits its managing firm (asks which firm when several); result shows new balance; "Credits sitting on client businesses" card moves stranded credits. Startup migration moves client-held credits to the single managing firm once (pending marker + move id, audit move_to_firm). AI tab shows firm name, balance and where to top up.

## 2026-12-04 — Round 26 (online only): Retail stock expiry dates
- One expiry date per Retail stock item (no batches), compulsory on create/edit (server + StockDialog); old undated items keep working, are listed as "needs expiry date" and the date is asked on edit and on POS (PUT /api/stock-items/{id}/expiry, audited).
- Sales of an item whose expiry is before the bill date are refused server-side (POS, vouchers, invoices); POS shows EXPIRED and refuses to add. Expiring today still sellable.
- Retail dashboard "Stock expiry" card (expired / expiring in 30 days / needs date); Stock page Expiry column, badges and filter chips; days counted in IST. Retail sample items carry expiry dates. Tests: test_round26_expiry.py, test_round26b_expiry_api.py; iteration_42.

- Round 26 follow-ups: sales voucher picker warns on expired items and asks dates for undated items (like POS); one message on a past date; refusal names every expired item.

## 2026-12-05 — Round 27 Phase A (online only)
- Party block/unblock (Sundry Debtors/Creditors): block with reason (admin/accountant), unblock admin only, history + audit; refused in new vouchers, ERP quotations/invoices, vendor purchase docs; recurring run skips blocked bills and reports them; BLOCKED shown in ledger list, ledger picker (disabled), ERP parties, client dropdown.
- TDS warning on payments: ledger TDS section / deductee type / PAN; /api/tds/check on every new payment (all lines); dialog Deduct (bank reduced, TDS Payable credited) / Proceed with reason (non-admin = pending admin approval) / Cancel; /tds-rules page with editable Finance Act 2025 defaults and decisions list.
- Bulk GSTIN: paste many GSTINs, checks format/state/check digit/repeats/existing, editable names, Client/Vendor/Both -> ledgers.
- Phase A fixes (2026-12-06): server refuses "deduct" without matching TDS Payable credit; rent monthly limits checked per month; ERP parties on blocked ledgers blocked + badge; blocked vendors disabled in PO list; TDS recalculated on payment edit (voucher.tds + decision synced); single active sidebar item, toasts, GSTIN invalid/repeated counts. Tested iteration_44 (31/31) + 40 regression tests pass. Next: Round 27 Phase B (own SMTP / own Twilio or Meta WhatsApp per business).
- Phase B (2026-12-06, PAUSED at a stable point for Round 28): own SMTP/Twilio/Meta accounts per business (msg_accounts.py, encrypted with MSG_ENCRYPTION_KEY; missing/short key -> connections switched off with a clear notice, one-tap sharing still works; key change -> "needs reconnect"); CA client reports + schedules + history (client_reports.py, components/ca/Report*.jsx); bank instruction box (bank_instr.py, InstructionBox.jsx); TDS skip-with-line refused + "TDS no longer applies" prompt; invoice share + payment reminders use own email/WhatsApp when connected, one-tap fallback (msg_accounts.share); minor items 1-6 fixed; test cleanup now per-run tag (X-Test-Run header -> businesses.test_run; conftest deletes only its own run). Tests: test_round27b (18) + extra (8) + 27a_fixes pass; frontend builds.
  - Phase B DONE (2026-12-06): encryption key derived via HKDF from JWT_SECRET (MSG_ENCRYPTION_KEY optional override, removed from .env; .env stays git-ignored, repo public); report_links TTL index removed (expiry checked in code); /health + /api/health; clear saved bank instructions; one-tap report shares audited; small UI fixes. Full serial regression 55 files: only round16 demo rate-limit failed (in-memory limiter reset by a backend reload; passes alone). Testing iteration_45: 5/5 UI flows pass. Ready for Redeploy.
  - Backlog (low): run Dr=Cr check before TDS pre-check on edit; friendlier report file names for '&'; hide suggested ledger on instruction-rejected bank rows.


## Backlog
- P0: Razorpay keys; package & upload the .exe; email the key after purchase
- P1: Bind offline activation to a machine id; relax email validation offline
- P0: Add Razorpay keys and test live checkout; replace SVG logo with user's real Hannusoft logo file
- P1: Share-link revocation/expiry; B2CL split in GSTR-1; offline desktop app build
- P1: Stock/inventory items with HSN master; GSTR-1/3B summaries; aging buckets on receivables
- P1: Multi-company support; FY deletion for empty years
- P2: Invoice templates/logo, email/WhatsApp invoices, bank reconciliation, cheque printing

## Round 6 (Nov 2026) - DONE
- One PC lock: offline keys bind to a Machine ID on first activation (/api/shop/activate, /activate page, offline Licence "Activate online"); other PCs 409; codes carry machine id "m" and offline app rejects codes for another PC or unbound (Round 5) codes. Admin Reset PC / Resend email.
- Email keys: Emergent-managed Resend email with licence key + GST tax invoice (HS/FY/NNNNN, SAC 997331, CGST/SGST or IGST) after every offline purchase/renewal, manual issue and online plan payment.
- Placeholders pending from user: SELLER_GSTIN, SELLER_ADDRESS (backend/.env), REACT_APP_LICENCE_SERVER (offline/build_frontend.bat). Razorpay keys still missing (payments off).
- Backlog: rate-limit /api/shop/activate, limit PC resets, downloadable invoice PDF.

## Round 7 (Nov 2026) - DONE
- One-click download & install: GitHub Actions workflow .github/workflows/build-windows.yml (windows-latest) builds UI + PyInstaller server + bundled MongoDB + one-click NSIS installer (no questions, desktop/Start menu shortcut, auto-launch) and publishes EasyBooksSetup.exe to GitHub Releases (v1.0.<run>) on every Save to GitHub.
- /download links to GitHub releases/latest/download/EasyBooksSetup.exe (Platform admin "Use latest GitHub release" helper).
- Website address placeholder in ONE place: offline/build-settings.txt WEBSITE_URL. User steps: offline/GITHUB-STEPS.md.
- Not yet run on real GitHub (needs user's Save to GitHub). Installer unsigned (SmartScreen warning). Repo must be public for customer downloads.
- Backlog: code-signing certificate, clear/unpublish download link.

## Round 8 (Nov 2026) - DONE
- Offline: no login (auto local owner session), 30-day full trial tracked by 2 HMAC-signed tokens (data folder + HKCU registry) with forward-only clock and tamper detection; paywall redirects to Licence after trial/licence expiry.
- Single-PC (₹12,000/₹6,500 + GST) and Multi-PC up to 8 computers (₹18,000/₹10,000 + GST) keys; per-PC Ed25519 codes; admin per-PC removal.
- Financial year: company default year switchable by any user + per-user working year stored server-side.
- Design doc: offline/LICENSING-DESIGN.md. Tests: iteration_8 100%.
- Download default: OFFLINE_DOWNLOAD_URL env + DB -> github.com/skch8233/EasyBooks releases/latest (repo currently not publicly reachable: 404).

## Round 9 ERP - Phase A (Nov 2026) - DONE
- ERP add-on inside Easy Books ("Projects / ERP"), plan ₹15,000+GST/yr (superadmin grant; Razorpay off). Roles + configurable permission matrix (admin, accountant, project_manager, data_entry, viewer).
- Clients/Vendors (auto ledgers), Projects (codes, dashboard, documents in object storage), Quotations (3 templates, statuses, convert to invoice/project/SO), Advanced invoices (retention, advance, deductions, running bills, finalize -> SAL voucher, versioned edits, cancel, payments -> RCT, ECN/EDN notes, email/WhatsApp, overdue), ERP dashboard.
- Backend: erp_core.py, erp_sales.py. Frontend: pages/erp/*, components/erp/*. Tests: tests/test_round9_erp_phase_a.py (10/10).
- Next: Phase B (purchases, expenses, vendor bills feeding project profit), Phase C (reports, offline build inclusion).

## Round 9 ERP - Phase B (Nov 2026) - DONE
- Purchase requisitions (draft/submit/approve/reject/cancel) -> RFQ (multi-vendor, email) -> vendor quotes -> comparative statement (lowest per item/total, reason for non-lowest) -> PO (3 print formats, approve/close/duplicate/cancel, WhatsApp) -> GRN (accepted/rejected, partial/received, cancel) -> purchase bills (limited to accepted-not-billed qty, duplicate vendor invoice check, posts PUR voucher, payments post PMT, cancel reverses).
- Project expenses: categories, GST, post as payment voucher, bill uploads, filters, category summary, Excel export.
- Double-submit protection: per-document lock (409) on bill post/payment, GRN, expense post, PO approve, RFQ->PO; buttons disabled while saving.
- Backend: erp_purchase.py; Frontend: pages/erp/Purchases, RfqView, PoEditor, BillEditor, Expenses. Tests: tests/test_round9_erp_phase_b.py (iteration 10).
- Next: Phase C (ERP reports, offline build inclusion).

## Round 9 ERP - Phase C (Nov 2026) - DONE
- 16 ERP reports (erp_reports.py, /erp/reports): project income & expenses, profitability, client, vendor, quotation/invoice/cancelled/outstanding (ageing), PR register, vendor comparison, PO register, pending delivery, GRN register, purchase bill register, PO vs GRN vs bill reconciliation, expenses. Filters: date, project, client, vendor, status. Excel + PDF.
- Company settings: PAN (validated, on documents), authorised signature image (ERP settings, printed on invoice/quotation/PO), links to Settings tabs (?tab=).
- Backup/restore: all erp_* collections + ERP counters; restore never rolls numbering back ($max).
- Offline: ERP unlocked with offline licence/trial, ERP nav visible offline, ERP modules in GitHub workflow + build_server.bat hidden imports, README updated.
- Tests: tests/test_round9_erp_phase_c.py (iteration 11); A+B+C suites 31/31 pass.

## Round 10 (Nov 2026) - DONE
- GST invoice formats matching user's 2 sample PDFs: goods (lib/gstInvoice.js goods()) and service-provider (service()); default for ERP invoices and accounting sales vouchers, chosen per invoice; GST meta fields (place of supply, RCM, transport, e-way no, vehicle, consignee, contract ref, billing period); public share link uses same format.
- Project tagging on all vouchers (ERP postings auto-tagged, 374 back-filled); project filter on TB/P&L/BS/registers ("none" = untagged); Project-wise P&L report.
- E-way bill page: prefill from invoice, validation, official bulk-upload JSON v1.0.0621 (transType, actualFrom/ToStateCode, OthValue, TotNonAdvolVal, mainHsnCode), portal link, 12-digit EWB number write-back.
- Final accounts (final_accounts.py, /final-accounts): Schedule III for companies, vertical for others; purpose company audit / tax audit 44AB / other; notes + policies, previous year, closing stock, signature blocks, Excel/PDF.
- Voucher items have unit; company business type + CIN.
- Tests: iteration 12-13; run suites serially: pytest -n 0 (57 passed).

## Round 13 - CA Multi-Client Access (Nov 2026)
- One login, many businesses: `memberships` collection (user_id, business_id, role); token carries optional `bid` claim, checked against memberships on every request (revoke is immediate).
- /ca "CA Clients" page: summary per business (year, entries, last entry, depreciation/tax posted, plan) with Open / Dep & Tax / Final accounts buttons; Add client business; business switcher in top bar.
- Business admins grant access to a CA's existing account by email (accountant/admin/viewer), list and revoke; guards on self-change and last admin.
- Offline Windows build includes it (local client businesses, switch remembered across restarts).
- Offline freeze: GitHub workflow publishes release `offline-final` (marked latest) on the next push, then skips all later builds while that release exists.
- Next: Round 14 (SaaS website + Super Admin) queued, not started.

## Round 14 Part 1 + Round 14b (Nov 2026)
- Industry SaaS: 5 industries (retail, college, hospital, wholesale, services; billing/complete modes for wholesale & services), industry stored on business, signup requires industry, Settings > Industry switch + sample data.
- Plans per industry (base 2 users, multi 3-8 users = base + 3,500 placeholder); ERP included except wholesale billing-only; legacy basic/pro kept.
- Public site: home with industry tabs/previews, /solutions/:industry, /pricing, /features, /about, /demo (sandbox, rate-limited by real client IP, 24h cleanup, hidden from Platform Admin).
- Modules: POS (barcode/MRP inclusive, thermal receipt), Students & fees (installments, late fine, fee receipt), Payroll (payslips), Patients & hospital billing (OPD/IPD/Lab/Pharmacy), Pharmacy batches & expiry, Recurring bills (atomic), Receipts & TDS. Billing-only modes blocked from accounting reports (UI + server middleware).
- 14b: grouped collapsible sidebar with up/down arrows (persisted), styled dropdowns (Pick) and DateInput on industry screens.
- Next: Round 14 Part 2 (Super Admin plan manager etc.).

## Round 14 Part 2 - Super Admin (Nov 2026) - DONE
- /super-admin (replaces Platform Admin; /platform redirects): Overview KPIs (orgs, active paid, expiring 7d, revenue 30d/12m, industry breakdown)
- Organizations: search/filters; Extend (+14d trial / +1 month / +1 year / custom days) with amount, method, reference; reference checked before any change; lifting suspension via Extend is an explicit checkbox and audited
- Industry/mode/plan change keeping expiry, seat-limit override, ERP module toggle; suspend/reactivate
- Expiry: 7-day read-only grace, then lock screen (423) "Subscription Expired - Contact Support to Renew"; billing/subscription endpoints stay open
- Support view: reason prompt, read-only token, banner + exit, access log
- Plan manager: edit name/annual/monthly price/max users/on-sale per industry plan (incl. 3-8 user tier), create custom plans (db.plan_settings, loaded at startup)
- Payments & renewals history (online + manual ledger) with UTF-8 BOM CSV export
- Dates parsed timezone-safely everywhere (parse_dt)
- Tests: test_round19_superadmin.py, test_round19b_naive_dates_retest.py; iteration_28/29 all passed

## Backlog
- P1: Delete/archive custom plans without a restart; split manual vs online revenue
- P2: Teardown for TEST_ orgs in older suites

## Round 15 - Offline side menu (Nov 2026) - READY TO PUBLISH
- New offline build = exact offline-final-v1.0.14 commit (d55a429) + offline/round15/side-menu-patch.txt (Layout.jsx only: 4 collapsible groups, down/up arrows, open/closed remembered in localStorage, current page highlighted + auto-opens its group)
- Workflow checks out OFFLINE_BASE, applies the patch, builds, tags the release on the base commit; manual Run workflow only; pushes stay frozen; concurrency split per event so a push cannot cancel a manual build
- Offline-mode React build of base+patch compiled successfully locally
- Online main code unchanged (Round 14 intact)

## Round 16 - Rename to EASYTALLY BOOKS (Nov 2026) - DONE online, offline ready to publish
- All visible branding (screens, page title, emails, invoices/PDF, Razorpay checkout, offline window/installer/shortcut) renamed to "EASYTALLY BOOKS"; Hannusoft branding kept
- Compatibility kept: EasyBooksSetup.exe file name + download link, appId in.hannusoft.easybooks, registry key Software\Hannusoft\EasyBooks, DB name, machine-ID salt, licence key formats; offline userData pinned to old "Easy Books" folder so existing data stays
- Offline build = d55a429 (v1.0.14) + offline/round15/offline-patch.txt (side menu + rename only); regenerate with offline/round15/rename.py

## Round 17 - Live domain https://hannusoft.com (Nov 2026)
- Offline build: WEBSITE_URL=https://hannusoft.com in offline/build-settings.txt and in offline/round15/offline-patch.txt (v1.0.14 + side menu + rename + URL); "Activate online" posts to https://hannusoft.com/api/shop/activate (verified reachable)
- Emails: emailer.site_url() uses the https Origin/Referer of the current request (live domain in production), falling back to PUBLIC_APP_URL env; WhatsApp/pay/invoice share links already use window.location.origin

## Round 18 Phase 1 - Dashboard invoices + optional project (Nov 2026) - DONE
- Dashboard: Invoices section with Create Invoice (ERP -> /erp/invoices/new, else /voucher/sales), total invoices (FY), pending payments, drafts, quick actions (Record Payment, Record Expense, All Invoices, Pending Payments), recent invoices; Recent Transactions; Invoices tab removed from ERP nav
- Optional project: SearchSelect (searchable), hidden with 0 projects, auto-selected with 1, no-project invoices post as "General (unallocated)"
- Tests: test_round20_dashboard_invoices.py (iteration_30)
## Round 18 Phase 2 - CA bank statement upload (next): bank picker (major Indian banks + Other) with bank-specific layout + generic fallback, free OCR

## Round 18 Phase 2 - CA Client Profile: bank statements (Nov 2026) - DONE
- /ca/clients/:bid Client Profile (CA clients only; viewers read-only): Bank Statement Upload (bank picker: 21 Indian banks + Other; bank layout first, generic fallback), Review & post, Ledgers & rules, Reconciliation (printable)
- Reading: CSV, XLSX/XLS, PDF tables, PDF text, scanned PDF + JPG/PNG via free RapidOCR (backend/bank_parse.py); balance validation, newest-first handling, account/IFSC/UTR/cheque extraction
- Review (backend/bank_stmt.py): rule categories, ERP invoice/bill matching, party-name ledger matching, remembered mappings (generic patterns ignored), confidence (<75% must be confirmed), duplicate + already-in-books detection, edit/split/notes/docs/history, approve one/many, reject, reverse with audit; ledgers auto-created only on approval; posted rows show actual ledgers
- Reconciliation: matched / missing in books / missing in statement / duplicates (books only when same reference), opening + closing differences, manual match with amount check
- Project reports include "General (unallocated)" row; Round 9 tests use fresh businesses
- Tests: test_round21*.py (+ bank_samples_gen.py, bank_cleanup.py, conftest pytest_sessionfinish cleanup); iteration_31, 33

## Round 19 - Offline version link (Nov 2026) - DONE
- Home page hero link "Offline version - visit www.hannusoft.in" and footer link (https://www.hannusoft.in, new tab); online only, offline build frozen

## 2026-11-30 — Round 22 + Round 21 + Round 20 close-out
- Round 22: Billing Only (Wholesale/Services, trial and paid ₹2,500) dashboard fixed (no stuck Loading); simple BillingHome; 7-item sidebar; voucher shortcuts/hotkeys and Record Payment/Expense hidden; route guard sends non-billing URLs to dashboard; Mark paid / Part paid on invoices; all 5 invoice formats.
- Round 21 online: Forgot password (/forgot-password, /reset-password) via Emergent-managed Resend email; hashed single-use tokens, 60 min expiry, 3/hour, same reply for unknown emails; failed sends don't use up a slot; email 429 -> friendly 503.
- Round 21 offline: optional start-up password (Licence page), unlock screen, Forgot = licence key (if activated) + one-time recovery code, no internet; 5 wrong tries -> 1 min wait. In offline/round15/offline-patch-r21.txt (v1.0.14 + side menu + rename + Round 20 bank upload/OCR + password). Workflow now uses r21 patch.
- Round 20: 320px header brand fits; /public/industries hides inactive plans.
- Tests: iteration_35 (round22 16/16, pwreset 4/4, regression ok except known test artifacts).
- Backlog: Sales Register show INV numbers + hide project filter in Billing Only; hide Project column/contractor fields in Billing Only; DocEditor init overwrite race; dashboard when no FY; test_easybooks_api user-cap test artifact; optional server-side block of /api/vouchers for Billing Only.

## 2026-12-01 — Billing Only polish + Round 23 Construction & Contractors (online only)
- Billing Only: Sales Register shows INV numbers, no project filter; invoice list hides Project column; editor hides Retention/Advance/Other deductions; new-invoice form no longer resets on a second load; FY auto-created when missing + no-fy-message; user-limit test uses fresh business.
- Round 23: industry `construction` (complete only, ₹10,000 + GST; 3–8 users ₹13,500). backend/construction.py (/api/con): BOQ, measurement book (Nos×L×B×D), RA bills (prev/this/cumulative, TDS 194C, labour cess, retention; certify posts sales + deduction journal, rollback on failure; cancel latest only), sub-contractor bills with TDS payable, TDS & cess summary, workers, daily attendance, wages payment (Site Labour Wages). Pages /con/billing and /con/labour; Solutions/pricing/signup entries; printable RA bill.
- Windows-safe rename: components/con -> components/construction (CON reserved name).
- Tests: test_round23_construction.py (5), test_round23b_construction_extra.py (10); iteration_36.
- Backlog: atomic RA draft/ra_no + attendance unique index & worker check; future-dated measurement block; BOQ delete 404; super-admin plan vs industry check; leaked test business in test_industry_and_plan; stale round2/3/4/5/8 tests; FY 500 error message; wages default month start; BOQ add button label; invoice editor date inputs.

## 2026-12-02 — Round 24 (online only): Construction double-click safety + Manufacturing + Financial Analysis
- Construction: concurrent RA-bill drafts / attendance can't duplicate (DB-level); future measurements refused.
- Manufacturing industry (Rs 15,000 + GST; 3-8 users Rs 18,500) and Manufacturing add-on (Rs 15,000 + GST) for full-accounting businesses (free in trial; Super Admin after trial). BOM (wastage, labour, overheads, scrap), MRP/planning, production orders, issue/return, production + QC/scrap, job work, WIP valuation, costing, wastage reporting, accounting + final accounts (WIP in closing stock). Fixes from iteration_37: in-use stock items can't be deleted, all items validated before posting, MRP no double count, job-work charges on returned qty only, wastage on dashboard/reports, estimate less scrap, paid add-on card, labels.
- Cash Flow (indirect, AS-3), Fund Flow, Working Capital, 11 Ratios, month/quarter trend, compare with last year, print tab / full pack PDF, CSV. Gross lines: loans taken / repaid, capital introduced / drawings, fixed assets bought / sold. Depreciation detected by group posting (expense debited against Fixed Assets) or ledger flag; interest by ledger flag ("In cash flow, treat this expense as" in ledger form) or expense posted with a Loans ledger (interest added to loan is non-cash). Bank charges stay operating.
- Subscription page shows the real plan name (plan_name from /billing/status). Dates re-sync when FY changes. "×" on last-year ratios. Mfg card negatives in brackets.
- Legacy tests updated (round2/3/5/8); tests/conftest.py removes TEST*/DT Co/demo businesses created during a pytest session. Full serial regression green.

## 2026-12-02 — Round 25 (online only): AI Accounting Assistant in CA Client Profile
- New first tab "AI Accounting Assistant" in CA Clients > Client profile. Upload up to 20 files (PDF, JPG/PNG/WEBP incl. handwritten, XLSX, CSV); Gemini 3 Flash reads them in the background (Emergent universal key) into draft entries; bank statements keep using the free Round 18 bank module.
- Draft entries: sales / purchase-expense (with GST) / payment / receipt / journal / contra; ledgers matched by GSTIN or normalised name, else "new" (created on posting, flagged AI). Checks: missing data, outside FY, unbalanced, GST mismatch, duplicates (books + other drafts), cash 269ST / 40A(3), low confidence, AI questions. Edit & confirm, approve one / many, reject, reverse (cancels voucher). Posted vouchers carry source=ai.
- Instructions box (Claude Sonnet 5.5): updates drafts, renames/regroups ledgers (system-ledger rules respected), proposes year-end journals, can save standing rules used on future documents; explanation + change list stored; full audit trail.
- Ledgers: AI-created / possible duplicates list, edit name/group/GSTIN/opening, merge (moves entries + opening, deactivates source), switch off unused.
- Review dashboard: documents, posted, ready, need clarification, ledgers created, unmatched bank, missing documents (posted bank debits > 25,000 with no doc), warnings; final checklist (docs read, no drafts, bank done, TB agrees, depreciation optional); CA admin approval locks the FY (reopen available); report shortcuts (TB, final accounts, cash/fund flow & ratios, P&L, BS, ledger, day book, debtors/creditors, GSTR-1/3B, BRS).
- Prepaid AI credits per CA firm (home business): 1 credit/page, 3 credits/instruction, packs 500 = Rs 499 + GST and 2,000 = Rs 1,499 + GST, all editable in Super Admin > AI credits; Super Admin adds credits manually after cash/bank payment; online Razorpay top-up switches on when keys exist (503 message until then). Balance + usage per client shown; AI stops with a clear message when credits run out; failed reads/instructions are refunded.

## Backlog
- Razorpay keys (subscriptions + AI top-ups) when the user provides them.
- AI: OCR of multi-hundred-page PDFs in chunks; auto bank-to-invoice matching suggestions inside the AI tab.



## 2026-12-06 — Round 28 Phase 2 (online only): accounting engine + screens
- Subgroups under the 15 primary groups, nested (ledger_groups.py, /groups-centres); Group Summary report; subgroup shown in TB/P&L/BS/ledgers.
- Cost categories & centres; per-line (journal/payment/receipt) and voucher-level (sales/purchase) allocation; Cost Centre report.
- Bill-wise allocation (billwise.py): 'Against bills' dialog on receipts/payments/journals; explicit allocations then FIFO (old data unchanged); Bill-wise Receivables/Payables with ageing; reminders use it.
- Maker-checker approvals (approvals.py, /approvals): rules by type and amount; accountant creates AND edits above the limit go to voucher_drafts; admin approve/reject; withdraw.
- Reversing entries (POST /vouchers/{id}/reverse), cancel of a reversal frees the original.
- Year-end closing (yearend.py, /year-closing): checklist, closing journal to capital (excluded from P&L), next FY auto-created, lock; re-open.
- Global search (Ctrl+K), quick-create menu, saved filters + column picker per user (search_prefs.py, ReportPrefs.jsx), report rows click through to ledger statement -> voucher.
- Small fixes: balance check before TDS prompt; clean report file names; instruction-skipped bank rows show only the reason.
- Tests: test_round28_p2 (7) + extra (9) pass; full serial regression 58 files, 0 failures; testing iteration_46.
- Backlog: reversal by accountant via approval / block reversing a reversal; frontend export file names '&'; closing preview shows capital line; reset nested-subgroup parent after add; search box placeholder wrap; reopen keeps manual lock; unique closing voucher no after re-close.

## Round 28 Phase 3 — Free Smart Accounting (Dec 2026)
- No LLM calls. Smart Accounting Assistant (CA) / Smart Accounting (own books, /ai-books) use doc_reader.py: PDF text layer, local OCR (RapidOCR), Excel/CSV column mapping, page-wise multi-bill split, rule-based extraction; handwritten/unclear bills go to review.
- Rule-based instructions (bank_instr parser): "X = Ledger (group)", "Treat X as Y", "Ignore X"; unknown lines listed as Not understood.
- GST suggestions (ai_gst.py, rules): CGST/SGST vs IGST, Sec 17(5) blocked ITC, RCM, HSN; confirmed by the user.
- Quick Answers (ai_chat.py) replace Ask Your Books; 8 buttons computed from reports with record links.
- Credit UI hidden (wallet, top-up, Super Admin AI tab); history kept; no signup credits.
- Phase 2 controls + 4 small fixes done (Profit_and_Loss file name, capital line, subgroup reset, one-line search hint).
- Tests: test_round28_p3.py 8 passed; legacy AI tests updated for the free engine; full serial regression of 58 suites green; testing agent iteration_47 passed 12 of 13 checks; the remaining credit-text item is now fixed.
- Backlog: Phase 3b bulk bill processing (same engine); drop "AI" wording left in labels; skip the party from OCR noise on low-confidence bills; hide the GST panel on 0-amount entries.

## Round 29 — GSTR-2A / 2B Reconciliation (Dec 2026)
- backend/gst_recon.py: upload portal JSON (2A/2B, b2b + cdnr) or Excel (portal 2-row header layout, B2B/CDNR sheets) / CSV per month or quarter; matching by GSTIN + normalised invoice no, fuzzy number match on amount; statuses matched / mismatch (amount, tax, date, number) / missing in books / not in portal / duplicate; ITC summary (portal, claimed, matched, to hold, held, claimable not booked); supplier-wise summary; manual link, accept, flag supplier, history, delete; audit logged.
- Book missing bill / hold ITC (journal to "ITC on Hold") go to voucher_drafts (approval); no double hold/book across re-uploaded runs.
- Approvals: client-wise section (/api/approvals/clients) for CAs with approve/reject per client; GSTR-2A/2B badges.
- UI: /gst-recon page (Reports & year end menu), CA client profile tab "GSTR-2A/2B", Excel/PDF export. Billing Only hidden.
- Tests: tests/test_round29_gst_recon.py (7 pass); testing agent iteration_48 all flows pass.
- Next: Phase 3b bulk bill processing.

## Round 30 — Stock locations & transfers (Dec 2026)
- backend/stock_locations.py: any number of named locations (factory/godown/shop/office/site/other), auto "Main Location", rename, make main (past entries pinned), delete/deactivate; transfers TRF/0001 (from→to, multi-item, vehicle, note) stored as paired stock_moves (totals/value unchanged), stock check at source on date and later, cancel (blocked if used at destination); stock-by-location summary with value; audit logged; included in backup.
- Sales/purchase vouchers carry optional location_id (select shows with 2+ locations); sales from a named location can't exceed its stock. Manufacturing orders carry a production location (issues/production moves at that location). Item movements show Location.
- UI: Stock page tabs Items / Locations / Transfers with Excel/PDF exports.
- Tests: tests/test_round30_locations.py (4 pass); full regression of 60 suites green; testing agent iteration_49 passed.
- Next: Round 31 offline update.

## Round 32 Phase A — CA client deletion with Super Admin approval (Dec 2026)
- backend/client_deletion.py: CA (admin on a CA-created client) submits request DEL/000N (archive or permanent delete, reason ≥10 chars, ICAI membership no. saved on firm); one pending per client; client stays accessible until approval; withdraw.
- Super Admin tab "Client deletions": filters + counts; approve (archive = hide + remove access, restorable; delete = copy every record to archive_records with 8-year retention, then remove live data; audit logs kept) or reject with reason. Records client ID, GSTIN, CA firm, membership no., reason, dates, status, administrator. CA notified by email + request card.
- Tests: tests/test_round32a_client_deletion.py (4 pass); full regression of 61 suites green; testing agent iteration_50 6/6 flows pass.
- Next: Round 32 Phase B (trial per membership, 5-year free, registration with email OTP, membership dashboard).

## Round 32 Phase B — CA membership: one trial, one subscription, 5-year free (Dec 2026)
- backend/ca_membership.py: ca_memberships (CAM-000001, registered email = primary identity, ICAI no. unique) created when a CA adds the first client; firm + all clients share one 30-day trial and one subscription (sync; paid never shortened; each business keeps its own industry plan). Deleting/re-creating clients never resets the trial. Permanent ca_trial_history; signup with an email that already used a CA trial gets no new trial.
- Startup migration for existing CAs: earliest trial among firm + clients applies to all; paid subscriptions untouched (33 memberships created on preview).
- Super Admin extensions (orgs extend / +14 days trial) apply to the whole membership.
- 5-year free: CA applies with a 6-digit ICAI no.; Super Admin verifies & grants / rejects / revokes; one benefit per ICAI no. (ca_free_claims unique); revoke also expires the 5-year offline key.
- Super Admin tab "CA memberships": filters with counts, search, manage dialog (businesses, trial history, audit), extend trial, manual offline memberships, 5-year offline key (1 PC / multi).
- Tests: tests/test_round32b_membership.py (7 pass); regression 62 suites (3 flaky failures passed on re-run); testing agent iteration_51 7/7.
- Next: registration security (email OTP, CAPTCHA, rate limit, duplicate detection), then migration, Share & Earn.

## Round 32 Phase C — Data migration (Dec 2026)
- backend/migration_parse.py + migration.py: Tally official XML (All Masters + Day Book, UTF-16 safe; raw Tally folder refused with export guide), BUSY/Marg exports and any Excel/CSV/XML/JSON via column mapping (auto-suggest, saved per header for reuse). Free rule-based mapping of groups (Tally reserved + parent chain + keywords), voucher types (skip memorandum/orders/stock journals), missing ledgers.
- Flow: analyse → map/recheck → Import All Data (confirm) → report; backup of all business collections first; opening balance conflicts only replaced with explicit tick; duplicates skipped (in file and already in books); Dr≠Cr vouchers skipped and listed; FYs created as needed; godowns → Stock Locations; stock lines → stock moves; opening difference → "Opening Balance Difference"; trial balance check per ledger; rollback (blocked if newer entries use created ledgers); history.
- UI: /migration ("Import from Tally / others" in side menu, admin), export guides, column mapper, review/result screens; home page banner "SWITCH TO OUR SOFTWARE…" (user: not on the dashboard, side menu only).
- Tests: tests/test_round32c_migration.py (5 pass); regression 63 suites green; testing agent iteration_52 all flows pass.
- Next: registration security (email OTP), then Share & Earn.

## Round 33 — Client deletion approved by firm Admin with password (Dec 2026)
- client_deletion.py: approve/reject/restore moved to /api/ca/deletion-requests/{rid}/(approve|reject|restore); only the CA firm's own Admin (home role admin) of the owning firm, after re-entering login password; wrong password = 400, nothing changes, audited (deletion_password_failed); 5 wrong in 15 min = 429. Super Admin list read-only (/api/super/deletion-requests); super approve/reject/restore removed.
- UI: FirmDecide password dialog; CA Clients deletion list shows Approve/Reject/Restore to firm Admin only; Super Admin tab read-only. Toast shows whether requester email was sent.
- Tests: test_round32a (updated + staff/admin + lockout), test_round32b updated, test_round33_firm_admin_edge; iteration_53 all pass.

## Round 34 Part 1 — Secure CA registration (Dec 2026)
- regsec.py: built-in image CAPTCHA (Pillow, HMAC-hashed, single use, 10 min), email OTP (6 digits, HMAC-hashed, 10 min, 5 tries, 60s cooldown, 5/h per email), per-IP limits (captcha 60/h, send 15/h, verify 30/h; IP from cf-connecting-ip or XFF hop before TRUSTED_PROXY_HOPS=2, spoof-proof), single-use verified-email token required by /auth/signup online.
- Duplicate checks (assert_unique) on email, mobile (10-digit, required online), ICAI (optional 6 digits) across users, ca_memberships, ca_free_claims; also used by Super Admin manual memberships; unique partial indexes on users.mobile/icai_no.
- Strong passwords (8+, upper, lower, digit, symbol) on signup/reset/change/admin-created users; bcrypt; pw_version in JWT revokes old sessions on any password change; change-password returns new token. Login no longer returns password_hash.
- Registration audit: users.registration + registration_audit {ip, user_agent, device, at}.
- UI: Signup step 3 Verify email (CAPTCHA + OTP), password rule chips, ICAI field; Settings/reset texts updated.
- Tests: test_round34_regsec.py (+ tester's _extra) 14 pass; conftest auto-verifies signups for older suites; full regression 65 files green; iteration_54.
- Next: Part 2 Share & Earn.

## Round 34 quick fixes + Part 2 Share & Earn (Dec 2026)
- Quick fixes: one-time backfill of existing admins' mobiles from their business phone (counted as taken); ICAI format checked before sending OTP; live password chips on Settings + reset; atomic OTP attempt counter (strict 5).
- referrals.py: per-admin code (ET+6), link /signup?ref=, attribution at signup (referral_code) and offline purchase (Buy page field; first purchase only, no renewals/existing users), self/duplicate blocked, unique per email. Reward 100 credits only via on_paid (Razorpay verify, Super Admin Extend with amount>0) and offline paid/manual sale; idempotent; reversal by Super Admin (refund/dispute).
- Eligibility: home admin with active paid or 5-year free status; trial users see a message.
- Wallet: credit_txns history; redemption claims (RDM/xxxxx) lock credits, 48h deadline, computed overdue; bank details Fernet-encrypted, masked for users/list, full only in audited Super Admin claim view; manual bank verification; flow submitted→verification pending→under review→approved→payment processing→paid (UTR + date, UTR unique) / rejected (credits restored) / payment failed (retry or restore). Min redeem credits set by Super Admin. Emails to claimant on decisions.
- UI: /share-earn (code, link, QR, WhatsApp/email/LinkedIn/Facebook/X, stats, bank, redeem, tracking, history); offline build shows code-entry + QR + Open online wallet (no sync); Super Admin tab "Share & Earn payouts" (20 columns, filters, overdue alert, claim dialog, referrals with reverse); landing 3 sections (Start Free Trial / Switch to Our Software / Share & Earn); signup ?ref chip; login ?next.
- Tests: test_round34b_share_earn.py + tester extra/gaps (25 pass); iteration_55.

## Round 31 update — offline-final-v1.0.30 from today's code (Dec 2026)
- Workflow builds from github.sha (no more v1.0.14 base + patch); version from offline/VERSION.txt (1.0.30); all backend modules auto hidden-imported; pymupdf/reportlab added; release notes updated; manual Run workflow builds (push stays frozen).
- Merged offline-only pieces into main: start-up password endpoints (shop.py), OfflineLock.jsx unlock screen + Licence card, AppContext openOffline/locked, client profile offline.
- Switched on offline: industry workspaces/nav, global search, quick create, Settings Industry tab, CA deletion requests (approved with start-up password; backend client_deletion offline check), Licence in billing-only nav. Share & Earn offline = typed code + QR + open online wallet. Online-only unchanged.
- Verified: upgrade v1.0.29 DB -> today's code with internet blocked (offline/round15/run_offline.sh + offline_upgrade_check.py): data, CA client, trial days, machine id, start-up password preserved; 5-year CA offline key activates offline (active till +5y); iteration_56 offline UI + online smoke pass.

## Round 35 — old direct registration restored (Dec 2026)
- Sign-up page: CAPTCHA + email code step removed; Start Free Trial creates the account directly. EmailVerify.jsx deleted.
- Kept (invisible): duplicate email/mobile/ICAI checks, permanent trial history, registration audit (ip/device; email_verified=false), background rate limit 10 sign-ups/IP/hour (regsec.signup_limit), bcrypt, strong password rule, referral code.
- Backend OTP/CAPTCHA endpoints left in place but unused by the UI. Forgot password, existing accounts and offline unaffected.

## Round 36 — new Easytally® Books logo (Dec 2026)
- Source JPEG downloaded; black corners made transparent (flood-fill + alpha ramp). Files: frontend/public/easytally-logo.png (256), easytally-logo-1024.png, favicon.ico (16-64), logo192/512.png, apple-touch-icon.png; backend/assets/easytally-logo.png (white bg, PDFs); offline/desktop/icon.ico (16-256) also used as window icon.
- EasyTallyLogo component (Hannusoft.jsx) replaces the old green book tile in website header + footer, login, signup (incl. mobile), forgot password, offline unlock, app sidebar, Download page. Hannusoft mark unchanged.
- Client report PDFs footer shows the logo; licence/GST-invoice purchase email shows the logo (from the site's own URL). Customers' own invoices keep their business branding.
- Offline build: workflow + build_server.bat bundle backend/assets; next offline release (v1.0.30) carries the new icon.

## Round 37 Phase 1 — gap check + module switchboard (Dec 2026)
- gap-report.md: Round 37 section classifying every List A–D item Built / Partial / Missing / Needs partner / Needs paid AI (not built); Android app listed as separate.
- backend/modules.py: catalogue of 23 optional modules (15 general + industry modules shown only for their industry), GET/PUT /api/modules (admin only, audited, per business, data never deleted). Existing modules default ON so nothing changes for current users; future modules will default OFF unless the industry needs them.
- Frontend: Settings → Modules tab (switches grouped), sidebar hides switched-off modules, opening a hidden screen shows "This module is switched off" with link back. Works online and offline.
- Tests: tests/test_round37_modules.py (2 pass); screen check on preview.
- Next: Phase 2 CA tools (tax/company audit schedules, 26AS/AIS import recon, UDIN register, GSTR-9/9C), then Hotel & Restaurant and Event Management industries.

## Round 37 Phase 2 — CA tools (Dec 2026)
- backend/ca_tools.py (/api/ca-tools): Form 3CD (10 key clauses auto-filled: 44AB, 40A(3) cash >10k, 269SS/T cash loans >20k, 43B open dues, TDS deducted/paid, turnover/GP/NP, GST expenditure split) and CARO 2020 (21 clauses with book hints) with per-clause status/remark per business+FY and Excel; 26AS/AIS import (TRACES ^ text, CSV, XLSX) reconciled per deductor by TAN first, else normalised name (Pvt/Private/P./Ltd/Limited, punctuation, case) only when the ledger has no TAN; UDIN register (firm level, 18-char check, duplicates blocked, revoke with reason, search, Excel); GSTR-9 tables 4/5/6/9/17 from monthly GSTR-1/3B + 9C turnover/ITC reconciliation with saved adjustment lines and Excel.
- Modules: ca_audit, ais_recon, udin, gstr9 start OFF, switched at CA firm level; side-menu group "CA tools"; off -> hidden + gate screen.
- Tests: test_round37_ca_tools.py (5) + modules (2) pass; tester probe file 7/9 (open: server-side module gate, corrupt xlsx -> 500); full regression 71 files green except a demo rate-limit test that passes standalone; iteration_57.

## Round 37 Phase 3 Part 1 — Rule 37 & MSME alerts (Dec 2026)
- New switchable module `payables_alerts` (starts OFF, server-gated 403): /alerts/payables page under Reports & year end.
- Rule 37: supplier bills with GST aged >=150 days; 180-day reversal flag, ITC at risk pro-rata on part payments.
- MSME (s.43B(h)): Micro/Small suppliers, agreed days (max 45), overdue/due-soon, interest at 3x bank rate (editable, saved per business).
- Ledger dialog: MSME category, Udyam no, agreed days for creditors.
- Fixes: 40A(3) per payee per day; damaged/.xls 26AS file gives clear message; eway/gst-recon/ca-tools/alerts blocked server-side when off; invalid as_of -> 400; bank-rate save upserts.
- Tests: test_round37_p3_alerts.py, test_round37_p3_edge.py; report iteration_58 (100%).
- Next: Phase 3 Event Management, then Hotel & Restaurant. Phase 4 queued.

## Round 37 Phase 3 Part 1 follow-up + Part 2 Event Management (Dec 2026)
- MSME: blank terms = 15 days (s.15) unless "agreed in writing" (up to 45; 0 honoured); Udyam format UDYAM-XX-00-0000000 validated; plain >45-day message. Rule 37 lists only bills where ITC was claimed (GST ledgers debited, not RCM).
- Event Management industry (events, ₹5,000/yr, editable in Super Admin): events with client/date/venue/guests/budget by category; vendor bookings -> purchase bills (+ optional payment); client invoices and advances; budget vs booked vs billed; profit and margin per event. Vouchers tagged via an erp_projects record (kind=event). Module "events" server-gated; other industries get 403.
- Tests: test_round37_events.py, test_round37_events_edge.py (18/18 with alerts suites); iteration_59.
- Next: Round 38 logo replacement, then Hotel & Restaurant. Phase 4 queued.

## Event fixes + Round 38 logo + Round 39 prices (Dec 2026)
- Events: invoice form clears after save; cancelled events refuse/hide vendor billing; quick "Add client" (LedgerDialog) on event form; alerts header "Due date".
- Round 38: new EasyTally Books logo from user's JPEG, background made transparent. easytally-mark.png (symbol on white tile: sidebar, nav, footer, login/signup/forgot, offline unlock), easytally-logo.png (symbol, transparent), easytally-logo-full.png (wordmark: download page, mobile login/signup, purchase email), favicon.ico/logo192/512/apple-touch (symbol), backend/assets logo for PDFs, offline/desktop/icon.ico.
- Round 39: BASE_PRICE retail/services 6,000; college/hospital/events 15,000; wholesale complete/construction/manufacturing/mfg add-on 10,000; Billing Only 2,500; 3-8 user plans kept (MULTI_PRICE; events multi 18,500). One-time migration of saved Super Admin base-plan overrides. Pricing page reads live prices from /api/public/plans. Tests: test_round39_prices.py; iteration_60.
- Next: Hotel & Restaurant (₹15,000). Phase 4 queued.

## Hotel & Restaurant + 3-8 user prices x1.5 + small fixes (Dec 2026)
- 3-8 user plans = 1-2 user price x 1.5 (MULTI_PRICE): Retail/Services 9,000; Wholesale/Construction/Manufacturing 15,000; College/Hospital/Hotel/Events 22,500; Billing Only 3,750. Manufacturing add-on has no multi tier (stays 10,000). One-time migration round39_multi.
- Small fixes: cancelled event's Cost excludes open bookings; Super Admin shows "Add-on" for mfg_addon; HannusoftMark uses unique gradient id (useId) so it renders on mobile login.
- Hotel & Restaurant industry (hotel, 15,000; module "hotel", backend/hotel.py, /api/hotel): menu (GST 5% default), tables with running bills + takeaway, KOT (new→preparing→ready→served, cancel only new), kitchen screen (10s refresh), table bill with discount: paid now (sales + receipt, Restaurant Walk-in Guests), credit to a debtor, or charge to room; rooms (GST 5% ≤₹7,500/night, 18% above), check-in (GRC no.), extras, advances, checkout = one GST room invoice + receipt, due tracked. Pages /hotel/tables, /hotel/kitchen, /hotel/rooms. Tests: test_round37_hotel.py; seed tests/ui_setup_r37ht.py.
- Room checkout: room nights + extras -> Room Revenue (SAC 996311); restaurant charged to room -> separate invoice to Restaurant Sales (SAC 996331). Table bill claims the order atomically before posting. iteration_61.
- Round 37 Phase 3 complete. Next: Phase 4 (practice management + HR).

## Round 37 Phase 4 part 1 — Practice management (Dec 2026)
- Module "practice" (CA tools, firm-level, default OFF; server-gated). backend/practice.py /api/practice: meta (firm clients from memberships, firm staff), tasks (allot, due, fee, status; staff may only move own task status; overdue), timesheets (own time; admin for others; ≤24h/day; no future), unbilled done tasks -> fee bill = sales voucher in firm books (Professional Fees, SAC 998221, per-client debtor ledger), fees due + WhatsApp reminder link with log, DSC register (expired / expiring ≤30 days / ok), summary cards.
- Frontend /practice (pages/catools/Practice.jsx, components/practice/*). Cancelled event Budget tab now excludes open bookings.
- Tests: test_round37_practice.py; seed tests/ui_setup_r37pm.py.
- Practice follow-ups: billed task client/fee locked; Admin-only delete of tasks (not billed), time entries, DSCs with audit log; DSC edit on screen with Valid from; bill/Remind buttons lock while busy; plain >24h message; viewers log time only on their own tasks.

## Round 37 Phase 4 part 2 — HR & Payroll (Dec 2026)
- Module "hr" (any business, default OFF). backend/hr.py /api/hr. Employees = existing payroll staff collection (db.staff) + emp code, PAN, UAN, ESIC no, PF/ESI flags. Attendance stored in the site-attendance collection (con_attendance, project_id "__hr__"): P/A/H/L/WO. Leave CL 12/SL 12/EL 15 per FY + LOP; apply/approve/reject; approved leave marks attendance; overlap and balance checks.
- Salary run (db.payroll_runs kind=hr, one per month incl. college runs): paid days = days − absent − LOP − ½ half days; PF 12% on basic up to ₹15,000 (EPS 8.33%, EPF 3.67%); ESI 0.75%/3.25% when monthly gross ≤ ₹21,000; posts Staff Salary + Employer PF & ESI vs bank, PF Payable, ESI Payable, deductions payable. Attendance/leave locked once posted. EPFO ECR 2.0 text file, ESIC upload xlsx, PF challan amounts (A/c 1/2/10/21). Printable salary slips.
- Employee self-service: role "employee" login (Admin creates; no plan seat) sees only own slips, leave balance and leave requests; server blocks every other API (auth.ESS_PATHS). Frontend Layout renders EmployeeHome for employees.
- Tests: test_round37_hr.py; seed tests/ui_setup_r37hr.py.
- HR/Practice fixes (iteration_63 all pass): inactive employee's login switched off (and name synced); negative net pay blocks salary run; login status refreshes after Give login; employee logins get only company name/logo from /api/settings; leave across 31 March split into two requests and balances counted per FY overlap; deleted task name kept on time entries; time on billed tasks cannot be deleted (button hidden); useList ignores stale responses.
- Next: Help Chatbot (Round 40).
- Small fixes: inactive employee login says "Your login is switched off"; reactivating an employee does not re-enable the old login (Admin gives login again); LOP taken includes absent days (half day 0.5); DSC table shows Valid from; challan "15th"; 31-March leave split saved all-or-nothing.

## Round 40 — Help chatbot (Dec 2026)
- backend/help.py /api/help: 26 built-in help articles (steps + app link) with keyword search = free answers; fallback to Claude Haiku 5.5 (claude-haiku-5-5, EMERGENT_LLM_KEY via emergentintegrations stream_message) answering only about EASYTALLY BOOKS in Hindi/English; never in offline mode (OFFLINE_MODE=1 -> free bot only); AI limited 20/hour per user or IP; "Not what I need - ask AI"; Talk to support -> support_tickets (HLP-00001) with transcript; Super Admin tab "Help chat": AI on/off switch (platform_settings help), 30-day usage counts, tickets with chat and close/reopen.
- Frontend: components/HelpChat.jsx floating widget on website and inside the app (rendered in App.js); superadmin/HelpAdmin.jsx. Tests: test_round40_help.py.
- Help fixes (iteration_64): better free-bot matching (make/print/banaye, employee self-service article, e-way needs "eway"), atomic HLP ticket counter (counters.help_ticket), transcript keeps steps and the latest 30 messages.
- Help follow-ups: reopen clears closed_by; switched-off / old-session users cannot raise tickets; ticket limit 5/h per logged-in user (per connection only for visitors); Super Admin reply on a ticket (saved in replies[], emailed via platform email when the ticket has an email; Reply & close).

## Round 41 part 1 — Counter hardware (Dec 2026)
- Module "hardware" (Billing group, default OFF, nav Hardware setup). lib/hardware.js: per-computer settings (localStorage), keyboard-wedge scanner hook (>=4 chars <40ms + Enter) used on POS to add items instantly, ESC/POS drawer kick (1B 70 00 19 FA) over Web Serial (Chrome/Edge desktop; offline Electron app enabled via select-serial-port + serial permission handlers in offline/desktop/main.js), or "printer driver" mode. Thermal receipt 58/80 mm with @page size; auto-print switch; drawer opens after cash bills. pages/Hardware.jsx shows what works where, test print, connect/open drawer, scan test. Seed tests/ui_setup_r41.py.
- Next: weighing scale, then restaurant KOT printers.
- Round 41 parts 2-4: weighing scale (Web Serial line parser kg/g, live reading, POS "Weigh" sets fractional qty); restaurant printing per counter (hardware setting kot: off / send = print KOT on the waiter's counter / kitchen = Kitchen Orders screen auto-prints new KOTs; category filter for bar/kitchen printers; table bill thermal print + drawer after cash); hotel menu "Code / barcode" so scans add dishes on Tables & Billing; pharmacy sells through POS so it uses the same scanner/printer/drawer. Minor: scans no longer type into other boxes (fast keys blocked, leaked first char removed), scanner on/off switch, clear "no device found" hint, ticket view shows "closed by" and hides "No chat" when replies exist; two cancelled test bills removed.

## Round 42 (Dec 2026) — user-reported fixes
- Sales invoice number is editable, unique per financial year, and changes are written to the audit log. A blank number takes the next auto number and skips any number already used. The custom number is used on print, GSTR-1 and the shared link and message.
- A supplier bill number cannot be repeated for the same supplier in a financial year.
- Add client from sales/purchase entry (LedgerDialog), ERP invoice/quotation and hotel credit bill (QuickClient).
- Project select and report filter are hidden when there are no projects.
- Hotel dish barcode code is unique. The Masala dosa 400 was a duplicate dish name.
- Open: Sales Register still shows the voucher no.; Recurring has no Add client; QuickClient has no GSTIN autofill or state; ERP register / Final Accounts project column; invoice no. not shown in lists, dialog or toast; scanner fast-key edge case; ERP purchase flows require a project.

## Round 42 follow-ups, 43 and 44 (Dec 2026)
- R42 items: Sales Register invoice no. (also shown in Complete Set mode), ERP purchase/expense forms work without a project, Recurring Add client, QuickClient GSTIN autofill + state/address, project column/select hidden without projects, invoice no. in list/dialog/toast/history (old → new), scanner keeps fast typing and ignores Ctrl/Alt/Cmd shortcuts, hardware on by default for retail/hospital/hotel.
- R43: home-page promo reel (PromoVideo.jsx, poster /promo-poster.jpg, lazy, muted on scroll).
- R44: CA Clients, CA tools, Practice and five-year CA membership only for Service Agencies firms (modules.effective, ca.require_service_firm). Existing clients are kept with a note. "CA access" (invite your own CA) is now a Settings tab in every industry.
- Races fixed: practice fee bill atomic claim; college fee per-student lock.
- Preview MongoDB has a 1024 open-files limit and crashes under parallel pytest. Run the suite one file at a time (test_reports/run_seq.sh).
- Open: voucher search by invoice no.; ERP purchase/expense register Project column; hotel credit quick-client width; audit written before update; lock expiry; bad-checksum GSTIN on ledger save.

## Round 37 Phase 5 Part 1 (Dec 2026) - ITR JSON & tax audit data
- Round 42 leftovers: voucher search by invoice no., ERP purchase/expense Project column hidden when there are no projects, hotel quick-client full width, invoice-no history written after the save, GSTIN check digit enforced on ledgers and ERP parties, promo poster overlay.
- itr.py + itr_schema.py, using the official CBDT AY 2026-27 schemas in backend/assets/itr_schemas (ITR-3 V1.1, ITR-4 V1.1, ITR-5 V1.1, ITR-6 V1.0, ITR-7 V0.1 draft). These are identical to the copies in memory/product/samples/itr.
- The form is picked by legal status: individual/HUF -> ITR-3, or ITR-4 with 44AD/44ADA; firm -> ITR-5, or ITR-4 when presumptive; LLP/AOP/BOI -> ITR-5; company -> ITR-6; trust/society/college/political party -> ITR-7 (139(4A)-(4D)). It can be overridden where the law allows.
- The tax computation covers the new regime slabs, 87A rebate with marginal relief, 115BAA, 30% firm rate, surcharge and cess. TDS and advance tax come from ledgers.
- Each file is checked against its schema with plain-word errors before download. The schema version is shown, and ITR-7 is labelled as a draft. Form 3CD data is reused from ca_tools._auto.
- Module "itr", group "Income tax & ROC", off by default. Page /itr.
- Open: 44AE is not implemented; PAN 4th-letter check; cash 5% question for the 44AB limits; test sign-up cleanup.

## Phase 5 follow-ups and Part 2 (Dec 2026)
- ITR: 44AE goods vehicles (profile vehicles, ScheduleBP.GoodsDtlsUs44AE), PAN 4th-letter check by status, clearer 44AB audit reason with a "cash 5% or less" box (higher limits 10 crore / 75 lakh; 44AD/44ADA ITR-4 limits 3 crore / 75 lakh), upload checklist, company due date 31 Oct.
- advance_tax.py, module "advance_tax", page /advance-tax: projected or user income, tax after TDS, 4 instalments (1 when presumptive), 234C with the 12%/36% safe harbour, 234B to the filing date, payments read from "Advance Tax" ledger debits, email reminders 7 days and 1 day before (atomic claim, retried if no email went out).
- conftest falls back to backend/.env so cleanup always runs.
- Open: expected TDS 0 cannot override the books figure; 234C shown as a projection for future instalments; vehicle column labels; shadcn date picker; 44AD 6%/8% rate uses the 5% cash box as a proxy.

## Phase 5 Part 3 - ROC (Dec 2026)
- Fixes: an expected TDS of 0 overrides the books; future instalment interest is labelled as projected; 44AE with no vehicles resets the selector; vehicle column labels; advance tax follows the header FY; 44AD 6%/8% uses actual cash vs digital receipts (books or entered); "Pay now" e-Pay Tax link in reminders; official offline utility link on /itr and in its checklist.
- roc.py, module "roc", page /roc. AOC-4 and MGT-7 (MGT-7A for small companies) data from the books plus a company profile (CIN/LLPIN, directors with DIN, capital, members, meetings, AGM, auditor), exported as Excel and JSON for the MCA V3 web forms. Due date tracker: DPT-3, MSME-1 H1/H2, AGM, DIR-3 KYC, ADT-1/AOC-4/MGT-7 from the AGM date, and LLP Form 11/8. It stores SRN and filing date, works out a late fee of Rs 100/day, and emails reminders 15, 7 and 1 days before.
- Open: roc_reminders unique index; late-fee line in reminder emails is not form-specific; ROC date fields use plain text or the browser picker; a cash receipt from a loan counts as a cash sale for 44AD.

## Phase 5 Part 4 - Banking (Dec 2026)
- ROC/ITR fixes: one-time reminder claims (unique index plus insert_one) for ROC and advance tax; late-fee line only for AOC-4/MGT-7/7A/LLP 8/11; app DateInput (clearable) for ROC dates; 44AD book cash counts only cash from sales/customers; all ROC profile errors reported together.
- banking.py, module "banking" (group Banking), page /banking:
  - Loans and EMI: reducing-balance schedule; auto loan and interest ledgers; post EMIs in order (claim-first, payment voucher splitting principal and interest); delete blocked once EMIs are posted.
  - Bulk NEFT/RTGS: supplier bank details with IFSC check; Generic/HDFC/ICICI/SBI CSV; RTGS from Rs 2 lakh; batches posted as payment vouchers, retry-safe per line.
  - UPI QR: standard upi:// link with tr/tn = invoice no. Bank statement upload matches an open sales invoice quoted in the narration (whole-token match, running balance within an upload) and posts the receipt against the bill.
- Account Aggregator is in the gap report only.
- Regression: every file run one at a time is clean, except environment items (real email send, localhost XFF test, ERP flaky 503).
- Open: soft warning when paying more than the payable; a batch stuck in "posting" after a crash; payable column alignment; blank loan rate is treated as 0%.

## Round 45 (Dec 2026)
- Removed every www.hannusoft.in offline link (home hero and footer). Replaced them with "Download offline software (Windows)" (OfflineDownloadLink.jsx), which downloads EasyBooksSetup.exe directly from the same /api/shop/download URL the /download page uses (GitHub releases/latest). It falls back to /download if no URL is set. The /download page is unchanged.

## Android "only Emergent logo" fix (Dec 2026)
- Root cause: the site had no web app manifest, so Chrome "Add to Home screen" made a plain shortcut to whatever page was open. It was very likely made from the *.preview.emergentagent.com link, which shows the Emergent wake-up splash when the preview sleeps.
- Added public/manifest.webmanifest (relative start_url /login?source=app, scope /, standalone, EASYTALLY BOOKS name, new-logo icons including maskable, theme #064e3b, background white).
- Added public/sw.js: network-only for pages and API (a new deploy is always picked up), caches only content-hashed /static files and the offline page. Old caches are removed on activate, skipWaiting/clients.claim, updateViaCache none.
- Added public/offline.html (no-internet screen, auto-retry when back online) and an in-app no-internet banner (NetStatus).
- Added a notice inside an app installed from a preview link telling users to reinstall from hannusoft.com.
- index.html description no longer says emergent.sh.

## Round 46 (Dec 2026)
- Install app button (Android prompt / iPhone steps), company payment details + UPI QR on Pricing/Subscription/Buy, manual UPI/NEFT with UTR -> Super Admin verify (UPI / NEFT payments tab).
- Launch offer: first 2000 paid users (distinct businesses + offline buyers), Rs 4000/6000 (3-8 users 6000/9000), Billing Only 2500; applied in Pricing, Subscription cards, Razorpay order and manual quote.
- Offline lifetime: Rs 8000 single, Rs 10000 unlimited LAN PCs, expires 9999-12-31, 1 yr updates; Rs 2000 update plan.
- Backlog: payment-screenshot upload, licence-key check at submit, show "Lifetime" in admin table, Subscription select overflow at 390px, header overflow on mobile.
- Round 46 follow-up (Dec 2026): optional payment screenshot upload (object storage, client compression, Super Admin "View screenshot"); licence key checked at submit for renewals/updates (tier-aware incl. legacy keys); admin licences table shows "Lifetime" + updates till; phone layout fixed (Subscription plan select, top bar); public manual-payment create (10/hr/IP) and proof upload (20/hr/IP) rate-limited.
- Backlog: remove old proof files on re-upload/reject; stream size check on upload; FY star slightly cramped on phones.
- Round 47 (Dec 2026): "Download for Android" / "Download for iPhone" buttons in home hero + shared public footer (DownloadAppButtons.jsx): Android install prompt or steps, iPhone Safari steps, desktop QR popup; hidden once installed; replaces Round 46 Install app button.
- Backlog: steps text says hannusoft.com (QR uses current site); iPad (Mac UA) gets QR instead of Safari steps.

## Round 50 Voice Accounting (Dec 2026)
- /voice page (module "voice", online only): mic -> whisper-1 STT -> editable transcript -> Claude claude-sonnet-5-5 JSON proposal -> server preview (double-entry lines, GST via compute_items, new ledgers flagged, issues) -> edit/Re-check -> Approve posts via routes_vouchers.create (approvals/locks apply) or Send for approval (data_entry). Questions/reports from real report functions, tts-1 spoken replies.
- AI credits: separate wallet (ai_wallets/ai_credit_log via ai_acct.wallet_key), 1 credit/command, packs ai500 Rs 499 / ai2000 Rs 1499 + GST via manual UPI/NEFT (kind ai_credits), Super Admin "Voice AI credits" tab (settings + grant), 10 free credits once per owner email / CA firm+client GSTIN.
- Audit: voice_sessions (transcript, ai, proposal, edited, approved_by, voucher_id, credits) + audit log.
- Backlog: gate+own-user check on /voice/speak and cancel; voice_used stat uses note regex; partial new-ledger rollback; app calendar for voice date; credit column hidden on phones; STT file-type whitelist; wrong account group not blocking in preview.
- Still pending from Round 49: note wording, pincode duplicate errors, distance 0, ERP debit notes as real debit notes.

## Offline 1.0.30 startup crash fix (Dec 2026)
- Root cause: VERSION.txt stayed 1.0.30, so later code was rebuilt as "1.0.30" (tag offline-final-v1.0.30-<time>). itr_schema.py and ewb_schema.py import jsonschema, which was missing from requirements-offline.txt, so the server crashed on import. ewb_schema.json was also outside the bundled assets.
- Fix: jsonschema in requirements-offline plus PyInstaller collect-all; ewb_schema.json moved to backend/assets; server.py loads feature modules one by one (LOAD_ERRORS, /api/health disabled_features); online-only voice/playstore/payments_manual routers skipped offline; migrate_legacy wrapped in try; offline_server.py writes logs/server-startup.log and server-app.log; main.js writes logs/server.log and database.log, stops a leftover server, reuses a running DB, catches early exit, shows log paths with an "Open log folder" button; workflow self-test step; VERSION 1.0.31.
- Verified: clean venv from requirements-offline with internet blocked; v1.0.29 data opened by v1.0.30 then by the new code. Customer steps: offline/CUSTOMER-RECOVERY.md.

## Round 49 follow-ups, Round 48 readiness, Round 52 (Dec 2026)
- Notes print with Issuer Details, note wording and a Note block, no sales terms. E-way: one pincode message, distance 0-4000.
- ERP debit notes: voucher_type sales (posting/GST unchanged) + doc_kind debit_note + invoice_no EDN; startup migrate_debit_notes (idempotent); GSTR-1 lists them in CDN as Debit Note (net = out + dn - cn), not as invoices.
- Play Store: guide + play-store-steps.md with bold Package ID com.hannusoft.easytallybooks and a Wrong signing key step; readiness check passed.
- Round 52: Smart Accounting > Bank statement tab (OwnBank.jsx) reuses the CA bank engine for own books; client_ctx allows the signed-in business; own-books upload no longer sets the bank opening balance.
- Backlog: Debit Note label in voucher lists/dialog; own-books copy says "client"; bank ledger still auto-created at upload (opening not set); AiBooks toBank ignores recon.

## Payment details update (Jan 2027)
- UPI ID replaced everywhere with yespay.bizsbiz328266@yesbankltd (default + saved Super Admin setting migrated at startup, idempotent).
- Official YES BANK QR saved at frontend/public/pay/yesbank-upi-qr.jpg; shown on Pricing, Subscription, Buy, Voice AI credits (shared PaymentDetails) and in payment received/not-verified emails. Amount-filled generated QR kept (uses new ID) when an amount is known.
- Fixed Voice Accounting 500 when a report answer contained Decimal values.
