import { useEffect, useState } from "react";
import { toast } from "sonner";
import { ArrowLeftRight, Plus, Trash2 } from "lucide-react";
import { api, errMsg } from "@/lib/api";
import { useApp } from "@/context/AppContext";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { DateInput } from "@/components/DateInput";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";

const today = () => new Date().toISOString().slice(0, 10);
const Sel = ({ value, onChange, testid, children }) => <select className="h-10 w-full rounded-md border bg-white px-3 text-sm" value={value} onChange={(e) => onChange(e.target.value)} data-testid={testid}>{children}</select>;

export const TransferDialog = ({ locs, onClose, onSaved }) => {
  const { fy } = useApp();
  const [f, setF] = useState({ date: fy && today() > fy.end_date ? fy.end_date : today(), from: locs[0]?.id || "", to: locs[1]?.id || "", vehicle_no: "", note: "" });
  const [lines, setLines] = useState([{ item_id: "", qty: "" }]);
  const [sum, setSum] = useState(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => { api.get("/stock-locations/summary", { params: { to_date: f.date } }).then((r) => setSum(r.data)).catch(() => {}); }, [f.date]);
  const avail = (iid) => sum?.rows.find((r) => r.item_id === iid)?.qty[f.from];
  const set = (i, k, v) => setLines(lines.map((l, j) => (j === i ? { ...l, [k]: v } : l)));
  const ok = f.from && f.to && f.from !== f.to && lines.some((l) => l.item_id && Number(l.qty) > 0);
  const save = async () => {
    setBusy(true);
    try {
      const { data } = await api.post("/stock-locations/transfers", { date: f.date, from_location_id: f.from, to_location_id: f.to, vehicle_no: f.vehicle_no, note: f.note,
        lines: lines.filter((l) => l.item_id && Number(l.qty) > 0).map((l) => ({ item_id: l.item_id, qty: Number(l.qty) })) });
      toast.success(`${data.number} saved: ${data.from_name} → ${data.to_name}`); onSaved();
    } catch (e) { toast.error(errMsg(e)); } finally { setBusy(false); }
  };
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-w-2xl" data-testid="transfer-dialog">
        <DialogHeader><DialogTitle className="font-heading text-xl">New stock transfer</DialogTitle></DialogHeader>
        <div className="space-y-4">
          <div className="grid grid-cols-[1fr_auto_1fr] items-end gap-2">
            <div className="space-y-1"><Label>From</Label><Sel value={f.from} onChange={(from) => setF({ ...f, from })} testid="transfer-from-select">{locs.map((l) => <option key={l.id} value={l.id}>{l.name}</option>)}</Sel></div>
            <Button variant="ghost" size="sm" className="mb-0.5" title="Swap" onClick={() => setF({ ...f, from: f.to, to: f.from })} data-testid="transfer-swap-btn"><ArrowLeftRight className="h-4 w-4" /></Button>
            <div className="space-y-1"><Label>To</Label><Sel value={f.to} onChange={(to) => setF({ ...f, to })} testid="transfer-to-select">{locs.map((l) => <option key={l.id} value={l.id}>{l.name}</option>)}</Sel></div>
          </div>
          {f.from === f.to && <p className="text-sm text-red-600" data-testid="transfer-same-error">From and To must be different.</p>}
          <div className="grid grid-cols-3 gap-3">
            <div className="space-y-1"><Label>Date</Label><DateInput value={f.date} onChange={(date) => setF({ ...f, date })} testid="transfer-date-input" /></div>
            <div className="space-y-1"><Label>Vehicle no. (optional)</Label><Input value={f.vehicle_no} onChange={(e) => setF({ ...f, vehicle_no: e.target.value })} data-testid="transfer-vehicle-input" /></div>
            <div className="space-y-1"><Label>Note (optional)</Label><Input value={f.note} onChange={(e) => setF({ ...f, note: e.target.value })} data-testid="transfer-note-input" /></div>
          </div>
          <div className="space-y-2">{lines.map((l, i) => { const a = avail(l.item_id); const it = sum?.rows.find((r) => r.item_id === l.item_id); return (
            <div key={i} className="grid grid-cols-[1fr_140px_auto] items-start gap-2" data-testid={`transfer-line-${i}`}>
              <div><Sel value={l.item_id} onChange={(v) => set(i, "item_id", v)} testid={`transfer-item-${i}`}><option value="">Choose item</option>
                {(sum?.rows || []).map((r) => <option key={r.item_id} value={r.item_id}>{r.name}</option>)}</Sel>
                {l.item_id && <div className={`mt-1 text-xs ${Number(l.qty) > (a || 0) ? "text-red-600" : "text-slate-500"}`} data-testid={`transfer-avail-${i}`}>Available at source: {a ?? 0} {it?.unit}</div>}</div>
              <Input type="number" step="any" min="0" placeholder="Qty" value={l.qty} onChange={(e) => set(i, "qty", e.target.value)} data-testid={`transfer-qty-${i}`} />
              <Button variant="ghost" size="sm" className="text-red-600" disabled={lines.length === 1} onClick={() => setLines(lines.filter((_, j) => j !== i))} data-testid={`transfer-remove-${i}`}><Trash2 className="h-4 w-4" /></Button>
            </div>); })}
            <Button variant="outline" size="sm" onClick={() => setLines([...lines, { item_id: "", qty: "" }])} data-testid="transfer-add-line"><Plus className="h-4 w-4 mr-1" />Add item</Button></div>
          <div className="flex justify-end gap-2"><Button variant="outline" onClick={onClose}>Cancel</Button><Button onClick={save} disabled={!ok || busy} data-testid="transfer-save-btn">{busy ? "Saving..." : "Save transfer"}</Button></div>
        </div>
      </DialogContent>
    </Dialog>
  );
};
