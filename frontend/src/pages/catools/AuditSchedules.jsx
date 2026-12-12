import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { api, errMsg } from "@/lib/api";
import { useApp } from "@/context/AppContext";
import { Textarea } from "@/components/ui/textarea";
import { ToolHead, XlsxButton, inr, useFyCode } from "@/components/catools/common";

const STATUS = [["", "-"], ["yes", "Yes"], ["no", "No"], ["na", "Not applicable"], ["qualified", "Qualified / comment"]];

const Clause = ({ c, kind, fy, canWrite }) => {
  const [f, setF] = useState({ status: c.status, remark: c.remark });
  const [dirty, setDirty] = useState(false);
  const save = async (v = f) => {
    try { await api.put(`/ca-tools/audit/${kind}`, { no: c.no, ...v }, { params: { fy } }); setDirty(false); toast.success(`Clause ${c.no} saved`); } catch (e) { toast.error(errMsg(e)); }
  };
  return (
    <tr data-testid={`audit-clause-${c.no}`}>
      <td className="font-mono text-xs align-top whitespace-nowrap">{kind === "caro" ? `3(${c.no})` : c.no}</td>
      <td className="align-top"><div className="font-medium text-sm">{c.title}</div><div className="text-xs text-emerald-800 mt-1" data-testid={`audit-auto-${c.no}`}>{c.auto}</div></td>
      <td className="align-top"><select className="h-9 rounded-md border bg-white px-2 text-sm" disabled={!canWrite} value={f.status} onChange={(e) => { const v = { ...f, status: e.target.value }; setF(v); save(v); }} data-testid={`audit-status-${c.no}`}>
        {STATUS.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></td>
      <td className="align-top w-[38%]"><Textarea rows={2} disabled={!canWrite} value={f.remark} onChange={(e) => { setF({ ...f, remark: e.target.value }); setDirty(true); }} onBlur={() => dirty && save()} placeholder="Auditor's remark" data-testid={`audit-remark-${c.no}`} /></td>
    </tr>
  );
};

const List = ({ title, rows, cols }) => !rows?.length ? null : (
  <div className="rounded-xl border bg-white"><div className="border-b px-4 py-2 font-semibold text-sm">{title} ({rows.length})</div>
    <table className="w-full eb-table text-sm"><thead><tr>{cols.map(([k, l]) => <th key={k}>{l}</th>)}</tr></thead>
      <tbody>{rows.map((r, i) => <tr key={i}>{cols.map(([k]) => <td key={k} className={typeof r[k] === "number" ? "text-right font-mono" : ""}>{typeof r[k] === "number" ? inr(r[k]) : r[k]}</td>)}</tr>)}</tbody></table></div>
);

export default function AuditSchedules() {
  const { canWrite } = useApp();
  const fy = useFyCode();
  const [kind, setKind] = useState("3cd");
  const [d, setD] = useState(null);
  const load = useCallback(() => { setD(null); api.get(`/ca-tools/audit/${kind}`, { params: { fy } }).then((r) => setD(r.data)).catch((e) => toast.error(errMsg(e))); }, [kind, fy]);
  useEffect(() => { load(); }, [load]);
  const a = d?.data;
  return (
    <div className="space-y-6" data-testid="ca-audit-page">
      <ToolHead title="Audit schedules" sub={`Form 3CD (tax audit) and CARO 2020 (company audit) for FY ${fy}, filled from these books. Add your status and remarks clause by clause; they are saved for this client and year.`}>
        <div className="flex rounded-full border p-1">{[["3cd", "Form 3CD"], ["caro", "CARO 2020"]].map(([k, l]) =>
          <button key={k} onClick={() => setKind(k)} className={`rounded-full px-4 py-1.5 text-sm font-medium transition-colors ${kind === k ? "bg-primary text-white" : ""}`} data-testid={`audit-kind-${k}`}>{l}</button>)}</div>
        <XlsxButton url={`/ca-tools/audit/${kind}/xlsx`} params={{ fy }} name={`${kind === "3cd" ? "Form_3CD" : "CARO_2020"}_${fy}.xlsx`} testid="audit-xlsx" />
      </ToolHead>
      {!d && <div className="text-slate-500">Loading...</div>}
      {d?.note && <div className="rounded-lg bg-amber-50 px-4 py-3 text-sm text-amber-800" data-testid="audit-note">{d.note}</div>}
      {a && <div className="grid grid-cols-2 gap-3 md:grid-cols-4" data-testid="audit-figures">
        {[["Turnover", inr(a.turnover)], ["Gross profit", `${inr(a.gross_profit)} (${a.gp_pct}%)`], ["Net profit", `${inr(a.net_profit)} (${a.np_pct}%)`], ["Current ratio", a.current_ratio ?? "-"]].map(([l, v]) =>
          <div key={l} className="rounded-xl border bg-white px-4 py-3"><div className="text-xs uppercase text-slate-500">{l}</div><div className="font-mono font-bold">{v}</div></div>)}</div>}
      {d && <div className="rounded-xl border bg-white overflow-x-auto"><table className="w-full eb-table"><thead><tr><th>Clause</th><th>Particulars / from the books</th><th>Status</th><th>Remark</th></tr></thead>
        <tbody>{d.clauses.map((c) => <Clause key={`${kind}-${c.no}`} c={c} kind={kind} fy={fy} canWrite={canWrite} />)}</tbody></table></div>}
      {a && kind === "3cd" && <div className="grid gap-4 lg:grid-cols-2">
        <List title="Cash expense payments over ₹10,000 - 40A(3)" rows={a.cash_40a3} cols={[["date", "Date"], ["voucher_no", "Voucher"], ["ledger", "Ledger"], ["amount", "Amount"]]} />
        <List title="Cash loans over ₹20,000 - 269SS / 269T" rows={a.cash_269} cols={[["date", "Date"], ["ledger", "Ledger"], ["type", "Type"], ["amount", "Amount"]]} />
        <List title="Statutory dues open at year end - 43B" rows={a.statutory_dues} cols={[["ledger", "Ledger"], ["balance", "Balance"]]} />
        <List title="TDS deducted and paid" rows={a.tds} cols={[["ledger", "Ledger"], ["deducted", "Deducted"], ["paid", "Paid"], ["unpaid", "Unpaid"]]} />
      </div>}
    </div>
  );
}
