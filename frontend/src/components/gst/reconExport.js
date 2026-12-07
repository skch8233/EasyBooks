import { exportExcel, exportPdf } from "@/lib/export";
import { STATUS } from "./ReconSummary";

export function exportRecon(run, kind, company) {
  const title = `GSTR-${run.kind} Reconciliation`;
  const sub = run.period;
  const rows = run.rows.map((r) => { const d = r.portal || r.books; return {
    name: d.name, gstin: d.gstin, status: STATUS[r.status][0] + (r.accepted ? " (accepted)" : ""), pnum: r.portal?.num || "", pdate: r.portal?.date || "",
    ptax: r.portal ? r.portal.tax : "", bno: r.books ? `${r.books.voucher_no} ${r.books.num}` : "", btax: r.books ? r.books.tax : "", reasons: r.reasons.join("; ") }; });
  const itc = [["ITC available in portal", run.itc.portal_itc], ["ITC claimed in books", run.itc.books_itc], ["Matched ITC", run.itc.matched_itc],
    ["To reverse / hold", run.itc.to_hold], ["Held (approved)", run.itc.held_itc], ["In portal, not booked", run.itc.claimable_not_booked]].map(([l, v]) => ({ l, v }));
  const sections = [
    { title: "ITC summary", columns: [{ key: "l", label: "Item" }, { key: "v", label: "Amount", num: true }], rows: itc },
    { title: "Documents", columns: [{ key: "name", label: "Supplier" }, { key: "gstin", label: "GSTIN" }, { key: "status", label: "Status" }, { key: "pnum", label: "Portal no." },
      { key: "pdate", label: "Date" }, { key: "ptax", label: "Portal tax", num: true }, { key: "bno", label: "Books" }, { key: "btax", label: "Books tax", num: true }, { key: "reasons", label: "Notes" }], rows },
    { title: "Supplier-wise", columns: [{ key: "name", label: "Supplier" }, { key: "gstin", label: "GSTIN" }, { key: "portal_tax", label: "Portal tax", num: true },
      { key: "books_tax", label: "Books tax", num: true }, { key: "difference", label: "Difference", num: true }, { key: "flag", label: "Flagged" }],
      rows: run.suppliers.map((s) => ({ ...s, flag: s.flagged ? "Yes" : "" })) },
  ];
  if (kind === "xlsx") exportExcel(title, sub, sections); else exportPdf(title, sub, sections, company);
}
