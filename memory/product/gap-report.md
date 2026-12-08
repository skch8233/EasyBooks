# Round 28 — Phase 1 Gap Report (audit only, no code changed)
Audited: 2026-12-06 · Online app (React + FastAPI + MongoDB). Offline build is frozen (decision: "Keep offline standalone, no sync").
Legend: **Built** = working end-to-end and tested in an earlier round · **Partly** = exists but limited or missing key parts · **Missing** = not in the app.
Paths: `B:` = /app/backend, `F:` = /app/frontend/src.

## Technology and architecture (what is already there)
- Backend: FastAPI with ~40 router modules registered in `B:server.py`; MongoDB (motor); JWT auth with roles admin/accountant/viewer (`B:auth.py`); multi-business with memberships and CA client switching (`B:auth.py`, `B:ca.py`).
- Accounting engine: `B:accounting.py` (fixed ledger groups, voucher types, validation, Decimal rounding), `B:routes_vouchers.py`, `B:routes_ledgers.py`, `B:routes_reports.py`, `B:final_accounts.py`, `B:analysis.py`.
- Industry packs: `B:industry.py` (retail POS, college, hospital, payroll, recurring bills), `B:construction.py`, `B:mfg.py`, ERP (`B:erp_core.py`, `B:erp_sales.py`, `B:erp_purchase.py`, `B:erp_reports.py`).
- AI: `B:ai_acct.py` (Gemini/LLM document reading via the Emergent key, credit wallet), bank statements `B:bank_stmt.py` + `B:bank_parse.py` + `B:bank_instr.py`.
- Messaging: `B:msg_accounts.py` (own SMTP / Twilio / Meta, encrypted), platform Resend for system email (`B:emailer.py`).
- Tests: 77+ pytest files in `B:tests/` (run serially with `tests/run_regression.sh`).

## 1. Advanced accounting
| Item | Status | Where / notes |
|---|---|---|
| Double-entry | Built | `B:accounting.py validate_entries` (Dr = Cr enforced, Decimal half-up) |
| Automatic ledger creation | Built | Auto-created from ERP parties (`B:erp_core.py`), AI posting (`B:ai_acct.py`), bank statement approval (`B:bank_stmt.py`), system ledgers (TDS Payable, depreciation) |
| Ledger groups and subgroups | Partly | 15 fixed groups in `B:accounting.py GROUPS`; no user-defined groups or subgroups |
| Payment, receipt, contra, journal | Built | `B:routes_vouchers.py`, `F:pages/VoucherEntry.jsx` |
| Sales and purchase | Built | Item-wise with GST, `F:components/voucher/*`, `B:accounting.py build_item_entries` |
| Credit / debit notes | Built | Voucher types `credit_note` / `debit_note`; ERP notes on invoices (`B:erp_sales.py /invoices/{id}/notes`) |
| Recurring vouchers | Partly | Recurring bills only for Services businesses (`B:industry.py /recurring`, `F:pages/industry/Recurring.jsx`); no recurring payment/journal for all businesses |
| Cost centres and cost categories | Missing | Projects act as a single optional tag (`project_id` on vouchers); no cost centre / category masters or allocation |
| Bill-wise outstanding | Partly | FIFO bill-wise ageing for customers (`B:reminders.py outstanding_bills`), ERP invoice/bill payment tracking; no Tally-style "Against Ref / New Ref" allocation on receipts and payments, nothing bill-wise for suppliers outside ERP |
| Multi-currency | Missing | INR only |
| Bank reconciliation | Built | CA bank statement upload, matching, reconcile (`B:bank_stmt.py`, `F:components/ca/BankReconcile.jsx`); for CA client profiles only, not in a business's own books |
| Voucher numbering | Built | Auto per type and financial year (`B:routes_vouchers.py next-number`), ERP numbering and manual numbers (`B:erp_core.py`, `PUT /{eid}/number`) |
| Voucher approval | Partly | Approval exists for POs, PRs, AI entries, TDS skips and bank entries; general accounting vouchers have no maker-checker approval |
| Voucher editing, cancellation, reversal | Partly | Edit and cancel with reason (`B:routes_vouchers.py`); reversal exists for AI and bank entries; no one-click reversing journal for ordinary vouchers |
| Complete audit trail | Built | `B:db.py audit` writes before/after to `audit_logs`; `F:pages/AuditLog.jsx` |
| Automatic year-end closing | Partly | Financial years with working year, lock and company default (`B:routes_admin.py`); balances carry forward because reports are cumulative; no closing entry moving P&L into capital, and no year-end checklist |
| Trial balance, day book, cash book, bank book | Built | `B:routes_reports.py`, `F:lib/reports.js` (day-book, cash-book, bank-book, trial-balance) |

## 2. AI automatic accounting
| Item | Status | Where / notes |
|---|---|---|
| Upload bank statements (PDF / Excel / CSV) | Built | `B:bank_parse.py` (PDF text + OCR, XLSX, CSV, 7+ bank layouts), instruction box `B:bank_instr.py` |
| Purchase and sales bills, scanned invoices, photos | Built | `B:ai_acct.py` (PDF, JPG, PNG, WEBP), `F:components/ai/AiUpload.jsx` |
| Handwritten notes, expense receipts | Built | Same AI reader; the prompt covers handwritten notes and receipts (`B:ai_acct.py READ_SYS`) |
| Excel data | Built | XLSX/CSV accepted by the AI reader (`B:ai_acct.py`) |
| Extract, identify parties and ledgers, suggest groups, Dr/Cr, voucher type | Built | `B:ai_acct.py` entries with lines, groups and voucher types; ledger mapping `F:components/ai/AiLedgers.jsx` |
| GST treatment | Partly | GST amounts are read and posted; no explicit GST classification (RCM, ITC eligible or blocked, place of supply) on AI entries |
| Duplicate detection | Built | Against the books and other AI entries (`B:ai_acct.py`), bank duplicate hash (`B:bank_stmt.py`) |
| Bank reconciliation | Built | See section 1 |
| Draft vouchers, explain, edit, correct, approve, post | Built | `F:components/ai/EntryDialog.jsx`, `AiEntries.jsx`, approve/reject/reverse endpoints |
| Keep source documents, confidence, approval history | Built | AI docs and bank txn docs stored; confidence and history on entries |
| Never auto-post uncertain transactions | Built | Blocks and CA questions (round 25 fixes); nothing posts without approval |
| Available outside CA client profiles | Partly | The AI assistant works inside CA client profiles; a business owner cannot use it in their own books |

## 3. Advanced GST and taxation
| Item | Status | Where / notes |
|---|---|---|
| GSTIN-wise accounting | Partly | One GSTIN per business; GSTIN validation and lookup (`B:gstin.py`); no multiple GSTINs or branches under one company |
| GSTR-1 | Built | `B:gst.py /gstr1` (B2B, B2C, CDN, HSN), `F:lib/reports.js` |
| GSTR-3B | Built | `B:gst.py /gstr3b` with ITC utilisation |
| GSTR-2B reconciliation | Missing | No import of the portal 2B file and no matching (decision: import the portal file) |
| ITC matching and reversal | Missing | No ITC reversal (Rule 42/43, 37) or blocked-credit handling |
| HSN/SAC management | Partly | HSN on stock items and invoice lines, HSN summary in GSTR-1; no HSN master or rate lookup |
| GST liability reports | Built | GSTR-3B payment table; tax ledgers in reports |
| E-invoice | Missing | No IRN JSON (decision: portal-ready JSON now, live API later) |
| E-way bill | Built | `B:eway.py`, `F:pages/EwayBill.jsx`, official bulk JSON (round 10) |
| GST notices and compliance | Missing | No notice register or compliance tracker |
| TDS | Built | Rules, thresholds and deduct/skip decisions (`B:tds.py`, `F:pages/TdsRules.jsx`), TDS receivable for services (`F:pages/industry/Tds.jsx`) |
| TCS | Missing | Not present |
| Income-tax computation | Partly | Tax provision and depreciation as per the IT Act (`B:fa_tax.py`, `F:pages/YearEnd.jsx`); no full ITR computation or working |
| Authorised filing integration | Missing | Decision: no live GSP/ERI filing now; portal-ready files only |

## 4. Advanced inventory
| Item | Status | Where / notes |
|---|---|---|
| Multiple warehouses / godowns | Missing | Single stock location (`B:stock.py`) |
| Batch tracking | Partly | Pharmacy batches for hospitals (`B:industry.py`, `F:pages/industry/Pharmacy.jsx`); not general |
| Serial tracking | Missing | |
| Expiry | Partly | Retail item expiry, POS block and 30-day alerts (`B:stock.py`, round 26); hospital medicines; not per batch for other industries |
| Barcode and QR | Partly | Barcode field and POS scan (`B:stock.py`, `F:pages/industry/Pos.jsx`); no label printing or QR codes for items; UPI QR on invoices |
| Multiple units and conversions | Missing | One unit per item |
| FIFO and weighted average | Partly | Weighted average cost only (`B:stock.py _view`, `B:final_accounts.py` closing stock) |
| Stock transfers | Missing | Needs godowns |
| Stock adjustment | Partly | Through manufacturing issue/return/scrap and purchase/sales vouchers; no stock journal or adjustment screen |
| Physical verification | Missing | |
| Reorder alerts | Built | Reorder level and low-stock count (`B:stock.py`, dashboard) |
| Negative-stock controls | Partly | Negative stock is shown and warned (`F:components/voucher/ItemsForm.jsx`); no setting to block it |
| Stock ageing | Missing | |
| Item-wise profitability | Partly | Manufacturing and ERP profitability (`B:erp_reports.py`, mfg dashboard); no item-wise gross profit report for trading |

## 5. Complete manufacturing
| Item | Status | Where / notes |
|---|---|---|
| BOM | Built | `B:mfg.py /boms` with versions, `F:pages/mfg/MfgBoms.jsx` |
| Multi-level BOM | Missing | Components are stock items; no sub-assembly explosion |
| Production orders | Built | `/orders`, issue/return/produce/close |
| Raw material planning | Built | `/mrp`, `F:pages/mfg/MfgPlanning.jsx` |
| Issue and consumption | Built | |
| WIP | Built | `B:mfg.py wip_value`, included in final accounts |
| Finished goods | Built | |
| Scrap / wastage | Built | Scrap item and wastage value |
| Labour and overhead costing | Built | Per-unit labour and overhead on BOM and orders |
| Machine costing | Missing | No machine or work-centre master or rates |
| Job work | Built | `/jobwork`, `F:pages/mfg/MfgJobwork.jsx` |
| Production costing | Built | Order costing and reports (`F:pages/mfg/MfgReports.jsx`) |
| Standard vs actual costing | Partly | Standard cost per unit on the BOM; actual cost on the order; no formal comparison report |
| Production variance analysis | Missing | No material/labour/overhead variance report |
| Integrated with inventory and accounting | Built | Stock moves and journals |

## 6. Sales and purchase ERP
| Item | Status | Where / notes |
|---|---|---|
| Quotation | Built | `B:erp_sales.py /quotations` with convert and duplicate |
| Sales order | Missing | Quotation converts straight to invoice; no separate SO with pending-to-deliver tracking |
| Delivery challan | Partly | Job-work challans and e-way details; no sales delivery challan document |
| Sales invoice | Built | Accounting vouchers and ERP invoices (`B:erp_sales.py`) |
| Purchase requisition | Built | `/prs` with actions |
| PO | Built | `/pos` with approve, close and duplicate |
| Goods receipt | Built | `/grns` |
| Purchase invoice | Built | `/bills` with posting |
| Debit / credit notes | Built | See section 1 |
| Comparative quotations | Built | RFQ vendor quotes, select and create PO (`F:pages/erp/RfqView.jsx`) |
| Multiple invoice formats | Built | Templates (`F:components/erp/DocTemplate.jsx`, `F:lib/gstInvoice.js`, round 10) |
| Invoice preview | Built | |
| Manual invoice numbering | Built | `PUT /{eid}/number` |
| Edit and cancellation controls | Built | Finalise, cancel with reason and permissions (`B:erp_core.py DEFAULT_PERMS`) |
| Customer and supplier management | Built | Parties and ledgers, block/unblock (round 27A) |
| Credit limits | Missing | Only credit days; no credit-limit check |
| Payment reminders | Built | `B:reminders.py`, own email/WhatsApp (round 27B) |

## 7. Project accounting
| Item | Status | Where / notes |
|---|---|---|
| Project-wise income and expenses | Built | `project_id` on vouchers, `F:pages/erp/ProjectView.jsx`, project P&L report |
| Budgets | Partly | Contract value and BOQ for construction (`B:construction.py`); no expense budget heads per project |
| Project P&L | Built | `F:lib/reports.js project-pl`, `/project-summary` |
| Material and labour costing | Partly | Construction labour and wages (`B:construction.py`), material via expenses/bills; not a structured cost sheet |
| Billing | Built | ERP invoices and RA bills for construction |
| Outstanding | Built | Project outstanding in ERP reports |
| Profitability | Built | `B:erp_reports.py` |
| Budget vs actual | Partly | BOQ vs measured vs billed for construction only |
| Project cash flow | Missing | |
| Project selection optional | Built | Projects are optional everywhere |

## 8. Advanced financial reports
| Item | Status | Where / notes |
|---|---|---|
| P&L, balance sheet, trial balance | Built | `B:routes_reports.py`, `B:final_accounts.py` (Schedule III style final accounts) |
| Cash flow, fund flow, ratio analysis, comparative statements | Built | `B:analysis.py`, `F:pages/FinancialAnalysis.jsx` (round 24) |
| Receivable and payable ageing | Partly | Receivable ageing for reminders and ERP ageing (`B:erp_reports.py`); no payable ageing outside ERP |
| Budget vs actual | Missing | No budget master for ledgers |
| Project profitability | Built | |
| Inventory valuation | Built | Stock summary with value (`F:lib/reports.js stock-summary`) |
| Manufacturing cost reports | Built | `F:pages/mfg/MfgReports.jsx` |
| Financial forecasting | Missing | |
| Custom dates and filters | Built | All reports (`F:components/ReportTable.jsx`) |
| Excel / PDF export and printing | Built | `F:lib/export.js`, server PDF/Excel for CA client reports |
| Drill-down to vouchers | Partly | Ledger statement opens vouchers; P&L, balance sheet and trial balance rows do not click through to the ledger and then the voucher |

## 9. CA practice management
| Item | Status | Where / notes |
|---|---|---|
| CA firm dashboard | Partly | Client list with status (`F:pages/CaClients.jsx`); no firm-level KPIs or work dashboard |
| Client master | Built | `B:ca.py /clients`, profile page |
| Client-wise accounting | Built | Switch into the client's books, AI, bank, reports (`F:pages/ca/ClientProfile.jsx`) |
| Document repository | Partly | AI and bank source documents per client; no general folder or document store |
| GST compliance | Partly | Client GSTR-1/3B reports; no filing status tracker |
| ITR preparation and filing workflow | Missing | |
| TDS returns | Missing | TDS data exists; no 24Q/26Q return preparation |
| Tax audit / statutory audit | Missing | |
| Assignment management, staff allocation | Missing | CA staff access exists (`/access`), but no tasks or assignments |
| Compliance calendar, due-date reminders | Missing | |
| Client portal | Partly | Client users can log into their own business; shared invoice and report links; no portal for uploading documents to the CA |
| Fee management | Missing | |
| Working papers and audit documentation | Missing | |
| Strict client data separation and permissions | Built | `B:bank_stmt.py client_ctx`, memberships, support-view read-only |

## 10. All-industry ERP (same accounting engine)
| Industry | Status | Where |
|---|---|---|
| Trading / wholesale | Built | `wholesale` (billing or complete) |
| Manufacturing | Built | `B:mfg.py` plus add-on for any business |
| Construction | Built | `B:construction.py` |
| Retail | Built | POS and expiry (`B:industry.py`, `B:stock.py`) |
| Service | Built | `services` with recurring bills and TDS |
| Healthcare | Built | `hospital` (patients, pharmacy, bills) |
| Education | Built | `college` (students, fees) |
| Real estate | Missing | |
| Transport | Missing | |
| Hospitality | Missing | |

## 11. AI business assistant (conversational)
| Item | Status | Where / notes |
|---|---|---|
| Chat Q&A over company data (profit, overdue, GST, stock, losses, project profitability, monthly reports) | Missing | The AI is for document reading, instructions and posting only (`B:ai_acct.py`); there is no question-answering chat with links to records. The data endpoints it would need already exist (reports, outstanding, stock, gstr3b, project-summary) |
| Prepare monthly financial reports | Partly | Scheduled CA client report packs (round 27B), but not from chat |

## 12. Cloud and offline — decision: keep offline standalone, no sync (section dropped)
| Item | Status | Where / notes |
|---|---|---|
| Cloud sync, offline queue, auto sync, conflict handling, sync logs | Not planned | Offline Windows build stays frozen and standalone |
| Automatic backup and recovery | Partly | Manual backup/restore JSON (`B:routes_admin.py /backup /restore`, `F:components/settings/BackupRestore.jsx`); no scheduled automatic backup or backup monitoring |

## 13. Modern UI
| Item | Status | Where / notes |
|---|---|---|
| Modern dashboard, simple sidebar | Built | `F:pages/Dashboard.jsx`, collapsible sidebar `F:components/Layout.jsx` |
| Quick-create buttons | Partly | Some quick links; no global "+ New" menu |
| Global search | Missing | `F:components/ui/command.jsx` is installed but unused |
| Keyboard shortcuts | Partly | `F:hooks/useHotkeys.js` (voucher shortcuts), POS keys; no shortcut help or full coverage |
| Customisable dashboard | Missing | |
| Light and dark themes | Missing | Light only |
| Responsive mobile | Built | Mobile header and menu (round 20) |
| Fast voucher entry | Built | Keyboard-friendly voucher entry |
| Customisable columns, saved filters | Missing | |
| User-based permissions | Partly | Three roles plus ERP action permissions (`B:erp_core.py`); no per-user module rights |

## 14. Security and administration
| Item | Status | Where / notes |
|---|---|---|
| Multi-company isolation | Built | `business_id` on every record; `require_roles` |
| Role-based access | Built | admin / accountant / viewer |
| User-level permissions | Partly | See section 13 |
| Approval hierarchy | Partly | ERP approvals by role; no multi-level hierarchy or limits |
| Two-factor authentication | Not planned | Decision: do NOT build 2FA now |
| Secure API authentication | Built | JWT, bcrypt, password reset (`B:pwreset.py`), rate limits on demo |
| Encryption | Partly | Messaging credentials encrypted (`B:msg_accounts.py`); passwords hashed; TLS from ingress; other data not encrypted at field level |
| Complete audit logs | Built | |
| Login history | Missing | Logins are not recorded per user |
| Backup monitoring, disaster recovery | Missing | Manual backup only |
| Subscription and licensing | Built | `B:billing.py`, `B:superadmin.py`, `B:licensing.py`, Super Admin |

## 15. Technical
| Item | Status | Where / notes |
|---|---|---|
| Retain the existing stack | Built | Unchanged |
| Modular architecture | Built | Domain modules per router |
| Reliable DB transactions | Partly | Writes are validated before they happen and use atomic counters and claims; no multi-document Mongo transactions |
| Documented APIs | Partly | FastAPI `/docs` is generated automatically; no written API guide |
| Background processing | Partly | Report scheduler loop and AI tasks (`asyncio.create_task`); no job queue |
| Backward-compatible migrations | Built | Startup migrations, idempotent (for example AI credit migration and `migrate_legacy`) |

## 16. Testing
| Item | Status | Where / notes |
|---|---|---|
| Debit-credit equality, trial balance, balance sheet, P&L | Built | Many suites (for example `test_round11*`, `test_round24_analysis.py`) |
| GST | Built | GSTR-1/3B and e-way tests (round 10) |
| Stock valuation | Built | Stock, expiry and closing stock tests |
| Manufacturing costing | Built | `test_round24*` mfg suites |
| Project profitability | Built | ERP phase tests (`test_round9_erp_*`) |
| Multi-company security | Built | CA client separation and permission tests |
| Offline sync | Not planned | Sync dropped |
| Concurrent transactions | Partly | Double-submit tests (construction, round 24); no load or race suite |
| Backup / restore | Built | ERP phase C coverage |
| Permissions | Built | Viewer, accountant and admin tests across modules |
| Performance | Missing | No performance benchmarks |
| Regression | Built | `B:tests/run_regression.sh` (serial); per-run tagged cleanup (round 27B) |

## Summary
- Of the 150+ items above: about **55% Built**, **25% Partly** and **20% Missing**, with section 12 sync and 2FA set aside by decision.
- Strongest areas: core vouchers and reports, AI document and bank accounting, GSTR-1/3B and e-way, manufacturing, purchase ERP, construction, CA client books.
- Biggest gaps, by phase:
  - **Phase 2 (accounting engine and UI):** user-defined groups and subgroups, cost centres, bill-wise allocation, voucher approval, reversing entries, year-end closing entry, recurring vouchers for all businesses, global search, dark theme, saved filters and columns, drill-down.
  - **Phase 3 (AI):** AI for a business's own books, GST classification on AI entries.
  - **Phase 4 (GST and taxation):** GSTR-2B import and reconciliation, ITC reversal, e-invoice JSON, TCS, HSN master, notice tracker, ITR working.
  - **Phase 5 (inventory and manufacturing):** godowns and transfers, batch and serial tracking, units and conversions, FIFO, stock journal and physical verification, ageing, negative-stock block, multi-level BOM, machine costing, variance reports.
  - **Phase 6 (sales, purchase and projects):** sales order and delivery challan, credit limits, project budgets and cash flow.
  - **Phase 7 (CA practice):** compliance calendar, assignments and staff, fees, document repository, ITR/TDS/audit workflows, working papers, client upload portal.
  - **Phase 8 (BI and reports):** conversational assistant, budget vs actual, forecasting, payable ageing.
  - **Phase 10 (security and testing):** login history, automatic backups and monitoring, per-user permissions, performance tests.
  - **Section 10 (industries):** real estate, transport and hospitality packs.
- Open items carried from Round 27 Phase B (paused at a stable point): final testing-agent pass, full serial regression re-run, and a deployment check that MSG_ENCRYPTION_KEY reaches production.

## Update — Round 28 Phase 3 (Dec 2026)
- Document reading (PDF/scan/photo/Excel/CSV, multi-bill): BUILT, free (backend/doc_reader.py)
- Instructions: BUILT, rule-based (ai_acct.py instruct + bank_instr.parse)
- GST suggestions: BUILT, rules (backend/ai_gst.py, GstPanel.jsx)
- Ask Your Books → Quick Answers: BUILT (backend/ai_chat.py, components/ai/AskBooks.jsx)
- Credit screens: HIDDEN (records kept)
- Bulk bill processing: MISSING → Phase 3b

## Update — Round 29 (Dec 2026)
- GSTR-2A/2B reconciliation: BUILT (backend/gst_recon.py, frontend/src/components/gst/*), client-wise approvals BUILT (approvals.py, ClientApprovals.jsx)
- Stock locations & transfers: BUILT (backend/stock_locations.py, frontend/src/components/stock/*) — Round 30
- CA client deletion with Super Admin approval: BUILT (backend/client_deletion.py, SuperDeletions.jsx) — Round 32A
- CA membership: one trial/subscription, 5-year free, Super Admin dashboard: BUILT (backend/ca_membership.py) — Round 32B
- Data migration (Tally XML / BUSY / Marg / generic): BUILT (backend/migration.py) — Round 32C
