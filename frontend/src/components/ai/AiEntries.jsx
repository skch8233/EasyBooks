import { useMemo, useState } from "react";
import { toast } from "sonner";
import { Check, Pencil, RotateCcw, X } from "lucide-react";
import { api, errMsg } from "@/lib/api";
import { dmy } from "@/lib/format";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/industry/common";
import { EntryDialog } from "@/components/ai/EntryDialog";
import { Pill, money, refName } from "@/components/ai/common";

const FILTERS = [["open", "To review"], ["ready", "Ready"], ["approved", "Posted"], ["rejected", "Rejected"], ["all", "All"]];
const VT = { sales: "Sales", purchase: "Purchase", payment: "Payment", receipt: "Receipt", journal: "Journal", contra: "Contra" };

const Row = ({ e, sel, toggle, ro, act, edit }) => {
  const p = e.plan;
  const other = p.lines?.length ? p.lines.map((x) => `${refName(x)} ${x.debit ? "Dr" : "Cr"}`).join(", ") : [refName(p.party), refName(p.account || p.cash)].join(" / ");
  return (
    <tr className="border-t align-top" data-testid={`ai-entry-${e.id}`}>
      <td className="py-2 pr-2">{["ready", "review"].includes(e.status) && !ro && <input type="checkbox" checked={sel} onChange={toggle} data-testid={`ai-entry-check-${e.id}`} />}</td>
      <td className="py-2 pr-3 whitespace-nowrap font-mono text-xs">{p.date ? dmy(p.date) : "-"}</td>
      <td className="py-2 pr-3 text-xs">{VT[p.voucher_type]}{p.reference_no && <div className="text-slate-500">{p.reference_no}</div>}</td>
      <td className="py-2 pr-3"><div className="text-sm">{other}</div><div className="text-xs text-slate-500">{p.narration}</div>
        {e.issues?.length > 0 && <ul className="mt-1 text-xs text-amber-800 list-disc pl-4" data-testid={`ai-entry-issues-${e.id}`}>{e.issues.map((i) => <li key={i.msg}>{i.msg}</li>)}</ul>}</td>
      <td className="py-2 pr-3 text-right num whitespace-nowrap">{money(p.amount)}{p.tax > 0 && <div className="text-xs text-slate-500">GST {money(p.tax)}</div>}</td>
      <td className="py-2 pr-3"><Pill s={e.status} testid={`ai-entry-status-${e.id}`} />{e.voucher_no && <div className="text-xs font-mono mt-1">{e.voucher_no}</div>}</td>
      <td className="py-2 text-right whitespace-nowrap">{!ro && <>
        {["ready", "review"].includes(e.status) && <Button size="sm" variant="ghost" onClick={() => edit(e)} data-testid={`ai-entry-edit-${e.id}`}><Pencil className="h-4 w-4" /></Button>}
        {e.status === "ready" && <Button size="sm" variant="ghost" className="text-emerald-700" onClick={() => act(e, "approve")} data-testid={`ai-entry-approve-${e.id}`}><Check className="h-4 w-4" /></Button>}
        {["ready", "review"].includes(e.status) && <Button size="sm" variant="ghost" className="text-red-600" onClick={() => act(e, "reject")} data-testid={`ai-entry-reject-${e.id}`}><X className="h-4 w-4" /></Button>}
        {e.status === "approved" && <Button size="sm" variant="ghost" onClick={() => act(e, "reverse")} data-testid={`ai-entry-reverse-${e.id}`}><RotateCcw className="h-4 w-4" /></Button>}
      </>}</td>
    </tr>
  );
};

export const AiEntries = ({ bid, ro, entries, ledgers, onChange }) => {
  const [f, setF] = useState("open");
  const [sel, setSel] = useState([]);
  const [edit, setEdit] = useState(null);
  const rows = useMemo(() => (entries || []).filter((e) => f === "all" || (f === "open" ? ["review", "ready"].includes(e.status) : e.status === f)), [entries, f]);
  const count = (k) => (entries || []).filter((e) => (k === "open" ? ["review", "ready"].includes(e.status) : k === "all" || e.status === k)).length;
  const act = async (e, a) => {
    try {
      const r = await api.post(`/ca/clients/${bid}/ai/entries/${e.id}/${a}`, a === "approve" ? undefined : { reason: a === "reverse" ? "Reversed from AI review" : "Rejected in AI review" });
      toast.success(a === "approve" ? `Posted ${r.data.voucher_no}` : a === "reverse" ? "Reversed - entry is back in review" : "Rejected");
      onChange();
    } catch (err) { toast.error(errMsg(err)); }
  };
  const many = async () => {
    try {
      const { data } = await api.post(`/ca/clients/${bid}/ai/entries/approve`, { ids: sel });
      toast.success(`${data.posted} posted${data.failed.length ? `, ${data.failed.length} still need review` : ""}`);
      setSel([]); onChange();
    } catch (err) { toast.error(errMsg(err)); }
  };
  const readyIds = rows.filter((e) => e.status === "ready").map((e) => e.id);
  return (
    <Card className="space-y-3 overflow-x-auto" data-testid="ai-entries-card">
      <div className="flex flex-wrap items-center gap-2">
        <div className="font-semibold mr-2">AI entries</div>
        {FILTERS.map(([k, l]) => <button key={k} onClick={() => setF(k)} className={`rounded-full px-3 py-1 text-xs font-semibold ${f === k ? "bg-primary text-white" : "bg-slate-100 text-slate-600"}`} data-testid={`ai-filter-${k}`}>{l} ({count(k)})</button>)}
        {!ro && <div className="ml-auto flex gap-2">
          <Button size="sm" variant="outline" disabled={!readyIds.length} onClick={() => setSel(readyIds)} data-testid="ai-select-ready">Select all ready</Button>
          <Button size="sm" disabled={!sel.length} onClick={many} data-testid="ai-approve-selected"><Check className="h-4 w-4 mr-1" />Post selected ({sel.length})</Button></div>}
      </div>
      {!rows.length ? <div className="py-6 text-center text-sm text-slate-500" data-testid="ai-entries-empty">Nothing here.</div> :
        <table className="w-full text-sm min-w-[860px]" data-testid="ai-entries-table">
          <thead><tr className="text-left text-xs uppercase text-slate-500"><th /><th className="pb-2">Date</th><th className="pb-2">Type</th><th className="pb-2">Ledgers / narration</th><th className="pb-2 text-right">Amount</th><th className="pb-2">Status</th><th className="pb-2 text-right">Actions</th></tr></thead>
          <tbody>{rows.map((e) => <Row key={e.id} e={e} ro={ro} sel={sel.includes(e.id)} toggle={() => setSel((s) => (s.includes(e.id) ? s.filter((x) => x !== e.id) : [...s, e.id]))} act={act} edit={setEdit} />)}</tbody>
        </table>}
      <EntryDialog bid={bid} e={edit} ledgers={ledgers || []} onClose={() => setEdit(null)} onDone={() => { setEdit(null); onChange(); }} />
    </Card>
  );
};
