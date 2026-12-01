import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { api, errMsg } from "@/lib/api";
import { useApp } from "@/context/AppContext";
import { amt, dmy, inr } from "@/lib/format";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { DateInput } from "@/components/DateInput";
import { Card, Td, Th, Pick, todayIso, useList } from "@/components/industry/common";

export const SubBillsTab = ({ pid, canWrite }) => {
  const [ledgers] = useList("/ledgers");
  const vendors = (ledgers || []).filter((l) => l.group === "sundry_creditors");
  const [rows, setRows] = useState([]);
  const [f, setF] = useState({ vendor_ledger_id: "", date: todayIso(), bill_no: "", description: "Sub-contract work", amount: "", gst_rate: 18, gst_type: "intra", tds_pct: 2 });
  const load = useCallback(() => api.get("/con/sub-bills", { params: { project_id: pid } }).then((r) => setRows(r.data)).catch(() => setRows([])), [pid]);
  useEffect(() => { load(); }, [load]);
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  const tds = Math.round(Number(f.amount || 0) * Number(f.tds_pct || 0)) / 100;
  const gst = f.gst_type === "none" ? 0 : Math.round(Number(f.amount || 0) * Number(f.gst_rate || 0)) / 100;
  const save = async () => {
    try { await api.post("/con/sub-bills", { ...f, project_id: pid, amount: Number(f.amount), gst_rate: Number(f.gst_rate), tds_pct: Number(f.tds_pct) }); toast.success("Sub-contractor bill posted with TDS"); setF({ ...f, bill_no: "", amount: "" }); load(); }
    catch (e) { toast.error(errMsg(e)); }
  };
  return (
    <div className="space-y-4" data-testid="con-sub-tab">
      {canWrite && <Card className="grid gap-3 md:grid-cols-9 items-end" data-testid="sub-form">
        <div className="space-y-1 md:col-span-2"><Label className="text-xs">Sub-contractor</Label><Pick value={f.vendor_ledger_id} onChange={(v) => setF({ ...f, vendor_ledger_id: v })} data-testid="sub-vendor-select">
          <option value="">Select supplier</option>{vendors.map((v) => <option key={v.id} value={v.id}>{v.name}</option>)}</Pick></div>
        <div className="space-y-1"><Label className="text-xs">Bill no</Label><Input className="h-10" value={f.bill_no} onChange={set("bill_no")} data-testid="sub-billno-input" /></div>
        <div className="space-y-1"><Label className="text-xs">Date</Label><DateInput value={f.date} onChange={(v) => setF({ ...f, date: v })} testid="sub-date-input" /></div>
        <div className="space-y-1 md:col-span-2"><Label className="text-xs">Work</Label><Input className="h-10" value={f.description} onChange={set("description")} data-testid="sub-desc-input" /></div>
        <div className="space-y-1"><Label className="text-xs">Amount before GST</Label><Input className="h-10" type="number" value={f.amount} onChange={set("amount")} data-testid="sub-amount-input" /></div>
        <div className="space-y-1"><Label className="text-xs">TDS 194C %</Label><Input className="h-10" type="number" step="any" value={f.tds_pct} onChange={set("tds_pct")} data-testid="sub-tds-input" /></div>
        <Button onClick={save} disabled={!f.vendor_ledger_id || !f.bill_no.trim() || !(Number(f.amount) > 0)} data-testid="sub-save-button">Post bill</Button>
        <div className="md:col-span-9 text-sm text-slate-600" data-testid="sub-preview">GST {inr(gst)} · TDS to deduct {inr(tds)} · Pay sub-contractor {inr(Number(f.amount || 0) + gst - tds)}{vendors.length === 0 && " · Add the sub-contractor under Projects & Contracts → Client List → Vendors first."}</div>
      </Card>}
      <Card className="overflow-x-auto"><table className="w-full text-sm" data-testid="sub-table"><thead><tr className="text-left"><Th>Date</Th><Th>Bill</Th><Th>Sub-contractor</Th><Th r>Amount</Th><Th r>GST</Th><Th r>TDS</Th><Th r>Net payable</Th></tr></thead>
        <tbody>{rows.length === 0 && <tr><td colSpan={7} className="py-8 text-center text-slate-500">No sub-contractor bills yet.</td></tr>}
          {rows.map((r) => <tr key={r.id} className="border-t" data-testid={`sub-row-${r.id}`}><Td>{dmy(r.date)}</Td><Td className="font-mono">{r.bill_no}</Td><Td>{r.vendor_name}</Td><Td r>{amt(r.amount)}</Td><Td r>{amt(r.gst)}</Td><Td r>{amt(r.tds)}</Td><Td r><b>{amt(r.net_payable)}</b></Td></tr>)}</tbody></table></Card>
    </div>
  );
};

export const TdsTab = () => {
  const { fy } = useApp();
  const [d, setD] = useState(null);
  useEffect(() => { if (fy) api.get("/con/tds-summary", { params: { from_date: fy.start_date, to_date: fy.end_date } }).then((r) => setD(r.data)).catch(() => setD(null)); }, [fy]);
  if (!d) return <div className="text-slate-500">Loading...</div>;
  return (
    <div className="space-y-4" data-testid="con-tds-tab">
      <div className="grid gap-3 sm:grid-cols-3">{[["TDS deducted by clients (receivable)", d.totals.tds_receivable, "tds-rec"], ["Labour cess deducted", d.totals.cess, "cess"], ["TDS we deducted (payable)", d.totals.tds_payable, "tds-pay"]].map(([l, v, id]) =>
        <Card key={id}><div className="text-xs uppercase text-slate-500">{l}</div><div className="num text-2xl font-semibold mt-1" data-testid={`con-${id}`}>{inr(v)}</div></Card>)}</div>
      <Card className="overflow-x-auto"><div className="font-semibold mb-2">On RA bills (this financial year)</div><table className="w-full text-sm"><thead><tr className="text-left"><Th>Date</Th><Th>RA bill</Th><Th>Client</Th><Th r>Work value</Th><Th r>TDS</Th><Th r>Cess</Th></tr></thead>
        <tbody>{d.receivable.map((r) => <tr key={r.number} className="border-t"><Td>{dmy(r.date)}</Td><Td className="font-mono">{r.number}</Td><Td>{r.client}</Td><Td r>{amt(r.gross)}</Td><Td r>{amt(r.tds)}</Td><Td r>{amt(r.cess)}</Td></tr>)}</tbody></table></Card>
      <Card className="overflow-x-auto"><div className="font-semibold mb-2">On sub-contractor bills</div><table className="w-full text-sm"><thead><tr className="text-left"><Th>Date</Th><Th>Bill</Th><Th>Sub-contractor</Th><Th r>Amount</Th><Th r>TDS</Th></tr></thead>
        <tbody>{d.payable.map((r) => <tr key={r.bill_no + r.vendor} className="border-t"><Td>{dmy(r.date)}</Td><Td className="font-mono">{r.bill_no}</Td><Td>{r.vendor}</Td><Td r>{amt(r.amount)}</Td><Td r>{amt(r.tds)}</Td></tr>)}</tbody></table></Card>
    </div>
  );
};
