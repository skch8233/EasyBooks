import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { api, errMsg } from "@/lib/api";
import { useApp } from "@/context/AppContext";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { ToolHead, XlsxButton, inr, useFyCode } from "@/components/catools/common";

const LABEL = { "4A_b2c": "4A Supplies to unregistered persons (B2C)", "4B_b2b": "4B Supplies to registered persons (B2B)", "4I_credit_notes": "4I Credit notes", "4N_net": "4N Net taxable outward supplies",
  "5D_nil_exempt": "5D Nil rated / exempt", "6B_itc_availed": "6B ITC availed (inputs, capital goods, services)" };
const H = ["taxable", "igst", "cgst", "sgst"];

const TaxTable = ({ title, rows }) => (
  <div className="rounded-xl border bg-white overflow-x-auto"><div className="border-b px-4 py-2 font-semibold text-sm">{title}</div>
    <table className="w-full eb-table text-sm"><thead><tr><th>Row</th>{H.map((h) => <th key={h} className="text-right uppercase">{h === "taxable" ? "Taxable value" : h}</th>)}</tr></thead>
      <tbody>{Object.entries(rows).map(([k, v]) => <tr key={k} data-testid={`gstr9-row-${k}`}><td>{LABEL[k] || k}</td>{H.map((h) => <td key={h} className="text-right font-mono">{v[h] === undefined ? "-" : inr(v[h])}</td>)}</tr>)}</tbody></table></div>
);

const Adjustments = ({ fy, lines, onSaved, canWrite }) => {
  const [rows, setRows] = useState(lines.length ? lines : [{ label: "", amount: "" }]);
  useEffect(() => setRows(lines.length ? lines : [{ label: "", amount: "" }]), [lines]);
  const save = async () => {
    try { await api.put("/ca-tools/gstr9/adjustments", { lines: rows.map((r) => ({ ...r, amount: Number(r.amount || 0) })) }, { params: { fy } }); toast.success("Adjustments saved"); onSaved(); } catch (e) { toast.error(errMsg(e)); }
  };
  return (
    <div className="space-y-2" data-testid="gstr9c-adjustments">
      {rows.map((r, i) => <div key={i} className="flex gap-2"><Input className="h-9" placeholder="e.g. Unbilled revenue at year end" value={r.label} disabled={!canWrite} onChange={(e) => setRows(rows.map((x, j) => (j === i ? { ...x, label: e.target.value } : x)))} data-testid={`gstr9c-adj-label-${i}`} />
        <Input className="h-9 w-40 font-mono" placeholder="± amount" value={r.amount} disabled={!canWrite} onChange={(e) => setRows(rows.map((x, j) => (j === i ? { ...x, amount: e.target.value } : x)))} data-testid={`gstr9c-adj-amount-${i}`} /></div>)}
      {canWrite && <div className="flex gap-2"><Button size="sm" variant="outline" onClick={() => setRows([...rows, { label: "", amount: "" }])} data-testid="gstr9c-adj-add">Add line</Button><Button size="sm" onClick={save} data-testid="gstr9c-adj-save">Save adjustments</Button></div>}
    </div>
  );
};

export default function Gstr9() {
  const { canWrite } = useApp();
  const fy = useFyCode();
  const [d, setD] = useState(null);
  const load = useCallback(() => api.get("/ca-tools/gstr9", { params: { fy } }).then((r) => setD(r.data)).catch((e) => toast.error(errMsg(e))), [fy]);
  useEffect(() => { load(); }, [load]);
  const c = d?.gstr9c;
  return (
    <div className="space-y-6" data-testid="ca-gstr9-page">
      <ToolHead title="GSTR-9 / 9C working" sub={`Annual return for FY ${fy} built from the year's GSTR-1 and GSTR-3B figures in these books, with the 9C reconciliation of turnover and ITC. Use it to prepare the return on the GST portal; nothing is filed from here.`}>
        <XlsxButton url="/ca-tools/gstr9/xlsx" params={{ fy }} name={`GSTR9_${fy}.xlsx`} testid="gstr9-xlsx" />
      </ToolHead>
      {!d && <div className="text-slate-500">Loading...</div>}
      {d && <>
        <TaxTable title="Table 4 - Outward supplies on which tax is payable" rows={d.table4} />
        <div className="grid gap-4 lg:grid-cols-2"><TaxTable title="Table 5 - Outward supplies without tax" rows={d.table5} /><TaxTable title="Table 6 - Input tax credit availed" rows={d.table6} /></div>
        <div className="rounded-xl border bg-white overflow-x-auto"><div className="border-b px-4 py-2 font-semibold text-sm">Table 9 - Tax payable and paid</div>
          <table className="w-full eb-table text-sm"><thead><tr><th>Head</th><th className="text-right">Payable</th><th className="text-right">Paid through ITC</th><th className="text-right">Paid in cash</th></tr></thead>
            <tbody>{["igst", "cgst", "sgst"].map((h) => <tr key={h}><td className="uppercase">{h}</td><td className="text-right font-mono">{inr(d.table9.tax_payable[h])}</td><td className="text-right font-mono">{inr(d.table9.paid_itc[h])}</td><td className="text-right font-mono">{inr(d.table9.paid_cash[h])}</td></tr>)}</tbody></table></div>
        <div className="rounded-xl border bg-white overflow-x-auto"><div className="border-b px-4 py-2 font-semibold text-sm">Table 17 - HSN-wise summary of outward supplies ({d.table17_hsn.length})</div>
          <table className="w-full eb-table text-sm"><thead><tr><th>HSN</th><th>Rate</th><th className="text-right">Qty</th>{H.map((h) => <th key={h} className="text-right uppercase">{h}</th>)}</tr></thead>
            <tbody>{d.table17_hsn.map((r) => <tr key={`${r.hsn}-${r.rate}`}><td className="font-mono">{r.hsn}</td><td>{r.rate}%</td><td className="text-right font-mono">{r.qty}</td>{H.map((h) => <td key={h} className="text-right font-mono">{inr(r[h])}</td>)}</tr>)}</tbody></table></div>
        <div className="rounded-xl border bg-white p-5 space-y-4" data-testid="gstr9c-card">
          <h2 className="font-heading text-lg font-bold">GSTR-9C reconciliation</h2>
          <div className="grid gap-3 md:grid-cols-2">
            <div className="space-y-1 text-sm">{[["Turnover as per books (P&L sales)", c.turnover_books], ["Adjusted turnover", c.adjusted_turnover], ["Turnover declared in GSTR-9 (4N + 5D)", c.turnover_gstr9], ["Unreconciled turnover", c.unreconciled_turnover, "turnover"]].map(([l, v, k]) =>
              <div key={l} className="flex justify-between border-b py-1"><span>{l}</span><span className={`font-mono ${k && Math.abs(v) > 1 ? "text-red-600 font-bold" : ""}`} data-testid={k ? "gstr9c-unreconciled-turnover" : undefined}>{inr(v)}</span></div>)}</div>
            <div className="space-y-1 text-sm">{[["ITC as per books (input GST ledgers)", c.itc_books], ["ITC availed in GSTR-9 (6B)", c.itc_gstr9], ["Unreconciled ITC", c.unreconciled_itc, "itc"]].map(([l, v, k]) =>
              <div key={l} className="flex justify-between border-b py-1"><span>{l}</span><span className={`font-mono ${k && Math.abs(v) > 1 ? "text-red-600 font-bold" : ""}`} data-testid={k ? "gstr9c-unreconciled-itc" : undefined}>{inr(v)}</span></div>)}</div>
          </div>
          <div><div className="text-sm font-medium mb-2">Reconciling items (added to books turnover; use minus for deductions)</div><Adjustments fy={fy} lines={c.adjustments} onSaved={load} canWrite={canWrite} /></div>
        </div>
      </>}
    </div>
  );
}
