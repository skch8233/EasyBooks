import { useState } from "react";
import { toast } from "sonner";
import { api, errMsg } from "@/lib/api";
import { inr } from "@/lib/format";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Card, Td, Th } from "@/components/industry/common";

const BLANK = { name: "", category: "Main course", price: "", gst_rate: 5, veg: true, active: true, code: "" };

export const MenuTab = ({ menu, reload, canWrite }) => {
  const [f, setF] = useState(BLANK);
  const save = async () => {
    try { await api.post("/hotel/menu", { ...f, price: Number(f.price), gst_rate: Number(f.gst_rate) }); toast.success(`${f.name} added to the menu`); setF(BLANK); reload(); }
    catch (e) { toast.error(errMsg(e)); }
  };
  const toggle = async (m) => { try { await api.put(`/hotel/menu/${m.id}`, { ...m, active: !m.active }); reload(); } catch (e) { toast.error(errMsg(e)); } };
  return (
    <div className="space-y-4">
      {canWrite && <Card className="grid gap-3 md:grid-cols-7 items-end" data-testid="menu-form">
        <div className="space-y-1 md:col-span-2"><Label className="text-xs">Dish / item</Label><Input value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} placeholder="Paneer tikka" data-testid="menu-name-input" /></div>
        <div className="space-y-1"><Label className="text-xs">Code / barcode</Label><Input value={f.code} onChange={(e) => setF({ ...f, code: e.target.value })} data-scan-owner="1" data-testid="menu-code-input" /></div>
        <div className="space-y-1"><Label className="text-xs">Category</Label><Input value={f.category} onChange={(e) => setF({ ...f, category: e.target.value })} data-testid="menu-category-input" /></div>
        <div className="space-y-1"><Label className="text-xs">Price (before GST)</Label><Input type="number" value={f.price} onChange={(e) => setF({ ...f, price: e.target.value })} data-testid="menu-price-input" /></div>
        <div className="space-y-1"><Label className="text-xs">GST % (restaurant 5%)</Label><Input type="number" value={f.gst_rate} onChange={(e) => setF({ ...f, gst_rate: e.target.value })} data-testid="menu-gst-input" /></div>
        <div className="flex items-center gap-3"><label className="flex items-center gap-1 text-sm"><input type="checkbox" checked={f.veg} onChange={(e) => setF({ ...f, veg: e.target.checked })} data-testid="menu-veg-checkbox" />Veg</label>
          <Button onClick={save} disabled={!f.name || !f.price} data-testid="menu-save-button">Add</Button></div>
      </Card>}
      <Card className="overflow-x-auto" data-testid="menu-table"><table className="w-full text-sm"><thead><tr className="text-left"><Th>Item</Th><Th>Category</Th><Th r>Price</Th><Th r>GST</Th><Th>Available</Th></tr></thead>
        <tbody>{menu.map((m) => <tr key={m.id} className="border-t"><Td><span className={`mr-2 inline-block h-2.5 w-2.5 rounded-sm border ${m.veg ? "border-emerald-600 bg-emerald-500" : "border-red-600 bg-red-500"}`} />{m.name}</Td><Td>{m.category}</Td><Td r>{inr(m.price)}</Td><Td r>{m.gst_rate}%</Td>
          <Td><button disabled={!canWrite} onClick={() => toggle(m)} className={`rounded px-2 py-0.5 text-xs ${m.active ? "bg-emerald-50 text-emerald-700" : "bg-slate-100 text-slate-500"}`} data-testid={`menu-toggle-${m.id}`}>{m.active ? "Yes" : "No"}</button></Td></tr>)}
          {!menu.length && <tr><td colSpan={5} className="py-6 text-center text-slate-400">Add your dishes to start billing</td></tr>}</tbody></table></Card>
    </div>
  );
};
