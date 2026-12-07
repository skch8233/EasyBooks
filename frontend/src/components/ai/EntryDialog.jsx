import { useEffect, useState } from "react";
import { toast } from "sonner";
import { Plus, Trash2 } from "lucide-react";
import { api, errMsg } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { GstPanel } from "@/components/ai/GstPanel";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { SearchSelect } from "@/components/SearchSelect";
import { DateInput } from "@/components/DateInput";
import { sel } from "@/components/industry/common";
import { VTYPES } from "@/components/ai/common";

const NEW = "__new__";
const toRef = (r) => (!r ? null : r.ledger_id ? { ledger_id: r.ledger_id } : { name: r.name || "", group: r.group || "", gstin: r.gstin || "" });

const RefPick = ({ label, r, set, ledgers, groups, testid }) => {
  const isNew = r && !r.ledger_id;
  const opts = [{ value: NEW, label: "+ New ledger", sub: "create on posting" }, ...ledgers.map((l) => ({ value: l.id, label: l.name, sub: l.group_name }))];
  return (
    <div className="space-y-1.5"><Label className="text-xs">{label}</Label>
      <SearchSelect options={opts} value={isNew ? NEW : r?.ledger_id} onChange={(v) => set(v === NEW ? { name: r?.name || "", group: r?.group || "" } : { ledger_id: v })} testid={testid} />
      {isNew && <div className="grid grid-cols-2 gap-2">
        <Input placeholder="New ledger name" value={r.name} onChange={(e) => set({ ...r, name: e.target.value })} data-testid={`${testid}-name`} />
        <select className={sel} value={r.group} onChange={(e) => set({ ...r, group: e.target.value })} data-testid={`${testid}-group`}>
          <option value="">Group...</option>{groups.map((g) => <option key={g.key} value={g.key}>{g.name}</option>)}</select></div>}
    </div>
  );
};

const Lines = ({ lines, setLines, ledgers, groups }) => (
  <div className="space-y-2" data-testid="ai-edit-lines">
    {lines.map((x, i) => <div key={i} className="grid grid-cols-[1fr_110px_110px_36px] gap-2 items-end">
      <RefPick label={`Line ${i + 1}`} r={x} set={(r) => setLines(lines.map((y, j) => (j === i ? { ...r, debit: y.debit, credit: y.credit } : y)))} ledgers={ledgers} groups={groups} testid={`ai-line-${i}`} />
      <Input type="number" placeholder="Debit" value={x.debit || ""} onChange={(e) => setLines(lines.map((y, j) => (j === i ? { ...y, debit: Number(e.target.value) || 0 } : y)))} data-testid={`ai-line-${i}-debit`} />
      <Input type="number" placeholder="Credit" value={x.credit || ""} onChange={(e) => setLines(lines.map((y, j) => (j === i ? { ...y, credit: Number(e.target.value) || 0 } : y)))} data-testid={`ai-line-${i}-credit`} />
      <Button size="icon" variant="ghost" onClick={() => setLines(lines.filter((_, j) => j !== i))} data-testid={`ai-line-${i}-remove`}><Trash2 className="h-4 w-4" /></Button>
    </div>)}
    <Button size="sm" variant="outline" onClick={() => setLines([...lines, { name: "", group: "", debit: 0, credit: 0 }])} data-testid="ai-line-add"><Plus className="h-4 w-4 mr-1" />Add line</Button>
  </div>
);

export const EntryDialog = ({ bid, e, ledgers, onClose, onDone }) => {
  const [f, setF] = useState(null);
  const [groups, setGroups] = useState([]);
  const [busy, setBusy] = useState(false);
  useEffect(() => { api.get("/groups").then((r) => setGroups(r.data)); }, []);
  useEffect(() => {
    if (!e) return;
    const p = e.plan;
    setF({ voucher_type: p.voucher_type, date: p.date || "", amount: p.amount || 0, taxable: p.taxable || 0, gst_rate: p.gst_rate || 0, gst_type: p.gst_type || "none",
      narration: p.narration || "", reference_no: p.reference_no || "", party: toRef(p.party), account: toRef(p.account), cash: toRef(p.cash),
      lines: (p.lines || []).map((x) => ({ ...toRef(x), debit: x.debit, credit: x.credit })) });
  }, [e]);
  if (!e || !f) return null;
  const set = (k) => (v) => setF({ ...f, [k]: v?.target ? v.target.value : v });
  const item = ["sales", "purchase"].includes(f.voucher_type), cash = ["payment", "receipt"].includes(f.voucher_type), jl = ["journal", "contra"].includes(f.voucher_type);
  const save = async () => {
    setBusy(true);
    try {
      const body = { ...f, amount: Number(f.amount) || 0, taxable: Number(f.taxable) || 0, gst_rate: Number(f.gst_rate) || 0, confirmed: true,
        party: jl ? null : f.party, account: item ? f.account : null, cash: cash ? f.cash : null, lines: jl ? f.lines : [] };
      const { data } = await api.put(`/ca/clients/${bid}/ai/entries/${e.id}`, body);
      toast.success(data.status === "ready" ? "Saved - ready to post" : "Saved - still needs attention");
      onDone();
    } catch (err) { toast.error(errMsg(err)); } finally { setBusy(false); }
  };
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-w-2xl max-h-[90vh] overflow-y-auto" data-testid="ai-entry-dialog">
        <DialogHeader><DialogTitle>Check AI entry</DialogTitle></DialogHeader>
        {e.issues?.length > 0 && <ul className="rounded-md bg-amber-50 border border-amber-200 px-3 py-2 text-sm text-amber-900 list-disc pl-6" data-testid="ai-entry-issues">{e.issues.map((i) => <li key={i.msg}>{i.msg}</li>)}</ul>}
        <div className="grid gap-3 sm:grid-cols-3">
          <div className="space-y-1.5"><Label className="text-xs">Type</Label><select className={sel} value={f.voucher_type} onChange={set("voucher_type")} data-testid="ai-edit-type">{VTYPES.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></div>
          <div className="space-y-1.5"><Label className="text-xs">Date</Label><DateInput value={f.date} onChange={(v) => setF({ ...f, date: v })} testid="ai-edit-date" /></div>
          <div className="space-y-1.5"><Label className="text-xs">Bill / ref no.</Label><Input value={f.reference_no} onChange={set("reference_no")} data-testid="ai-edit-ref" /></div>
        </div>
        {item && <div className="grid gap-3 sm:grid-cols-3">
          <div className="space-y-1.5"><Label className="text-xs">Taxable value</Label><Input type="number" value={f.taxable} onChange={set("taxable")} data-testid="ai-edit-taxable" /></div>
          <div className="space-y-1.5"><Label className="text-xs">GST %</Label><Input type="number" value={f.gst_rate} onChange={set("gst_rate")} data-testid="ai-edit-gst-rate" /></div>
          <div className="space-y-1.5"><Label className="text-xs">GST type</Label><select className={sel} value={f.gst_type} onChange={set("gst_type")} data-testid="ai-edit-gst-type">
            <option value="intra">CGST + SGST</option><option value="inter">IGST</option><option value="none">No GST</option></select></div>
        </div>}
        {cash && <div className="space-y-1.5"><Label className="text-xs">Amount</Label><Input type="number" value={f.amount} onChange={set("amount")} data-testid="ai-edit-amount" /></div>}
        {!jl && <RefPick label={item ? "Party (or Cash / Bank if paid at once)" : "Party / ledger"} r={f.party} set={set("party")} ledgers={ledgers} groups={groups} testid="ai-edit-party" />}
        {item && <RefPick label={f.voucher_type === "sales" ? "Sales / income ledger" : "Purchase, expense or asset ledger (non-purchase ledgers post as a journal)"} r={f.account} set={set("account")} ledgers={ledgers} groups={groups} testid="ai-edit-account" />}
        {cash && <RefPick label="Cash or bank ledger" r={f.cash} set={set("cash")} ledgers={ledgers.filter((l) => ["cash", "bank"].includes(l.group))} groups={groups} testid="ai-edit-cash" />}
        {jl && <Lines lines={f.lines} setLines={set("lines")} ledgers={ledgers} groups={groups} />}
        <div className="space-y-1.5"><Label className="text-xs">Narration</Label><Input value={f.narration} onChange={set("narration")} data-testid="ai-edit-narration" /></div>
        <GstPanel bid={bid} e={e} onDone={onDone} />
        <DialogFooter><Button variant="outline" onClick={onClose} data-testid="ai-edit-cancel">Cancel</Button><Button onClick={save} disabled={busy} data-testid="ai-edit-save">Save & confirm</Button></DialogFooter>
      </DialogContent>
    </Dialog>
  );
};
