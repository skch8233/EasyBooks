import { useState } from "react";
import { toast } from "sonner";
import { api, errMsg } from "@/lib/api";
import { useApp } from "@/context/AppContext";
import { amt, dmy } from "@/lib/format";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { DateInput } from "@/components/DateInput";
import { Card, PageHead, Pick, Td, Th, todayIso, useList } from "@/components/industry/common";
import { MfgGate, Status, newReq } from "@/components/mfg/common";

const Receive = ({ j, onDone }) => {
  const [f, setF] = useState({ date: todayIso(), qty: j.expected_qty - j.received_qty, charges: "", gst_rate: 18, gst_type: "intra", bill_no: "" });
  const [req] = useState(newReq);
  const [busy, setBusy] = useState(false);
  const go = async () => {
    setBusy(true);
    try { await api.post(`/mfg/jobwork/${j.id}/receive`, { ...f, qty: Number(f.qty), charges: Number(f.charges || 0), gst_rate: Number(f.gst_rate), req_id: req }); toast.success("Received back into stock"); onDone(); }
    catch (e) { toast.error(errMsg(e)); setBusy(false); }
  };
  return (
    <div className="grid gap-2 md:grid-cols-7 items-end mt-3 rounded-lg bg-slate-50 p-3" data-testid={`jw-receive-form-${j.id}`}>
      <div className="space-y-1"><Label className="text-xs">Date</Label><DateInput value={f.date} onChange={(v) => setF({ ...f, date: v })} testid="jw-recv-date" /></div>
      <div className="space-y-1"><Label className="text-xs">Qty received ({j.unit})</Label><Input className="h-10" type="number" step="any" value={f.qty} onChange={(e) => setF({ ...f, qty: e.target.value })} data-testid="jw-recv-qty" /></div>
      <div className="space-y-1"><Label className="text-xs">Job charges (₹, before GST)</Label><Input className="h-10" type="number" value={f.charges} onChange={(e) => setF({ ...f, charges: e.target.value })} data-testid="jw-recv-charges" /></div>
      <div className="space-y-1"><Label className="text-xs">GST %</Label><Input className="h-10" type="number" value={f.gst_rate} onChange={(e) => setF({ ...f, gst_rate: e.target.value })} data-testid="jw-recv-gst" /></div>
      <div className="space-y-1"><Label className="text-xs">GST type</Label><Pick value={f.gst_type} onChange={(v) => setF({ ...f, gst_type: v })} data-testid="jw-recv-gst-type"><option value="intra">CGST + SGST</option><option value="inter">IGST</option><option value="none">No GST</option></Pick></div>
      <div className="space-y-1"><Label className="text-xs">Bill no</Label><Input className="h-10" value={f.bill_no} onChange={(e) => setF({ ...f, bill_no: e.target.value })} data-testid="jw-recv-bill" /></div>
      <Button onClick={go} disabled={busy || !(Number(f.qty) > 0)} data-testid="jw-recv-save">Receive</Button>
    </div>
  );
};

const Body = () => {
  const { canWrite } = useApp();
  const [rows, load] = useList("/mfg/jobwork");
  const [stock] = useList("/stock-items");
  const [ledgers] = useList("/ledgers");
  const items = stock?.items || [];
  const vendors = (ledgers || []).filter((l) => l.group === "sundry_creditors");
  const [f, setF] = useState({ vendor_ledger_id: "", date: todayIso(), process: "", item_id: "", qty: "", receive_item_id: "", expected_qty: "" });
  const [open, setOpen] = useState(null);
  const [req, setReq] = useState(newReq);
  const send = async () => {
    try {
      await api.post("/mfg/jobwork", { vendor_ledger_id: f.vendor_ledger_id, date: f.date, process: f.process, lines: [{ item_id: f.item_id, qty: Number(f.qty) }], receive_item_id: f.receive_item_id || f.item_id, expected_qty: Number(f.expected_qty || f.qty), req_id: req });
      toast.success("Job work challan made; material moved to job worker"); setF({ ...f, process: "", item_id: "", qty: "", expected_qty: "" }); setReq(newReq()); load();
    } catch (e) { toast.error(errMsg(e)); }
  };
  return (
    <div className="space-y-4">
      {canWrite && <Card className="grid gap-3 md:grid-cols-8 items-end" data-testid="jw-form">
        <div className="space-y-1 md:col-span-2"><Label className="text-xs">Job worker</Label><Pick value={f.vendor_ledger_id} onChange={(v) => setF({ ...f, vendor_ledger_id: v })} data-testid="jw-vendor-select"><option value="">Select supplier</option>{vendors.map((v) => <option key={v.id} value={v.id}>{v.name}</option>)}</Pick></div>
        <div className="space-y-1"><Label className="text-xs">Date</Label><DateInput value={f.date} onChange={(v) => setF({ ...f, date: v })} testid="jw-date-input" /></div>
        <div className="space-y-1"><Label className="text-xs">Process</Label><Input className="h-10" placeholder="Powder coating" value={f.process} onChange={(e) => setF({ ...f, process: e.target.value })} data-testid="jw-process-input" /></div>
        <div className="space-y-1"><Label className="text-xs">Send item</Label><Pick value={f.item_id} onChange={(v) => setF({ ...f, item_id: v })} data-testid="jw-item-select"><option value="">Select</option>{items.map((i) => <option key={i.id} value={i.id}>{i.name} ({i.on_hand})</option>)}</Pick></div>
        <div className="space-y-1"><Label className="text-xs">Qty sent</Label><Input className="h-10" type="number" step="any" value={f.qty} onChange={(e) => setF({ ...f, qty: e.target.value })} data-testid="jw-qty-input" /></div>
        <div className="space-y-1"><Label className="text-xs">Comes back as</Label><Pick value={f.receive_item_id} onChange={(v) => setF({ ...f, receive_item_id: v })} data-testid="jw-recv-item-select"><option value="">Same item</option>{items.map((i) => <option key={i.id} value={i.id}>{i.name}</option>)}</Pick></div>
        <Button onClick={send} disabled={!f.vendor_ledger_id || !f.item_id || !(Number(f.qty) > 0) || !f.process.trim()} data-testid="jw-send-button">Send</Button>
        {vendors.length === 0 && <p className="md:col-span-8 text-xs text-slate-500">Add the job worker as a supplier first (Ledgers → Sundry Creditors, or ERP vendors).</p>}
      </Card>}
      <Card className="overflow-x-auto"><table className="w-full text-sm min-w-[860px]" data-testid="jw-table"><thead><tr className="text-left"><Th>Challan</Th><Th>Date</Th><Th>Job worker</Th><Th>Process</Th><Th>Sent</Th><Th r>Value</Th><Th r>Received</Th><Th r>Charges</Th><Th>Status</Th><Th /></tr></thead>
        <tbody>{rows && rows.length === 0 && <tr><td colSpan={10} className="py-8 text-center text-slate-500">No job work yet.</td></tr>}
          {(rows || []).map((j) => <tr key={j.id} className="border-t align-top" data-testid={`jw-row-${j.id}`}><Td className="font-mono">{j.number}</Td><Td>{dmy(j.date)}</Td><Td>{j.vendor_name}</Td><Td>{j.process}</Td>
            <Td className="text-xs">{j.sent.map((s) => `${s.name} ${s.qty}`).join(", ")}</Td><Td r>{amt(j.sent_value)}</Td><Td r>{j.received_qty}/{j.expected_qty}</Td><Td r>{amt(j.charges)}</Td><Td><Status s={j.status} /></Td>
            <Td>{canWrite && j.status === "with_job_worker" && <button className="text-primary text-xs font-semibold" onClick={() => setOpen(open === j.id ? null : j.id)} data-testid={`jw-receive-${j.id}`}>Receive</button>}</Td></tr>)}</tbody></table>
        {open && <Receive j={(rows || []).find((j) => j.id === open)} onDone={() => { setOpen(null); load(); }} />}</Card>
    </div>
  );
};

export default function MfgJobwork() {
  return <div className="space-y-6" data-testid="mfg-jobwork-page"><PageHead title="Job Work" sub="Send material to job workers, receive it back, and book their charges with GST." /><MfgGate><Body /></MfgGate></div>;
}
