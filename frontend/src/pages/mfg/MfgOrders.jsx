import { useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { toast } from "sonner";
import { Plus } from "lucide-react";
import { api, errMsg } from "@/lib/api";
import { useApp } from "@/context/AppContext";
import { dmy } from "@/lib/format";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { DateInput } from "@/components/DateInput";
import { Card, PageHead, Pick, Td, Th, todayIso, useList } from "@/components/industry/common";
import { MfgGate, Status } from "@/components/mfg/common";

const NewOrder = ({ open, onClose, boms }) => {
  const nav = useNavigate();
  const [f, setF] = useState({ bom_id: "", qty: "", start_date: todayIso(), due_date: todayIso(), note: "" });
  const [busy, setBusy] = useState(false);
  const [locs, setLocs] = useState([]);
  useEffect(() => { api.get("/stock-locations").then((r) => setLocs(r.data.filter((l) => l.active))).catch(() => {}); }, []);
  const save = async () => {
    setBusy(true);
    try { const { data } = await api.post("/mfg/orders", { ...f, qty: Number(f.qty), location_id: f.location_id || null }); toast.success(`${data.number} created`); nav(`/mfg/orders/${data.id}`); }
    catch (e) { toast.error(errMsg(e)); } finally { setBusy(false); }
  };
  const bom = boms.find((b) => b.id === f.bom_id);
  return (
    <Dialog open={open} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-w-lg" data-testid="order-dialog">
        <DialogHeader><DialogTitle className="font-heading text-xl">New production order</DialogTitle></DialogHeader>
        <div className="space-y-3">
          <div className="space-y-1"><Label>Product</Label><Pick value={f.bom_id} onChange={(v) => setF({ ...f, bom_id: v })} data-testid="order-bom-select"><option value="">Select product with a BOM</option>{boms.map((b) => <option key={b.id} value={b.id}>{b.product_name}</option>)}</Pick></div>
          <div className="space-y-1"><Label>Quantity to make {bom && `(${bom.unit})`}</Label><Input className="h-10" type="number" step="any" value={f.qty} onChange={(e) => setF({ ...f, qty: e.target.value })} data-testid="order-qty-input" /></div>
          <div className="grid grid-cols-2 gap-3"><div className="space-y-1"><Label>Start</Label><DateInput value={f.start_date} onChange={(v) => setF({ ...f, start_date: v })} testid="order-start-input" /></div>
            <div className="space-y-1"><Label>Due</Label><DateInput value={f.due_date} onChange={(v) => setF({ ...f, due_date: v })} testid="order-due-input" /></div></div>
          {locs.length > 1 && <div className="space-y-1"><Label>Production location (materials issued and goods made here)</Label><Pick value={f.location_id || ""} onChange={(v) => setF({ ...f, location_id: v })} data-testid="order-location-select">
            {locs.map((l) => <option key={l.id} value={l.is_main ? "" : l.id}>{l.name}{l.is_main ? " (main)" : ""}</option>)}</Pick></div>}
          {bom && Number(f.qty) > 0 && <div className="rounded-lg bg-slate-50 p-3 text-sm" data-testid="order-req-preview">Needs: {bom.components.map((c) => `${c.name} ${Math.round(c.per_unit * Number(f.qty) * 1000) / 1000} ${c.unit} (stock ${c.on_hand})`).join(" · ")}</div>}
          {boms.length === 0 && <p className="text-sm text-amber-700">Create a BOM first. <Link to="/mfg/boms?new=1" className="underline">New BOM</Link></p>}
          <div className="flex justify-end gap-2"><Button variant="outline" onClick={onClose}>Cancel</Button><Button onClick={save} disabled={busy || !f.bom_id || !(Number(f.qty) > 0)} data-testid="order-save-button">Create order</Button></div>
        </div>
      </DialogContent>
    </Dialog>
  );
};

const Body = () => {
  const { canWrite } = useApp();
  const [sp, setSp] = useSearchParams();
  const [orders] = useList("/mfg/orders");
  const [boms] = useList("/mfg/boms");
  const [q, setQ] = useState("");
  const [st, setSt] = useState("");
  const rows = useMemo(() => (orders || []).filter((o) => (!st || o.status === st) && `${o.number} ${o.product_name}`.toLowerCase().includes(q.toLowerCase())), [orders, q, st]);
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap gap-2 items-center"><Input className="h-10 max-w-xs" placeholder="Search order or product" value={q} onChange={(e) => setQ(e.target.value)} data-testid="order-search" />
        <Pick className="w-44" value={st} onChange={setSt} data-testid="order-status-filter"><option value="">All statuses</option>{["planned", "in_progress", "completed", "closed", "cancelled"].map((s) => <option key={s} value={s}>{s.replace("_", " ")}</option>)}</Pick>
        {canWrite && <Button onClick={() => setSp({ new: "1" })} data-testid="order-new-button"><Plus className="h-4 w-4 mr-1" /> New order</Button>}</div>
      <Card className="overflow-x-auto"><table className="w-full text-sm min-w-[860px]" data-testid="orders-table"><thead><tr className="text-left"><Th>Order</Th><Th>Product</Th><Th r>Qty</Th><Th r>Good</Th><Th r>Rejected</Th><Th>Due</Th><Th r>Cost/unit</Th><Th>Progress</Th><Th>Status</Th></tr></thead>
        <tbody>{orders && rows.length === 0 && <tr><td colSpan={9} className="py-8 text-center text-slate-500">No production orders.</td></tr>}
          {rows.map((o) => <tr key={o.id} className="border-t hover:bg-slate-50" data-testid={`order-row-${o.id}`}>
            <Td><Link to={`/mfg/orders/${o.id}`} className="font-mono text-primary hover:underline" data-testid={`order-link-${o.id}`}>{o.number}</Link></Td><Td>{o.product_name}</Td><Td r>{o.qty} {o.unit}</Td><Td r>{o.good_qty}</Td><Td r>{o.rejected_qty}</Td>
            <Td><span className={o.overdue ? "text-red-600 font-semibold" : ""}>{dmy(o.due_date)}</span></Td><Td r>{o.cost_per_unit || "—"}</Td>
            <Td><div className="h-2 w-24 rounded-full bg-slate-100"><div className="h-2 rounded-full bg-emerald-500" style={{ width: `${o.progress}%` }} /></div></Td><Td><Status s={o.status} /></Td></tr>)}</tbody></table></Card>
      <NewOrder open={!!sp.get("new")} onClose={() => setSp({})} boms={boms || []} />
    </div>
  );
};

export default function MfgOrders() {
  return <div className="space-y-6" data-testid="mfg-orders-page"><PageHead title="Production Orders" sub="Plan, issue materials, record production and receive finished goods." /><MfgGate><Body /></MfgGate></div>;
}
