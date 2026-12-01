import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { Trash2 } from "lucide-react";
import { api, errMsg } from "@/lib/api";
import { dmy } from "@/lib/format";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { DateInput } from "@/components/DateInput";
import { Card, Td, Th, Pick, todayIso } from "@/components/industry/common";
import { useBoq } from "@/components/construction/BoqTab";
import { num } from "@/components/construction/common";

const BLANK = { boq_id: "", location: "", nos: "", length: "", breadth: "", depth: "", qty: "" };

export const MeasureTab = ({ pid, canWrite }) => {
  const [boq] = useBoq(pid);
  const [rows, setRows] = useState([]);
  const [f, setF] = useState({ ...BLANK, date: todayIso() });
  const load = useCallback(() => api.get("/con/measurements", { params: { project_id: pid } }).then((r) => setRows(r.data)).catch(() => setRows([])), [pid]);
  useEffect(() => { load(); }, [load]);
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  const dims = ["nos", "length", "breadth", "depth"].map((k) => num(f[k]));
  const calc = f.qty !== "" ? Number(f.qty) : dims.some(Boolean) ? dims.reduce((a, d) => a * (d || 1), 1) : 0;
  const item = (boq?.items || []).find((b) => b.id === f.boq_id);
  const save = async () => {
    try {
      await api.post("/con/measurements", { boq_id: f.boq_id, date: f.date, location: f.location, nos: num(f.nos), length: num(f.length), breadth: num(f.breadth), depth: num(f.depth), qty: num(f.qty) });
      toast.success("Measurement recorded"); setF({ ...BLANK, boq_id: f.boq_id, date: f.date }); load();
    } catch (e) { toast.error(errMsg(e)); }
  };
  const del = async (id) => { try { await api.delete(`/con/measurements/${id}`); load(); } catch (e) { toast.error(errMsg(e)); } };
  return (
    <div className="space-y-4" data-testid="con-measure-tab">
      {canWrite && <Card className="grid gap-3 md:grid-cols-12 items-end" data-testid="measure-form">
        <div className="space-y-1 md:col-span-3"><Label className="text-xs">BOQ item *</Label><Pick value={f.boq_id} onChange={(v) => setF({ ...f, boq_id: v })} data-testid="measure-boq-select">
          <option value="">Select item</option>{(boq?.items || []).map((b) => <option key={b.id} value={b.id}>{b.code} · {b.description.slice(0, 40)}</option>)}</Pick></div>
        <div className="space-y-1 md:col-span-2"><Label className="text-xs">Date</Label><DateInput value={f.date} onChange={(v) => setF({ ...f, date: v })} testid="measure-date-input" /></div>
        <div className="space-y-1 md:col-span-2"><Label className="text-xs">Location / details</Label><Input className="h-10" value={f.location} onChange={set("location")} data-testid="measure-location-input" /></div>
        {[["nos", "Nos"], ["length", "L"], ["breadth", "B"], ["depth", "D / H"]].map(([k, l]) =>
          <div key={k} className="space-y-1"><Label className="text-xs">{l}</Label><Input className="h-10" type="number" step="any" value={f[k]} onChange={set(k)} disabled={f.qty !== ""} data-testid={`measure-${k}-input`} /></div>)}
        <div className="space-y-1"><Label className="text-xs">or Qty</Label><Input className="h-10" type="number" step="any" value={f.qty} onChange={set("qty")} data-testid="measure-qty-input" /></div>
        <Button onClick={save} disabled={!f.boq_id || !(calc > 0)} data-testid="measure-save-button">Add</Button>
        <div className="md:col-span-12 text-sm text-slate-600" data-testid="measure-preview">Quantity: <b className="num">{Math.round(calc * 1000) / 1000}</b> {item?.unit}{item && <> · balance in BOQ {item.balance_qty} {item.unit}</>}</div>
      </Card>}
      <Card className="overflow-x-auto">
        <table className="w-full text-sm min-w-[860px]" data-testid="measure-table"><thead><tr className="text-left"><Th>Date</Th><Th>Item</Th><Th>Location</Th><Th r>Nos</Th><Th r>L</Th><Th r>B</Th><Th r>D</Th><Th r>Qty</Th><Th>Status</Th><Th /></tr></thead>
          <tbody>{rows.length === 0 && <tr><td colSpan={10} className="py-8 text-center text-slate-500">No measurements yet.</td></tr>}
            {rows.map((m) => <tr key={m.id} className="border-t" data-testid={`measure-row-${m.id}`}>
              <Td>{dmy(m.date)}</Td><Td><span className="font-mono">{m.boq_code}</span> {m.boq_description.slice(0, 40)}</Td><Td>{m.location}</Td>
              {["nos", "length", "breadth", "depth"].map((k) => <Td key={k} r>{m[k] ?? ""}</Td>)}<Td r><b>{m.qty}</b> {m.unit}</Td>
              <Td><span className={`rounded-full px-2 py-0.5 text-xs ${m.ra_status === "certified" ? "bg-emerald-50 text-emerald-700" : m.ra_status === "draft" ? "bg-amber-50 text-amber-700" : "bg-slate-100 text-slate-600"}`}>{m.ra_status === "certified" ? "Billed" : m.ra_status === "draft" ? "In draft bill" : "Unbilled"}</span></Td>
              <Td>{canWrite && !m.ra_bill_id && <button onClick={() => del(m.id)} className="text-slate-400 hover:text-red-600" data-testid={`measure-del-${m.id}`}><Trash2 className="h-4 w-4" /></button>}</Td></tr>)}</tbody></table>
      </Card>
    </div>
  );
};
