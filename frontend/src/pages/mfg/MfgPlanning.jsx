import { useState } from "react";
import { Link } from "react-router-dom";
import { toast } from "sonner";
import { Plus, Trash2 } from "lucide-react";
import { api, errMsg } from "@/lib/api";
import { useApp } from "@/context/AppContext";
import { amt, dmy } from "@/lib/format";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { DateInput } from "@/components/DateInput";
import { Card, PageHead, Pick, Td, Th, todayIso, useList } from "@/components/industry/common";
import { MfgGate, Status } from "@/components/mfg/common";

const MrpTable = ({ rows, testid }) => (
  <table className="w-full text-sm" data-testid={testid}><thead><tr className="text-left"><Th>Material</Th><Th r>Required</Th><Th r>In stock</Th><Th r>Reserved (open orders)</Th><Th r>Free</Th><Th r>Shortage</Th><Th r>Buy for ≈</Th></tr></thead>
    <tbody>{rows.map((m) => <tr key={m.item_id} className="border-t"><Td>{m.name}</Td><Td r>{m.required} {m.unit}</Td><Td r>{m.on_hand}</Td><Td r>{m.reserved}</Td><Td r>{m.free}</Td>
      <Td r>{m.shortage > 0 ? <b className="text-red-600">{m.shortage}</b> : <span className="text-emerald-700">OK</span>}</Td><Td r>{m.shortage > 0 ? amt(m.purchase_value) : ""}</Td></tr>)}</tbody></table>
);

const Body = () => {
  const { canWrite } = useApp();
  const [boms] = useList("/mfg/boms");
  const [plans, load] = useList("/mfg/plans");
  const [name, setName] = useState("");
  const [lines, setLines] = useState([{ bom_id: "", qty: "", due_date: todayIso() }]);
  const [mrp, setMrp] = useState(null);
  const valid = lines.filter((l) => l.bom_id && Number(l.qty) > 0).map((l) => ({ ...l, qty: Number(l.qty) }));
  const setL = (i, k, v) => { setLines(lines.map((l, j) => (j === i ? { ...l, [k]: v } : l))); setMrp(null); };
  const check = async () => { try { setMrp((await api.post("/mfg/mrp", { name: name || "Plan", lines: valid })).data.materials); } catch (e) { toast.error(errMsg(e)); } };
  const save = async () => {
    try { await api.post("/mfg/plans", { name: name.trim(), lines: valid }); toast.success("Plan saved"); setName(""); setLines([{ bom_id: "", qty: "", due_date: todayIso() }]); setMrp(null); load(); } catch (e) { toast.error(errMsg(e)); }
  };
  const orders = async (p) => { try { const { data } = await api.post(`/mfg/plans/${p.id}/orders`); toast.success(`${data.order_ids.length} production order${data.order_ids.length === 1 ? "" : "s"} created`); load(); } catch (e) { toast.error(errMsg(e)); } };
  return (
    <div className="space-y-5">
      {canWrite && <Card className="space-y-3" data-testid="plan-form">
        <div className="font-semibold">New production plan</div>
        <div className="space-y-1 max-w-sm"><Label className="text-xs">Plan name</Label><Input className="h-10" placeholder="e.g. December production" value={name} onChange={(e) => setName(e.target.value)} data-testid="plan-name-input" /></div>
        {lines.map((l, i) => <div key={i} className="grid grid-cols-12 gap-2" data-testid={`plan-line-${i}`}>
          <div className="col-span-5"><Pick value={l.bom_id} onChange={(v) => setL(i, "bom_id", v)} data-testid={`plan-bom-${i}`}><option value="">Select product</option>{(boms || []).map((b) => <option key={b.id} value={b.id}>{b.product_name}</option>)}</Pick></div>
          <Input className="col-span-2 h-10" type="number" step="any" placeholder="Qty" value={l.qty} onChange={(e) => setL(i, "qty", e.target.value)} data-testid={`plan-qty-${i}`} />
          <div className="col-span-4"><DateInput value={l.due_date} onChange={(v) => setL(i, "due_date", v)} testid={`plan-due-${i}`} /></div>
          <button className="col-span-1 text-slate-400 hover:text-red-600" onClick={() => setLines(lines.filter((_, j) => j !== i))} data-testid={`plan-del-${i}`}><Trash2 className="h-4 w-4" /></button></div>)}
        <div className="flex flex-wrap gap-2"><Button variant="outline" size="sm" onClick={() => setLines([...lines, { bom_id: "", qty: "", due_date: todayIso() }])} data-testid="plan-add-line"><Plus className="h-4 w-4 mr-1" /> Add product</Button>
          <Button variant="outline" onClick={check} disabled={!valid.length} data-testid="plan-mrp-button">Check materials (MRP)</Button>
          <Button onClick={save} disabled={!valid.length || !name.trim()} data-testid="plan-save-button">Save plan</Button></div>
        {(boms || []).length === 0 && <p className="text-sm text-amber-700">Create a BOM first. <Link to="/mfg/boms?new=1" className="underline">New BOM</Link></p>}
        {mrp && <div className="overflow-x-auto"><MrpTable rows={mrp} testid="plan-mrp-table" /></div>}
      </Card>}
      {(plans || []).map((p) => <Card key={p.id} className="space-y-3 overflow-x-auto" data-testid={`plan-${p.id}`}>
        <div className="flex flex-wrap items-center gap-3"><div className="font-semibold">{p.name}</div><Status s={p.status} /><div className="text-sm text-slate-500">{p.lines.map((l) => `${l.product_name} ${l.qty} ${l.unit} by ${dmy(l.due_date)}`).join(" · ")}</div>
          {canWrite && p.status === "draft" && <Button size="sm" className="ml-auto" onClick={() => orders(p)} data-testid={`plan-orders-${p.id}`}>Create production orders</Button>}</div>
        <MrpTable rows={p.materials} testid={`plan-mrp-${p.id}`} /></Card>)}
    </div>
  );
};

export default function MfgPlanning() {
  return <div className="space-y-6" data-testid="mfg-planning-page"><PageHead title="Production Planning & MRP" sub="Plan what to make; see the raw materials needed, what's in stock and what to buy." /><MfgGate><Body /></MfgGate></div>;
}
