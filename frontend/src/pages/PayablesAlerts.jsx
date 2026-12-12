import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { api, errMsg } from "@/lib/api";
import { useApp } from "@/context/AppContext";
import { dmy } from "@/lib/format";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { inr } from "@/components/catools/common";

const R37 = { nearing: ["Pay before deadline", "bg-amber-50 text-amber-700"], reverse_itc: ["Reverse ITC", "bg-red-50 text-red-700"] };
const MS = { overdue: ["Overdue", "bg-red-50 text-red-700"], due_soon: ["Due within 7 days", "bg-amber-50 text-amber-700"], ok: ["Within limit", "bg-emerald-50 text-emerald-700"] };
const Badge = ({ m, s }) => <span className={`rounded-full px-2 py-0.5 text-xs font-semibold whitespace-nowrap ${m[s][1]}`}>{m[s][0]}</span>;
const Card = ({ l, v, tone = "" }) => <div className={`rounded-xl border bg-white px-4 py-3 ${tone}`}><div className="text-xs uppercase text-slate-500">{l}</div><div className="font-mono text-lg font-bold">{v}</div></div>;

const Rate = ({ value, onSaved }) => {
  const { isAdmin } = useApp();
  const [v, setV] = useState(value);
  useEffect(() => setV(value), [value]);
  const save = async () => { try { await api.put("/alerts/payables/bank-rate", { bank_rate: Number(v) }); toast.success("Bank rate saved"); onSaved(); } catch (e) { toast.error(errMsg(e)); } };
  return <div className="flex items-center gap-2 text-sm">RBI bank rate <Input className="h-9 w-20 font-mono" value={v} disabled={!isAdmin} onChange={(e) => setV(e.target.value)} data-testid="alerts-bank-rate-input" />%
    {isAdmin && <Button size="sm" variant="outline" disabled={Number(v) === value || !(Number(v) > 0)} onClick={save} data-testid="alerts-bank-rate-save">Save</Button>}</div>;
};

export default function PayablesAlerts() {
  const [d, setD] = useState(null);
  const load = useCallback(() => api.get("/alerts/payables").then((r) => setD(r.data)).catch((e) => toast.error(errMsg(e))), []);
  useEffect(() => { load(); }, [load]);
  const s = d?.summary;
  return (
    <div className="space-y-6" data-testid="payables-alerts-page">
      <div className="flex flex-wrap items-end gap-3"><div className="mr-auto"><h1 className="font-heading text-3xl font-extrabold tracking-tight">Rule 37 & MSME payment alerts</h1>
        <p className="text-slate-500 mt-1 max-w-3xl text-sm">Unpaid supplier bills from the bill-wise payables. Rule 37: ITC must be reversed if a bill is not paid within 180 days of the invoice date. MSME (micro / small suppliers with Udyam): pay within the agreed days, at most 45, or pay interest at three times the RBI bank rate (section 16, MSMED Act) and lose the deduction under section 43B(h).</p></div>
        {d && <Rate value={d.bank_rate} onSaved={load} />}</div>
      {!d && <div className="text-slate-500">Loading...</div>}
      {s && <div className="grid grid-cols-2 gap-3 md:grid-cols-4 lg:grid-cols-7" data-testid="alerts-summary">
        <Card l="Bills at Rule 37 risk" v={s.rule37_bills} /><Card l="ITC at risk" v={inr(s.itc_at_risk)} /><Card l="ITC to reverse now" v={inr(s.itc_to_reverse)} tone={s.itc_to_reverse ? "border-red-300" : ""} />
        <Card l="MSME overdue" v={s.msme_overdue} tone={s.msme_overdue ? "border-red-300" : ""} /><Card l="MSME due in 7 days" v={s.msme_due_soon} /><Card l="MSME interest (s.16)" v={inr(s.msme_interest)} /><Card l="43B(h) disallowance" v={inr(s.disallow_43bh)} /></div>}
      {d && <div className="rounded-xl border bg-white overflow-x-auto"><h2 className="border-b px-4 py-2 font-semibold">Rule 37 - bills unpaid 150+ days ({d.rule37.length})</h2>
        <table className="w-full eb-table text-sm"><thead><tr><th>Supplier</th><th>Bill</th><th>Date</th><th className="text-right">Age</th><th className="text-right">Pending</th><th className="text-right">ITC at risk</th><th>180-day deadline</th><th>Action</th></tr></thead>
          <tbody>{!d.rule37.length && <tr><td colSpan={8} className="py-6 text-center text-slate-500">No bills near 180 days.</td></tr>}
            {d.rule37.map((r) => <tr key={`${r.voucher_no}-${r.ref_no}`} data-testid={`r37-row-${r.voucher_no}`}><td>{r.party}</td><td className="font-mono text-xs">{r.ref_no || r.voucher_no}</td><td>{dmy(r.date)}</td><td className="text-right font-mono">{r.age_days} d</td>
              <td className="text-right font-mono">{inr(r.pending)}</td><td className="text-right font-mono">{inr(r.itc_at_risk)}</td><td>{dmy(r.deadline)} <span className="text-xs text-slate-500">({r.days_left >= 0 ? `${r.days_left} days left` : `${-r.days_left} days ago`})</span></td><td><Badge m={R37} s={r.status} /></td></tr>)}</tbody></table></div>}
      {d && <div className="rounded-xl border bg-white overflow-x-auto"><h2 className="border-b px-4 py-2 font-semibold">MSME suppliers - unpaid bills ({d.msme.length})</h2>
        <table className="w-full eb-table text-sm"><thead><tr><th>Supplier</th><th>Udyam</th><th>Bill</th><th>Date</th><th className="text-right">Pending</th><th>Due date</th><th className="text-right">Interest s.16</th><th className="text-right">43B(h)</th><th>Status</th></tr></thead>
          <tbody>{!d.msme.length && <tr><td colSpan={9} className="py-6 text-center text-slate-500">No unpaid bills from MSME suppliers. Mark suppliers as Micro / Small in their ledger to track them.</td></tr>}
            {d.msme.map((r) => <tr key={`${r.voucher_no}-${r.ref_no}`} data-testid={`msme-row-${r.voucher_no}`}><td>{r.party}<div className="text-[11px] text-slate-500"><span className="capitalize">{r.category}</span> · {r.limit_days} days{r.written_agreement ? " (agreed)" : " (no written agreement)"}</div></td><td className="font-mono text-xs">{r.udyam || "-"}</td>
              <td className="font-mono text-xs">{r.ref_no || r.voucher_no}</td><td>{dmy(r.date)}</td><td className="text-right font-mono">{inr(r.pending)}</td>
              <td>{dmy(r.due_date)} <span className="text-xs text-slate-500">({r.days_left >= 0 ? `${r.days_left} days left` : `${-r.days_left} days late`})</span></td>
              <td className="text-right font-mono">{inr(r.interest_s16)}</td><td className="text-right font-mono">{r.disallow_43bh ? inr(r.disallow_43bh) : "-"}</td><td><Badge m={MS} s={r.status} /></td></tr>)}</tbody></table></div>}
    </div>
  );
}
