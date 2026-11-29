import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { Printer } from "lucide-react";
import { api, errMsg } from "@/lib/api";
import { dmy, inr } from "@/lib/format";
import { Button } from "@/components/ui/button";
import { StatementPicker } from "@/components/ca/BankUpload";

const Card = ({ l, v, t, tone = "" }) => <div className="rounded-xl border bg-white p-4"><div className="text-xs uppercase text-slate-500">{l}</div><div className={`mt-1 num text-xl font-semibold ${tone}`} data-testid={t}>{v}</div></div>;
const Sec = ({ title, children, t }) => <section className="rounded-xl border bg-white" data-testid={t}><h3 className="border-b px-4 py-3 font-semibold">{title}</h3><div className="overflow-x-auto">{children}</div></section>;
const signed = (x) => (x.credit ? x.credit : -x.debit);

export const BankReconcile = ({ bid, ro, sid, setSid }) => {
  const [d, setD] = useState(null);
  const [pick, setPick] = useState({});
  const base = `/ca/clients/${bid}/bank/reconcile/${sid}`;
  const load = useCallback(() => sid && api.get(base).then((r) => setD(r.data)).catch((e) => toast.error(errMsg(e))), [base, sid]);
  useEffect(() => { setD(null); load(); }, [load]);
  const match = async (txn_id, voucher_id) => { try { await api.post(`${base}/match`, { txn_id, voucher_id }); load(); } catch (e) { toast.error(errMsg(e)); } };
  const s = d?.summary;
  return (
    <div className="space-y-4" data-testid="bank-reconcile">
      <div className="flex items-center gap-2 print:hidden"><StatementPicker bid={bid} sid={sid} setSid={setSid} />{d && <Button variant="outline" className="ml-auto" onClick={() => window.print()} data-testid="recon-print"><Printer className="h-4 w-4 mr-1" />Print report</Button>}</div>
      {d && <>
        <div className="hidden print:block"><h1 className="text-xl font-bold">Bank Reconciliation - {d.statement.bank_name} ({d.statement.bank_ledger_name})</h1><p>{dmy(d.statement.period_from)} to {dmy(d.statement.period_to)}</p></div>
        <div className={`rounded-xl border p-4 font-semibold ${s.reconciled ? "bg-emerald-50 text-emerald-800 border-emerald-200" : "bg-amber-50 text-amber-800 border-amber-200"}`} data-testid="recon-status">
          {s.reconciled ? "Reconciled - statement and books agree." : "Not reconciled yet - see the differences below."}</div>
        <div className="grid gap-3 grid-cols-2 lg:grid-cols-7">
          <Card l="Closing as per statement" v={s.closing_statement != null ? inr(s.closing_statement) : "-"} t="recon-closing-stmt" />
          <Card l="Closing as per books" v={inr(s.closing_books)} t="recon-closing-books" />
          <Card l="Difference" v={s.difference != null ? inr(s.difference) : "-"} t="recon-difference" tone={Math.abs(s.difference || 0) > 0.009 ? "text-red-600" : "text-emerald-700"} />
          <Card l="Opening difference" v={inr(s.opening_difference)} t="recon-opening-diff" tone={Math.abs(s.opening_difference) > 0.009 ? "text-amber-700" : ""} />
          <Card l="In statement, not in books" v={`${s.unmatched_statement} · ${inr(s.missing_in_books)}`} t="recon-missing-books" />
          <Card l="In books, not in statement" v={`${s.unmatched_books} · ${inr(s.missing_in_statement)}`} t="recon-missing-stmt" />
          <Card l="Unexplained" v={s.unexplained != null ? inr(s.unexplained) : "-"} t="recon-unexplained" tone={Math.abs(s.unexplained || 0) > 0.009 ? "text-red-600" : ""} />
        </div>
        <Sec title={`Missing in books (${d.unmatched_statement.length})`} t="recon-unmatched-stmt"><table className="w-full text-sm"><tbody>
          {d.unmatched_statement.map((t) => <tr key={t.id} className="border-t" data-testid={`recon-stmt-${t.seq}`}><td className="p-2 font-mono text-xs">{dmy(t.date)}</td><td className="p-2">{t.description}</td>
            <td className="p-2 text-right num">{inr(signed(t))}</td><td className="p-2 text-xs capitalize">{t.status}</td>
            <td className="p-2 print:hidden">{!ro && d.unmatched_books.length > 0 && <div className="flex gap-1"><select className="h-8 rounded border px-1 text-xs" value={pick[t.id] || ""} onChange={(e) => setPick({ ...pick, [t.id]: e.target.value })} data-testid={`recon-pick-${t.seq}`}>
              <option value="">Match with a book entry...</option>{d.unmatched_books.map((v) => <option key={v.id} value={v.id}>{v.voucher_no} · {dmy(v.date)} · {inr(v.amount)}</option>)}</select>
              <Button size="sm" variant="outline" className="h-8" disabled={!pick[t.id]} onClick={() => match(t.id, pick[t.id])} data-testid={`recon-match-${t.seq}`}>Match</Button></div>}</td></tr>)}
          {!d.unmatched_statement.length && <tr><td className="p-4 text-slate-500">Every statement entry is in the books.</td></tr>}</tbody></table></Sec>
        <Sec title={`Missing in statement (${d.unmatched_books.length})`} t="recon-unmatched-books"><table className="w-full text-sm"><tbody>
          {d.unmatched_books.map((v) => <tr key={v.id} className="border-t"><td className="p-2 font-mono text-xs">{dmy(v.date)}</td><td className="p-2 font-mono text-xs">{v.voucher_no}</td><td className="p-2">{v.party || v.narration}</td><td className="p-2 text-right num">{inr(v.amount)}</td></tr>)}
          {!d.unmatched_books.length && <tr><td className="p-4 text-slate-500">No book entries missing from the statement.</td></tr>}</tbody></table></Sec>
        <Sec title={`Matched (${d.matched.length})`} t="recon-matched"><table className="w-full text-sm"><tbody>
          {d.matched.map((m) => <tr key={m.txn.id} className="border-t"><td className="p-2 font-mono text-xs">{dmy(m.txn.date)}</td><td className="p-2">{m.txn.description}</td><td className="p-2 text-right num">{inr(signed(m.txn))}</td>
            <td className="p-2 font-mono text-xs">{m.voucher_no}{m.manual && " (manual)"}</td>
            <td className="p-2 print:hidden">{!ro && m.manual && <Button size="sm" variant="ghost" className="h-7 text-xs" onClick={() => match(m.txn.id, null)}>Unmatch</Button>}</td></tr>)}</tbody></table></Sec>
        {(d.duplicates.length > 0 || d.book_duplicates.length > 0) && <Sec title="Possible duplicates" t="recon-duplicates"><ul className="p-4 text-sm space-y-1">
          {d.duplicates.map((t) => <li key={t.id}>Statement #{t.seq} {dmy(t.date)} {t.description} {inr(signed(t))} - also in an earlier upload</li>)}
          {d.book_duplicates.map((b) => <li key={b.voucher_no}>Books: {b.voucher_no} and {b.other} on {dmy(b.date)} for {inr(b.amount)}</li>)}</ul></Sec>}
      </>}
    </div>
  );
};
