import { useEffect, useState } from "react";
import { toast } from "sonner";
import { Paperclip, Plus, Trash2 } from "lucide-react";
import { api, errMsg } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { DateInput } from "@/components/DateInput";
import { SearchSelect } from "@/components/SearchSelect";

const GROUPS = [["sundry_debtors", "Sundry Debtors (Customers)"], ["sundry_creditors", "Sundry Creditors (Suppliers)"], ["indirect_expense", "Indirect Expenses"], ["direct_expense", "Direct Expenses"],
  ["indirect_income", "Indirect Income"], ["duties_taxes", "Duties & Taxes"], ["loans", "Loans"], ["capital", "Capital"], ["current_liabilities", "Current Liabilities"], ["current_assets", "Current Assets"], ["fixed_assets", "Fixed Assets"], ["cash", "Cash"], ["bank", "Bank"]];

const LedgerPick = ({ line, set, ledgers, i }) => (
  <div className="grid grid-cols-12 gap-2 items-center">
    <div className="col-span-5">{line.new_ledger ? <Input className="h-9" value={line.new_ledger.name} onChange={(e) => set({ ...line, new_ledger: { ...line.new_ledger, name: e.target.value } })} data-testid={`split-newname-${i}`} />
      : <SearchSelect className="h-9" testid={`split-ledger-${i}`} value={line.ledger_id || ""} onChange={(v) => set({ ...line, ledger_id: v })} placeholder="Choose ledger" options={ledgers.map((x) => ({ value: x.id, label: x.name, sub: x.group_name }))} />}</div>
    <div className="col-span-3">{line.new_ledger ? <select className="h-9 w-full rounded-md border px-2 text-sm bg-white" value={line.new_ledger.group} onChange={(e) => set({ ...line, new_ledger: { ...line.new_ledger, group: e.target.value } })} data-testid={`split-newgroup-${i}`}>
      {GROUPS.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select>
      : <button type="button" className="text-xs text-primary underline" onClick={() => set({ ...line, ledger_id: null, new_ledger: { name: "", group: "sundry_creditors" } })} data-testid={`split-new-${i}`}>+ new ledger</button>}</div>
    <div className="col-span-3"><Input className="h-9 num" type="number" value={line.amount} onChange={(e) => set({ ...line, amount: e.target.value })} data-testid={`split-amount-${i}`} /></div>
    <div className="col-span-1">{set.remove && <Button size="icon" variant="ghost" className="h-8 w-8" onClick={set.remove}><Trash2 className="h-4 w-4" /></Button>}</div>
  </div>
);

export const TxnDialog = ({ bid, t, ledgers, ro, onClose, onSaved }) => {
  const [f, setF] = useState(null);
  const [docs, setDocs] = useState([]);
  useEffect(() => {
    setDocs(t?.docs || []);
    if (!t) return setF(null);
    const s = t.suggestion;
    setF({ date: t.date, description: t.description, debit: t.debit, credit: t.credit, notes: t.notes || "", reason: "",
      lines: t.splits?.length ? t.splits : [{ ledger_id: s.ledger_id, new_ledger: s.ledger_id ? null : s.new_ledger, amount: t.credit || t.debit }] });
  }, [t]);
  if (!t || !f) return null;
  const pending = t.status === "pending";
  const total = Number(f.credit || 0) || Number(f.debit || 0);
  const sum = f.lines.reduce((a, l) => a + Number(l.amount || 0), 0);
  const setLine = (i) => Object.assign((v) => setF({ ...f, lines: f.lines.map((x, j) => (j === i ? v : x)) }), f.lines.length > 1 ? { remove: () => setF({ ...f, lines: f.lines.filter((_, j) => j !== i) }) } : {});
  const save = async () => {
    const one = f.lines.length === 1;
    const body = { date: f.date, description: f.description, debit: Number(f.debit || 0), credit: Number(f.credit || 0), notes: f.notes, reason: f.reason || "Edited in review",
      splits: one ? [] : f.lines.map((l) => ({ ...l, amount: Number(l.amount || 0) })) };
    if (one) Object.assign(body, f.lines[0].new_ledger ? { new_ledger: f.lines[0].new_ledger, ledger_id: null } : { ledger_id: f.lines[0].ledger_id });
    try { await api.put(`/ca/clients/${bid}/bank/txns/${t.id}`, body); toast.success("Saved - ready to approve"); onSaved(); } catch (e) { toast.error(errMsg(e)); }
  };
  const attach = async (file) => {
    const fd = new FormData(); fd.append("file", file);
    try { const { data } = await api.post(`/ca/clients/${bid}/bank/txns/${t.id}/docs`, fd); setDocs((d) => [...d, data]); toast.success("Document attached"); } catch (e) { toast.error(errMsg(e)); }
  };
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-w-3xl max-h-[90vh] overflow-y-auto" data-testid="txn-dialog">
        <DialogHeader><DialogTitle>Entry #{t.seq} {pending ? "- review" : `- ${t.status}`}</DialogTitle></DialogHeader>
        <div className="grid grid-cols-4 gap-3">
          <div className="space-y-1"><Label className="text-xs">Date</Label><div className={!pending || ro ? "pointer-events-none opacity-60" : ""}><DateInput value={f.date} onChange={(v) => setF({ ...f, date: v })} testid="txn-date-input" /></div></div>
          <div className="space-y-1 col-span-3"><Label className="text-xs">Description</Label><Input value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} disabled={!pending || ro} data-testid="txn-desc-input" /></div>
          <div className="space-y-1"><Label className="text-xs">Withdrawal</Label><Input type="number" value={f.debit || ""} onChange={(e) => setF({ ...f, debit: e.target.value, credit: e.target.value ? 0 : f.credit })} disabled={!pending || ro} data-testid="txn-debit-input" /></div>
          <div className="space-y-1"><Label className="text-xs">Deposit</Label><Input type="number" value={f.credit || ""} onChange={(e) => setF({ ...f, credit: e.target.value, debit: e.target.value ? 0 : f.debit })} disabled={!pending || ro} data-testid="txn-credit-input" /></div>
          <div className="col-span-2 text-xs text-slate-500 self-end pb-2">Original from statement: {t.original?.debit ? `withdrawal ${t.original.debit}` : `deposit ${t.original?.credit}`} on {t.original?.date}</div>
        </div>
        {pending && !ro && <div className="space-y-2 rounded-lg border p-3" data-testid="txn-splits">
          <div className="flex items-center"><Label>Post to ledger(s)</Label><span className={`ml-auto text-xs ${Math.abs(sum - total) < 0.01 ? "text-emerald-700" : "text-red-600"}`} data-testid="split-total">{sum.toFixed(2)} of {total.toFixed(2)}</span></div>
          {f.lines.map((l, i) => <LedgerPick key={i} i={i} line={l} set={setLine(i)} ledgers={ledgers} />)}
          <Button size="sm" variant="outline" onClick={() => setF({ ...f, lines: [...f.lines, { ledger_id: null, new_ledger: null, amount: Math.max(0, total - sum).toFixed(2) }] })} data-testid="split-add"><Plus className="h-4 w-4 mr-1" />Split across another ledger</Button>
        </div>}
        {!pending && t.posted_ledgers?.length > 0 && <div className="rounded-lg border bg-slate-50 p-3 text-sm" data-testid="txn-posted-detail">
          <div className="text-xs font-semibold uppercase text-slate-500 mb-1">{t.post_mode === "linked" ? "Linked to book entry" : "Posted to"} {t.voucher_no}</div>
          {t.posted_ledgers.map((x) => <div key={x.ledger_id} className="flex"><span>{x.name}</span><span className="ml-auto num">{Number(x.amount).toLocaleString("en-IN", { minimumFractionDigits: 2 })}</span></div>)}</div>}
        <div className="space-y-1"><Label className="text-xs">Notes</Label><Textarea rows={2} value={f.notes} onChange={(e) => setF({ ...f, notes: e.target.value })} disabled={!pending || ro} data-testid="txn-notes-input" /></div>
        {pending && !ro && <div className="space-y-1"><Label className="text-xs">Reason for change (audit trail)</Label><Input value={f.reason} onChange={(e) => setF({ ...f, reason: e.target.value })} data-testid="txn-reason-input" /></div>}
        <div className="flex flex-wrap items-center gap-2 text-sm">{docs.map((d) => <button key={d.id} type="button" className="rounded border px-2 py-0.5 text-xs hover:bg-slate-50" data-testid={`txn-doc-${d.id}`}
            onClick={async () => { try { const r = await api.get(`/ca/clients/${bid}/bank/txns/${t.id}/docs/${d.id}`, { responseType: "blob" }); window.open(URL.createObjectURL(r.data), "_blank"); } catch (e) { toast.error(errMsg(e)); } }}>
            <Paperclip className="inline h-3 w-3" /> {d.name}</button>)}
          {!ro && <label className="cursor-pointer text-xs text-primary underline" data-testid="txn-doc-label">Attach document<input type="file" className="hidden" onChange={(e) => e.target.files[0] && attach(e.target.files[0])} data-testid="txn-doc-input" /></label>}</div>
        {t.history?.length > 0 && <details className="text-xs" data-testid="txn-history"><summary className="cursor-pointer font-semibold">History ({t.history.length})</summary>
          <ul className="mt-1 space-y-0.5">{t.history.map((h, i) => <li key={i}>{h.at?.slice(0, 16).replace("T", " ")} · {h.by} · {h.action}{h.reason ? ` - ${h.reason}` : ""}{h.voucher_no ? ` (${h.voucher_no})` : ""}</li>)}</ul></details>}
        <DialogFooter><Button variant="outline" onClick={onClose}>Close</Button>{pending && !ro && <Button onClick={save} disabled={Math.abs(sum - total) > 0.009} data-testid="txn-save-button">Save</Button>}</DialogFooter>
      </DialogContent>
    </Dialog>
  );
};
