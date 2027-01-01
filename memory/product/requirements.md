# Requirements: Easy Books Accounting

## Core Value
"Build a complete, simple and professional accounting and bookkeeping software similar to Tally Prime, but with a much easier user interface."

## Personas & Roles
Small businesses, traders, wholesalers and shop owners in India.
User login and permissions; role-based access.

## Features
1. Dashboard: Total sales, Total purchases, Cash balance, Bank balance, Customer outstanding, Supplier outstanding, Monthly income and expenses
2. Voucher Entry — simple entry screens for: Payment, Receipt, Sales, Purchase, Contra, Journal, Debit Note, Credit Note
3. Ledger Management: Create unlimited ledgers; Customer accounts; Supplier accounts; Cash account; Bank accounts; Expense accounts; Income accounts; Opening balances; Automatic ledger posting
4. Accounting Engine: Implement proper double-entry bookkeeping. Every voucher must have balanced debit and credit entries. Automatically update ledgers and balances. Prevent unbalanced vouchers from being saved. Maintain transaction history. Allow editing and cancellation with audit history.
5. Reports: Day Book, Cash Book, Bank Book, Ledger Statement, Trial Balance, Profit and Loss Account, Balance Sheet, Receivables, Payables, Sales Register, Purchase Register
6. Other Features: Financial year management, Automatic voucher numbering, Date-wise transaction search, Party-wise search, Excel and PDF export, Print reports, Data backup and restore, User login and permissions
7. Indian Accounting Requirements: INR currency, Indian date format DD-MM-YYYY, GST-ready sales and purchase entries, CGST, SGST and IGST ledgers, Optional GSTIN and HSN/SAC fields, Configurable GST rates

## Critical user flow
"First build the complete working MVP with dashboard, ledger creation, voucher entry and basic reports. Test the accounting calculations before adding advanced features."
(Phase 1 = MVP; then remaining features from the list above.)

## UI/UX Rules
Very clean and simple interface. Professional accounting software appearance. Easy-to-use entry forms. Large buttons and readable tables. Desktop, tablet and mobile compatibility (responsive web app). Minimal clicks for daily transactions.

## Technical
Use a proper database. Secure authentication. Role-based access. Reliable accounting calculations. Automatic database validation. Test all debit and credit calculations. Never allow deletion of financial records without maintaining an audit trail.

## Round 2 — user's request (build now)
"Subscription Plans: Add trader sign-up with 30-day free trial and Razorpay annual plans at ₹6,500 and ₹10,000
Offline Licence Keys: Add annual licence keys for the offline version, with activation and expiry alerts
GST Returns Summary: Show GSTR-1 and GSTR-3B summaries so traders can file GST easily every month
Branded Invoices: Let traders print sales invoices with their logo, GSTIN and a UPI payment QR code"
- Each trader business gets its own sign-up and separate books (multi-business), per "offer it to other traders and shop owners".
- Pricing/trial details: see Next Round section above (₹6,500 + 18% GST for 1+1 free user; ₹10,000 + 18% GST for 3 to 8 users; 30-day free trial).
- Razorpay: user's own Razorpay account; request keys from user via secrets when needed.

## Round 8 — user's request (build now) — OFFLINE licensing redesign
User's words (verbatim):
"for offline software, Act as a software developer and licensing expert. I need you to design a licensing and authentication workflow for a desktop accounting software application that operates entirely offline.
1. Initial Installation & Grace Period (First 30 Days):
- Upon downloading and installing the software, the user should be granted complete, unrestricted access to all features for the first 30 days without needing to create or enter a Login ID / Password repeatedly.
- The software must securely track the installation date locally (or via a secure hidden token) to prevent users from simply altering their system clock to bypass the trial.
2. Post-30-Day Paywall:
- Exactly after the 30-day trial expires, the software must block access and prompt the user to enter a valid "Subscription Key."
- To get this key, the user must make a payment. Once payment is verified, a valid subscription key is generated.
3. License Validation (Single-User vs. Multi-User):
- Single-User License: The key must be tied to a unique hardware ID (HWID) or MAC address, ensuring it works completely offline but only on that specific local system.
- Multi-User License: The key should allow activation on a predefined number of allowed systems (e.g., up to 3 or 5 machines) using local network validation or a multi-activation key structure.
4. Offline Authentication Continuity:
- Even when the subscription key is active, the software should not require a daily online login ID or password. Once activated locally with the key, it must work completely offline.
Provide the pseudo-code, database schema logic for tracking the trial period securely offline, and the architectural design for the key validation process.
and there should be an option to change the financial year for which accounting is done on the user basis and provide the .exe file of offline software in a link"

User decisions:
- Offline multi-user licence: up to 8 computers per key.
- Offline multi-user price: ₹18,000 + GST first year, then ₹10,000 + GST renewal. (Single-user offline stays ₹12,000 + GST first year, ₹6,500 + GST renewal.) Both offline tiers purchasable on /buy.
- Offline login: "No login at all, the app opens straight to the books".
- Financial year: user picked both — "Each user picks their own working year, and the app remembers it per user; One year for the whole company, which any user can switch". Interpreted: company default year that anyone can switch, and each user's/PC's own chosen working year is remembered.
- Deliver the design (pseudo-code, trial-tracking schema, key validation architecture) as a readable document in the repo (e.g. offline/LICENSING-DESIGN.md) and implement it in the offline app.
- .exe: GitHub build succeeded and EasyBooksSetup.exe is on the user's Releases page. Make sure the new version builds the same way.

## Round 7 — user's request (build now)
User: "provide me single click download and install"
User approved: "yes but i dont have website now will do it later i have github account"
- Website address: none yet — keep a placeholder that is easy to change later (one place), and document how to change it.
- User has a GitHub account; they will use Save to GitHub.
- Build: automatic cloud build of the Windows .exe via GitHub Actions (Windows runner) when code is saved to GitHub, published to GitHub Releases; the /download page links to the latest .exe for one-click download; one-click installer (no setup questions, desktop shortcut, auto-launch).
- Give the user simple non-technical steps for what to click on GitHub.

## Round 6 — user's request (build now)
"One PC Lock: Make each offline licence work on only one computer so keys can't be shared
Email Keys: Send every buyer their licence key and GST invoice by email right after payment"
- Email: use Resend (Emergent-managed).

## Round 5 — user's request (build now)
"Offline Windows Version: Build the standalone offline version with licence keys and a website download page
Online Key Purchase: Let traders buy every plan on the website and get their key right away"
- See all offline details below (standalone, no sync; ₹12,000 first year, then ₹6,500 + GST renewal key required yearly; .exe download page; keys from website after payment).
- GST on ₹12,000 not confirmed by user — default assumed: ₹12,000 + 18% GST (consistent with other plans); keep it easy to change.
- The .exe itself must be packaged outside Emergent: provide the offline app source ready to package, plus simple step-by-step packaging instructions for the user, and a download page where the .exe can be uploaded/linked.
- Razorpay keys still not added; payments stay off until added.

## Round 5 — queued (user's words)
User was offered: (a) installable desktop app that works with internet + download page, (b) fully offline Windows installer like Tally. User said: "both"
- Fully offline Windows installer is a bigger separate project; the code needs packaging outside Emergent. It must use the existing licence key activation/expiry.
- Offline version: "stay a completely separate standalone product" (no sync with the online version).
- Offline pricing (user's words): "offline version use the 12000 annual price and also need compulsory subscription key to work after 1 year which will cast 6500+gst annually"
  - Interpreted: first year ₹12,000; from year 2, the software requires a renewed annual key at ₹6,500 + 18% GST per year to keep working. (GST on the ₹12,000 to be confirmed.)
- User's words: "also provide the exe file for offline software download link and get annual subscription key for every plan online from website after payment fees"
  - Website download page for the offline .exe (file to be packaged outside Emergent, then hosted/linked here).
  - Every plan (online plans + offline first-year + offline renewal) can be bought on the website and the annual key is shown/sent right after payment.

## Round 4 — user's request (build now)
"Stock Management: Add stock items so traders see quantity on hand after every sale and purchase
Payment Reminders: Send customers WhatsApp reminders for overdue bills with a UPI payment link"
- Then (Round 4b, built separately by mobile specialist after this): "Mobile App: Turn Easy Books into a proper phone app traders can install and use daily"

## Round 3 — user's request (build now)
"Hannusoft Branding: Add the Hannusoft logo and "All rights reserved to Hannusoft Private Limited" across the app
Razorpay Payments: Turn on live UPI and card payments so traders can buy plans themselves
Pricing Landing Page: Make a public Easy Books page showing features, both plans and a free-trial button
WhatsApp Invoice Sharing: Let traders send any sales invoice to customers on WhatsApp in one tap"
- Also finish the interrupted retest of Round 2 fixes.
- Razorpay keys: user will add via secure secrets card (RAZORPAY_KEY_ID / RAZORPAY_KEY_SECRET).
- Logo image file is not available in the environment yet; recreate it faithfully from the description below until the user uploads the file.
"this is our company hannusoft private limited logo and use all right reserved to hannusoft private limited"
- Logo: Hannusoft Private Limited (round gradient pink-orange "H" icon, "Hannu" dark navy + "soft" orange, "PRIVATE LIMITED" grey). Show as the software maker's branding, plus "© All rights reserved to Hannusoft Private Limited". Logo image file to be obtained from user upload.

## Next Round (after MVP) — user's words
"offer it to other traders and shop owners"
"I want to make a two version of this software one is offline with annually subscription key and other is online mobile app as well as for dextop with annually subscription fees"
- Needs: multi-business sign-up with separate data per business; annual subscription; licence key for the offline version. Details to be confirmed with user.
- Annual fee: traders pay online by UPI or card inside the app (Razorpay — India; needs user's own Razorpay account/keys).
- Pricing (user's words): "annual subscription fees= 6500+18%gst for single user plus 1 free and more than 2 user upto 8 annually subscription fees = 10000 + 18%gst"
  - Interpreted: Plan 1 = ₹6,500 + 18% GST/year, 1 user + 1 free user (2 users). Plan 2 = ₹10,000 + 18% GST/year, 3 to 8 users.
- Free trial: "yes 30 days free trial"

## Integrations
Login: Email and password (default assumed).

## Round 9 — ERP (build in phases) — user's request verbatim
"Build a Complete Project-Wise ERP Management System
Act as an expert ERP architect and full-stack developer. Build a modern, professional, fully functional, responsive, project-wise ERP system for business management.
IMPORTANT: My accounting software is already prepared. Do not rebuild or duplicate accounting features. Develop the remaining ERP modules and integrate them with the existing accounting software through secure APIs or database integration.
1. Dashboard: total projects, active/completed projects, client information, total quotations, invoices, purchases, expenses, outstanding payments, project profitability and recent activities.
2. Project Management: Create unlimited projects with unique project codes. Client, project manager, location and description. Start date, completion date and contract value. Project status: Planning, Running, On Hold, Completed and Cancelled. Project-wise income, purchases, expenses and profitability. Upload project documents. Individual dashboard for every project.
3. Client & Vendor Management: Client and vendor master databases. Company name, GSTIN, PAN, address, state, contact person, mobile and email. Opening balances and payment terms. Multiple projects under one client. Complete transaction and document history.
4. Sales Quotation Generator: Create professional quotations with automatic or manual quotation numbers. Three optional quotation designs. Client and project selection. Item descriptions, quantities, rates, discounts and GST. Scope of work, delivery and payment terms. Live preview before saving. Edit, duplicate, cancel, print and download PDF. Save drafts and track Sent, Accepted, Rejected and Expired status. Convert accepted quotations into sales orders, projects or invoices.
5. Advanced Invoice Generator: three formats: Classic Professional, Modern Corporate, Detailed Project Invoice. Include: Company logo and details. Client and project details. Automatic or manual invoice numbering. Invoice date and due date. Item descriptions, quantity, rate and discount. CGST, SGST and IGST. Previous billing, current billing and cumulative billing. Retention, advance adjustment and deductions. Bank details, terms and authorized signature. Amount in words.
Mandatory: Live preview before finalizing. Switch between all three formats without re-entering information. Preview must match the final PDF. Save draft and edit drafts. Authorized editing of finalized invoices with version history. Cancel invoice with reason and confirmation. Delete drafts only; preserve finalized invoice audit history. Duplicate invoice into a new draft. Print and download PDF. Share through email or WhatsApp where supported. Full and partial payment tracking. Credit notes and debit notes. Overdue invoice tracking. Prevent duplicate invoice numbers. Never reuse cancelled invoice numbers.
6. Purchase & Procurement Management:
Purchase Requisition (PR): Request materials or services project-wise, with approval and status tracking.
Request for Quotation (RFQ): Send quotation requests to multiple vendors.
Vendor Quotations: Record and compare vendor prices, discounts, GST, delivery times and payment terms.
Comparative Statement: Compare multiple vendors, highlight lowest quotations and allow authorized vendor selection.
Purchase Order (PO): Generate professional purchase orders with three optional formats, automatic/manual numbering, live preview, edit, duplicate, approval, cancellation, printing and PDF download.
Goods Receipt Note (GRN): Record received, accepted, rejected and pending quantities. Support partial deliveries and multiple GRNs against one PO.
Purchase Bills: Record vendor invoices, link them with PO and GRN, prevent duplicate vendor invoice numbers and track pending bills.
7. Expense Management: Project-wise expense vouchers. Expense categories. Vendor/person paid. Date, amount, GST and payment mode. Upload bills and receipts. Expense reports.
8. Project-Wise Tracking: Every project has a separate dashboard showing: Contract value. Quotations and sales orders. Total invoices and billed amount. Payments received. Outstanding client balance. Purchase orders. Material received. Purchase bills. Project expenses. Project profitability. Project documents and progress.
9. Reports (Excel and PDF): Project-wise income and expenses. Client and vendor reports. Quotation register. Invoice register. Cancelled invoice report. Outstanding invoices. Purchase requisition register. Vendor comparison report. Purchase order register. Pending delivery report. GRN register. Purchase bill register. PO versus GRN versus bill reconciliation. Project profitability. Include date, project, client, vendor and status filters.
10. Company Settings: Company name, logo, address, GSTIN and PAN. Bank details and authorized signature. Invoice and quotation prefixes. Financial year April–March. Default invoice and quotation templates. GST settings. Terms and conditions. User and role management.
11. User Roles & Permissions: Super Admin, Administrator, Accountant, Project Manager, Data Entry Operator and Viewer roles. Control permissions for creating, editing, approving, finalizing, cancelling and viewing documents. Maintain complete audit logs.
12. Design & Technical: Premium modern corporate interface. Responsive desktop, tablet and mobile design. Simple sidebar navigation. Secure login and role-based access. Relational database with proper document linking. Functional Add, Edit, View, Delete and Search operations. PDF generation and Excel exports. Automatic calculations and validation. Backup and restore. Secure API integration with existing accounting software.
IMPORTANT DEVELOPMENT INSTRUCTIONS: Do not build just a UI prototype. Build fully working modules with real database storage and functional workflows. Keep the entire ERP project-centric. Every quotation, invoice, purchase requisition, RFQ, purchase order, GRN, purchase bill and expense must be linked to the relevant project. Do not duplicate accounting entries. Integrate approved financial transactions with my existing accounting software. Develop in phases, test every module, and ensure all modules work together before final deployment."

User decisions:
- Lives inside Easy Books as a new "Projects / ERP" section (same login; posts approved transactions into the existing Easy Books books — existing ledgers/vouchers are the accounting).
- Access: user answered "Every Easy Books business; Only businesses on a new paid ERP plan" → available to every business, unlocked by a new paid ERP plan at "15000 plus gst" per year.
- Both online and offline (offline Windows build must include ERP too).
- Customers: "A mix of project businesses; Provide option to select industry".

Phasing (build and test each before the next; report after each phase):
- Phase A: ERP section + roles/permissions, Projects (+ per-project dashboard, documents), Client & Vendor masters, Quotations, Advanced Invoices (with accounting posting), ERP dashboard, ERP plan.
- Phase B: Purchase workflow PR → RFQ → Vendor quotes → Comparative statement → PO → GRN → Purchase bills (posting), Expenses.
- Phase C: All ERP reports, company settings additions, backup/restore coverage, offline build inclusion.

## Round 10 — user's request (build now)
User's words: "use these 2 samples as a invoice format in exectly same manner and include accounting also project wise and add a page for e way bill generation and provide accounting reports project wise as well as combined over all basis and final accounts should be in vertical formation with notes of account generation of final account must show final account preparation for company audit, income tax audit, and for other purpose"
Sample invoices (copy layout exactly):
- Goods format: https://customer-assets-m6fa6gv7.emergentagent.net/job_bharat-books-10--8pob58tc/artifacts/1f46a3b1c2ddc47f_GST_Tax_Invoice_Sample.pdf
- Service provider format: https://customer-assets-m6fa6gv7.emergentagent.net/job_bharat-books-10--8pob58tc/artifacts/5d4ec4cdaf11e30e_GST_Tax_Invoice_Sample__Service_Provider_Format_.pdf
User decisions:
- Invoice formats: "Yes, in both, with the user choosing goods or service format" — both samples become default invoice formats in Easy Books accounting sales invoices AND ERP invoices; user picks goods or service format.
- Accounting project-wise: accounting entries can be tagged to a project; accounting reports available project-wise and combined overall.
- E-way bill: "Fill the e-way bill page, then download a ready JSON file to upload on ewaybillgst.gov.in; also add link of eway bill generation page" (no direct government API).
- Final accounts in vertical format with Notes to Accounts: "Both, chosen by business type" — Companies: Schedule III vertical Balance Sheet and P&L with Notes; Proprietorship/partnership: vertical format with notes. Purpose selection: company audit, income tax audit, and other purpose.
- Income tax audit: "Final accounts with notes only" (no Form 3CD schedules).

## Round 11 — user's request (build now)
"Fixed Asset Depreciation: Work out yearly depreciation on fixed assets and show it in the final accounts notes
Tax Provision: Add an income-tax provision entry so company accounts show tax expense and profit after tax"

## Round 12 — user's request (send after Round 11 fixes)
"and also in invoice generator after enter gst no of buyer automatically fetch comlete detail and after sale bill generated automatically shown in sales voucher"
- GSTIN lookup decision (user's words): "Skip auto-fetch; fill the state and PAN from the GSTIN number itself; fill onece gst information and other detail of buyer next time automatically shown after gstno enter enter"
  - No paid API. On entering a GSTIN: state and PAN fill from the number itself. Once a buyer's details are entered, next time that GSTIN is typed (in any invoice/voucher), all saved buyer details fill automatically.
- Sales voucher: every invoice from the invoice generator appears automatically in Easy Books Sales Vouchers / Day Book "When finalized" (drafts stay out of the books).

## Round 13 — user's request (build now)
"CA Multi-Client Access: Let one CA log in once and prepare final accounts for all their client businesses"

## Offline freeze — UPDATED by user: "First provide offline software till multiple client access then built a site"
- So: the offline Windows version must INCLUDE Round 13 (CA multi-client access). Build a new offline installer with it, and freeze the offline version only AFTER that. Then start the online-only website work (Round 14).

## Offline freeze — earlier wording (superseded by the update above)
"Save offline version till here and now completely online website"
- Freeze the offline Windows version at its current state (current GitHub release stays the final offline installer and the download link keeps working).
- From now on, new work is for the online website only. Future pushes must not rebuild or change the offline installer (make the Windows build manual-only, or build from a frozen tag/branch).

## Round 14 — user's request (build after Round 13) — SaaS website + Super Admin
User uploaded two documents and said "now completely online website":
- SaaS spec (follow it; Part 1 first, verify, then Part 2): https://customer-assets-m6fa6gv7.emergentagent.net/job_bharat-books-10--8pob58tc/artifacts/2b75784064600248_Emergent_SaaS_Build_Prompts___Customer___Super_Admin_Edition.pdf
- Company profile (use for About Us / Vision content on the website): https://customer-assets-m6fa6gv7.emergentagent.net/job_bharat-books-10--8pob58tc/artifacts/aafb1b879f09bd63_Company_Profile_-_About_Us___Vision.pdf
- Keep the existing accounting, ERP, final accounts, GST and e-way bill engine as is (the spec says the core engine must not be broken or removed). Existing decided prices stay unless the spec's pricing is adopted by the user (confirm with E1 if the spec's prices differ).
Round 14 decisions (user):
- Pricing: "New document pricing: Retail ₹5,000; College ₹15,000; Hospital ₹15,000; Wholesale/Service ₹2,500 billing-only or ₹5,000 complete" (all + GST, per year). Replaces old online pricing (₹6,500/₹10,000/₹15,000 ERP). User did not pick ERP as a separate add-on. Offline pricing unchanged (offline frozen).
- User limits: "Yes, keep the user limits" (2 users base vs 3 to 8 users). Price for the 3-8 user tier under new pricing not given yet — keep it configurable in the Super Admin plan manager.
- Industries: "Yes, build all five industries now" (Retail POS, Colleges fees/student directory/payroll, Hospitals OPD/IPD/patient registration/pharmacy batch-expiry, Wholesale, Services) per the spec.
- Existing businesses on old plans keep their current validity.

## Round 14b — user's request (after Part 1 is fixed and verified, before Part 2)
"also change the interface of website make it more userfriendy and add drop downand up cursor in options side also"
- Interpreted: friendlier overall interface; the side menu (options side) gets collapsible groups with a down/up arrow to open and close each group.
- Also from the Part 1 open items: use the app's own styled dropdowns and date pickers on the industry screens.

## Round 15 — queued (user's words)
"IN OFFLINE VERSION ALSO ADD DROP DOWN AND UP CURSOR IN OPTION SIDE ALSO"
- Offline is frozen at offline-final-v1.0.14. Adding the collapsible side-menu groups (down/up arrows, from Round 14b) needs a new offline build.
- User decisions: "Only the new side menu with up/down arrows, everything else stays as 1.0.14; and then start online version". Timing: "Right after the Super Admin fixes finish".
  - So: build the new offline installer from the exact 1.0.14 code plus ONLY the collapsible side menu (four groups, down/up arrows, remembered open/closed state, current page highlighted). No industries, POS, college, hospital, Super Admin, styled pickers or any other online change.
  - Publish as a new offline-final-v1.0.N release marked latest, same download link. Then re-freeze and continue online-only work.

## Round 16 — queued (user's words)
"Easy tallybooks should be the name in place of easy books"
- Rename product from "Easy Books" to the new name everywhere.
- User decisions: name exactly "EASYTALLY BOOKS". Apply to "Online and the offline installer too". Offline: "Yes, wait and include the new name in that same offline build" — i.e. the pending Round 15 offline build (v1.0.14 code + side menu) must ALSO carry the rename (app title, window title, installer name/shortcut, screens, invoices/emails branding). Keep the download link working (if the .exe file name changes, keep EasyBooksSetup.exe available too or keep that file name).
- Keep "by Hannusoft Private Limited" branding. Do not change data/licence compatibility for existing users.

## Round 17 — live domain
- App is live at https://hannusoft.com (production on Emergent). Use it as the website address everywhere it's needed: offline "Activate online" licence server (WEBSITE_URL in offline/build-settings.txt / offline build), shared invoice/payment links, emails, download/activate page links.

## Round 18 — user's request (verbatim, pasted in full by user)
Sections given by user (keep all rules exactly):
1) Invoice Generation from Dashboard: "Remove the Invoice Generation option from the main ERP sidebar/navigation menu. Display a prominent Create Invoice button directly on the main dashboard. Clicking the button should open the existing invoice creation screen immediately. Show recent invoices, total invoices, pending payments, and quick invoice actions on the dashboard. Keep invoice generation accessible directly from the dashboard without navigating through multiple ERP menus."
2) Optional Project Selection: "Make project selection conditional rather than compulsory. If the user has no projects created, completely hide the project selection field. Allow invoice creation without creating or selecting a project. If multiple projects exist, provide an optional searchable project dropdown. If only one project exists, automatically select it or allow the user to skip it. Never force the user to create a project just to generate an invoice. Project-wise accounting should work only when a project is selected. General business transactions should automatically be recorded under the general/unallocated category. All accounting, invoicing, and reporting workflows must work without project selection."
3) Bank Statement Upload – CA Client Section: "This feature must be available specifically under: CA Section → Clients → Select Client → Client Profile → Bank Statement Upload. Do not place this feature on the main dashboard or in the general accounting menu."
 A. Client-wise upload: dedicated option inside each client's profile; CA selects client first; all statements, transactions, entries and ledgers associated with that client; separate data per client; never mix clients.
 B. Formats: Excel (.xlsx, .xls), CSV, PDF, scanned PDF, JPG and PNG. "Use OCR to extract transaction details from scanned documents and images."
 C. Extract: transaction date, description, debit, credit, running balance, cheque/reference no., UTR no., bank account details; identify incoming/outgoing.
 D. Auto entries: 1 match customer/vendor ledgers; 2 match receipts with sales invoices; 3 match payments with purchase bills and expenses; 4 identify bank charges, interest, transfers, customer receipts, supplier payments, other common; 5 suggest groups and ledgers; 6 auto-create missing ledgers; 7 generate Dr/Cr entries; 8 detect duplicates, prevent duplicate entries; 9 remember approved description→ledger mappings; 10 reuse them.
 E. Auto ledger creation: only when no suitable ledger; correct group (customer, supplier, bank charges, expenses, income, other); CA can edit ledger names and groups; check existing first; no duplicate ledgers; double-entry; linked to selected client.
 F. Review before posting: change suggested ledger, category, date, description, amounts; split one transaction into multiple entries; match/link with invoices and bills; notes and supporting documents; approve individually; approve all selected; reject; edit/reverse/cancel posted entries per accounting rules. "Never silently modify posted accounting records. Maintain a complete audit trail containing the original entry, correction, user, date, time, and reason."
 G. Bank reconciliation: auto reconcile with client's bank ledger; matched/unmatched; missing and possible duplicate entries; difference statement vs ledger balance; manual reconciliation; final reconciliation report.
4) Online and offline: all bank statement features must work in both. Online: central DB, authorized CA users review/approve, real-time, multiple users with permissions. Offline: uploads without internet, read Excel/CSV/PDF/images locally, process locally, ledgers/corrections/approvals offline, local DB. Automatic Synchronization when internet available: sync offline transactions to online DB, no duplicates, keep original references, resolve conflicts safely, preserve audit logs, never silently overwrite approved records, sync status and error notifications.
5) Dashboard quick actions: Create Invoice, Record Payment, Record Expense, Recent Invoices, Recent Transactions, Pending Payments, Outstanding Receivables, Outstanding Payables, Important Accounting Alerts. "Do not display Bank Statement Upload on the main dashboard."
6) CA section structure: CA Dashboard, Clients, Client List, Client Profile, Client Accounting, Bank Statement Upload, Transaction Review, Automatic Ledger Creation, Bank Reconciliation, Client Reports. Each client independent workspace.
7) Design: "modern interface inspired by Zoho Books with the simplicity of Tally accounting workflows." Clean minimal, simple navigation, responsive, searchable dropdowns, auto-complete, inline editing, keyboard-friendly, clear validation, minimal popups, fast entry, access control.
8) Accuracy & security: double-entry, balanced vouchers, separate books per CA client, no duplicates, audit trails, preserve history, backups, validate imported statement totals and balances. "Do not automatically post uncertain or low-confidence accounting classifications without user approval."
9) Implementation: analyse existing architecture; reuse existing invoice, project, CA client, ledger, voucher, banking modules; no duplicate databases/ledger systems/workflows; integrate; test online and offline separately; test sync, duplicates, accuracy; don't disturb existing functionality.
Round 18 decisions (user):
- "Online first now; offline in a later separate round" — build ONLINE only now; offline stays frozen (do not touch the offline build/patch).
- "Keep offline standalone, no sync" — no offline↔online synchronization (section 4 sync is dropped).
- Scanned PDFs/images: "Free basic OCR" (no paid AI).
- Bank Statement Upload: "Only CA accounts, inside CA Clients → Client Profile, as you wrote".
- Bank choice (user's words): "Select bank and do all" — on Bank Statement Upload the CA first selects the bank from a list (all major Indian banks: SBI, HDFC, ICICI, Axis, Kotak, PNB, Bank of Baroda, Canara, Union, IndusInd, Yes, IDFC First, etc., plus "Other bank"), and statements from all banks must be read; use the selected bank's layout to read the file, with generic fallback for others.

## Round 19 — queued (user's words)
"Also add in main page to offline version visit www.hannusoft.in"
- Meaning (user decisions): "On the website's home page, as an "Offline version" link" to "www.hannusoft.in"; also "Just the website link in the footer". User: "It is the website where offline version of various software of our company avilable to download". Online website only (offline build stays frozen). Link opens https://www.hannusoft.in.

## Round 20 — user's request (build now)
"Mobile Header Fix: Make the website's top bar fit fully on phones, including Start Free Trial
Offline Bank Upload: Add bank statement upload and reconciliation to the offline Windows version"
- Mobile header: online website only.
- Offline: add the Round 18 Phase 2 bank statement features (CA Clients → Client Profile: bank picker, upload Excel/CSV/PDF/scanned PDF/JPG/PNG with free OCR working fully offline, review, auto ledgers, approval, reverse/reject with audit trail, reconciliation report) to the offline installer. Keep the same pattern as before: offline = frozen v1.0.14 code + existing offline patch (side menu, rename, hannusoft.com) + ONLY these bank features. No other online changes (no industries, dashboard changes, Super Admin, etc.). Standalone, no sync (user decision from Round 18). Same download link, existing licences and data keep working; publish as new offline-final-v1.0.N marked latest, then re-freeze.

## Round 21 — queued (user's words)
"Also add option to forgot password if user forget his password in online and offline both"
- Online: "Forgot password?" on login → reset link by email (Resend, Emergent-managed) → set new password; link expires; works for all users incl. CA and Super Admin.
- Offline: currently has NO login (Round 8 user decision: "No login at all, the app opens straight to the books"). User chose "B": add an OPTIONAL password the owner can switch on in the offline software (default stays no login). If forgotten, reset it offline using the licence key plus a recovery code shown once when the password is set. Works without internet. Offline build pattern unchanged: frozen v1.0.14 code + existing offline patch + Round 20 bank features + ONLY this password feature; publish as new offline-final-v1.0.N marked latest, same download link, existing licences/data keep working, re-freeze.

## Round 22 — user's request + BUG (billing-only plan)
"In online version we have one option to generate invoice only at rs 2500 it's dashboard is not working in both the industry plz make it very simple create invoice, sale register, client list with all invoice format"
- Bug: dashboard of the ₹2,500 Billing Only mode (Wholesale and Services) is not working.
- Wanted: Billing Only workspace kept very simple: Create Invoice, Sales Register, Client List, with all invoice formats (goods/service samples + 3 designs) available.
- Repro (user): seen on both hannusoft.com and preview; dashboard is "Stuck on "Loading..."" for Billing Only mode in both Wholesale and Services.
- Payments: "Yes, simple "mark paid / part paid" on each invoice".

## Round 23 — queued (user's words)
"Plz add one more industry construction and contractor"
- New industry "Construction & Contractors" on the online website (industry page, signup choice, own workspace/menu, pricing).
- User decisions: price "10000 plus gst" per year (complete ERP only, no billing-only mode). Features beyond existing project ERP: "All of the above" = BOQ with measurement-based running (RA) bills; site labour attendance and wages; TDS and labour cess on contract bills. User limits as other plans (3-8 user tier editable in Super Admin plan manager). Online only (offline stays as built).

## Round 24 — Manufacturing + Financial Analysis (user's request verbatim)
"Add a complete, simple, and user-friendly Manufacturing Module to my existing accounting software.
Do not rebuild the existing accounting system. Integrate all manufacturing functions with the existing accounting, inventory, purchase, sales, GST, ledger, voucher, and reporting modules.
1. Manufacturing Module — Include: Manufacturing Dashboard; Raw Material and Finished Goods; Bill of Materials (BOM); Production Planning; Material Requirement Planning; Production Orders; Material Issue and Return; Production Entry; Work-in-Progress (WIP); Finished Goods Receipt; Job Work; Quality Control; Scrap and Wastage Management
2. Automatic Manufacturing Workflow — Allow users to create a product, define its raw materials, plan production, issue materials, record production, and receive finished goods into stock. Automatically calculate material requirements, stock availability, production cost, wastage, and cost per unit.
3. Automatic Accounting — Automatically generate accounting and inventory entries for material issue, production, labour, overheads, finished goods, scrap, and production expenses. Integrate with existing ledgers, vouchers, GST, inventory valuation, and financial statements. Avoid duplicate entries.
4. Cash Flow, Fund Flow and Ratio Analysis — Provide integrated financial analysis across the entire software, including manufacturing, trading, purchase, sales, inventory, and accounting. Include: Cash Flow Statement (Operating, Investing and Financing Activities); Fund Flow Statement; Working Capital Analysis; Current Ratio; Quick Ratio; Debt-Equity Ratio; Gross Profit Ratio; Net Profit Ratio; Operating Profit Ratio; Inventory Turnover Ratio; Debtor Turnover Ratio; Creditor Turnover Ratio; Return on Capital Employed (ROCE); Return on Investment (ROI). Automatically calculate these reports using existing accounting data, with monthly, quarterly, yearly, and comparative analysis.
5. User-Friendly Interface — Create a separate Manufacturing section in the existing sidebar with a simple dashboard, easy forms, searchable tables, automatic calculations, and clear status tracking. Allow users to view production, stock, expenses, profitability, cash flow, fund flow, and financial ratios from one dashboard.
6. Final Requirement — Build a fully functional, integrated manufacturing system with a simple interface suitable for non-technical users. Reuse existing software components and database wherever possible. Ensure accurate accounting, inventory, costing, financial reports, and secure user permissions. The complete system should work seamlessly from raw material purchase to production, finished goods, sales, and final financial analysis."
Round 24 decisions (user):
- Offered both ways: "As a new 7th industry "Manufacturing" with its own plan; As an add-on module any business can switch on".
- Price: "₹15,000 + GST" per year for the Manufacturing plan. Add-on price not given separately — default ₹15,000 + GST, editable in the Super Admin plan manager (3-8 user tier editable too).
- Cash Flow, Fund Flow and Ratio Analysis: "Every plan with full accounting" (all industries except Billing Only).
- "Online first; offline in a later round" — offline stays frozen.
- First, include the construction double-click safety fix: two clicks at the same moment must not create two draft RA bills or duplicate attendance entries; also block future-dated measurements.

## Round 25 — queued: AI Accounting Assistant in CA Client Section (user's request, verbatim summary of every rule)
"AI Automatic Accounting & Final Accounts Module – CA Client Section. Add a new AI Accounting Assistant in the existing CA Client Section of my accounting software. Do not create a separate software or disturb existing modules."
1 Upload Documents: CA uploads multiple files per client: bank statements (PDF, Excel, CSV); purchase and sales invoices (PDF, images); Excel files and accounting data; handwritten notes and vouchers; scanned documents and receipts. "AI should read, understand, extract and organize all uploaded documents automatically using OCR and intelligent document processing."
2 Automatic Accounting by AI: identify transactions, dates, amounts, GST, narration and parties; classify income, expenses, assets, liabilities and capital; create vouchers with correct Dr/Cr; match bank transactions with invoices, payments and receipts; identify duplicate, missing, suspicious and incorrect entries; auto-create ledgers, groups and sub-ledgers; prepare journal, payment, receipt, contra, purchase and sales entries; calculate depreciation, outstanding expenses, prepaid expenses and other year-end adjustments wherever applicable; proper double-entry and accounting principles.
3 Automatic Ledger Creation: create ledgers from transaction details and existing records; check existing first to avoid duplication; options to edit ledger name, group, GST details and opening balance; change entries and classification; merge duplicate ledgers; delete or deactivate incorrect ledgers subject to accounting controls; give instructions to AI for correcting/reclassifying.
4 AI Instructions and Corrections: simple AI instruction box, e.g. "Treat all transactions of ABC Ltd. as purchases." "Classify bank charges under bank expenses." "Create a separate ledger for each customer." "Correct all entries wrongly classified as expenses." "Prepare accounts as per applicable accounting standards." AI follows instructions, updates relevant entries and explains the changes made.
5 Final Accounts Preparation: Trial Balance; Trading Account; Profit and Loss Account; Balance Sheet; Cash Flow Statement; Fund Flow Statement; Ratio Analysis; Bank Reconciliation Statement; General Ledger and Day Book; Debtors and Creditors Summary; GST Summary and applicable tax reports. "Prepare final accounts according to applicable Indian accounting principles and the client's business type."
6 Review and Approval dashboard: documents processed; entries created; ledgers created; entries requiring clarification; unmatched bank transactions; missing documents; errors and warnings; final accounts completion status. "AI should automatically process everything possible and ask the CA only about unclear or uncertain transactions. Keep all entries editable before final approval. No final accounts should be locked or submitted without CA approval."
7 Integration: directly with existing accounting engine, ledger system, voucher system, reports and CA Client Section. No duplicate accounting records or separate ledgers. Complete audit trails of AI-created, edited, approved and deleted entries. Export final accounts and reports to Excel, PDF and other existing formats.
"Main Objective: The CA should only need to select a client, upload bank statements, Excel files, PDFs or handwritten notes, and give instructions if required. AI should perform the complete bookkeeping, ledger creation, transaction classification, reconciliation and final accounts preparation automatically, quickly and accurately."
- Reuse Round 18 bank statement module and Round 24 Phase 2 cash flow/fund flow/ratios. Start after Round 24 is complete.
Round 25 decisions (user):
- AI: "Gemini 3 Flash for reading documents, Claude Sonnet 5.5 for instructions and checks" (Emergent universal key).
- Payment: "Prepaid AI credits that CAs top up". Credit price/packs not given — make them editable in Super Admin (e.g. credits per page/instruction, pack prices + GST). Top-up online via Razorpay when keys exist; until then Super Admin can add credits manually after cash/bank payment. Show balance and usage per client; stop AI work with a clear message when credits run out.
- Timing: start after Round 24 (Manufacturing + Financial Analysis) is finished and tested.
- Typical CA client ≈ 100 pages/year (user). APPROVED by user ("Plz set") default packs (editable in Super Admin): 500 credits ₹499 + GST; 2,000 credits ₹1,499 + GST; 1 credit = 1 page read, AI instruction = 2-5 credits.

## Round 26 — user's request (online)
"In retail shopkeepers business there should be expiry date of stock"
- Retail industry: stock items can carry batch + expiry date (reuse the existing Hospital pharmacy batch/expiry logic where possible, no duplicate stock system). Details to confirm with user.
Round 26 decisions (user):
- "Simple: one expiry date per item, no batch numbers".
- POS: "Block selling expired stock, and sell the nearest-expiry batch first automatically" — with one date per item there are no batches, so: block selling any item whose expiry date has passed (clear message on POS). Nearest-expiry-first is not applicable without batches.
- Near-expiry alerts on dashboard: 30 days before expiry (plus expired list).
- "Yes, compulsory for all items" — expiry date is required when creating/editing any Retail stock item. Existing Retail items without a date: must not break; show them in a "needs expiry date" list and ask for the date when next edited or sold.
- Retail industry only, online only. Reuse existing stock/item screens; no duplicate stock system.

## Round 27 — 7 new features (user's request, verbatim rules)
"Add 7 New Features to My Existing Accounting Software. I already have a working Accounting Software. I want to add the following features without disturbing any existing functionality, database, or accounting records."
1. Bulk GSTIN Fetching: "Allow copy-pasting multiple GSTIN numbers at once. Automatically fetch and verify party details. Provide classification options: Client, Vendor, or Both. Allow bulk saving and prevent duplicate entries."
2. Party Block / Unblock: "Add Block / Unblock options in Party Master. Blocked parties should not be allowed in any new voucher or financial transaction. Only authorized users should be able to unblock parties. Maintain block/unblock history."
3. Bank Statement Upload: "Add an Instruction Box before uploading the statement. Allow users to provide instructions for transaction identification, categorization, and reconciliation. Integrate with the existing bank reconciliation system."
4. CA Client Financial Reports: "Add Day-Wise, Week-Wise, Month-Wise, and Custom Date Range reports. Provide P&L, Balance Sheet, Trial Balance, Ledger, Receivables, and Payables reports. Allow Email and WhatsApp sharing in PDF/Excel format. Add automatic daily, weekly, and monthly report scheduling. Maintain report sending history."
5. Automatic TDS Warning in Payment Voucher: "Automatically check TDS applicability whenever a payment is entered. Check individual and financial-year cumulative payment thresholds. Identify applicable TDS section, rate, and PAN conditions. Display a warning if TDS deduction is applicable. Provide options to Deduct TDS, Proceed Without TDS (with reason/approval), or Cancel. Automatically calculate TDS and create necessary accounting entries after confirmation. Keep TDS rates and thresholds configurable according to applicable Indian tax laws."
6. Automatic GST & TDS Return Preparation with JSON Export: "Automatically prepare GSTR-1, GSTR-3B and other applicable GST returns. Automatically prepare TDS returns such as Form 24Q, 26Q and other applicable forms. Generate portal-compatible JSON files for uploading directly to the GST and Income Tax portals. Provide period-wise return preparation, data validation, error detection, preview, and download options. Maintain return preparation history and update statutory formats as required."
7. Bulk Data Import & Complete Accounting Software Migration: separate option "Import Existing Accounting Data"; migrate complete data from other software; bulk upload via Excel, CSV and other formats; ready-made Excel templates; import Company Details, Party/Customer/Vendor Masters, GSTIN and PAN, Ledger Masters, Opening Balances, Sales and Purchase, Receipt and Payment, Journal, Debit/Credit Notes, Bank Transactions, Stock and Inventory, Previous FY Data, Outstanding Receivables and Payables; automatic column mapping and conversion; detect duplicates, missing info, incorrect entries; import preview with errors before final upload; correct errors and re-upload failed records; keep original voucher numbers, dates, GST details, ledger references wherever possible; verify opening balances and trial balance after migration; final summary of successful, failed, skipped; complete import history and rollback where safely possible. "IMPORTANT: Ensure that migrated data maintains accounting accuracy, GST accuracy, ledger balances, and historical transaction references."
GENERAL: "Do not create a new accounting software. Only enhance my existing software. First understand the existing project and database. Integrate all 7 features into their respective existing modules. Do not delete or modify existing accounting records. Maintain the current design and functionality. Ensure proper security, data validation, backup, and testing before implementation."
- Start after Round 26 is finished. Online only unless user says otherwise.
Round 27 decisions (user):
- Bulk GSTIN: "Free: fill state and PAN from each GSTIN, plus details already saved (as today), and verify the GSTIN format" (no paid lookup).
- Scheduled reports: "Automatic by email and WhatsApp" — email via Resend (Emergent-managed); WhatsApp automatic sending via Twilio WhatsApp (user's own Twilio account and keys, to be requested via secure secrets when needed). Until keys are added, WhatsApp falls back to a one-tap share button and the schedule sends email only, with a clear note.
- TDS returns: "A ready file in the government's format, plus steps to validate it with the free tool and upload" (NSDL/Protean RPU-compatible text format for 24Q/26Q; validate with FVU; GST returns as portal JSON).
- Order: "Party block/unblock, TDS warning and bulk GSTIN (quick wins), then the rest" — Phase A: features 2, 5, 1. Phase B: 3, 4. Phase C: 6. Phase D: 7.
- "Online first, offline in a later round."
- UPDATE (user's words): "FOR WHATS APP AND EMAIL EVERY CA OR CLIENT SHOULD USE TO ADD THEIR OWN ACCOUNT"
  - Each business (CA firm or client) connects its OWN email and WhatsApp in Settings, used for sharing and scheduled reports (feature 4) and other business messages to their customers/clients:
    - Email: own sending account (Gmail / Outlook / Zoho or any SMTP: host, port, email, app password), with a "Send test email" button.
    - WhatsApp: own WhatsApp Business API account (Twilio or Meta WhatsApp Cloud API credentials), with a "Send test message" button.
  - Credentials stored encrypted per business, never shown back in full, only editable by that business's admin.
  - If a business hasn't connected its own accounts: email and WhatsApp sharing fall back to one-tap share (open mail app / WhatsApp link) and schedules show "connect your email/WhatsApp to send automatically".
  - The platform's own email (Resend) stays only for system emails: password reset, licence keys, invoices for Hannusoft plans.
  - No platform Twilio account is needed.

## Round 28 — HANNUSOFT COMPLETE ACCOUNTING ERP UPGRADE MASTER PROMPT (queued; start after Round 27 is finished)
User's goal (verbatim): "Upgrade my existing cloud-based accounting software into an advanced, AI-powered, all-industry Accounting ERP that aims to offer more comprehensive functionality, automation and usability than Tally and BUSY."
Rules (verbatim): "Upgrade my existing software only. Do not create a separate application. Preserve all existing working modules, features, database records and accounting workflows. First inspect the complete source code, database, technology stack and application architecture. Do not change the existing technology unnecessarily. Do not remove, replace or break existing functionality. Integrate all new features with the existing accounting engine and database. Implement actual working features, not just UI designs or demonstrations."
Sections requested (user's lists):
1 ADVANCED ACCOUNTING: double-entry; automatic ledger creation; ledger groups and subgroups; payment, receipt, contra, journal; sales and purchase; credit/debit notes; recurring vouchers; cost centres and cost categories; bill-wise outstanding; multi-currency; bank reconciliation; voucher numbering and approval; voucher editing, cancellation and reversal; complete audit trail; automatic year-end closing; trial balance, day book, cash book, bank book.
2 AI AUTOMATIC ACCOUNTING: uploads (bank statements PDF/Excel/CSV, purchase and sales bills, scanned invoices and photos, handwritten notes, expense receipts, Excel data); extract, identify parties/ledgers, suggest ledgers/groups, Dr/Cr, voucher types, GST treatment, duplicates, bank reconciliation, draft vouchers, explain entries, edit/correct/approve, post approved; keep source docs, confidence scores, approval history; "Never automatically post uncertain transactions."
3 ADVANCED GST AND TAXATION: GSTIN-wise accounting; GSTR-1, GSTR-3B; GSTR-2B reconciliation; ITC matching and reversal; HSN/SAC management; GST liability reports; e-invoice integration; e-way bill integration; GST notices and compliance; TDS and TCS; income tax computation and authorised filing integration. "Use authorised APIs and require approval before statutory filing."
4 ADVANCED INVENTORY: multiple warehouses/godowns; batch and serial tracking; expiry; barcode and QR; multiple units and conversions; FIFO and weighted average; stock transfers; stock adjustment; physical verification; reorder alerts; negative-stock controls; stock ageing; item-wise profitability.
5 COMPLETE MANUFACTURING: BOM; multi-level BOM; production orders; raw material planning; issue and consumption; WIP; finished goods; scrap/wastage; labour and overhead costing; machine costing; job work; production costing; standard vs actual costing; production variance analysis; integrated with inventory and accounting.
6 SALES AND PURCHASE ERP: quotation; sales order; delivery challan; sales invoice; purchase requisition; PO; goods receipt; purchase invoice; debit/credit notes; comparative quotations; multiple invoice formats; invoice preview; manual invoice numbering; edit and cancellation controls; customer and supplier management; credit limits and payment reminders.
7 PROJECT ACCOUNTING: project-wise income/expenses; budgets; project P&L; material and labour costing; billing; outstanding; profitability; budget vs actual; project cash flow; "Project selection must be optional for businesses that do not require projects."
8 ADVANCED FINANCIAL REPORTS: P&L; balance sheet; cash flow; fund flow; trial balance; ratio analysis; comparative statements; receivable and payable ageing; budget vs actual; project profitability; inventory valuation; manufacturing cost reports; financial forecasting. "Every report must support custom dates, filters, Excel/PDF export, printing and drill-down to vouchers."
9 CA PRACTICE MANAGEMENT: CA firm dashboard; client master; client-wise accounting; document repository; GST compliance; ITR preparation and filing workflow; TDS returns; tax audit; statutory audit; assignment management; staff allocation; compliance calendar; due-date reminders; client portal; fee management; working papers and audit documentation; strict client-wise data separation and permissions.
10 ALL-INDUSTRY ERP: trading; manufacturing; construction; real estate; retail; wholesale; service; transport; healthcare; education; hospitality — all on the same central accounting engine.
11 AI BUSINESS ASSISTANT (conversational): e.g. "What is my monthly profit?" "Which customers have overdue payments?" "What is my GST liability?" "What is my current stock value?" "Which products are generating losses?" "Show project-wise profitability." "Prepare monthly financial reports." Answers use authorised company data with links to underlying records.
12 CLOUD AND OFFLINE: automatic cloud sync; secure offline transactions; offline queue; auto sync after internet restoration; duplicate prevention; conflict detection/resolution; sync logs; automatic backup and recovery; "Never silently overwrite conflicting accounting transactions."
13 MODERN UI: modern dashboard; simple sidebar; quick-create buttons; global search; keyboard shortcuts; customisable dashboard; light and dark themes; responsive mobile; fast voucher entry; customisable columns; saved filters; user-based permissions. "Make it simple for ordinary business owners and powerful for professional accountants."
14 SECURITY AND ADMINISTRATION: multi-company isolation; role-based access; user-level permissions; approval hierarchy; two-factor authentication; secure API authentication; encryption; complete audit logs; login history; backup monitoring; disaster recovery; subscription and licensing management.
15 TECHNICAL: retain existing stack; modular architecture; reliable DB transactions, documented APIs, background processing, backward-compatible migrations.
16 TESTING: debit-credit equality; trial balance; balance sheet; P&L; GST; stock valuation; manufacturing costing; project profitability; multi-company security; offline sync; concurrent transactions; backup/restore; permissions; performance and regression. "Never release untested accounting features."
17 PROCESS: PHASE 1 complete audit; 2 accounting engine and UI; 3 AI automatic accounting; 4 GST and taxation; 5 inventory and manufacturing; 6 sales, purchase and project ERP; 7 CA practice management; 8 AI BI and advanced reports; 9 cloud/offline sync and mobile; 10 security, testing and production deployment. "After every phase, provide a working demonstration, completed-feature report and testing results."
FINAL: "Do not merely create a prototype, dashboard or design. Implement real, functional modules in my existing application. Preserve the existing accounting database and workflows. Avoid duplicate modules and unnecessary rewrites. ... Upgrade the existing Hannusoft software step by step without disrupting existing customers or their accounting data."
- Phase 1 deliverable: a gap report (already built vs partly built vs missing) for every item above, written to /app/memory/product/gap-report.md, before building anything new. Many items already exist from Rounds 1–27.
Round 28 decisions (user):
- Offline: "Keep offline standalone, no sync" — section 12 sync is dropped; offline stays frozen.
- Statutory APIs: "Prepare portal-ready files and reports now; add live API filing later when you have a GSP account" (e-invoice JSON, e-way bill JSON, GSTR-2B import from portal file, ITR working; no live GSP/ERI API now).
- 2FA: user answered "OTP by email; No two factor login ignore it" → do NOT build 2FA now.
- Timing: "Pause the current round and start now" — bring Round 27 Phase B work to a safe, stable state first (nothing half-written), then start Round 28 Phase 1 audit.
- Next steps (user): "First run the short final test of the paused round, so you can Redeploy it, then start Phase 2". Phase 2 order: "Both together" (accounting engine items AND screen items from gap-report.md, built side by side).
- Theme (user's words): "Don't use dark theme I like existing theme do rest" — NO dark theme; keep the existing light theme exactly. Build everything else in Round 28.

## Round 28 Phase 3 — user's request (build now)
"Phase 3 AI Upgrade: Bring AI document reading to every business's own books, with GST suggestions
Ask Your Books: Give owners a chat that answers questions like monthly profit, with links to records"
- Reuse the existing CA AI Accounting Assistant engine (Round 25) for every full-accounting business on its own books (not Billing Only unless it has invoices only — keep Billing Only out). Same review/approval rules: never auto-post uncertain entries; audit trail.
- GST suggestions on AI entries: suggest GST rate, CGST/SGST vs IGST, ITC eligibility, HSN/SAC, RCM where applicable; user confirms.
- Ask Your Books: chat answering from the business's own authorised data only (examples from master prompt: monthly profit, overdue customers, GST liability, stock value, loss-making products, project-wise profitability, prepare monthly financial reports), each answer with links to the underlying records. Read-only (no posting from chat). Respect user permissions and company isolation.
- Defaults (E1): Gemini 3 Flash reads documents; Claude Sonnet 5.5 answers chat questions (same as Round 25 choices). Uses the same prepaid AI credits system — credits now held per business for owners (CA firms keep theirs); chat question = 1 credit (editable in Super Admin).
- Also fix the Phase 2 control gaps: accountants' reversals go through approval; a reversal cannot be reversed; re-open keeps manually locked years locked; re-closing gets a fresh closing number.

## Round 28 Phase 3b — AI Bulk Bill Processing (queued; start after Phase 3 is reported)
User's words (verbatim rules): "Also add advanced AI Bulk Bill Processing System. Allow users to upload hundreds or thousands of bills in one batch. Support bulk upload of PDF files, scanned documents, photographs, handwritten bills, ZIP folders and multiple files together. AI should automatically separate individual bills, including multiple bills contained in one PDF. Read and process every bill independently. Automatically identify purchase bills, labour bills, job work bills and other vendor expense bills. Extract vendor name, GSTIN, address, invoice number, invoice date, taxable amount, GST rate, CGST, SGST, IGST and total amount from every bill. Automatically identify existing vendor and expense ledgers or suggest new ledger creation. Apply vendor-wise previously approved ledger mapping. Prepare the correct accounting voucher for every bill. Automatically identify GST and non-GST transactions. Detect duplicate invoices across the current batch and previously posted transactions. Identify unreadable, incomplete, suspicious or mismatched bills and move them to an exception queue. Display processing progress with total uploaded, processed, pending, approved, rejected and failed bills. Allow users to review and approve bills individually or select multiple bills for bulk approval. Provide bulk posting of approved accounting vouchers. Allow bulk editing of ledger mapping, voucher dates, cost centres and project allocation. Automatically attach each original bill to its respective accounting voucher. Provide batch-wise processing reports and downloadable error reports. If processing is interrupted, resume from the last successfully processed bill without creating duplicate entries. Maintain complete batch-wise audit history, user activity and posting logs."
BULK PROCESSING DASHBOARD: "Batch ID and upload date. Total files uploaded. Total individual bills identified. Successfully extracted bills. GST bills and non-GST bills. Duplicate bills. Bills requiring manual verification. Ready-to-post bills. Successfully posted vouchers. Failed or rejected bills."
"IMPORTANT AI INSTRUCTION: Do not merely upload multiple files and process them one by one manually. Build an intelligent bulk-processing engine that automatically reads, classifies, extracts, validates, maps ledgers, prepares accounting entries and processes the entire batch. The system must support background processing, parallel OCR/AI processing, large batch handling, automatic retry and error recovery. Never silently discard a bill or post uncertain accounting entries without the configured approval rules."
- Defaults (E1): available wherever the AI document reading is (CA client profile and every full-accounting business). Reuse the Round 25/Phase 3 AI engine, credits (1 credit per page), approvals and audit trail — no duplicate engine. Show estimated credits before starting a batch; pause the batch (resumable) when credits run out. Online only.

## AI model change — user's words (applies to ALL AI, now)
"Use Claude 5 .5 ai for every kind of ai work"
- Use Claude Sonnet 5.5 (Emergent universal key) for every AI task: document reading (Round 25 CA assistant, Phase 3 business AI reading, Phase 3b bulk bills), instructions, checks, GST suggestions and Ask Your Books chat. Replaces Gemini 3 Flash everywhere. Free OCR for the bank-statement module (Round 18) stays as is.

## AI decision — FINAL (supersedes "AI model change" above and Round 25/Phase 3 model + credit choices)
User asked: "Can we use it without ai can it be free system". Decisions: "Fully free only, removing paid AI completely"; handwritten notes and bad photos: "They go to the review queue for manual entry".
- No paid AI / LLM calls anywhere (no Claude, no Gemini, no universal key usage).
- Document reading everywhere (CA AI Accounting Assistant from Round 25, Phase 3 business document reading, Phase 3b bulk bills) uses the free local OCR + rule-based extraction already used by the bank-statement module (GSTIN/invoice no./date/amount/GST patterns, Excel/CSV column mapping, page-wise splitting of multi-bill PDFs), plus remembered vendor→ledger mappings, duplicate checks, GST vs non-GST, exception queue, review/approval and audit trail.
- Handwritten notes, unreadable or low-confidence bills → review queue for manual entry (never discarded, never auto-posted).
- CA "instructions" box: rule-based instructions in simple fixed forms (like the bank instruction box), with a preview of how each rule was understood. No free-text AI.
- Ask Your Books → free "Quick Answers": fixed question buttons (monthly profit, overdue customers, GST liability, stock value, loss-making products, project-wise profitability, monthly financial report), each answer computed from the books with links to records.
- Remove AI credits: hide credit packs, balances, top-up and Super Admin AI credits screens; keep past credit records in the database untouched (no deletion), just unused. Rename "AI Accounting Assistant" to "Smart Accounting Assistant" (or similar) so customers aren't told it's AI.
- GST suggestions: from GSTIN state code, vendor's past approved bills and configured HSN/SAC rates; user confirms.

## Round 28 Phase 3c — GSTR-2A / 2B reconciliation (queued; after Phase 3)
User's words: "Also add gstr 2A, 2b reconciliation"
- No GSP/API (Round 28 decision): user downloads GSTR-2A and GSTR-2B from the GST portal (JSON or Excel) and uploads it per month/quarter; free parsing, no AI.
- Match against purchase vouchers/bills by supplier GSTIN + invoice number + date + taxable/tax amounts, with small tolerance; results: matched, mismatched (amount/date/number), in 2A/2B but not in books, in books but not in 2A/2B, duplicates.
- Show ITC available vs claimed, ITC to reverse/defer, supplier-wise summary; actions to link manually, accept, flag supplier for follow-up; Excel/PDF export; history per period; audit trail. Never change posted entries silently.
- Available on full-accounting plans and CA client profiles. Online only.

---
## Round 29 — GSTR-2A / GSTR-2B Reconciliation (START NOW)
User's words: "Also add gstr 2A, 2b reconciliation" and "Start 2A 2b reconciliation also add in approval section client wise also"

Agreed scope (online first; offline stays frozen standalone, no sync; fully free, no paid AI):
- Upload GSTR-2A or 2B downloaded from the GST portal (JSON or Excel) per month/quarter.
- Auto-match against existing purchase bills/vouchers by supplier GSTIN, invoice number, date, taxable value and tax. Status per bill: matched, mismatched (amount/date/number), in 2A/2B but missing in books, in books but missing in 2A/2B (supplier not filed), duplicate.
- ITC summary: available vs claimed, to reverse/hold; supplier-wise summary for follow-up.
- Actions: manual link, accept, flag supplier, export Excel/PDF, history per period. Audit logged.
- Available for full-accounting plans and in CA Clients → Client Profile.
- NEW: Add 2A/2B reconciliation items into the Approval section, client wise — a CA sees pending 2A/2B approvals grouped per client business. Reuse existing approval workflow; nothing posts to books without approval.
- Reuse existing accounting, purchase, GST and ITC data; do not duplicate; preserve existing records. Light theme only.
- Bulk bill processing (Phase 3b) comes after this round.

---
## Round 30 (NEXT ROUND — after Round 29) — Stock movement between locations
User's words: "Also add in stock, movement of stock recording in factory to godown vise versa"
- Record stock transfers between locations (factory → godown and godown → factory) inside the existing Stock module; integrate with existing inventory, manufacturing and reports; do not duplicate; preserve existing records. Online first.
- User decision: "Option to add many places with name" — businesses can add any number of named locations (factories, godowns, etc.); transfers record from-location → to-location.

---
## Round 31 (AFTER Rounds 29 & 30 are tested online) — Offline software update
User's words: "Also update all changes in offline software also"
- Bring all new online changes into the standalone offline Windows app (still no sync, works fully offline, free/local only): free Smart Accounting (local OCR/rules, Quick Answers, manual review queue), GSTR-2A/2B reconciliation with client-wise approvals, multi-location stock transfers, and other online rounds since offline-final-v1.0.29.
- Preserve existing offline licences, data, trial and optional password. Build a new release offline-final-v1.0.30+ via the existing GitHub workflow; test offline with outside internet blocked.

---
## Round 32+ (QUEUED — after Round 30 stock transfers; before/with Round 31 offline update) — CA Membership, Trial, 5-Year Free, Migration, Share & Earn
The user pasted a long spec, "COMPLETE SOFTWARE UPGRADE & CORRECTION PROMPT". It covers:
1. CA client deletion, which needs Super Admin approval.
2. One 30-day trial per CA Membership ID.
3. A five-year free subscription, assigned only by Super Admin, for online and offline.
4. One membership = one subscription, covering all clients.
5. Strong CA registration: email + mobile OTP, CAPTCHA, rate limit, duplicate detection, audit. Super Admin can create memberships manually for offline.
6. A Super Admin CA Membership dashboard with filters.
7. One-click migration from Tally ERP/Prime, BUSY, Marg, Excel/CSV/XML/JSON. It includes automatic mapping, validation, a backup, rollback, trial-balance reconciliation, migration history, and a home + dashboard banner reading "SWITCH TO OUR SOFTWARE – IMPORT YOUR COMPLETE ACCOUNTING DATA IN ONE CLICK."
8–12. Share & Earn referrals:
   - Referral code, link, QR, and WhatsApp/email/social sharing.
   - 100 credits (₹1,000) only after a referred user's PAID subscription is activated. Trials and five-year free plans earn zero. Refunds reverse the reward. One reward per new membership. No self-referrals.
   - A wallet. Redeem to a bank account (encrypted, masked) with a request ID and credits locked. A 48-hour deadline with overdue alerts.
   - A Super Admin claims & payout dashboard with the full status list, UTR recording, and retry/restore of credits.
13. Home page sections: Start Free Trial, Switch to Our Software, Share & Earn.
14–15. Database constraints, audit logs, and the full 23-point test list.
16. Preserve everything; no new app; no data reset; safe migrations.
Standing decisions still apply: all "AI" mapping is FREE rule-based only (no paid AI); the light theme stays.
USER DECISIONS: (1) "email otp only" — email OTP at registration now, mobile OTP later (keep mobile unique-validated). (2) Payout: finance team pays manually by NEFT/UPI and records UTR in Super Admin — no payout API. (3) Bank ownership verified manually by Super Admin — no verification API. Offline stays standalone, no sync: Super Admin issues 5-year free offline keys from the CA membership record; offline licences are bought on hannusoft.com so referral credits are tracked online.

### Round 32 — START NOW. Phase A first = item 1, CA Client Deletion with Super Admin approval
The user re-sent this item on its own, so it goes first:
"Add a Delete Client option in the CA Client Section. CA users can only submit deletion requests. Permanent deletion or archival requires Super Admin approval. Super Admin should have Approve/Reject options. Until approval, the client must remain accessible. Record client ID, CA Membership ID, reason, request date, approval status and administrator details. Notify the CA about the decision. Follow applicable data retention requirements."
After Phase A is tested, continue with the other Round 32 items in phases (trial/membership/5-year free/registration/dashboard → migration → Share & Earn/wallet/payouts → home page). Report after each phase.

### Round 32 Phase B (next after Phase A) — Correct the 30-day free trial (user re-sent verbatim)
"Only one 30-day free trial per CA Membership ID. The email used during original CA registration must be the primary verified registration identity. Trial starts only once upon CA membership activation. Creating multiple clients must not generate additional trials. Deleting and recreating clients must not reset the trial. Changing the registered email must not generate another trial. All clients under one CA membership must use the same subscription. Maintain permanent trial history to prevent misuse. Example: One CA creates 100 clients, but receives only one 30-day free trial."
- USER DECISION (existing CAs on production): "Keep their earliest trial date and apply it to all their clients". When the fix goes live, each existing CA membership keeps the earliest trial start date among its client businesses, and that single trial (and expiry) applies to all its clients. Paid subscriptions already bought stay untouched.
- Phase A DONE (client deletion). START Phase B now: trial correction + one membership/one subscription + 5-year free (Super Admin assigns by hand per the user's spec; "not automatic for every CA") + Super Admin CA Membership dashboard. Then registration security (email OTP only).
- USER DECISION (5-year free eligibility): "any ca having valid membership number". Any CA with a valid ICAI membership number is eligible. The CA enters the number, and Super Admin checks it and grants the 5-year free plan; it's still not automatic. One benefit per membership number, with duplicates blocked.
- USER GOAL for 5-year free CAs (use in the Share & Earn phase): "Both". Free CAs should bring their paying business clients onto EASYTALLY BOOKS and also refer other CAs. Rewards still follow the approved rule: 100 credits only when the referred user buys a PAID plan; trials and 5-year free plans earn zero.

### Round 32 Phase C (after Phase B) — One-click accounting data migration (user re-sent the full text; verbatim key points)
- Prominent option on the website home page AND the software dashboard: "SWITCH TO OUR SOFTWARE – IMPORT YOUR COMPLETE ACCOUNTING DATA IN ONE CLICK."
- Sources: Tally ERP and Tally Prime, BUSY Accounting, Marg ERP, other supported software, plus Excel, CSV, XML and JSON files.
- What to import: company details and financial years; ledgers and groups; debtors and creditors; opening balances; all vouchers (sales, purchase, payment, receipt, journal, contra); GSTIN, GST rates and HSN/SAC; stock groups and items; inventory balances and stock movements; units, batches and godowns (map godowns to the new named Stock Locations); bank accounts and reconciliation data; cost centres; manufacturing records; outstanding receivables and payables; invoice details and historical references.
- Automatic mapping (FREE rule-based only, no paid AI): identify the source software; map ledgers, groups, voucher types and GST; detect duplicates, incorrect entries and missing info; create missing ledgers after validation; preserve original voucher numbers and dates.
- Steps: select source → upload → analyse → auto-map → show errors and missing details → manual corrections → summary → "Import All Data" → confirmation report.
- Safety: automatic backup first; never overwrite without approval; prevent duplicate vouchers; verify debit and credit totals; reconcile opening balances and trial balance; difference reports; rollback; full migration history.
- "Use officially supported export formats and documented integrations. Do not claim compatibility with unsupported proprietary backups."
- USER DECISION (migration test data): "build from Tally's official XML format". The user uploaded a raw Tally Prime company data folder (company 010005, saved at /app/memory/product/samples/tally/010005.zip). That is Tally's private binary format, so do NOT build a reader for it. Instead:
  - Build the import from Tally's official XML export (All Masters + Day Book).
  - Show an in-app guide on the migration screen: Open the company in Tally Prime → Alt+E Export → Masters → All Masters → format XML (Data Interchange) → Export; then Alt+E → Transactions → Day Book, full date range, XML → Export; then zip and upload both files.
  - If someone uploads a raw Tally data folder, show a friendly message telling them to export XML instead.
- USER CLARIFICATION (migration sources): "any software wether tally, busy, marg etc".
  - Build ready-made importers for each one's official exports: Tally (XML), BUSY (Excel/XML export), Marg (Excel export).
  - For ANY other software, provide a generic Excel/CSV/XML/JSON importer with column mapping: auto-detect and suggest column matches, the user confirms or edits, and the mapping is saved for reuse.
  - Show export guides on the migration screen for Tally, BUSY and Marg.
- START NOW, user request: "Data Migration: Build one-click import from Tally, BUSY, Marg and Excel with backup and rollback". Build Round 32 Phase C (the migration section above, including all the user clarifications). Registration security comes after this.

### Round 32 Phase D (after Phase C migration and registration security) — Share & Earn Super Admin payouts + home page (user re-sent verbatim)
SUPER ADMIN – separate dashboard "SHARE & EARN – CREDIT CLAIMS & PAYOUT MANAGEMENT".
- Columns: 1 Redemption Request ID, 2 User Name, 3 CA/User Membership ID, 4 Registered Email, 5 Registered Mobile, 6 Total Credits Available, 7 Credits Requested, 8 Payable Amount, 9 Account Holder Name, 10 Bank Name, 11 Bank Account Number, 12 IFSC Code, 13 Branch Name, 14 Bank Verification Status, 15 Request Date and Time, 16 Expected 48-Hour Deadline, 17 Redemption Status, 18 Payment Reference/UTR, 19 Actual Payment Date, 20 Responsible Super Admin/Finance Executive.
- "Only authorised administrators should access full bank account details."
- Actions: View Claim, Verify Bank Details, Approve Claim, Reject with Reason, Initiate Bank Transfer, Record UTR, Mark Paid after verification, Retry Failed Payment, View Redemption History. Payouts are manual: NEFT/UPI paid by the finance team outside the app, then the UTR is recorded; no payout API.
- Statuses: Submitted, Verification Pending, Under Review, Approved, Payment Processing, Paid Successfully, Rejected, Payment Failed, Overdue.
- Filters: user, membership ID, date, amount, status.
WEBSITE HOME PAGE — three prominent sections:
A. Start Your Free Trial — new eligible users register and start their applicable trial.
B. Switch to Our Software — "Already using Tally, BUSY or other accounting software? Import your complete accounting data and switch easily." with a Start Migration button.
C. Share & Earn — "Refer new paid subscribers and earn 100 credits worth ₹1,000 for every successful referral." with a Join Share & Earn button.
"Public visitors can see the programme, but only eligible logged-in members can access their wallet and referral earning features."
- USER CORRECTION (migration banner): "remove it from the dashboard keep it only side column". Remove the big "SWITCH TO OUR SOFTWARE – IMPORT YOUR COMPLETE ACCOUNTING DATA IN ONE CLICK" banner from the software dashboard. Keep the import option only in the side menu (sidebar). The website home page section stays as planned.

---
## Round 33 — START NOW. Change who approves client deletion
User's words: "client deletion request should be approve by admin of that account not by superadmin by usng its login password"
- Change Round 32 Phase A: a client deletion request is approved or rejected by the Admin of that CA account (the CA firm's own admin user), NOT by the Super Admin.
- The Admin confirms by re-entering their own login password before approving. A wrong password means no approval.
- Remove the Super Admin approve/reject step for client deletions. The Super Admin may still see the list read-only for audit.
- Keep everything else: Archive or Permanent delete, the 8-year retention copy, Restore for archived clients, audit logs, notice to the requester, and the client staying usable until approval.
- If the requester is the Admin themselves, they confirm with their password.

### Round 32 Phase D-1 (queued after Round 33) — Share & Earn referral programme + wallet (user re-sent verbatim)
Where: main website home page, online software dashboard, offline software dashboard ("with online synchronisation when connected" — see the open decision below).
Eligibility: "Only verified registered CA members and active subscribed users can access the referral earning facility. Free trial users cannot earn or redeem referral rewards. Five-year free CA members may access the referral facility, but their referrals must qualify through paid subscription conversion."
Features: unique referral code, unique referral link, QR code, WhatsApp sharing, email sharing, social media sharing, copy referral link, referral tracking.
Reward: 100 credits per successful referral; 1 credit = ₹10; 100 credits = ₹1,000.
Strict conditions:
1. Credits only when a new referred user purchases and activates a PAID subscription.
2. This applies to both online and offline paid software.
3. Free trial registration earns zero.
4. Using a 30-day trial earns zero.
5. Receiving the five-year free plan earns zero.
6. If a trial user later buys a paid plan, the original referrer gets 100 credits.
7. Failed, pending, cancelled, refunded or disputed payments don't qualify.
8. Refunds reverse or adjust the reward.
9. Only one reward per unique new membership.
10. Extra companies, clients or installations earn nothing.
11. Self-referrals and duplicate referrals are blocked.
12. The original referral attribution is kept permanently.
Payments counted as "paid": Razorpay is not configured yet, so manual payments recorded by Super Admin (Extend / offline licence sale) count as paid activation; Razorpay payments count once it's enabled.
Dashboard and wallet: referral code, referral link, total referrals, successful, pending, paid conversions, total credits earned, total amount earned, redeemed credits, available credits, redemption history. Total Reward Value = Total Credits × ₹10. A credit wallet with full transaction history; "Users cannot edit their own credit balance."

---
## Round 34 — START NOW: Secure CA Registration + Share & Earn (Phases D-1 and D above)
User's words: "Secure CA Registration: Add email OTP sign-up with CAPTCHA and duplicate email, mobile and ICAI checks" and "Share & Earn: Build referral codes, QR sharing, wallet and NEFT/UPI payout claims for CAs"
Part 1, registration security (from the Round 32 spec):
- Email OTP only; mobile OTP comes later, but mobile numbers must be unique.
- CAPTCHA built into the app, with no outside account needed.
- Registration rate limiting.
- Duplicate checks on email, mobile and ICAI number.
- Strong passwords with secure hashing, secure sessions, and password recovery.
- Audit of registration date, device and IP.
- Super Admin's manual offline memberships keep the same duplicate checks.
Part 2, Share & Earn: build Phase D-1 (referrals and wallet) and Phase D (Super Admin claims and payout dashboard, plus the three home page sections), exactly as written above. Defaults, since the user did not answer these:
- Offline software shows the CA's referral code and QR, with a button that opens the online wallet on hannusoft.com. There is NO sync, and offline stays standalone.
- Only the Super Admin sees full bank details and handles payouts; a Finance Executive role can come later.
- Payouts are manual (NEFT/UPI, then the UTR is recorded), and bank details are checked by hand.
- Super Admin sets the minimum number of credits that can be redeemed.

---
## Round 31 update — user re-confirmed (run right AFTER Round 34 is tested)
User's words: "now do all updates in offline software as it is in online software"
- Bring every online change since offline-final-v1.0.29 into the standalone offline Windows app, the same as online:
  - Free Smart Accounting
  - GSTR-2A/2B reconciliation with client-wise approvals
  - Stock locations and transfers
  - CA client deletion approved by the firm Admin with password
  - One trial per CA membership
  - 5-year free offline keys
  - Data migration from Tally, BUSY, Marg and Excel, with backup and undo
  - The Share & Earn referral code and QR, with a button to open the online wallet
  - All fixes
- Offline stays standalone with NO sync. Online-only items stay online: email OTP sign-up, CAPTCHA, the referral wallet and payouts, and Super Admin.
- Preserve existing offline licences, data, the trial and the optional password.
- Build a new release offline-final-v1.0.30 or later through the GitHub workflow, and test it offline with internet blocked.
- START NOW, user request: "Offline Software Update: Bring every new online feature into the Windows installer as a new release". Build Round 31 as written in the "Round 31 update" section above. Rounds 29 through 34 are now live on hannusoft.com. Prepare the offline patch and GitHub workflow for offline-final-v1.0.30, and tell me the exact steps the user must take (Save to GitHub, run workflow).

---
## Round 35 — START NOW: restore the old registration method
User's words: "Plz update old method to register on site remove captcha code and send code on email restore old one"
- On the website sign-up, REMOVE the CAPTCHA picture and the email OTP "Send code" step. Restore the old direct sign-up: fill in the details, then Start Free Trial creates the account straight away.
- Keep the protections that the user doesn't see:
  - Duplicate email, mobile and ICAI checks, which the one-trial-per-CA rules need.
  - Permanent trial history.
  - The registration audit record.
  - Rate limiting in the background.
  - Secure password hashing.
- Existing accounts and the forgot-password flow are unaffected.
- Offline is unaffected (it has no sign-up).
- After this, Rounds 32–34 rules still apply. Do not change anything else.

---
## Round 36 — START NOW: new EASYTALLY BOOKS logo (trademark)
User's words: "Use this logo as trademark"
Logo URL: https://customer-assets-m6fa6gv7.emergentagent.net/job_bharat-books-10--8pob58tc/artifacts/86b5cd370c86763d_IMG_5202.jpeg
- The logo shows an open blue book with green growth bars and a tick, "Easytally®" (Easy in navy, tally in green) and a navy "Books" pill, as a rounded app-icon square. It is a JPEG with a black outer corner area.
- Use it as the product logo/trademark everywhere the EASYTALLY BOOKS mark appears:
  - Website header and footer
  - Login and sign-up pages
  - App sidebar
  - Browser favicon
  - Branded invoices/PDF headers where the product brand appears
  - Download page
  - Offline Windows app and installer icon (included in the next offline build)
- Keep "by Hannusoft Private Limited" and the Hannusoft mark as they are. Keep the light theme.
- Download the logo into the app's assets. Do not hotlink.

---
## Round 37 (START right after Round 36 logo) — "India's most advanced": optional modules master plan
User's words (verbatim summary of the full list the user sent):
"ADD THESE FEATURES to the phase-wise plan. Keep them optional modules that can be switched on or off, so the software stays simple." ... "plz check the features not in my software should be include in it in a single run do otional those features are specific for some industery also add hotel and restaurent, event management industry"

### Step 1 (first, in this run)
1. Gap check: compare every item below with what already exists. Mark each one Built / Partial / Missing, in /app/memory/product/gap-report.md.
2. Module switchboard: Settings → Modules, where the business Admin switches each optional module on or off. Off means it's hidden from the menu and screens, and data is kept. Industry-specific modules show only for the relevant industry. Defaults stay simple: new modules are OFF unless the industry needs them.
3. Add two new industries: Hotel & Restaurant, and Event Management. Each gets its own workspace on the same accounting engine.
4. Then build the Missing and Partial items phase by phase, testing each phase and reporting after each, in the order given below. Reuse existing modules and never duplicate them.

### List A
1. Accounting: recurring entries, post-dated cheques, interest calculation, inter-company consolidation, multiple price lists.
2. GST: GSTIN verification, HSN/SAC finder, rule 37 180-day ITC alert, ITC mismatch follow-up, GSTR-9/9C preparation, LUT and export invoices, notice and reply tracker.
3. CA tools: tax audit and company audit schedules, audit working papers, sampling, ledger scrutiny with red flags, 26AS/AIS reconciliation, net worth, turnover and CMA data reports, UDIN register.
4. Practice management: task allotment, staff timesheets, client billing, fee reminders, document vault, DSC expiry alerts.
5. Inventory and manufacturing: multiple godowns, bill of materials, job work, reorder alerts, serial numbers.
6. Sales: quotations, CRM follow-ups, loyalty points, credit limits, online store, payment links.
7. HR: attendance, leave, PF, ESI, salary slips, employee self-service.
8. Smart tools: cash flow forecast, fraud and unusual-entry detection, voice entry in Hindi and English, chatbot help.
9. Connectivity: WhatsApp and email reminders, bank feeds, API access, Excel import, Android app.
10. Owner dashboard: daily profit, cash, receivables, payables, stock and due dates on one screen.

### List B ("MAKE IT INDIA'S MOST ADVANCED")
1. GST: Invoice Management System (accept/reject/pending), GSTR-1A, ITC-04, refund working, vendor compliance score, GSTIN-wise multi-state dashboard.
2. MSME: 45-day payment tracking for MSE suppliers, related tax disallowance report, delayed payment interest, TReDS support.
3. Income tax and ROC: advance tax estimate, tax audit data, ITR-ready export, AOC-4 and MGT-7 data, ROC due date tracker.
4. Banking: Account Aggregator bank feeds, bulk vendor payments, dynamic UPI QR with auto receipt matching, loan and EMI tracker.
5. AI assistant: ask "Who owes me the most?" in Hindi or English; make entries from voice, photo or WhatsApp; draft notice replies for CA review; explain why profit changed.
6. Industry packs: retail, medical, garments, restaurant, manufacturing, transport, real estate, NGO, schools.
7. Commerce: ONDC and e-commerce order import, marketplace settlement reconciliation, GST TCS matching.
8. Control: maker-checker approval, backdated entry lock, user activity report, anomaly alerts.
"For every government or bank integration, check current official API rules and tell me which licence, GSP or partner is needed. Never show a feature as working if it is only a demo."

### List C
1. Assets and investments: fixed asset register with QR tags, lease accounting, investment and capital gains tracking.
2. Projects: job-wise profit, stage billing, retention money, contractor bills.
3. Subscriptions: auto-recurring invoices, renewals, AMC and service contracts.
4. Field work: salesman app, van sales, route planning, delivery proof, expense claims with photos.
5. Approvals and documents: purchase requisition, three-way matching of order, receipt and bill, e-signature, documents attached to every entry.
6. Portals: customer and vendor logins for ledgers, invoices and balance confirmations.
7. Planning: what-if scenarios, break-even, branch-wise targets, loan eligibility reports.
8. Hardware: thermal printer, barcode scanner, weighing scale, cash drawer.
9. Admin: custom fields, invoice designer, custom report builder, workflow rules.
10. Selling the software: subscription plans, free trial, licence control, reseller panel, in-app training videos and support tickets.

### List D ("FUTURE AI" modules) — "All must show their reasons and need user approval"
1. Continuous audit (a risk score on every entry).
2. Smart close (month-end accruals, provisions and depreciation).
3. Document reader (agreements, loan letters, leases).
4. Notice assistant (read a notice, match it with the books, draft a reply and evidence list).
5. Forecasting (late payers, stock shortages, cash gaps).
6. Vendor fraud check (changed bank details, duplicate vendors, unusual prices).
7. Report writer (explains results in Hindi or English, with a voice summary).
8. Command mode (prepares a task for one-tap approval).
9. Anonymous benchmarking (with consent only).

### Standing rules that still apply
- ALL "AI" stays FREE: rules, OCR and the browser's free speech-to-text only, with no paid AI models (user decision). Where an item truly needs a paid model, mark it "needs paid AI — not built" in the gap report instead of faking it.
- Offline stays standalone with no sync.
- Light theme.
- Preserve all records.
- Government/bank items (GSTIN live verification, IMS, Account Aggregator, TReDS, bulk payouts, ONDC, e-signature, 26AS/AIS): build portal-ready file import/export now. List the licence, GSP or partner each one needs in the gap report. NEVER show a demo as working.
- The Android app is a separate surface and is NOT part of this run; list it in the gap report.
- USER DECISION (Round 37 order): "CA Tools First: Start with the module switchboard, then audit schedules, 26AS/AIS, UDIN register and GSTR-9". START NOW.
  - Phase 1 = gap check + module switchboard.
  - Phase 2 = CA tools: tax audit and company audit schedules, 26AS/AIS reconciliation (portal file import), UDIN register, GSTR-9 (and 9C working).
  - Then the rest of CA tools and GST (working papers, sampling, ledger scrutiny red flags, net worth, turnover, CMA, MSME 45-day), then the other lists. Report after each phase.

---
## Round 37 Phase 3 — START NOW (user's words)
"Event Management: Add the Event Management industry with event-wise budgets, vendor bookings and profit"
"Rule 37 and MSME Alerts: Warn on supplier bills nearing 180 days unpaid and MSME 45-day limits"
"Hotel & Restaurant: Add the Hotel & Restaurant industry with table billing, kitchen orders and room bills"
- Build each as a switchable module or industry, on the existing accounting engine, with no duplicates. Order: Rule 37 + MSME alerts, then Hotel & Restaurant, then Event Management. Report after each.
- New industries appear on the website "Solutions by Industry" and in sign-up. Pricing: editable in Super Admin. Start at ₹5,000/year + GST each until the user decides.
- Also fix these correctness issues found in Phase 2:
  - 40A(3) must total cash payments per payee per day.
  - A damaged 26AS Excel file must give a clear error, with .xls removed from the picker unless it can be read.
  - Switched-off modules must also be blocked on the server.

## Round 37 Phase 4 (queued after Phase 3: alerts + Hotel & Restaurant + Event Management)
User's words: "Practice management: task allotment, staff timesheets, client billing, fee reminders, document vault, DSC expiry alerts." and "HR: attendance, leave, PF, ESI, salary slips, employee self-service."
- Practice management: for CA firms, as a switchable module under CA tools, linked to CA Clients.
- HR: a switchable module for any business. Reuse the existing payroll (built for College) and the site labour attendance (built for Construction); do not duplicate them.
- PF/ESI: calculate and prepare the challan/ECR files only, with no live EPFO/ESIC filing. Employee self-service is a staff login that shows their own slips and leave only.

## Round 37 Phase 5 (queued after Phase 4)
User's words: "Income tax and ROC: advance tax estimate, tax audit data, ITR-ready export, AOC-4 and MGT-7 data, ROC due date tracker." and "Banking: Account Aggregator bank feeds, bulk vendor payments, dynamic UPI QR with auto receipt matching, loan and EMI tracker."
- Income tax & ROC: switchable modules. Reuse the Form 3CD schedules for the tax audit data. Prepare ITR-ready, AOC-4 and MGT-7 data as export files only, with no live portal filing.
- Banking:
  - Loan and EMI tracker: build it fully.
  - Bulk vendor payments: prepare the bank's bulk-upload file (NEFT/RTGS format) only.
  - Dynamic UPI QR: generate a standard UPI QR with the amount and invoice reference. Matching works through the existing bank statement upload, because live payment confirmation needs a payment partner.
  - Account Aggregator: needs a licensed AA/FIU partner. List it in the gap report and do NOT fake it.

---
## Round 38 — replace the logo again (do right after the current Phase 3 part finishes)
User's words: "please add new logo of easytally books"
New logo URL: https://customer-assets-m6fa6gv7.emergentagent.net/job_bharat-books-10--8pob58tc/artifacts/6f86653d25627811_new%20logo%20estly.jpeg
- The logo shows a navy outline open book with green tally marks (four strokes plus a diagonal), and the words "EasyTally" in navy and "Books" in green underneath, on an off-white background (1024x1024 JPEG).
- It REPLACES the Round 36 logo everywhere Round 36 placed it: website header and footer, login, sign-up, forgot password, offline unlock screen, sidebar, download page, favicon and touch icons, client report PDFs, the licence email, and the offline app and installer icon.
- Make the background transparent. For small spots (favicon, sidebar, app icon), use the book symbol alone. Download it into the app's files and don't hotlink it. Keep "by Hannusoft Private Limited" and the light theme.

---
## Round 39 — New price list (apply right after Round 38 logo, before Hotel & Restaurant)
User's words: "new price list shopkeepers and service provider cost 6000plus gst and colleges restaurent eventmanagement hospital cost 15000 plus gst and all other 10000 plus gst annually"
Yearly prices, all + GST:
- Retail / Shopkeepers: ₹6,000
- Service Agencies / Service providers (complete plan): ₹6,000
- Colleges & Institutes: ₹15,000
- Hotel & Restaurant: ₹15,000
- Event Management: ₹15,000
- Hospitals & Clinics: ₹15,000
- All other industries: ₹10,000. This covers Wholesalers & Distributors (complete), Construction & Contractors, and Manufacturing (both the industry and the add-on).
Assumptions (the user said "do what you think right"):
- The Billing Only ₹2,500 plan stays unchanged.
- The 3–8 user plan prices stay as set in Super Admin, editable there.
- Existing paid customers keep their current price until their next renewal.
- New prices apply to new purchases and renewals.
Update every place prices show: the website Pricing page, Solutions by Industry, sign-up, the Subscription page, Super Admin plan settings, the GST invoice/licence email, and the offline Buy page.
- USER CONFIRMATION (Round 39): "yes its stay as it is, yes, no update all from now".
  - Billing Only ₹2,500 stays as it is.
  - The 3–8 user plans stay as they are.
  - Existing customers: NO price protection; new prices apply to everyone from now. Any renewal, upgrade, trial-to-paid or new purchase from today uses the new prices, including existing customers.
  - Periods already paid are not changed or re-charged.

---
## Round 40 (queued after Hotel & Restaurant) — Help chatbot
User's words: "also build a ai based chatbox which solve the user problems related about software"
- A help chat inside the app and on the website that answers users' questions about how to use EASYTALLY BOOKS.
- USER DECISION: "c" = Both. First a FREE help bot that searches built-in help articles for every screen and answers with steps and links. Only when the bot cannot answer does it fall back to real AI chat (Claude Haiku 5.5 on the Emergent universal key, Hindi or English, answering only about EASYTALLY BOOKS usage). This is a deliberate exception to the free-only rule, for the help chat ONLY. Add a "Talk to support" button that raises a ticket to Super Admin when the chat cannot solve the problem. Show the chat inside the online app and on the website; offline shows the free help bot only (no internet AI). Super Admin can switch the AI fallback off and see usage.
- USER DECISION (3–8 user plans): "increase multiuser plan by 50% all". Each 3–8 user plan = its 1–2 user price × 1.5, all + GST yearly:
  - Retail and Services: ₹9,000
  - Wholesale complete, Construction, Manufacturing and the add-on: ₹15,000
  - Colleges, Hospitals, Hotel & Restaurant, Event Management: ₹22,500
  - Billing Only, if it has a 3–8 user plan: ₹3,750
  Applies to everyone from now. Super Admin can still edit.

---
## START NOW — Round 37 Phase 4 + Round 40 (user's words)
"Practice Management: Add task allotment, staff timesheets, client billing, fee reminders and DSC expiry alerts"
"HR & Payroll: Add attendance, leave, PF, ESI, salary slips and employee self-service"
"Help Chatbot: Add the free help bot with AI backup and a Talk to Support button"
- Build them as written in the Phase 4 section and the Round 40 section above, in this order: Practice Management, then HR & Payroll, then the Help Chatbot. Report after each.
- Also fix: a cancelled event's Budget vs actual tab should leave out its open bookings, the same way the Cost card does.

## Round 41 (queued after the Help Chatbot) — Hardware
User's words: "Hardware: thermal printer, barcode scanner, weighing scale, cash drawer."
- A switchable module for POS, restaurant and pharmacy billing.
- Thermal printer: 58mm and 80mm bill and KOT print layouts.
- Barcode scanner: USB/Bluetooth scanners that type like a keyboard, adding items instantly on the billing screens.
- Weighing scale: reads weight from a serial/USB scale. In the browser this uses Chrome/Edge desktop serial access; in the offline Windows app, a direct serial connection.
- Cash drawer: opens through the receipt printer's drawer-kick signal (the offline app sends it directly; online, through the printer driver setting, where the browser allows it).
- State clearly on screen what works in the browser and what needs the offline app. Never fake a hardware connection.
- USER: "ok do it". Build order default: kirana/retail counter first (scanner, thermal printer, cash drawer), then weighing scale, then restaurant KOT printers.

## Phase 5 addition — ITR JSON (user's words)
"also add the option to file ready made itr with json generate option"
- Build ready-made ITR preparation from the books. Generate the JSON file in the official CBDT/Income Tax e-filing JSON schema for the relevant AY, so the user can upload it on the e-filing portal (incometax.gov.in → e-File → Income Tax Return → upload JSON).
- Validate it against the official schema before download. Show errors in plain words.
- Pull from the books: P&L, balance sheet, 3CD/tax audit data, 26AS/AIS reconciliation, TDS and advance tax.
- No direct filing. Live e-filing needs ERI registration with the Income Tax Department; list this in the gap report.
- USER DECISION: "itr 3 to 6 as per client legal structure". Build ITR-3, ITR-4, ITR-5 and ITR-6. The software picks the right form from the client business's legal structure: individual/HUF with business income → ITR-3, or ITR-4 if eligible for presumptive tax (44AD/44ADA/44AE) and the user opts for it; partnership firm, LLP, AOP or BOI → ITR-5; company → ITR-6. The user can see why that form was chosen and can override it where the law allows.

---
## Round 42 — START NOW (all industries). User's words:
"do some changes in all type of industry add cliet feature should there at invoice andsales voucher upside the client column and till user not created the project till then no project needed in invoice or voucher genertion project related every thing should be use when user create project in its descreation and when we edit sales voucher in place of invoice number voucher number shows and which cant bechange it should be invoice number which can be edit"
1. "Add client": on EVERY invoice and sales voucher screen in every industry (including POS, ERP invoices, event, hotel, college and hospital billing where a client/party is picked), put an "+ Add client" option right above the client/party field. It creates the customer ledger (with the existing GSTIN autofill) and selects it at once.
2. Projects only when used: until the business has created at least one project, NO project field, column, filter or prompt appears anywhere in invoice or voucher creation or editing, or in invoice/voucher lists, in any industry. Once projects exist, the project field is optional (as built before). Check every screen, because the user still sees it.
3. Invoice number when editing: editing a sales voucher must show the INVOICE NUMBER, editable, not the internal voucher number, which is locked. Keep the voucher number internal and read-only (it can show small). Block duplicate invoice numbers within the financial year with a plain message. Audit-log the change. Apply this to purchase bills' supplier invoice numbers too.
Reproduce each issue first, fix it, and recheck the same steps in at least 3 industries.

## Round 43 (right after Round 42) — Promotional video on the website
User's words: "add this promotional vedio also on site"
Video URL (30-second reel, 1080p MP4): https://customer-assets-m6fa6gv7.emergentagent.net/job_bharat-books-10--8pob58tc/artifacts/38d9a1ed9bfce52a_EasyTally%20Books%20%E2%80%94%2030s%20Reel%20%281080p%29.mp4
- Show it prominently on the website home page, near the top, below the hero: a "See EasyTally Books in 30 seconds" section.
- Playback: plays muted on scroll, with play/pause and sound controls, and loads lazily so the page stays fast.
- A poster frame appears before it plays. It must look good on phones.
- The public URL may be used directly for the video source. Light theme.

## Round 44 (after Round 43) — CA Clients only for service-sector businesses
User's words: "optiont add ca client should be eligble only for service sector organization not for all organzation"
- The CA Clients section and its "Add client" option appear ONLY for businesses in the Service Agencies (service sector) industry. Every other industry hides it from the menu, and the server refuses it.
- This covers adding CA clients, the client switcher for CA-created clients, CA tools that work across clients, Practice Management and CA membership features.
- Unaffected: a normal business giving its own CA access by email still works in every industry, because that is the client inviting the CA.
- USER CONFIRMED: "A business inviting its own CA by email will still work in every industry yes it should work".
- Existing non-service businesses that already have CA clients (USER CHOSE option a: "Keep their existing clients working, but block adding new ones (safest)"): their existing clients keep working, but they cannot add new CA clients. A short note explains that this is a Service Agencies feature. No data is ever deleted.

---
## START NOW — Round 37 Phase 5 (user's words)
"Income Tax Phase: Start ITR-3 to 6 JSON, advance tax, ROC tracker and banking tools"
- Build Phase 5 as written in the "Round 37 Phase 5" and "Phase 5 addition — ITR JSON" sections above, including the user's decision on ITR-3 to 6 by legal structure. Order:
  1. ITR-3 to 6 JSON and tax audit data
  2. Advance tax estimate
  3. AOC-4 and MGT-7 data, plus the ROC due date tracker
  4. Banking tools
  Report after each part.
- First, quick fixes left over from Round 42:
  - Voucher search finds the custom invoice number.
  - ERP purchase and expense lists hide the Project column when there are no projects.
  - The hotel credit-bill add-client form uses the full width.
  - The "invoice no. changed" history line is written only after the save succeeds.
  - A GSTIN with a wrong check digit can't be saved.
  - The home-page promo video shows its poster frame before playing (it looked dark in a quick check).
- USER INPUT: official ITR JSON schemas for AY 2026-27 (JSON Schema draft-04), saved at /app/memory/product/samples/itr/:
  - ITR-3_2026_Main_V1.1.json
  - ITR-4_2026_Main_V1.1.json
  - ITR-5_2026_Main_V1.1.json
  - ITR-6_2026_Main_V1.0.json
  - ITR-7_2026_Main_V0.1.json
  Use these exact schemas to build and validate the JSON (copy them into the app's backend; don't fetch them at runtime). Show the schema version on screen.
  The user also sent ITR-7. Add ITR-7 for trusts, NGOs, colleges/educational institutions and political parties (sections 139(4A)–(4D)) in the form-picker by legal structure. Its schema is V0.1, a draft, so label it "draft schema — check against the latest utility before filing".

## Small addition (do with the next part) — Offline utility link
User's words: "Also add offline official utility link on income tax page"
- On the "ITR JSON & tax audit" page (and in its upload checklist), add a clear link/button "Download official offline utility (Income Tax Department)" that opens the official downloads page https://www.incometax.gov.in/iec/foportal/downloads in a new tab.
- Add a short note: download the offline utility for the same AY and ITR form, then import the JSON there to check it or complete the remaining schedules before uploading.

---
## Round 45 — START NOW: offline download link on the website
User's words: "For offline version download remove hannusoft.in link from home and add direct link to download offline software"
- Remove every www.hannusoft.in link for the offline version from the website home page, the footer and anywhere else on the site.
- Replace it with a direct download of the latest offline Windows installer. Clicking starts the EasyBooksSetup.exe download straight away, using the same latest-release direct URL the /download page already uses (GitHub releases/latest/download/EasyBooksSetup.exe).
- Label: "Download offline software (Windows)". Keep the existing /download page with its install steps.

---
## Round 46 — START NOW (user's words)
"Install Button: Add an "Install app" button on the phone home page for one-tap install from hannusoft.com also add pyment detail of company
and for the frst 2000 users flat rate will 4000 of any industry and for 2 year purchase 6000 plud gst and for offline software lifetime version will be avilable at a singl cost 8000 for single user and 10000 for ulimited users work on an basis and 2000 annual subscription cost for updates plus gst it is optional"

### 1. Install app button
On phones, the website home page shows an "Install app" button that installs from hannusoft.com in one tap (the browser's install prompt). On iPhone, show "Share → Add to Home Screen" steps instead. Hide it once the app is installed.

### 2. Company payment details (from the user's photos of the Yes Bank cheque and UPI standee)
- Bank: YES BANK Ltd., Indirapuram branch: GR FLR, BG 16,17, Aditya City Center, Plot No 3, Vaibhav Khand, Indirapuram, Ghaziabad, Uttar Pradesh 201012
- Account type: Current
- Account number: 012761900008406
- IFSC: YESB0000127
- UPI ID: yespay.mabs0127619IKIT8406@yesbankltd (read from the photo; the user must verify it)
- Account holder name: not visible in the photos; assume "Hannusoft Private Limited" until the user confirms.
Show these on the Pricing page, the Subscription/renew page, the offline Buy page and the GST invoice/licence email. Generate a fresh UPI QR in the app from the UPI ID, with the amount filled in where the plan is known; don't use the photo. Super Admin can edit all these payment details.
Manual payment flow (Razorpay isn't set up):
1. The customer pays by UPI or NEFT and enters the UTR/reference, with an optional screenshot.
2. The request appears in Super Admin.
3. Super Admin verifies it and activates the plan or licence key (reusing the existing Extend / licence issue, so referral credits still work).
4. The customer gets an email.

### 3. Launch offer for the first 2000 users
- Flat ₹4,000 + GST per year for ANY industry (1–2 users).
- A 2-year purchase costs ₹6,000 + GST.
- It applies to the first 2000 paid users; counted by paid purchases. Show "X of 2000 launch seats left" on the Pricing page. After 2000, the normal price list applies automatically. Super Admin can change the limit and switch the offer off.
- Defaults (not specified by the user): the 3–8 user plans during the offer are 1.5× (₹6,000 per year, ₹9,000 for 2 years); Billing Only stays ₹2,500.

### 4. Offline lifetime licence (new, alongside the existing annual offline keys)
- Single user: ₹8,000 + GST, one-time, lifetime.
- Unlimited users: ₹10,000 + GST, one-time, lifetime. Assumed to mean unlimited PCs/users on the office network (LAN), like the existing Multi-PC licence ("work on an basis" is unclear).
- Optional update plan: ₹2,000 + GST per year for updates. Without it, the software keeps working forever on the last version they got.
- The lifetime key must activate offline and never expire. The update-plan expiry only controls access to new versions.
- Update the offline Buy page, Pricing page, Super Admin licence issue and the licence email.
- USER CONFIRMED (Round 46): "yes,yes,yes (a), yes"
  - Account holder name: Hannusoft Private Limited.
  - UPI ID yespay.mabs0127619IKIT8406@yesbankltd is correct.
  - The ₹10,000 offline lifetime licence = unlimited PCs on the office network (LAN).
  - Launch-offer 3–8 user plans: ₹6,000/year and ₹9,000 for 2 years (+ GST).

---
## Round 47 — START NOW: "Download app" buttons on the home page
User's words: "Also add download app button on home page for both android and iphone"
- Add two clear buttons on the website home page, visible on every device (desktop too), near the hero and in the footer:
  - "Download for Android"
  - "Download for iPhone"
- There is no Play Store or App Store app yet. The buttons install the existing installable web app (PWA) from hannusoft.com:
  - Android phone: opens Chrome's install prompt (reuse the Round 46 InstallAppButton). If the prompt isn't available, show short steps: ⋮ → Install app.
  - iPhone: shows short steps: open in Safari → Share → Add to Home Screen.
  - Desktop: a small popup with a QR code for hannusoft.com and the steps for both phones, so users scan and install on their phone.
- Don't show store badges or claim Play Store/App Store availability. Hide the buttons once the app is installed on that phone. Light theme, and it must fit phones without sideways scrolling.

---
## Round 48 — START NOW: Google Play Store listing
User's words: "Play Store App: Put EASYTALLY BOOKS in the Google Play Store so customers find and trust it easily"
Approach: publish the existing installable web app (PWA) as a Play Store app through a Trusted Web Activity (TWA). It's the same app, and it updates automatically with every Redeploy. No separate native app.
The builder prepares everything that lives in our app:
1. PWA quality: the manifest has everything Play/TWA packaging needs (id, name, short_name, description, categories, 512px maskable and regular icons, screenshots, theme and background colours, start_url, scope, display standalone). The service worker and offline page are working.
2. Digital Asset Links: serve https://hannusoft.com/.well-known/assetlinks.json for package name "com.hannusoft.easytallybooks". The SHA-256 signing-key fingerprint is editable in Super Admin, because it comes from the Play Console after the user uploads the app. Until it's set, serve a valid file with no fingerprint.
3. Pages Play requires:
   - A public Privacy Policy page (/privacy).
   - A public "Delete my account" page (/delete-account) that explains how to request account and data deletion, with a request form going to Super Admin. Respect the 8-year retention rule for accounting records already built.
   - Terms page (/terms), if missing.
4. Store listing kit, at a Super Admin page or a downloadable zip:
   - App name, short description (80 characters), full description (4,000 characters), in English and Hindi.
   - A 512x512 icon.
   - A 1024x500 feature graphic.
   - 4–8 phone screenshots of the real app (dashboard, invoice, GST, reports).
5. A written step-by-step guide for the user in /app/memory/product/play-store-steps.md, also shown on that Super Admin page:
   - Create the AAB with PWABuilder.com (Android, package com.hannusoft.easytallybooks).
   - Upload to the Play Console.
   - Copy the SHA-256 fingerprint into Super Admin.
   - Fill in the store listing, content rating, data safety and app access (demo login for reviewers).
   - Closed testing, then production.
PENDING USER INPUT: Google Play developer account type (personal or organisation).

---
## Round 49 — START NOW, before resuming Round 48 (user's words)
"add eway bill schema also in debit note and credit note gst number and address of party is not showing plz rectify"
1. BUG (fix first): on debit notes and credit notes, the party's GST number (GSTIN) and address don't show. They must show the same way as on sales invoices: on screen when the party is picked, on the printed/PDF note, and on the shared copy. Reproduce it first, then fix and recheck it in at least 2 industries.
2. E-way bill on debit and credit notes: allow generating the e-way bill JSON from credit notes and debit notes too, as well as invoices.
   - The user uploaded the official NIC e-way bill JSON attributes file, saved at /app/memory/product/samples/ewb/EWB_Attributes.xlsx. Its sheets are: EWB Attributes, Schema (official JSON schema), Validations, Sample JSON (bulk "billLists" format) and Master Codes (supplyType, subSupplyType, docType, transMode, vehicleType, state codes, units).
   - Use this exact schema and the master codes for ALL e-way bill JSON (invoices, credit notes, debit notes): the correct docType codes for each document, supplyType (outward/inward) and subSupplyType.
   - Validate against the schema before download, with plain error messages, as was done for ITR.
   - Copy the schema into the app's backend.
Then resume Round 48 (Google Play Store prep), which was cancelled partway. Check what was already done before continuing.
- USER CLARIFICATION (Round 49): "point 1 continue and use eway bill schema to enerate ewaybill json file in eway bill section thats it"
  - Do point 1 (the debit/credit note party GSTIN and address bug).
  - For e-way bills: use the official schema ONLY in the existing E-way bill section, to generate the e-way bill JSON file. Do NOT add e-way bill generation to debit/credit notes.
  - Nothing else in this round.

---
## Round 50 — START NOW, FIRST priority: Voice-Based Accounting (paid AI credits)
User's words:
"Voice-Based Accounting
Create sales, purchase, payment, receipt, journal and contra entries through voice.
Create ledgers and record expenses by speaking.
Ask questions about cash balance, bank balance, outstanding payments and profits.
Generate trial balance, P&L and balance sheet through voice commands.
AI should understand, prepare entries and show a preview for approval before posting
Important Requirements
Support Hindi and English voice conversations.
Work in existing online system
Maintain double-entry accounting accuracy.
Include AI verification, editing, approval and audit trails.
Maintain complete data security and user permissions.
Integrate without disturbing existing Easytally Books modules do this first in using this features user should have credits"

Decisions (from the user's earlier choices; defaults that Super Admin can edit):
- This feature uses REAL paid AI and needs credits. It is an explicit exception to the free-only rule, for Voice Accounting only. Smart Accounting stays free.
- Speech-to-text: OpenAI Whisper (Hindi and English, including Hinglish). AI understanding: Claude Sonnet 5.5 (the user earlier asked for Claude 5.5 for AI tasks). Spoken replies: OpenAI TTS (Hindi or English to match the user). All run on the Emergent universal key.
- AI credits: a SEPARATE "AI credits" wallet per business. Do not mix it with Share & Earn referral credits, which are worth ₹10 each; label the two clearly differently.
  - Default packs: 500 AI credits for ₹499 + GST, and 2,000 AI credits for ₹1,499 + GST (the user approved these earlier).
  - Default use: 1 AI credit per voice command or question.
  - Bought through the existing manual UPI/NEFT payment flow (Razorpay is off). Super Admin verifies and the credits are added. Super Admin can also grant credits.
  - With no credits, the voice button shows "Buy AI credits".
  - Every use goes in a credit ledger. Users cannot edit their balance.
  - Old AI credit records from before the free-only change are kept; reuse them if suitable.
- Flow:
  1. Tap the mic and speak.
  2. The transcript is shown and can be edited.
  3. The AI prepares the entry: voucher type, ledgers, amounts, GST, date, party, and narration.
  4. A preview shows the double-entry lines, with the debit and credit totals checked and anything unclear highlighted.
  5. The user can edit it, then Approve or Cancel. Nothing posts without approval.
  6. Posting uses the existing voucher engine, so all existing rules apply (GST, TDS, stock, project optional, approvals and maker-checker if switched on, locked periods).
- New ledgers: proposed in the preview and created only on approval.
- Questions (cash/bank balance, outstanding, profit) and reports (trial balance, P&L, balance sheet): answered from the real books using the existing report functions. Show the numbers with a link to the full report, and speak a short summary.
- Permissions: respect roles. A Viewer can only ask questions. Data Entry and Accountant can prepare entries. Posting follows the existing approval rules.
- Audit trail: store the transcript, the AI's proposed entry, the user's edits, who approved it, the posted voucher id and the credits used.
- Module: a "Voice Accounting" module, online only. It's hidden in the offline app. Switchable in Settings → Modules.
- Security: send only what's needed to the AI. Don't store raw audio longer than processing needs.
- The previous Round 49 follow-ups (note wording, pincode errors, distance 0, ERP debit notes as real debit notes) are still pending. Finish them AFTER Round 50.
- USER DECISION (Round 50): "Yes 10 free credits". Every new business gets 10 free AI credits once, at sign-up, to try Voice Accounting. Existing businesses also get 10 free credits once when the feature launches. Free credits can't be claimed again by deleting and re-creating a business; tie them to the CA membership or owner email, the same as the one-trial rule. Super Admin can change the number.

---
## Round 51 — Google Search Console verification file (do right after the Round 50 safety fixes)
User's words: "Upload to: https://hannusoft.com/ To stay verified, don't remove the file, even after verification succeeds."
- Serve the file at https://hannusoft.com/google7fc798589c74cf66.html, exactly as uploaded, saved at /app/memory/product/samples/google/google7fc798589c74cf66.html.
- Its exact content is the single line: google-site-verification: google7fc798589c74cf66.html
- Put it in frontend/public so it is served as a plain static file (not caught by the React router or service worker), and keep it permanently.

---
## Round 52 (after the Round 49 follow-ups and the Round 48 check) — Bank statement upload for every user
User's words: "Option to upload bank statement should be in smart accounting page so every user can easily use it and also in ca client"
- Add the existing bank statement upload and reconciliation to the Smart Accounting page (own books), for EVERY business and industry, not just CA accounts.
- Keep it in CA Clients → Client Profile as it is.
- Reuse the same engine: formats CSV/Excel/PDF/scan with free OCR, the bank picker, suggested ledgers, invoice/bill matching, duplicate checks, approve/reject/reverse, reconciliation, and UPI invoice-number matching. No duplicate code. Ledgers are auto-created only on approval.
- Respect roles: Viewer can only view.
- Offline: also on the offline Smart Accounting page, with local OCR.
- User note on Play Store: "Package ID change to : com.hannusoft.easytallybooks." The package ID is exactly com.hannusoft.easytallybooks, with no trailing dot. Make sure assetlinks and the guide use exactly that.

## Payment details update (apply NOW, small): new UPI ID and QR
User's words: "Use this scanner and upi id till I get razerpay key"
- The new UPI ID REPLACES the old one everywhere: yespay.bizsbiz328266@yesbankltd (payee HANNUSOFT PRIVATE LIMITED, YES BANK).
- The user's official YES BANK UPI QR image (download it into the app's files; don't hotlink): https://customer-assets-m6fa6gv7.emergentagent.net/job_bharat-books-10--8pob58tc/artifacts/0c4e7f0cd274533e_e548dfba-44a2-4c78-83e0-fce12e882417.jpeg
- Show this official QR on the Pricing, Subscription/renew, offline Buy and AI credits pages, and in the payment emails. Keep the generated amount-filled QR too, but use the NEW UPI ID.
- Update the default payment details AND the saved Super Admin payment settings in the database, online and offline. Bank account details are unchanged.
- This stays until Razorpay keys are added.
