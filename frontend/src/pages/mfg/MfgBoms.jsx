import { useEffect, useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { toast } from "sonner";
import { Plus, Trash2 } from "lucide-react";
import { api, errMsg } from "@/lib/api";
import { useApp } from "@/context/AppContext";
import { amt } from "@/lib/format";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Card, PageHead, Pick, Td, Th, useList } from "@/components/industry/common";
import { MfgGate } from "@/components/mfg/common";

const BLANK = { product_id: "", output_qty: 1, components: [{ item_id: "", qty: "", wastage_pct: 0 }], labour_per_unit: 0, overhead_per_unit: 0, scrap_item_id: "", scrap_per_unit: 0, note: "" };

const BomDialog = ({ open, bom, items, onClose, onSaved }) => {
  const [f, setF] = useState(BLANK);
  useEffect(() => { if (open) setF(bom ? { ...BLANK, ...bom, scrap_item_id: bom.scrap_item_id || "" } : BLANK); }, [open, bom]);
  const setC = (i, k, v) => setF({ ...f, components: f.components.map((c, j) => (j === i ? { ...c, [k]: v } : c)) });
  const rate = (id) => items.find((x) => x.id === id)?.avg_cost || 0;
  const mat = f.components.reduce((a, c) => a + (Number(c.qty) || 0) * (1 + (Number(c.wastage_pct) || 0) / 100) * rate(c.item_id), 0) / (Number(f.output_qty) || 1);
  const save = async () => {
    const body = { ...f, output_qty: Number(f.output_qty), labour_per_unit: Number(f.labour_per_unit || 0), overhead_per_unit: Number(f.overhead_per_unit || 0), scrap_per_unit: Number(f.scrap_per_unit || 0),
      scrap_item_id: f.scrap_item_id || null, components: f.components.filter((c) => c.item_id).map((c) => ({ item_id: c.item_id, qty: Number(c.qty), wastage_pct: Number(c.wastage_pct || 0) })) };
    try { bom ? await api.put(`/mfg/boms/${bom.id}`, body) : await api.post("/mfg/boms", body); toast.success("BOM saved"); onSaved(); } catch (e) { toast.error(errMsg(e)); }
  };
  const ok = f.product_id && f.components.some((c) => c.item_id && Number(c.qty) > 0);
  return (
    <Dialog open={open} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-w-3xl max-h-[90vh] overflow-y-auto" data-testid="bom-dialog">
        <DialogHeader><DialogTitle className="font-heading text-xl">{bom ? "Edit Bill of Materials" : "New Bill of Materials"}</DialogTitle></DialogHeader>
        <div className="grid gap-3 sm:grid-cols-3">
          <div className="space-y-1 sm:col-span-2"><Label>Product (finished / semi-finished item)</Label><Pick value={f.product_id} onChange={(v) => setF({ ...f, product_id: v })} disabled={!!bom} data-testid="bom-product-select">
            <option value="">Select product</option>{items.filter((i) => i.item_type !== "raw" && i.item_type !== "scrap").map((i) => <option key={i.id} value={i.id}>{i.name}</option>)}</Pick></div>
          <div className="space-y-1"><Label>Makes (output qty)</Label><Input className="h-10" type="number" step="any" value={f.output_qty} onChange={(e) => setF({ ...f, output_qty: e.target.value })} data-testid="bom-output-input" /></div>
        </div>
        <div className="space-y-2"><Label>Raw materials needed for that output</Label>
          <div className="grid grid-cols-12 gap-2 text-xs text-slate-500"><div className="col-span-6">Material</div><div className="col-span-2">Quantity</div><div className="col-span-2">Wastage %</div><div className="col-span-2 text-center">Remove</div></div>
          {f.components.map((c, i) => <div key={i} className="grid grid-cols-12 gap-2" data-testid={`bom-comp-${i}`}>
            <div className="col-span-6"><Pick value={c.item_id} onChange={(v) => setC(i, "item_id", v)} data-testid={`bom-comp-item-${i}`}><option value="">Select material</option>
              {items.filter((x) => x.id !== f.product_id).map((x) => <option key={x.id} value={x.id}>{x.name} ({x.unit})</option>)}</Pick></div>
            <Input className="col-span-2 h-10" type="number" step="any" placeholder="Qty" value={c.qty} onChange={(e) => setC(i, "qty", e.target.value)} data-testid={`bom-comp-qty-${i}`} />
            <Input className="col-span-2 h-10" type="number" step="any" placeholder="Wastage %" value={c.wastage_pct} onChange={(e) => setC(i, "wastage_pct", e.target.value)} data-testid={`bom-comp-waste-${i}`} />
            <button className="col-span-2 text-slate-400 hover:text-red-600" onClick={() => setF({ ...f, components: f.components.filter((_, j) => j !== i) })} data-testid={`bom-comp-del-${i}`}><Trash2 className="h-4 w-4 mx-auto" /></button></div>)}
          <Button variant="outline" size="sm" onClick={() => setF({ ...f, components: [...f.components, { item_id: "", qty: "", wastage_pct: 0 }] })} data-testid="bom-add-comp"><Plus className="h-4 w-4 mr-1" /> Add material</Button>
        </div>
        <div className="grid gap-3 sm:grid-cols-4">
          <div className="space-y-1"><Label>Labour per unit (₹)</Label><Input className="h-10" type="number" value={f.labour_per_unit} onChange={(e) => setF({ ...f, labour_per_unit: e.target.value })} data-testid="bom-labour-input" /></div>
          <div className="space-y-1"><Label>Overheads per unit (₹)</Label><Input className="h-10" type="number" value={f.overhead_per_unit} onChange={(e) => setF({ ...f, overhead_per_unit: e.target.value })} data-testid="bom-overhead-input" /></div>
          <div className="space-y-1"><Label>Scrap item</Label><Pick value={f.scrap_item_id} onChange={(v) => setF({ ...f, scrap_item_id: v })} data-testid="bom-scrap-select"><option value="">None</option>{items.filter((x) => x.item_type === "scrap").map((x) => <option key={x.id} value={x.id}>{x.name}</option>)}</Pick></div>
          <div className="space-y-1"><Label>Scrap per unit</Label><Input className="h-10" type="number" step="any" value={f.scrap_per_unit} onChange={(e) => setF({ ...f, scrap_per_unit: e.target.value })} data-testid="bom-scrap-qty-input" /></div>
        </div>
        <div className="rounded-lg bg-slate-50 p-3 text-sm" data-testid="bom-cost-preview">Standard cost per unit: materials <b>₹{amt(mat)}</b> + labour ₹{amt(f.labour_per_unit)} + overheads ₹{amt(f.overhead_per_unit)} = <b>₹{amt(mat + Number(f.labour_per_unit || 0) + Number(f.overhead_per_unit || 0))}</b></div>
        <div className="flex justify-end gap-2"><Button variant="outline" onClick={onClose}>Cancel</Button><Button onClick={save} disabled={!ok} data-testid="bom-save-button">Save BOM</Button></div>
      </DialogContent>
    </Dialog>
  );
};

const Body = () => {
  const { canWrite } = useApp();
  const [sp, setSp] = useSearchParams();
  const [boms, load] = useList("/mfg/boms");
  const [stock] = useList("/stock-items");
  const [dlg, setDlg] = useState(sp.get("new") ? { bom: null } : null);
  const [q, setQ] = useState("");
  const items = stock?.items || [];
  const rows = useMemo(() => (boms || []).filter((b) => b.product_name.toLowerCase().includes(q.toLowerCase())), [boms, q]);
  const del = async (b) => { if (!window.confirm(`Delete BOM of ${b.product_name}?`)) return; try { await api.delete(`/mfg/boms/${b.id}`); load(); } catch (e) { toast.error(errMsg(e)); } };
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap gap-2"><Input className="h-10 max-w-xs" placeholder="Search product" value={q} onChange={(e) => setQ(e.target.value)} data-testid="bom-search" />
        {canWrite && <Button onClick={() => setDlg({ bom: null })} data-testid="bom-new-button"><Plus className="h-4 w-4 mr-1" /> New BOM</Button>}</div>
      {items.length > 0 && !items.some((i) => i.item_type === "raw") && <Card className="text-sm text-amber-800 bg-amber-50 border-amber-200" data-testid="bom-hint">Tip: mark your raw materials as "Raw material" in Stock (Edit item → Item type) so they are easy to pick and valued separately.</Card>}
      <Card className="overflow-x-auto"><table className="w-full text-sm min-w-[820px]" data-testid="bom-table"><thead><tr className="text-left"><Th>Product</Th><Th>Materials</Th><Th r>Material cost/unit</Th><Th r>Labour + OH</Th><Th r>Std cost/unit</Th><Th r>Can make now</Th><Th>Actions</Th></tr></thead>
        <tbody>{boms && rows.length === 0 && <tr><td colSpan={7} className="py-8 text-center text-slate-500">No BOMs yet. Create one for each product you make.</td></tr>}
          {rows.map((b) => <tr key={b.id} className="border-t" data-testid={`bom-row-${b.id}`}><Td><b>{b.product_name}</b><div className="text-xs text-slate-500">makes {b.output_qty} {b.unit} · v{b.version}</div></Td>
            <Td className="text-xs">{b.components.map((c) => `${c.name} ${c.qty}${c.wastage_pct ? ` +${c.wastage_pct}%` : ""}`).join(", ")}</Td><Td r>{amt(b.material_cost_per_unit)}</Td>
            <Td r>{amt(b.labour_per_unit + b.overhead_per_unit)}</Td><Td r><b>{amt(b.std_cost_per_unit)}</b></Td><Td r>{b.can_make} {b.unit}</Td>
            <Td>{canWrite && <div className="flex gap-2"><button className="text-primary text-xs font-semibold" onClick={() => setDlg({ bom: b })} data-testid={`bom-edit-${b.id}`}>Edit</button><button className="text-slate-400 hover:text-red-600" onClick={() => del(b)} data-testid={`bom-del-${b.id}`}><Trash2 className="h-4 w-4" /></button></div>}</Td></tr>)}</tbody></table></Card>
      <BomDialog open={!!dlg} bom={dlg?.bom} items={items} onClose={() => { setDlg(null); setSp({}); }} onSaved={() => { setDlg(null); setSp({}); load(); }} />
    </div>
  );
};

export default function MfgBoms() {
  return <div className="space-y-6" data-testid="mfg-boms-page"><PageHead title="Bill of Materials" sub="What goes into each product, with wastage, labour and overheads. Standard cost updates with your stock rates." /><MfgGate><Body /></MfgGate></div>;
}
