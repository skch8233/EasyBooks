import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { Printer } from "lucide-react";
import { api, errMsg } from "@/lib/api";
import { useApp } from "@/context/AppContext";
import { amt, dmy, inr } from "@/lib/format";
import { printRaBill } from "@/lib/raPrint";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { DateInput } from "@/components/DateInput";
import { Card, Td, Th, Pick, todayIso } from "@/components/industry/common";

const Status = ({ s }) => <span className={`rounded-full px-2 py-0.5 text-xs font-medium ${s === "certified" ? "bg-emerald-50 text-emerald-700" : s === "draft" ? "bg-amber-50 text-amber-700" : "bg-red-50 text-red-700"}`}>{s}</span>;

const RaDetail = ({ r, onAction, canWrite }) => {
  const { settings } = useApp();
  const t = r.totals;
  return (
    <Card className="space-y-4" data-testid={`ra-detail-${r.id}`}>
      <div className="flex flex-wrap items-center gap-3"><div className="font-heading text-lg font-bold">RA bill {r.ra_no} {r.number && <span className="font-mono text-sm text-slate-500">{r.number}</span>}</div><Status s={r.status} />
        <div className="ml-auto flex gap-2"><Button variant="outline" size="sm" onClick={() => printRaBill(r, settings)} data-testid="ra-print-button"><Printer className="h-4 w-4 mr-1" /> Print</Button>
          {canWrite && r.status === "draft" && <><Button size="sm" variant="outline" onClick={() => onAction("delete", r)} data-testid="ra-delete-button">Delete draft</Button><Button size="sm" onClick={() => onAction("certify", r)} data-testid="ra-certify-button">Certify & post</Button></>}
          {canWrite && r.status === "certified" && <Button size="sm" variant="outline" onClick={() => onAction("cancel", r)} data-testid="ra-cancel-button">Cancel bill</Button>}</div></div>
      <div className="overflow-x-auto"><table className="w-full text-sm min-w-[820px]"><thead><tr className="text-left"><Th>Item</Th><Th>Description</Th><Th r>BOQ qty</Th><Th r>Previous</Th><Th r>This bill</Th><Th r>Up to date</Th><Th r>Rate</Th><Th r>Amount</Th></tr></thead>
        <tbody>{r.lines.map((l) => <tr key={l.boq_id} className="border-t"><Td className="font-mono">{l.code}</Td><Td>{l.description} <span className="text-slate-400">{l.unit}</span>{l.excess && <span className="ml-2 text-xs text-red-600 font-semibold">over BOQ</span>}</Td>
          <Td r>{l.boq_qty}</Td><Td r>{l.previous_qty}</Td><Td r><b>{l.this_qty}</b></Td><Td r>{l.cumulative_qty}</Td><Td r>{amt(l.rate)}</Td><Td r>{amt(l.amount)}</Td></tr>)}</tbody></table></div>
      <div className="grid gap-2 sm:grid-cols-4 text-sm" data-testid="ra-totals">
        {[["Work value", t.gross], ["GST", t.gst], ["Bill total", t.invoice_total], [`TDS 194C ${r.tds_pct}%`, -t.tds], [`Labour cess ${r.cess_pct}%`, -t.cess], [`Retention ${r.retention_pct}%`, -t.retention], ["Previous RA bills", r.previous_billed], ["Net payable", t.net_payable]].map(([l, v]) =>
          <div key={l} className={`rounded-lg border p-3 ${l === "Net payable" ? "bg-emerald-50 border-emerald-200" : ""}`}><div className="text-xs text-slate-500">{l}</div><div className="num font-semibold" data-testid={`ra-total-${l.split(" ")[0].toLowerCase()}`}>{inr(v)}</div></div>)}
      </div>
    </Card>
  );
};

export const RaBillsTab = ({ pid, canWrite }) => {
  const [bills, setBills] = useState([]);
  const [open, setOpen] = useState(null);
  const [f, setF] = useState({ date: todayIso(), upto_date: todayIso(), gst_type: "intra", tds_pct: 2, cess_pct: 1, retention_pct: 5, notes: "" });
  const load = useCallback(() => api.get("/con/ra-bills", { params: { project_id: pid } }).then((r) => setBills(r.data)).catch(() => setBills([])), [pid]);
  useEffect(() => { load(); }, [load]);
  const create = async () => {
    try { const { data } = await api.post("/con/ra-bills", { ...f, project_id: pid, tds_pct: Number(f.tds_pct), cess_pct: Number(f.cess_pct), retention_pct: Number(f.retention_pct) }); toast.success(`Draft RA bill ${data.ra_no} made from the measurements`); setOpen(data.id); load(); }
    catch (e) { toast.error(errMsg(e)); }
  };
  const onAction = async (a, r) => {
    try {
      if (a === "certify") { const { data } = await api.post(`/con/ra-bills/${r.id}/certify`); toast.success(`${data.number} certified and posted to the books`); }
      if (a === "delete") { await api.delete(`/con/ra-bills/${r.id}`); toast.success("Draft deleted; measurements are unbilled again"); setOpen(null); }
      if (a === "cancel") { const reason = window.prompt("Reason for cancelling this RA bill"); if (!reason || reason.trim().length < 3) return; await api.post(`/con/ra-bills/${r.id}/cancel`, { reason }); toast.success("RA bill cancelled; accounting entries reversed"); }
      load();
    } catch (e) { toast.error(errMsg(e)); }
  };
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  const cur = bills.find((b) => b.id === open);
  return (
    <div className="space-y-4" data-testid="con-ra-tab">
      {canWrite && <Card className="grid gap-3 md:grid-cols-8 items-end" data-testid="ra-form">
        <div className="space-y-1"><Label className="text-xs">Bill date</Label><DateInput value={f.date} onChange={(v) => setF({ ...f, date: v })} testid="ra-date-input" /></div>
        <div className="space-y-1"><Label className="text-xs">Work measured up to</Label><DateInput value={f.upto_date} onChange={(v) => setF({ ...f, upto_date: v })} testid="ra-upto-input" /></div>
        <div className="space-y-1"><Label className="text-xs">GST</Label><Pick value={f.gst_type} onChange={(v) => setF({ ...f, gst_type: v })} data-testid="ra-gst-select"><option value="intra">CGST + SGST</option><option value="inter">IGST</option><option value="none">No GST</option></Pick></div>
        <div className="space-y-1"><Label className="text-xs">TDS 194C %</Label><Input className="h-10" type="number" step="any" value={f.tds_pct} onChange={set("tds_pct")} data-testid="ra-tds-input" /></div>
        <div className="space-y-1"><Label className="text-xs">Labour cess %</Label><Input className="h-10" type="number" step="any" value={f.cess_pct} onChange={set("cess_pct")} data-testid="ra-cess-input" /></div>
        <div className="space-y-1"><Label className="text-xs">Retention %</Label><Input className="h-10" type="number" step="any" value={f.retention_pct} onChange={set("retention_pct")} data-testid="ra-retention-input" /></div>
        <div className="space-y-1"><Label className="text-xs">Notes</Label><Input className="h-10" value={f.notes} onChange={set("notes")} data-testid="ra-notes-input" /></div>
        <Button onClick={create} data-testid="ra-create-button">Make RA bill</Button>
        <p className="md:col-span-8 text-xs text-slate-500">TDS 194C is 1% for an individual/HUF contractor and 2% for others. It is worked out on the value of work before GST. Unbilled measurements up to the date go into the bill.</p>
      </Card>}
      <Card className="overflow-x-auto"><table className="w-full text-sm" data-testid="ra-table"><thead><tr className="text-left"><Th>RA</Th><Th>Number</Th><Th>Date</Th><Th r>Work value</Th><Th r>Deductions</Th><Th r>Net payable</Th><Th>Status</Th></tr></thead>
        <tbody>{bills.length === 0 && <tr><td colSpan={7} className="py-8 text-center text-slate-500">No RA bills yet.</td></tr>}
          {bills.map((b) => <tr key={b.id} onClick={() => setOpen(b.id === open ? null : b.id)} className={`border-t cursor-pointer hover:bg-slate-50 ${b.id === open ? "bg-slate-50" : ""}`} data-testid={`ra-row-${b.id}`}>
            <Td>{b.ra_no}</Td><Td className="font-mono">{b.number || "Draft"}</Td><Td>{dmy(b.date)}</Td><Td r>{amt(b.totals.gross)}</Td><Td r>{amt(b.totals.deductions)}</Td><Td r><b>{amt(b.totals.net_payable)}</b></Td><Td><Status s={b.status} /></Td></tr>)}</tbody></table></Card>
      {cur && <RaDetail r={cur} onAction={onAction} canWrite={canWrite} />}
    </div>
  );
};
