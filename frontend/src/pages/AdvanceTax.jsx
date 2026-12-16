import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { BellRing, CalendarClock } from "lucide-react";
import { api, errMsg } from "@/lib/api";
import { amt, dmy } from "@/lib/format";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useApp } from "@/context/AppContext";

const fyNow = () => { const d = new Date(); const y = d.getMonth() >= 3 ? d.getFullYear() : d.getFullYear() - 1; return `${y}-${String(y + 1).slice(2)}`; };
const Stat = ({ l, v, testid, tone = "" }) => <div className="rounded-xl border bg-white p-4"><div className="text-xs font-semibold uppercase tracking-wide text-slate-500">{l}</div><div className={`mt-1 font-mono text-xl font-bold ${tone}`} data-testid={testid}>{v}</div></div>;

const Settings = ({ d, fy, onSaved }) => {
  const [f, setF] = useState(d.settings);
  useEffect(() => setF(d.settings), [d]);
  const save = async () => {
    try {
      const { data } = await api.put("/advance-tax/settings", { ...f, estimated_income: f.estimated_income === "" || f.estimated_income == null ? null : Number(f.estimated_income), expected_tds: f.expected_tds === "" || f.expected_tds == null ? null : Number(f.expected_tds) }, { params: { fy } });
      toast.success("Saved"); onSaved(data);
    } catch (e) { toast.error(errMsg(e)); }
  };
  return (
    <div className="rounded-xl border bg-white p-5 space-y-3" data-testid="adv-settings">
      <h2 className="font-heading text-lg font-bold">Estimate</h2>
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <div className="space-y-1"><Label className="text-xs">Your estimate of the year's income (blank = projected from books)</Label><Input type="number" value={f.estimated_income ?? ""} onChange={(e) => setF({ ...f, estimated_income: e.target.value })} data-testid="adv-estimated-income" /></div>
        <div className="space-y-1"><Label className="text-xs">Expected TDS for the year (blank = from books)</Label><Input type="number" value={f.expected_tds ?? ""} onChange={(e) => setF({ ...f, expected_tds: e.target.value })} data-testid="adv-expected-tds" /></div>
        <div className="space-y-1"><Label className="text-xs">Return filing date (for 234B)</Label><Input type="date" value={f.filing_date || ""} onChange={(e) => setF({ ...f, filing_date: e.target.value })} data-testid="adv-filing-date" /></div>
        <div className="flex flex-col justify-end gap-2 text-sm">
          <label className="flex items-center gap-2"><input type="checkbox" checked={!!f.presumptive} onChange={(e) => setF({ ...f, presumptive: e.target.checked })} data-testid="adv-presumptive" />Presumptive 44AD / 44ADA (one instalment by 15 March)</label>
          <label className="flex items-center gap-2"><input type="checkbox" checked={!!f.reminders} onChange={(e) => setF({ ...f, reminders: e.target.checked })} data-testid="adv-reminders" />Email reminders 7 days and 1 day before</label>
        </div>
      </div>
      <Button onClick={save} data-testid="adv-save">Save and recalculate</Button>
    </div>
  );
};

export default function AdvanceTax() {
  const { fy: hdr } = useApp();
  const fy = /^\d{4}-\d{2}$/.test(hdr?.name || "") ? hdr.name : fyNow();
  const [d, setD] = useState(null);
  const load = useCallback(() => api.get("/advance-tax", { params: { fy } }).then((r) => setD(r.data)).catch((e) => toast.error(errMsg(e))), [fy]);
  useEffect(() => { load(); }, [load]);
  if (!d) return <div className="text-slate-500" data-testid="adv-loading">Loading...</div>;
  return (
    <div className="space-y-6" data-testid="advance-tax-page">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div><h1 className="font-heading text-3xl font-extrabold tracking-tight">Advance tax</h1><p className="mt-1 text-slate-500">Estimate from your books, instalments, and interest u/s 234B / 234C.</p></div>
        <div className="rounded-md border bg-white px-3 py-2 text-sm font-semibold" data-testid="adv-fy">FY {fy} <span className="font-normal text-slate-500">(change it in the header)</span></div>
      </div>
      {d.next && d.applies && <div className="flex items-center gap-3 rounded-xl border border-amber-200 bg-amber-50 p-4 text-amber-900" data-testid="adv-next">
        <CalendarClock className="h-6 w-6" /><div><b>Next instalment: {dmy(d.next.due)}</b> ({d.next.days_left} days) - pay about <b className="font-mono">{amt(d.next.pay_now)}</b> to reach {d.next.cum_pct}% of the year's tax.</div>
      </div>}
      {!d.applies && <p className="rounded-xl border bg-emerald-50 p-4 text-emerald-800" data-testid="adv-not-applicable">Tax after TDS is below Rs 10,000, so advance tax is not needed (section 208).</p>}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Stat l={d.estimated_by_user ? "Income (your estimate)" : `Projected income (${d.months_in_books} months of books)`} v={amt(d.income)} testid="adv-income" />
        <Stat l="Tax for the year" v={amt(d.tax.total)} testid="adv-tax" /><Stat l="Less TDS" v={amt(d.tds)} testid="adv-tds" /><Stat l="Paid so far" v={amt(d.paid)} testid="adv-paid" />
      </div>
      <div className="overflow-x-auto rounded-xl border bg-white">
        <table className="w-full eb-table min-w-[720px]" data-testid="adv-schedule"><thead><tr><th>Due date</th><th>Cumulative</th><th className="text-right">Should have paid</th><th className="text-right">Paid by due date</th><th className="text-right">Shortfall</th><th className="text-right">234C interest</th></tr></thead>
          <tbody>{(d.rows || []).map((r) => <tr key={r.due} data-testid={`adv-row-${r.due}`}><td>{dmy(r.due)}</td><td>{r.cum_pct}%</td><td className="text-right font-mono">{amt(r.needed)}</td><td className="text-right font-mono">{amt(r.paid_by_due)}</td><td className="text-right font-mono">{amt(r.shortfall)}</td><td className="text-right font-mono">{amt(r.interest_234c)}{r.projected && r.interest_234c > 0 && <div className="text-[10px] font-sans text-slate-400" data-testid={`adv-projected-${r.due}`}>projected if unpaid</div>}</td></tr>)}
            {!d.rows?.length && <tr><td colSpan={6} className="text-center text-slate-500">No instalments needed.</td></tr>}</tbody></table>
      </div>
      <div className="grid gap-4 sm:grid-cols-3">
        <Stat l="Interest u/s 234C" v={amt(d.interest_234c)} testid="adv-234c" />
        <Stat l={`Interest u/s 234B (${d.months_234b} months${d.projected_234b ? ", projected" : ""})`} v={amt(d.interest_234b)} testid="adv-234b" />
        <Stat l="Total interest" v={amt(d.total_interest)} testid="adv-total-interest" tone={d.total_interest ? "text-rose-600" : ""} />
      </div>
      <Settings d={d} fy={fy} onSaved={setD} />
      <div className="rounded-xl border bg-white p-5" data-testid="adv-payments">
        <h2 className="font-heading text-lg font-bold">Payments found in the books</h2>
        <p className="text-xs text-slate-500">Record advance tax as a payment debiting a ledger named "Advance Tax". It shows up here automatically.</p>
        <ul className="mt-2 text-sm">{d.payments.map((p) => <li key={p.voucher_no} className="flex justify-between border-b py-1.5"><span>{dmy(p.date)} · {p.voucher_no}</span><span className="font-mono">{amt(p.amount)}</span></li>)}
          {!d.payments.length && <li className="text-slate-500">No advance tax payments yet.</li>}</ul>
        <p className="mt-3 flex items-center gap-2 text-xs text-slate-500"><BellRing className="h-4 w-4" />Interest is an estimate: 1% a month on the shortfall, rounded down to the nearest Rs 100. For instalments not yet due, it shows what you would owe if nothing more is paid.</p>
      </div>
    </div>
  );
}
