import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { Plus, Trash2 } from "lucide-react";
import { api, errMsg } from "@/lib/api";
import { amt, inr } from "@/lib/format";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Card, Td, Th } from "@/components/industry/common";

const BLANK = { code: "", description: "", unit: "", qty: "", rate: "", gst_rate: 18 };

export const useBoq = (pid) => {
  const [boq, setBoq] = useState(null);
  const load = useCallback(() => pid && api.get("/con/boq", { params: { project_id: pid } }).then((r) => setBoq(r.data)).catch(() => setBoq({ items: [], totals: {} })), [pid]);
  useEffect(() => { load(); }, [load]);
  return [boq, load];
};

export const BoqTab = ({ pid, canWrite }) => {
  const [boq, load] = useBoq(pid);
  const [f, setF] = useState(BLANK);
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  const add = async () => {
    try { await api.post("/con/boq", { ...f, project_id: pid, qty: Number(f.qty), rate: Number(f.rate), gst_rate: Number(f.gst_rate) }); toast.success("BOQ item added"); setF(BLANK); load(); }
    catch (e) { toast.error(errMsg(e)); }
  };
  const del = async (id) => { try { await api.delete(`/con/boq/${id}`); load(); } catch (e) { toast.error(errMsg(e)); } };
  const t = boq?.totals || {};
  return (
    <div className="space-y-4" data-testid="con-boq-tab">
      <div className="grid gap-3 sm:grid-cols-3">
        {[["BOQ value", t.boq_value, "boq-value"], ["Work measured", t.measured_value, "measured-value"], ["Billed (certified)", t.billed_value, "billed-value"]].map(([l, v, id]) =>
          <Card key={id}><div className="text-xs uppercase text-slate-500">{l}</div><div className="num text-2xl font-semibold mt-1" data-testid={`con-${id}`}>{inr(v)}</div></Card>)}
      </div>
      {canWrite && <Card className="grid gap-3 md:grid-cols-12 items-end" data-testid="boq-form">
        <div className="space-y-1 md:col-span-1"><Label className="text-xs">Item no</Label><Input className="h-10" placeholder="Auto" value={f.code} onChange={set("code")} data-testid="boq-code-input" /></div>
        <div className="space-y-1 md:col-span-4"><Label className="text-xs">Description *</Label><Input className="h-10" value={f.description} onChange={set("description")} data-testid="boq-desc-input" /></div>
        <div className="space-y-1 md:col-span-1"><Label className="text-xs">Unit</Label><Input className="h-10" placeholder="cum" value={f.unit} onChange={set("unit")} data-testid="boq-unit-input" /></div>
        <div className="space-y-1 md:col-span-2"><Label className="text-xs">BOQ qty *</Label><Input className="h-10" type="number" value={f.qty} onChange={set("qty")} data-testid="boq-qty-input" /></div>
        <div className="space-y-1 md:col-span-2"><Label className="text-xs">Rate (₹) *</Label><Input className="h-10" type="number" value={f.rate} onChange={set("rate")} data-testid="boq-rate-input" /></div>
        <div className="space-y-1 md:col-span-1"><Label className="text-xs">GST %</Label><Input className="h-10" type="number" value={f.gst_rate} onChange={set("gst_rate")} data-testid="boq-gst-input" /></div>
        <Button className="md:col-span-1" onClick={add} disabled={!f.description.trim() || !(Number(f.qty) > 0) || f.rate === ""} data-testid="boq-add-button"><Plus className="h-4 w-4" /></Button>
      </Card>}
      <Card className="overflow-x-auto">
        <table className="w-full text-sm min-w-[900px]" data-testid="boq-table"><thead><tr className="text-left"><Th>No</Th><Th>Description</Th><Th>Unit</Th><Th r>BOQ qty</Th><Th r>Rate</Th><Th r>Amount</Th><Th r>Measured</Th><Th r>Billed</Th><Th r>Balance</Th><Th>Progress</Th><Th /></tr></thead>
          <tbody>{(boq?.items || []).length === 0 && <tr><td colSpan={11} className="py-8 text-center text-slate-500">{boq ? "No BOQ items yet. Add them from the work order." : "Loading..."}</td></tr>}
            {(boq?.items || []).map((r) => <tr key={r.id} className="border-t" data-testid={`boq-row-${r.id}`}>
              <Td className="font-mono">{r.code}</Td><Td>{r.description}</Td><Td>{r.unit}</Td><Td r>{r.qty}</Td><Td r>{amt(r.rate)}</Td><Td r>{amt(r.amount)}</Td>
              <Td r><span className={r.excess ? "text-red-600 font-semibold" : ""}>{r.measured_qty}</span></Td><Td r>{r.billed_qty}</Td><Td r>{r.balance_qty}</Td>
              <Td><div className="h-2 w-24 rounded-full bg-slate-100"><div className={`h-2 rounded-full ${r.excess ? "bg-red-500" : "bg-emerald-500"}`} style={{ width: `${r.progress}%` }} /></div><div className="text-[11px] text-slate-500">{r.progress}%{r.excess ? " · over BOQ" : ""}</div></Td>
              <Td>{canWrite && r.measured_qty === 0 && <button onClick={() => del(r.id)} className="text-slate-400 hover:text-red-600" data-testid={`boq-del-${r.id}`}><Trash2 className="h-4 w-4" /></button>}</Td></tr>)}</tbody></table>
      </Card>
    </div>
  );
};
