import { useMemo, useState } from "react";
import { toast } from "sonner";
import { api, errMsg } from "@/lib/api";
import { inr } from "@/lib/format";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { DateInput } from "@/components/DateInput";
import { Card, Pick, todayIso, useMoneyLedgers } from "@/components/industry/common";
import { newReq } from "@/components/mfg/common";

const r3 = (x) => Math.round(x * 1000) / 1000;

const useSubmit = (url, onDone) => {
  const [busy, setBusy] = useState(false);
  const [req] = useState(newReq);
  const go = async (body, msg) => {
    setBusy(true);
    try { const { data } = await api.post(url, { ...body, req_id: req }); toast.success(msg); onDone(data); } catch (e) { toast.error(errMsg(e)); setBusy(false); }
  };
  return [busy, go];
};

export const IssueForm = ({ o, kind, onDone, onCancel }) => {
  const init = () => Object.fromEntries(o.materials.map((m) => [m.item_id, kind === "issue" ? Math.max(0, Math.min(m.balance_to_issue, m.on_hand)) : 0]));
  const [q, setQ] = useState(init);
  const [d, setD] = useState(todayIso());
  const [busy, go] = useSubmit(`/mfg/orders/${o.id}/${kind}`, onDone);
  const lines = o.materials.filter((m) => Number(q[m.item_id]) > 0).map((m) => ({ item_id: m.item_id, qty: Number(q[m.item_id]) }));
  return (
    <Card className="space-y-3" data-testid={`${kind}-form`}>
      <div className="flex items-end gap-3"><div className="font-semibold flex-1">{kind === "issue" ? "Issue materials from stock to this order" : "Return unused materials to stock"}</div>
        <div className="space-y-1"><Label className="text-xs">Date</Label><DateInput value={d} onChange={setD} testid={`${kind}-date-input`} /></div></div>
      {o.materials.map((m) => <div key={m.item_id} className="grid grid-cols-12 items-center gap-2 text-sm">
        <div className="col-span-5">{m.name}</div><div className="col-span-4 text-xs text-slate-500">{kind === "issue" ? `still to issue ${m.balance_to_issue} · in stock ${m.on_hand}` : `on order ${m.in_wip}`} {m.unit}</div>
        <Input className="col-span-3 h-9" type="number" step="any" min="0" value={q[m.item_id]} onChange={(e) => setQ({ ...q, [m.item_id]: e.target.value })} data-testid={`${kind}-qty-${m.item_id}`} /></div>)}
      <div className="flex justify-end gap-2"><Button variant="outline" onClick={onCancel}>Cancel</Button>
        <Button disabled={busy || !lines.length} onClick={() => go({ date: d, lines }, kind === "issue" ? "Materials issued" : "Materials returned to stock")} data-testid={`${kind}-save-button`}>{kind === "issue" ? "Issue" : "Return"}</Button></div>
    </Card>
  );
};

export const ProduceForm = ({ o, onDone, onCancel }) => {
  const money = useMoneyLedgers();
  const left = Math.max(0, r3(o.qty - o.good_qty - o.rejected_qty));
  const [f, setF] = useState({ date: todayIso(), good_qty: left, rejected_qty: 0, scrap_qty: r3(left * (o.scrap_per_unit || 0)), labour: Math.round(left * o.labour_per_unit), overhead: Math.round(left * o.overhead_per_unit), paid_from_ledger_id: "", qc_status: "passed", qc_note: "" });
  const [busy, go] = useSubmit(`/mfg/orders/${o.id}/produce`, onDone);
  const made = Number(f.good_qty || 0) + Number(f.rejected_qty || 0);
  const mat = useMemo(() => o.materials.reduce((a, m) => { const l = m.issued - m.returned - m.consumed; return a + (l > 0 ? (m.issued_value - m.returned_value - m.consumed_value) / l : 0) * m.per_unit * made; }, 0), [o, made]);
  const scrapVal = Number(f.scrap_qty || 0) * (o.scrap_rate || 0);
  const est = Math.max(0, mat + Number(f.labour || 0) + Number(f.overhead || 0) - scrapVal);
  const set = (k) => (e) => {
    const v = e.target.value;
    const n = { ...f, [k]: v };
    if (k === "good_qty" || k === "rejected_qty") { const m = Number(n.good_qty || 0) + Number(n.rejected_qty || 0); n.labour = Math.round(m * o.labour_per_unit); n.overhead = Math.round(m * o.overhead_per_unit); n.scrap_qty = r3(m * (o.scrap_per_unit || 0)); }
    setF(n);
  };
  const body = { ...f, good_qty: Number(f.good_qty), rejected_qty: Number(f.rejected_qty || 0), scrap_qty: Number(f.scrap_qty || 0), labour: Number(f.labour || 0), overhead: Number(f.overhead || 0), paid_from_ledger_id: f.paid_from_ledger_id || null };
  return (
    <Card className="space-y-3" data-testid="produce-form">
      <div className="font-semibold">Record production (finished goods go into stock at actual cost)</div>
      <div className="grid gap-3 md:grid-cols-6">
        <div className="space-y-1"><Label className="text-xs">Date</Label><DateInput value={f.date} onChange={(v) => setF({ ...f, date: v })} testid="produce-date-input" /></div>
        <div className="space-y-1"><Label className="text-xs">Good qty (passed QC)</Label><Input className="h-10" type="number" step="any" value={f.good_qty} onChange={set("good_qty")} data-testid="produce-good-input" /></div>
        <div className="space-y-1"><Label className="text-xs">Rejected qty</Label><Input className="h-10" type="number" step="any" value={f.rejected_qty} onChange={set("rejected_qty")} data-testid="produce-rejected-input" /></div>
        <div className="space-y-1"><Label className="text-xs">Scrap qty {o.scrap_item_id ? "" : "(no scrap item in BOM)"}</Label><Input className="h-10" type="number" step="any" disabled={!o.scrap_item_id} value={f.scrap_qty} onChange={set("scrap_qty")} data-testid="produce-scrap-input" /></div>
        <div className="space-y-1"><Label className="text-xs">Labour (₹)</Label><Input className="h-10" type="number" value={f.labour} onChange={set("labour")} data-testid="produce-labour-input" /></div>
        <div className="space-y-1"><Label className="text-xs">Overheads (₹)</Label><Input className="h-10" type="number" value={f.overhead} onChange={set("overhead")} data-testid="produce-overhead-input" /></div>
        <div className="space-y-1 md:col-span-2"><Label className="text-xs">Labour & overheads paid from</Label><Pick value={f.paid_from_ledger_id} onChange={(v) => setF({ ...f, paid_from_ledger_id: v })} data-testid="produce-paid-select">
          <option value="">Not paid yet (Wages & Overheads Payable)</option>{money.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}</Pick></div>
        <div className="space-y-1"><Label className="text-xs">Quality check</Label><Pick value={f.qc_status} onChange={(v) => setF({ ...f, qc_status: v })} data-testid="produce-qc-select"><option value="passed">Passed</option><option value="partly">Partly passed</option><option value="failed">Failed</option></Pick></div>
        <div className="space-y-1 md:col-span-3"><Label className="text-xs">QC note</Label><Input className="h-10" value={f.qc_note} onChange={set("qc_note")} data-testid="produce-qc-note" /></div>
      </div>
      <div className="rounded-lg bg-slate-50 p-3 text-sm" data-testid="produce-preview">Materials used ≈ {inr(mat)} + labour + overheads − scrap {inr(scrapVal)} = {inr(est)} · cost per good unit ≈ <b>{inr(Number(f.good_qty) > 0 ? est / Number(f.good_qty) : 0)}</b></div>
      <div className="flex justify-end gap-2"><Button variant="outline" onClick={onCancel}>Cancel</Button><Button disabled={busy || !(Number(f.good_qty) > 0)} onClick={() => go(body, "Production recorded; finished goods added to stock")} data-testid="produce-save-button">Save production</Button></div>
    </Card>
  );
};

export const CloseForm = ({ o, onDone, onCancel }) => {
  const [d, setD] = useState(todayIso());
  const [reason, setReason] = useState("");
  const [busy, go] = useSubmit(`/mfg/orders/${o.id}/close`, onDone);
  const left = o.materials.filter((m) => m.in_wip > 0);
  return (
    <Card className="space-y-3" data-testid="close-form">
      <div className="font-semibold">Close this order</div>
      {left.length ? <p className="text-sm text-amber-800">Still on the order: {left.map((m) => `${m.name} ${m.in_wip} ${m.unit}`).join(", ")}. Return what is usable first; anything left will be written off as wastage.</p> : <p className="text-sm text-slate-600">No materials are left on the order.</p>}
      <div className="flex flex-wrap items-end gap-3"><div className="space-y-1"><Label className="text-xs">Date</Label><DateInput value={d} onChange={setD} testid="close-date-input" /></div>
        <div className="space-y-1 flex-1"><Label className="text-xs">Reason / note</Label><Input className="h-10" value={reason} onChange={(e) => setReason(e.target.value)} data-testid="close-reason-input" /></div>
        <Button variant="outline" onClick={onCancel}>Cancel</Button><Button disabled={busy} onClick={() => go({ date: d, reason }, "Order closed")} data-testid="close-save-button">Close order</Button></div>
    </Card>
  );
};
