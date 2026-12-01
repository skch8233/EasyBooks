import { amt, dmy } from "@/lib/format";

const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

export function printRaBill(r, s = {}) {
  const t = r.totals;
  const rows = r.lines.map((l) => `<tr><td>${esc(l.code)}</td><td>${esc(l.description)}</td><td>${esc(l.unit)}</td><td class="n">${l.boq_qty}</td><td class="n">${l.previous_qty}</td><td class="n">${l.this_qty}</td><td class="n">${l.cumulative_qty}</td><td class="n">${amt(l.rate)}</td><td class="n">${amt(l.amount)}</td></tr>`).join("");
  const line = (k, v, b) => `<tr${b ? ' class="b"' : ""}><td>${k}</td><td class="n">${v}</td></tr>`;
  const html = `<html><head><title>${esc(r.number || `Draft RA ${r.ra_no}`)}</title><style>
    body{font-family:Arial,sans-serif;font-size:12px;margin:24px;color:#0f172a} h1{font-size:18px;margin:0} table{border-collapse:collapse;width:100%;margin-top:12px}
    th,td{border:1px solid #cbd5e1;padding:5px 6px;text-align:left} th{background:#f1f5f9} .n{text-align:right} .b td{font-weight:bold} .head{display:flex;justify-content:space-between}
    .sum{width:45%;margin-left:auto}</style></head><body>
    <div class="head"><div><h1>${esc(s.company_name)}</h1><div>${esc(s.address)}</div><div>${s.gstin ? `GSTIN: ${esc(s.gstin)}` : ""}</div></div>
    <div style="text-align:right"><h1>RUNNING ACCOUNT BILL ${r.ra_no}</h1><div>No: <b>${esc(r.number || "DRAFT")}</b></div><div>Date: ${dmy(r.date)}</div><div>Work measured up to: ${dmy(r.upto_date)}</div></div></div>
    <p><b>Client:</b> ${esc(r.client_name)} &nbsp; <b>Project:</b> ${esc(r.project_code)} ${esc(r.project_name)} &nbsp; <b>Contract value:</b> ₹${amt(r.contract_value)}</p>
    <table><thead><tr><th>Item</th><th>Description</th><th>Unit</th><th class="n">BOQ qty</th><th class="n">Previous qty</th><th class="n">This bill qty</th><th class="n">Up to date qty</th><th class="n">Rate</th><th class="n">Amount (this bill)</th></tr></thead><tbody>${rows}</tbody></table>
    <table class="sum"><tbody>${line("Value of work this bill", amt(t.gross))}${line("GST", amt(t.gst))}${line("Bill total", amt(t.invoice_total), 1)}
    ${line(`Less: TDS u/s 194C @ ${r.tds_pct}%`, amt(t.tds))}${line(`Less: Labour welfare cess @ ${r.cess_pct}%`, amt(t.cess))}${line(`Less: Retention @ ${r.retention_pct}%`, amt(t.retention))}
    ${line("Net payable", amt(t.net_payable), 1)}${line("Billed in previous RA bills", amt(r.previous_billed))}${line("Total billed up to date", amt(r.previous_billed + t.gross))}</tbody></table>
    ${r.notes ? `<p>${esc(r.notes)}</p>` : ""}<p style="margin-top:48px;display:flex;justify-content:space-between"><span>Prepared by</span><span>Checked by (Engineer-in-charge)</span><span>For ${esc(s.company_name)}</span></p>
    <script>window.onload=()=>window.print()</script></body></html>`;
  const w = window.open("", "_blank");
  if (w) { w.document.write(html); w.document.close(); }
}
