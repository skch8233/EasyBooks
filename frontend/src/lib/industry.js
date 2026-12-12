import { Store, GraduationCap, Stethoscope, Truck, Briefcase, HardHat, Factory, PartyPopper, Hotel } from "lucide-react";

export const INDUSTRIES = {
  retail: { label: "Retail & Shopkeepers", short: "Retail", icon: Store, tagline: "Fast POS billing, barcode & MRP lookup, thermal receipts and Udhaar reminders.",
    price: "₹6,000", format: "Tailored POS / thermal & GST receipt",
    points: ["Fast POS billing with barcode / MRP lookup", "58mm thermal and A4 GST receipts", "Low-stock alerts on every item", "Customer credit (Udhaar) reminders on WhatsApp", "Full final accounts, GST returns and e-way bill"],
    flow: [["Scan or search", "Type a barcode or item name - MRP and GST fill in."], ["Collect payment", "Cash, UPI or card, posted straight into your cash or bank book."], ["Print receipt", "Thermal receipt in one click, sales register updated."]] },
  college: { label: "Colleges & Institutes", short: "Colleges", icon: GraduationCap, tagline: "Student directory, fee collection with installments and late fines, staff payroll.",
    price: "₹15,000", format: "Tailored student fee receipt",
    points: ["Student directory with course, batch and roll no", "Installment fee plans with automatic late fine", "Fee receipts with installment breakdown", "Monthly staff payroll with payslips", "Full final accounts for your trust or society"],
    flow: [["Add students", "Course, batch, roll no and the fee installments."], ["Collect fees", "Late fine is calculated; receipt prints instantly."], ["Run payroll", "Salary for all staff posted in one entry each month."]] },
  hospital: { label: "Hospitals & Clinics", short: "Hospitals", icon: Stethoscope, tagline: "Patient registration, OPD/IPD and lab billing, pharmacy with batch and expiry.",
    price: "₹15,000", format: "Tailored OPD / IPD, lab & pharmacy receipt",
    points: ["Patient registration with UHID", "OPD, IPD, lab and pharmacy receipts", "Pharmacy stock by batch with expiry alerts", "Expired batches are blocked from sale", "Full final accounts and GST reports"],
    flow: [["Register patient", "UHID is created with age, gender and contact."], ["Bill the visit", "Consultation, lab tests or medicines by batch."], ["Watch expiry", "Batches expiring within 90 days are flagged."]] },
  wholesale: { label: "Wholesalers & Distributors", short: "Wholesale", icon: Truck, tagline: "Your existing GST invoice format, e-way bills, party master and full ERP.",
    price: "₹2,500 / ₹10,000", format: "Existing GST bill format (preserved as-is)",
    points: ["Existing GST tax invoice format, unchanged", "E-way bill JSON for the government portal", "Party master and sales register", "Complete set: full ERP, stock, GSTR-1 and final accounts", "Choose Billing Only or Complete Set"],
    flow: [["Pick the party", "GSTIN fills the party details automatically."], ["Make the invoice", "Your existing GST invoice format, printed or shared."], ["Generate e-way bill", "Upload-ready JSON from the same invoice."]] },
  services: { label: "Service Agencies", short: "Services", icon: Briefcase, tagline: "Project and retainer invoicing, recurring bills, payment receipts and TDS tracking.",
    price: "₹2,500 / ₹6,000", format: "Existing invoice format (preserved as-is)",
    points: ["Client list and project / retainer invoicing", "Recurring monthly bills generated in one click", "Payment receipts with TDS deducted", "Complete set: project expenses, ledgers, P&L and balance sheet", "Choose Billing Only or Complete Set"],
    flow: [["Set up retainers", "Monthly bills for each client on autopilot."], ["Receive payment", "Record TDS deducted by the client in the same entry."], ["Track TDS", "TDS receivable register for your return."]] },
  construction: { label: "Construction & Contractors", short: "Construction", icon: HardHat, tagline: "BOQ, measurement book, RA bills with TDS and labour cess, site labour attendance and wages.",
    price: "₹10,000", format: "RA (running account) bill with BOQ abstract",
    points: ["BOQ for every project with progress and balance quantity", "Measurement book (Nos × L × B × D) feeding RA bills", "RA bills with previous / this / cumulative quantities", "TDS 194C, labour welfare cess and retention on every bill", "Site labour attendance, overtime and wage payments", "Sub-contractor bills with TDS, plus full ERP and final accounts"],
    flow: [["Enter the BOQ", "Items, units, quantities and rates from the work order."], ["Record measurements", "Site engineer adds measurements; quantities add up per item."], ["Raise the RA bill", "Unbilled work becomes the next RA bill with TDS, cess and retention."]] },
  manufacturing: { label: "Manufacturing", short: "Manufacturing", icon: Factory, tagline: "BOM, production planning, MRP, production orders, WIP, job work, quality and scrap, with automatic costing.",
    price: "₹10,000", format: "GST tax invoice for finished goods + production order costing",
    points: ["Raw materials, semi-finished and finished goods in one stock register", "Bill of Materials with wastage %, labour and overheads", "Production planning with automatic material requirement (MRP) and shortages", "Production orders: issue, return, production entry, quality check", "WIP, scrap and wastage valued automatically in final accounts", "Job work out and back with job charges and GST", "Cost per unit for every batch, plus cash flow, fund flow and ratios"],
    flow: [["Define the product", "Make the BOM: raw materials, quantity, wastage, labour and overheads."], ["Plan and issue", "Plan production, see shortages, raise orders and issue materials."], ["Produce and receive", "Record good, rejected and scrap quantities; finished goods enter stock at actual cost."]] },
  events: { label: "Event Management", short: "Events", icon: PartyPopper, tagline: "Event-wise budgets, vendor bookings, client billing, advances and profit for every event.",
    price: "₹15,000", format: "GST tax invoice for event services (SAC 998596)",
    points: ["Every event with client, date, venue and guests", "Budget by category: venue, catering, decor, sound, artists and more", "Vendor bookings that turn into purchase bills with GST", "Client invoices and advances tagged to the event", "Budget vs booked vs billed, and profit and margin per event", "Full final accounts, GST returns and TDS"],
    flow: [["Create the event", "Client, date, venue and the budget for each category."], ["Book vendors", "Caterer, decorator and sound vendors booked against the budget."], ["Bill and see profit", "Invoice the client, enter vendor bills - profit per event updates live."]] },
  hotel: { label: "Hotel & Restaurant", short: "Hotel", icon: Hotel, tagline: "Table billing, kitchen order tickets (KOT), room check-in and GST room bills.",
    price: "₹15,000", format: "GST restaurant bill (5%) and room invoice (5% / 18% by tariff)",
    points: ["Table map with running bills and takeaway orders", "Kitchen order tickets on a live kitchen screen", "Restaurant bills paid, on credit or charged to the room", "Room check-in, advances, extras and checkout bill", "Room GST 5% up to ₹7,500 a night, 18% above", "Full final accounts, GST returns and TDS"],
    flow: [["Seat the guests", "Open the table and send items to the kitchen as a KOT."], ["Kitchen cooks", "The kitchen screen moves each KOT from new to ready."], ["Bill or charge to room", "Print the bill, take payment, or add it to the guest's room."]] },
};
export const IND_KEYS = Object.keys(INDUSTRIES);
export const MODES = { billing: "Invoice & Billing Only", complete: "Complete Accounting & Billing" };
export const hasModes = (k) => k === "wholesale" || k === "services";

const ACCOUNTING = ["reports", "year-end", "final-accounts", "gst", "tds-rules", "audit", "ca"];
const EXTRA = {
  pos: { to: "/pos", label: "POS Billing", id: "pos", write: true },
  students: { to: "/students", label: "Students & Fees", id: "students" },
  payroll: { to: "/payroll", label: "Staff Payroll", id: "payroll" },
  patients: { to: "/patients", label: "Patients & Billing", id: "patients" },
  pharmacy: { to: "/pharmacy", label: "Pharmacy Stock", id: "pharmacy" },
  recurring: { to: "/recurring", label: "Recurring Bills", id: "recurring" },
  tds: { to: "/tds", label: "Receipts & TDS", id: "tds", match: (p) => p === "/tds" || p.startsWith("/tds/") },
  conbill: { to: "/con/billing", label: "BOQ & RA Bills", id: "con-billing" },
  conlabour: { to: "/con/labour", label: "Site Labour", id: "con-labour" },
  events: { to: "/events", label: "Events", id: "events" },
  htables: { to: "/hotel/tables", label: "Tables & Billing", id: "hotel-tables" },
  hkitchen: { to: "/hotel/kitchen", label: "Kitchen Orders", id: "hotel-kitchen" },
  hrooms: { to: "/hotel/rooms", label: "Rooms & Guests", id: "hotel-rooms" },
  salesreg: { to: "/reports/sales-register", label: "Sales Register", id: "sales-register" },
  newinv: { to: "/erp/invoices/new", label: "Create Invoice", id: "create-invoice", write: true },
  invoices: { to: "/erp/invoices", label: "Invoices", id: "invoices", match: (p) => p.startsWith("/erp/invoices") && p !== "/erp/invoices/new" },
  clients: { to: "/erp/parties", label: "Client List", id: "clients", match: (p) => p.startsWith("/erp/parties") },
};
const BILLING_ONLY = { only: new Set(["dashboard", "create-invoice", "invoices", "sales-register", "clients", "settings", "subscription", "platform"]),
  hide: new Set(), extra: [EXTRA.newinv, EXTRA.invoices, EXTRA.salesreg, EXTRA.clients], labels: {} };
export const isBillingOnly = (ind) => !!ind && ["wholesale", "services"].includes(ind.industry_type) && ind.industry_mode === "billing";

// Returns { hide: Set of nav ids, extra: [nav items to insert after Dashboard], labels: {id: label} }
export function navFor(ind = "wholesale", mode = "complete") {
  if (ind === "retail") return { hide: new Set(["erp"]), extra: [EXTRA.pos], labels: { ledgers: "Customers & Suppliers", reminders: "Udhaar Reminders" } };
  if (ind === "college") return { hide: new Set(["erp", "eway", "stock", "reminders"]), extra: [EXTRA.students, EXTRA.payroll], labels: { reminders: "Fee Reminders" } };
  if (ind === "hospital") return { hide: new Set(["erp", "eway", "reminders"]), extra: [EXTRA.patients, EXTRA.pharmacy], labels: {} };
  if (ind === "construction") return { hide: new Set(), extra: [EXTRA.conbill, EXTRA.conlabour], labels: { erp: "Projects & Contracts" } };
  if (ind === "hotel") return { hide: new Set(["erp"]), extra: [EXTRA.htables, EXTRA.hkitchen, EXTRA.hrooms], labels: {} };
  if (ind === "events") return { hide: new Set(), extra: [EXTRA.events], labels: {} };
  if (ind === "services") {
    const extra = [EXTRA.recurring, EXTRA.tds];
    if (mode === "billing") return BILLING_ONLY;
    return { hide: new Set(), extra, labels: { erp: "Projects & Invoicing" } };
  }
  if (mode === "billing") return BILLING_ONLY;
  return { hide: new Set(), extra: [], labels: {} };
}
