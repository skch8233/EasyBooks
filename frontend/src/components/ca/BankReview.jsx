import { useCallback, useEffect, useMemo, useState } from "react";
import { toast } from "sonner";
import { Check, Eye, Link2, Pencil, RotateCcw, X } from "lucide-react";
import { api, errMsg } from "@/lib/api";
import { dmy, inr } from "@/lib/format";
import { Button } from "@/components/ui/button";
import { SearchSelect } from "@/components/SearchSelect";
import { StatementPicker } from "@/components/ca/BankUpload";
import { TxnDialog } from "@/components/ca/TxnDialog";

const amt = (n) => (n ? Number(n).toLocaleString("en-IN", { minimumFractionDigits: 2 }) : "");
const Conf = ({ c }) => <span className={`rounded px-1.5 py-0.5 text-[11px] font-bold ${c >= 0.9 ? "bg-emerald-100 text-emerald-800" : c >= 0.75 ? "bg-sky-100 text-sky-800" : "bg-amber-100 text-amber-800"}`}>{Math.round(c * 100)}%</span>;
const STAT = { pending: "bg-slate-100", posted: "bg-emerald-100 text-emerald-800", rejected: "bg-red-100 text-red-700" };
const FILTERS = [["all", "All"], ["pending", "Pending"], ["low", "Needs a ledger"], ["dup", "Possible duplicates"], ["posted", "Posted"], ["rejected", "Rejected"]];

export const useLedgers = (bid) => {
  const [l, setL] = useState([]);
  const load = useCallback(() => api.get(`/ca/clients/${bid}/bank/ledgers`).then((r) => setL(r.data)), [bid]);
  useEffect(() => { load(); }, [load]);
  return [l, load];
};
export const ledgerOptions = (ledgers) => ledgers.map((x) => ({ value: x.id, label: x.name, sub: x.group_name }));

const Summary = ({ st }) => {
  const v = st.validation;
  return (
    <div className="rounded-xl border bg-white p-4 text-sm grid gap-3 md:grid-cols-5" data-testid="statement-summary">
      <div><div className="text-xs text-slate-500">Bank / layout</div><b>{st.bank_name}</b><div className="text-xs">{st.layout} · {st.method.toUpperCase()}</div></div>
      <div><div className="text-xs text-slate-500">Opening</div><b className="num" data-testid="stmt-opening">{v.opening != null ? inr(v.opening) : "-"}</b></div>
      <div><div className="text-xs text-slate-500">Deposits / withdrawals</div><b className="num">{inr(v.total_credit)}</b> / <b className="num">{inr(v.total_debit)}</b></div>
      <div><div className="text-xs text-slate-500">Closing</div><b className="num" data-testid="stmt-closing">{v.closing != null ? inr(v.closing) : "-"}</b></div>
      <div data-testid="stmt-validation">{v.ok ? <span className="font-semibold text-emerald-700">All balances check out</span> : <details><summary className="cursor-pointer font-semibold text-amber-700">{v.issues.length} balance issue(s)</summary>
        <ul className="mt-1 list-disc pl-4 text-xs text-slate-600">{v.issues.map((i) => <li key={i}>{i}</li>)}</ul></details>}</div>
    </div>
  );
};

const Row = ({ t, sel, toggle, ledgers, ro, act, setLedger, edit }) => {
  const s = t.suggestion;
  const opts = ledgerOptions(ledgers);
  const pending = t.status === "pending";
  return (
    <tr className={`border-t align-top ${t.duplicate_of ? "bg-red-50/50" : ""}`} data-testid={`txn-row-${t.seq}`}>
      <td className="p-2">{pending && !ro && <input type="checkbox" checked={sel} onChange={() => toggle(t.id)} data-testid={`txn-select-${t.seq}`} />}</td>
      <td className="p-2 font-mono text-xs whitespace-nowrap">{dmy(t.date)}</td>
      <td className="p-2 max-w-[320px]"><div className="break-words">{t.description}</div>
        <div className="text-[11px] text-slate-500">{[t.utr && `UTR ${t.utr}`, t.cheque && `Chq ${t.cheque}`, s.reason].filter(Boolean).join(" · ")}</div>
        {t.duplicate_of && <div className="text-[11px] font-semibold text-red-600" data-testid={`txn-dup-${t.seq}`}>Possible duplicate of an earlier upload</div>}
        {t.book_match_no && pending && <div className="text-[11px] font-semibold text-sky-700">Already in books? {t.book_match_no}</div>}
        {t.splits?.length > 0 && <div className="text-[11px] text-violet-700">Split into {t.splits.length} lines</div>}</td>
      <td className="p-2 text-right num text-red-700">{amt(t.debit)}</td><td className="p-2 text-right num text-emerald-700">{amt(t.credit)}</td>
      <td className="p-2 text-right num text-slate-500 text-xs">{t.balance != null ? amt(t.balance) : ""}</td>
      <td className="p-2 min-w-[220px]">{pending && !ro && !t.splits?.length ? <SearchSelect className="h-9" testid={`txn-ledger-${t.seq}`} value={s.ledger_id || ""} onChange={(v) => setLedger(t, v)}
        placeholder={s.new_ledger ? `New: ${s.new_ledger.name}` : "Choose ledger"} options={opts} /> :
        <span className="text-sm" data-testid={`txn-posted-ledgers-${t.seq}`}>{t.posted_ledgers?.length ? t.posted_ledgers.map((x) => x.name).join(", ") : t.splits?.length ? `Split: ${t.splits.map((x) => ledgers.find((l) => l.id === x.ledger_id)?.name || x.new_ledger?.name).join(", ")}` : ledgers.find((x) => x.id === s.ledger_id)?.name || (s.new_ledger ? `New: ${s.new_ledger.name}` : "-")}</span>}
        {s.new_ledger && !s.ledger_id && pending && <div className="text-[11px] text-amber-700 mt-0.5">New ledger "{s.new_ledger.name}" will be created on approval</div>}
        {s.match && <div className="text-[11px] text-emerald-700 mt-0.5">Settles {s.match.number}</div>}</td>
      <td className="p-2">{pending ? <Conf c={s.confidence} /> : <span className="text-xs text-slate-400">-</span>}</td>
      <td className="p-2"><span className={`rounded-full px-2 py-0.5 text-xs font-semibold capitalize ${STAT[t.status]}`} data-testid={`txn-status-${t.seq}`}>{t.status}</span>
        {t.voucher_no && <div className="text-[11px] font-mono text-slate-500">{t.voucher_no}</div>}</td>
      <td className="p-2 whitespace-nowrap">{ro ? <Button size="icon" variant="outline" className="h-8 w-8" title="View details" onClick={() => edit(t)} data-testid={`txn-view-${t.seq}`}><Eye className="h-4 w-4" /></Button> : <div className="flex gap-1">
        {pending && <Button size="icon" className="h-8 w-8" title="Approve & post" onClick={() => act(t, "approve")} data-testid={`txn-approve-${t.seq}`}><Check className="h-4 w-4" /></Button>}
        {pending && t.book_match_voucher_id && <Button size="icon" variant="outline" className="h-8 w-8" title={`Link to ${t.book_match_no} (no new entry)`} onClick={() => act(t, "link")} data-testid={`txn-link-${t.seq}`}><Link2 className="h-4 w-4" /></Button>}
        <Button size="icon" variant="outline" className="h-8 w-8" title="Edit / split / notes / history" onClick={() => edit(t)} data-testid={`txn-edit-${t.seq}`}><Pencil className="h-4 w-4" /></Button>
        {pending && <Button size="icon" variant="ghost" className="h-8 w-8 text-red-600" title="Reject" onClick={() => act(t, "reject")} data-testid={`txn-reject-${t.seq}`}><X className="h-4 w-4" /></Button>}
        {t.status !== "pending" && <Button size="icon" variant="ghost" className="h-8 w-8" title={t.status === "posted" ? "Reverse posting" : "Restore to pending"} onClick={() => act(t, "reverse")} data-testid={`txn-reverse-${t.seq}`}><RotateCcw className="h-4 w-4" /></Button>}
      </div>}</td>
    </tr>
  );
};

export const BankReview = ({ bid, ro, sid, setSid, onChange }) => {
  const [st, setSt] = useState(null);
  const [ledgers, loadLedgers] = useLedgers(bid);
  const [sel, setSel] = useState([]);
  const [flt, setFlt] = useState("all");
  const [editing, setEditing] = useState(null);
  const base = `/ca/clients/${bid}/bank`;
  const load = useCallback(() => sid && api.get(`${base}/statements/${sid}`).then((r) => setSt(r.data)).catch((e) => toast.error(errMsg(e))), [base, sid]);
  useEffect(() => { setSt(null); setSel([]); load(); }, [load]);
  const after = () => { load(); loadLedgers(); onChange(); };
  const act = async (t, kind) => {
    try {
      if (kind === "approve" || kind === "link") await api.post(`${base}/txns/${t.id}/approve${kind === "link" ? "?link=true" : ""}`);
      else { const reason = window.prompt(kind === "reject" ? "Why reject this entry?" : "Reason for reversing (kept in the audit trail)"); if (!reason) return; await api.post(`${base}/txns/${t.id}/${kind}`, { reason }); }
      after();
    } catch (e) { toast.error(errMsg(e)); }
  };
  const setLedger = async (t, v) => { try { await api.put(`${base}/txns/${t.id}`, { ledger_id: v, reason: "Ledger chosen" }); load(); } catch (e) { toast.error(errMsg(e)); } };
  const bulk = async () => {
    try {
      const { data } = await api.post(`${base}/approve`, { ids: sel });
      toast.success(`${data.posted} posted${data.skipped.length ? `, ${data.skipped.length} need review` : ""}`);
      if (data.skipped.length) toast.message(data.skipped.slice(0, 4).map((s) => `#${s.seq}: ${s.reason}`).join("\n"));
      setSel([]); after();
    } catch (e) { toast.error(errMsg(e)); }
  };
  const rows = useMemo(() => (st?.txns || []).filter((t) => flt === "all" || (flt === "low" ? t.status === "pending" && t.suggestion.confidence < 0.75 && !t.confirmed : flt === "dup" ? t.duplicate_of : t.status === flt)), [st, flt]);
  const pend = rows.filter((t) => t.status === "pending").map((t) => t.id);
  return (
    <div className="space-y-4" data-testid="bank-review">
      <StatementPicker bid={bid} sid={sid} setSid={setSid} />
      {!sid && <p className="text-slate-500 text-sm">Upload a statement first.</p>}
      {st && <>
        <Summary st={st} />
        <div className="flex flex-wrap items-center gap-2">
          {FILTERS.map(([k, l]) => <button key={k} onClick={() => setFlt(k)} data-testid={`txn-filter-${k}`} className={`rounded-full border px-3 py-1 text-sm ${flt === k ? "bg-slate-900 text-white" : "bg-white"}`}>{l}</button>)}
          {!ro && <Button className="ml-auto" disabled={!sel.length} onClick={bulk} data-testid="txn-approve-selected"><Check className="h-4 w-4 mr-1" />Approve selected ({sel.length})</Button>}
        </div>
        <p className="text-xs text-slate-500">Nothing is posted until you approve. Suggestions under 75% and possible duplicates must be checked (choose/confirm the ledger) before they can be approved.</p>
        <div className="rounded-xl border bg-white overflow-x-auto">
          <table className="w-full text-sm min-w-[1200px]" data-testid="txn-table"><thead className="bg-slate-50 text-left text-xs uppercase text-slate-500"><tr>
            <th className="p-2">{!ro && <input type="checkbox" checked={pend.length > 0 && pend.every((i) => sel.includes(i))} onChange={(e) => setSel(e.target.checked ? pend : [])} data-testid="txn-select-all" />}</th>
            <th className="p-2">Date</th><th className="p-2">Description</th><th className="p-2 text-right">Withdrawal</th><th className="p-2 text-right">Deposit</th><th className="p-2 text-right">Balance</th>
            <th className="p-2">Ledger</th><th className="p-2">Confidence</th><th className="p-2">Status</th><th className="p-2" /></tr></thead>
            <tbody>{rows.map((t) => <Row key={t.id} t={t} sel={sel.includes(t.id)} toggle={(id) => setSel((s) => (s.includes(id) ? s.filter((x) => x !== id) : [...s, id]))}
              ledgers={ledgers} ro={ro} act={act} setLedger={setLedger} edit={setEditing} />)}
              {!rows.length && <tr><td colSpan={10} className="p-6 text-center text-slate-500">No entries in this view.</td></tr>}</tbody></table>
        </div>
      </>}
      <TxnDialog bid={bid} t={editing} ledgers={ledgers} ro={ro} onClose={() => setEditing(null)} onSaved={() => { setEditing(null); after(); }} />
    </div>
  );
};
