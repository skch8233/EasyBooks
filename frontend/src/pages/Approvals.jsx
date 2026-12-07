import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { CheckCircle2, XCircle, Undo2, ShieldCheck } from "lucide-react";
import { api, errMsg } from "@/lib/api";
import { useApp } from "@/context/AppContext";
import { amt, dmy, VT, VTYPES } from "@/lib/format";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";
import { Checkbox } from "@/components/ui/checkbox";
import { ClientApprovals } from "@/components/ClientApprovals";

const ST = { pending: "bg-amber-50 text-amber-700", approved: "bg-emerald-50 text-emerald-700", rejected: "bg-red-50 text-red-700", withdrawn: "bg-slate-100 text-slate-600" };

const Rules = () => {
  const [s, setS] = useState(null);
  useEffect(() => { api.get("/approval-settings").then((r) => setS(r.data)); }, []);
  if (!s) return null;
  const save = async (n) => { try { setS((await api.put("/approval-settings", n)).data); toast.success("Approval rules saved"); } catch (e) { toast.error(errMsg(e)); } };
  return (
    <section className="rounded-xl border bg-white p-6 space-y-4" data-testid="approval-rules">
      <div className="flex items-center gap-3"><ShieldCheck className="h-5 w-5 text-primary" /><h2 className="font-heading text-lg font-bold mr-auto">Approval rules</h2>
        <label className="flex items-center gap-2 text-sm"><Switch checked={s.enabled} onCheckedChange={(enabled) => save({ ...s, enabled })} data-testid="approval-enabled" />{s.enabled ? "On" : "Off"}</label></div>
      <p className="text-sm text-slate-500">When on, vouchers entered by accountants wait here until an admin approves them. Nothing reaches the books before approval. Admin entries post directly.</p>
      <div className="flex flex-wrap gap-4">{VTYPES.map((v) => <label key={v.key} className="flex items-center gap-2 text-sm">
        <Checkbox checked={s.types.includes(v.key)} onCheckedChange={(c) => save({ ...s, types: c ? [...s.types, v.key] : s.types.filter((x) => x !== v.key) })} data-testid={`approval-type-${v.key}`} />{v.label}</label>)}</div>
      <div className="flex items-end gap-2 max-w-sm"><div className="flex-1 space-y-1.5"><Label>Only for amounts of at least (₹)</Label>
        <Input type="number" min="0" defaultValue={s.min_amount} onBlur={(e) => Number(e.target.value) !== s.min_amount && save({ ...s, min_amount: Number(e.target.value) || 0 })} data-testid="approval-min-amount" /></div></div>
    </section>
  );
};

export default function Approvals() {
  const { user } = useApp();
  const admin = user?.role === "admin";
  const [status, setStatus] = useState("pending");
  const [rows, setRows] = useState(null);
  const [tick, setTick] = useState(0);
  const load = useCallback(() => api.get("/approvals", { params: { status } }).then((r) => setRows(r.data)), [status]);
  useEffect(() => { load(); }, [load]);
  const act = async (d, what) => {
    let body = {};
    if (what === "reject") { const reason = window.prompt("Reason for rejecting"); if (!reason) return; body = { reason }; }
    try { const { data } = await api.post(`/approvals/${d.id}/${what}`, body); toast.success(what === "approve" ? `Approved and posted as ${data.voucher_no}` : what === "reject" ? "Rejected" : "Withdrawn"); load(); setTick((t) => t + 1); }
    catch (e) { toast.error(errMsg(e)); }
  };
  return (
    <div className="space-y-6" data-testid="approvals-page">
      <div><h1 className="font-heading text-3xl font-extrabold tracking-tight">Voucher Approvals</h1><p className="text-slate-500 mt-1">Maker-checker control for accounting vouchers, including bills and ITC holds from GSTR-2A/2B reconciliation.</p></div>
      {admin && <Rules />}
      <ClientApprovals onChange={load} tick={tick} />
      <div className="flex gap-2">{["pending", "approved", "rejected", ""].map((s) => <button key={s || "all"} onClick={() => setStatus(s)} data-testid={`approvals-filter-${s || "all"}`}
        className={`rounded-full border px-4 py-1.5 text-sm ${status === s ? "bg-primary text-white border-primary" : "bg-white"}`}>{s ? s[0].toUpperCase() + s.slice(1) : "All"}</button>)}</div>
      <div className="rounded-xl border bg-white overflow-x-auto"><table className="w-full eb-table min-w-[900px]">
        <thead><tr><th>Date</th><th>Type</th><th>Party / entries</th><th className="!text-right">Amount</th><th>Submitted</th><th>Status</th><th /></tr></thead>
        <tbody>
          {rows && !rows.length && <tr><td colSpan={7} className="text-center text-slate-500 py-8" data-testid="approvals-empty">Nothing here.</td></tr>}
          {(rows || []).map((d) => <tr key={d.id} className="align-top" data-testid={`approval-row-${d.id}`}>
            <td className="font-mono text-xs">{dmy(d.date)}</td><td>{VT[d.voucher_type]?.label}</td>
            <td><div className="font-medium">{d.party_name}{d.source === "gst_recon" && <span className="ml-2 rounded bg-sky-50 px-1.5 text-[10px] font-bold text-sky-700" data-testid={`approval-gst-${d.id}`}>{d.recon_label}</span>}</div>{d.reverse_of_no && <div className="text-xs font-semibold text-amber-700" data-testid={`approval-reverse-of-${d.id}`}>Reversal of {d.reverse_of_no}</div>}{d.edit_of_no && <div className="text-xs font-semibold text-amber-700" data-testid={`approval-edit-of-${d.id}`}>Change to {d.edit_of_no}</div>}{d.entries.map((e, i) => <div key={i} className="text-xs text-slate-500">{e.ledger_name} {e.debit ? `Dr ${amt(e.debit)}` : `Cr ${amt(e.credit)}`}</div>)}
              {d.narration && <div className="text-xs italic text-slate-500">{d.narration}</div>}</td>
            <td className="text-right num">{amt(d.amount)}</td><td className="text-xs">{d.submitted_by}<div className="text-slate-400">{new Date(d.submitted_at).toLocaleString("en-IN")}</div></td>
            <td><span className={`rounded-full px-2 py-0.5 text-xs font-semibold ${ST[d.status]}`} data-testid={`approval-status-${d.id}`}>{d.status}</span>
              {d.voucher_no && <div className="text-xs font-mono mt-1">{d.voucher_no}</div>}{d.reason && <div className="text-xs text-red-600 mt-1">{d.reason}</div>}</td>
            <td className="whitespace-nowrap text-right space-x-1">{d.status === "pending" && <>
              {admin && <Button size="sm" onClick={() => act(d, "approve")} data-testid={`approval-approve-${d.id}`}><CheckCircle2 className="h-4 w-4 mr-1" />Approve</Button>}
              {admin && <Button size="sm" variant="outline" className="text-red-600" onClick={() => act(d, "reject")} data-testid={`approval-reject-${d.id}`}><XCircle className="h-4 w-4 mr-1" />Reject</Button>}
              {!admin && <Button size="sm" variant="outline" onClick={() => act(d, "withdraw")} data-testid={`approval-withdraw-${d.id}`}><Undo2 className="h-4 w-4 mr-1" />Withdraw</Button>}</>}</td>
          </tr>)}
        </tbody></table></div>
    </div>
  );
}
