import { useEffect, useState } from "react";
import { toast } from "sonner";
import { GitMerge, Pencil, Trash2 } from "lucide-react";
import { api, errMsg } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { SearchSelect } from "@/components/SearchSelect";
import { Card, sel } from "@/components/industry/common";
import { money } from "@/components/ai/common";

const EditLedger = ({ bid, l, onClose, onDone }) => {
  const [f, setF] = useState(null);
  const [groups, setGroups] = useState([]);
  useEffect(() => { api.get("/groups").then((r) => setGroups(r.data)); }, []);
  useEffect(() => { if (l) setF({ name: l.name, group: l.group, gstin: l.gstin || "", opening_balance: l.opening_balance || 0, opening_type: l.opening_type || "Dr" }); }, [l]);
  if (!l || !f) return null;
  const save = async () => {
    try { await api.put(`/ca/clients/${bid}/ai/ledgers/${l.id}`, { ...f, opening_balance: Number(f.opening_balance) || 0 }); toast.success("Ledger saved"); onDone(); } catch (e) { toast.error(errMsg(e)); }
  };
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent data-testid="ai-ledger-dialog">
        <DialogHeader><DialogTitle>Edit ledger</DialogTitle></DialogHeader>
        <div className="grid gap-3">
          <div className="space-y-1.5"><Label className="text-xs">Name</Label><Input value={f.name} onChange={set("name")} data-testid="ai-ledger-name" /></div>
          <div className="space-y-1.5"><Label className="text-xs">Group</Label><select className={sel} value={f.group} onChange={set("group")} disabled={!!l.system_key} data-testid="ai-ledger-group">{groups.map((g) => <option key={g.key} value={g.key}>{g.name}</option>)}</select></div>
          <div className="space-y-1.5"><Label className="text-xs">GSTIN</Label><Input value={f.gstin} onChange={(e) => setF({ ...f, gstin: e.target.value.toUpperCase() })} data-testid="ai-ledger-gstin" /></div>
          <div className="grid grid-cols-2 gap-3">
            <div className="space-y-1.5"><Label className="text-xs">Opening balance</Label><Input type="number" min="0" value={f.opening_balance} onChange={set("opening_balance")} data-testid="ai-ledger-opening" /></div>
            <div className="space-y-1.5"><Label className="text-xs">Dr / Cr</Label><select className={sel} value={f.opening_type} onChange={set("opening_type")} data-testid="ai-ledger-opening-type"><option>Dr</option><option>Cr</option></select></div>
          </div>
        </div>
        <DialogFooter><Button variant="outline" onClick={onClose} data-testid="ai-ledger-cancel">Cancel</Button><Button onClick={save} data-testid="ai-ledger-save">Save</Button></DialogFooter>
      </DialogContent>
    </Dialog>
  );
};

const Merge = ({ bid, from, ledgers, onClose, onDone }) => {
  const [into, setInto] = useState("");
  if (!from) return null;
  const go = async () => { try { const { data } = await api.post(`/ca/clients/${bid}/ai/ledgers/merge`, { from_id: from.id, into_id: into }); toast.success(data.message); onDone(); } catch (e) { toast.error(errMsg(e)); } };
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent data-testid="ai-merge-dialog">
        <DialogHeader><DialogTitle>Merge {from.name}</DialogTitle></DialogHeader>
        <p className="text-sm text-slate-600">All entries and the opening balance of <b>{from.name}</b> move to the ledger you choose. {from.name} is then switched off. This is recorded in the audit log.</p>
        <SearchSelect options={ledgers.filter((l) => l.id !== from.id).map((l) => ({ value: l.id, label: l.name, sub: l.group_name }))} value={into} onChange={setInto} testid="ai-merge-into" />
        <DialogFooter><Button variant="outline" onClick={onClose} data-testid="ai-merge-cancel">Cancel</Button><Button disabled={!into} onClick={go} data-testid="ai-merge-confirm">Merge</Button></DialogFooter>
      </DialogContent>
    </Dialog>
  );
};

export const AiLedgers = ({ bid, ro, ledgers, onChange }) => {
  const [edit, setEdit] = useState(null);
  const [merge, setMerge] = useState(null);
  const [only, setOnly] = useState(true);
  const rows = (ledgers || []).filter((l) => !only || l.ai_created || l.possible_duplicate);
  const off = async (l) => { try { await api.delete(`/ca/clients/${bid}/ai/ledgers/${l.id}`); toast.success(`${l.name} switched off`); onChange(); } catch (e) { toast.error(errMsg(e)); } };
  const done = () => { setEdit(null); setMerge(null); onChange(); };
  return (
    <Card className="space-y-3 overflow-x-auto" data-testid="ai-ledgers-card">
      <div className="flex items-center gap-3"><div className="font-semibold">Ledgers</div>
        <label className="ml-auto flex items-center gap-2 text-sm"><input type="checkbox" checked={only} onChange={(e) => setOnly(e.target.checked)} data-testid="ai-ledgers-only" />Only AI-created and possible duplicates</label></div>
      {!rows.length ? <div className="text-sm text-slate-500" data-testid="ai-ledgers-empty">No AI-created ledgers yet.</div> :
        <table className="w-full text-sm" data-testid="ai-ledgers-table"><thead><tr className="text-left text-xs uppercase text-slate-500"><th className="pb-2">Ledger</th><th className="pb-2">Group</th><th className="pb-2">GSTIN</th><th className="pb-2 text-right">Opening</th><th className="pb-2 text-right">Entries</th><th className="pb-2 text-right">Actions</th></tr></thead>
          <tbody>{rows.map((l) => <tr key={l.id} className="border-t" data-testid={`ai-ledger-${l.id}`}>
            <td className="py-2 pr-3 font-medium">{l.name}{l.ai_created && <span className="ml-2 rounded bg-violet-100 px-1.5 text-[10px] font-bold text-violet-800">AI</span>}{l.possible_duplicate && <span className="ml-2 rounded bg-amber-100 px-1.5 text-[10px] font-bold text-amber-800" data-testid={`ai-ledger-dup-${l.id}`}>possible duplicate</span>}</td>
            <td className="py-2 pr-3 text-xs">{l.group_name}</td><td className="py-2 pr-3 font-mono text-xs">{l.gstin || "-"}</td>
            <td className="py-2 pr-3 text-right num">{l.opening_balance ? `${money(l.opening_balance)} ${l.opening_type}` : "-"}</td><td className="py-2 pr-3 text-right num">{l.entries}</td>
            <td className="py-2 text-right whitespace-nowrap">{!ro && <>
              <Button size="sm" variant="ghost" onClick={() => setEdit(l)} data-testid={`ai-ledger-edit-${l.id}`}><Pencil className="h-4 w-4" /></Button>
              {!l.system_key && <Button size="sm" variant="ghost" onClick={() => setMerge(l)} data-testid={`ai-ledger-merge-${l.id}`}><GitMerge className="h-4 w-4" /></Button>}
              {!l.system_key && !l.entries && <Button size="sm" variant="ghost" className="text-red-600" onClick={() => off(l)} data-testid={`ai-ledger-off-${l.id}`}><Trash2 className="h-4 w-4" /></Button>}</>}</td>
          </tr>)}</tbody></table>}
      <EditLedger bid={bid} l={edit} onClose={() => setEdit(null)} onDone={done} />
      <Merge bid={bid} from={merge} ledgers={ledgers || []} onClose={() => setMerge(null)} onDone={done} />
    </Card>
  );
};
