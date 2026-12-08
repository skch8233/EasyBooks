const FIELDS = { ledgers: ["ledger", "group", "opening", "drcr", "debit", "credit", "gstin", "state", "address", "phone", "email"],
  vouchers: ["date", "vtype", "number", "ledger", "debit", "credit", "amount", "drcr", "narration"], items: ["item", "group", "unit", "hsn", "gst_rate", "qty", "rate", "godown"] };
const LABEL = { ledger: "Ledger / account name", group: "Group", opening: "Opening balance", drcr: "Dr / Cr", debit: "Debit", credit: "Credit", gstin: "GSTIN", state: "State", address: "Address",
  phone: "Phone", email: "Email", date: "Date", vtype: "Voucher type", number: "Voucher no.", amount: "Amount", narration: "Narration", item: "Item name", unit: "Unit", hsn: "HSN/SAC",
  gst_rate: "GST %", qty: "Opening qty", rate: "Rate", godown: "Godown" };

export const ColumnMap = ({ t, value, onChange }) => {
  const v = value || { kind: t.kind, map: t.map };
  const slug = t.file.replace(/[^a-z0-9]/gi, "-");
  return (
    <div className="rounded-lg border p-3 space-y-2" data-testid={`migration-table-${slug}`}>
      <div className="flex flex-wrap items-center gap-2 text-sm"><b className="mr-auto">{t.file}</b><span className="text-xs text-slate-500">{t.rows} rows{t.saved ? " · saved mapping used" : ""}</span>
        <select className="h-8 rounded-md border bg-white px-2 text-sm" value={v.kind} onChange={(e) => onChange({ kind: e.target.value, map: {} })} data-testid={`migration-kind-${slug}`}>
          <option value="ledgers">Ledgers / opening balances</option><option value="vouchers">Vouchers / day book</option><option value="items">Stock items</option></select></div>
      <div className="grid gap-2 sm:grid-cols-3">{FIELDS[v.kind].map((f) => <label key={f} className="flex items-center gap-2 text-xs"><span className="w-28 shrink-0 text-slate-600">{LABEL[f]}</span>
        <select className="h-8 flex-1 rounded-md border bg-white px-1 text-xs" value={v.map[f] ?? ""} onChange={(e) => onChange({ ...v, map: { ...v.map, [f]: e.target.value === "" ? undefined : Number(e.target.value) } })} data-testid={`migration-col-${slug}-${f}`}>
          <option value="">(none)</option>{t.header.map((h, i) => <option key={i} value={i}>{h || `Column ${i + 1}`}</option>)}</select></label>)}</div>
      {t.sample?.length > 0 && <div className="overflow-x-auto"><table className="text-[11px] text-slate-500"><tbody>{t.sample.map((r, i) => <tr key={i}>{r.map((c, j) => <td key={j} className="pr-3">{c}</td>)}</tr>)}</tbody></table></div>}
    </div>
  );
};
