import { amt } from "@/lib/format";

export const ReportTable = ({ section, onRowClick, onLedgerClick, hidden = [], testid }) => {
  const cols = section.columns.filter((c, i) => i === 0 || !hidden.includes(c.key));
  const click = (r) => (r.voucher_id ? onRowClick?.(r.voucher_id) : r.ledger_id ? onLedgerClick?.(r.ledger_id) : null);
  return (
    <div className="rounded-xl border bg-white overflow-x-auto print-area">
      {section.title && <div className="px-4 py-3 border-b font-heading font-semibold">{section.title}</div>}
      <table className="w-full eb-table" data-testid={testid}>
        <thead><tr>{cols.map((c) => <th key={c.key} className={c.num ? "!text-right" : ""}>{c.label}</th>)}</tr></thead>
        <tbody>
          {section.rows.length === 0 && <tr><td colSpan={cols.length} className="text-center text-slate-500 py-10">No data for this period.</td></tr>}
          {section.rows.map((r, i) => (
            <tr key={i} onClick={() => click(r)} title={r.voucher_id ? "Open voucher" : r.ledger_id && onLedgerClick ? "Open ledger statement" : undefined}
              className={`${r._bold ? "font-semibold" : ""} ${r.voucher_id || (r.ledger_id && onLedgerClick) ? "cursor-pointer hover:bg-sky-50/60" : ""}`} data-testid={r.ledger_id ? `report-row-ledger-${r.ledger_id}` : undefined}>
              {cols.map((c) => (
                <td key={c.key} className={`${c.num ? "text-right num" : ""} ${["date", "voucher_no", "balance", "gstin"].includes(c.key) ? "font-mono text-xs" : ""} whitespace-pre`}>
                  {c.num ? (r[c.key] === "" || r[c.key] == null ? "" : amt(r[c.key])) : r[c.key]}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
        {section.footer && (
          <tfoot><tr>{cols.map((c) => <td key={c.key} className={c.num ? "text-right num" : ""}>{c.num ? (section.footer[c.key] == null ? "" : amt(section.footer[c.key])) : section.footer[c.key]}</td>)}</tr></tfoot>
        )}
      </table>
    </div>
  );
};
