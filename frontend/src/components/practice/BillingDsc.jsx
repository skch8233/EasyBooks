import { useState } from "react";
import { toast } from "sonner";
import { MessageCircle } from "lucide-react";
import { api, errMsg } from "@/lib/api";
import { inr, dmy } from "@/lib/format";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { DateInput } from "@/components/DateInput";
import { Card, Pick, Td, Th, todayIso, useList } from "@/components/industry/common";

const L = ({ l, children, className = "" }) => <div className={`space-y-1 ${className}`}><Label className="text-xs">{l}</Label>{children}</div>;

export const BillingTab = ({ meta, reloadSummary }) => {
  const [unb, loadU] = useList("/practice/unbilled");
  const [fees, loadF] = useList("/practice/fees");
  const [extra, setExtra] = useState({ client_id: "", description: "", amount: "" });
  const [busy, setBusy] = useState("");
  const bill = async (body, msg, key = "extra") => {
    if (busy) return false;
    setBusy(key);
    try { const { data } = await api.post("/practice/bills", { date: todayIso(), gst_rate: 18, gst_type: "intra", ...body }); toast.success(`${msg} · ${data.voucher_no} ${inr(data.total)}`); loadU(); loadF(); reloadSummary(); return true; }
    catch (e) { toast.error(errMsg(e)); return false; } finally { setBusy(""); }
  };
  const remind = async (r) => {
    if (busy) return;
    setBusy(`r-${r.client_id}`);
    try { const { data } = await api.post(`/practice/fees/${r.client_id}/remind`); window.open(data.whatsapp_url, "_blank", "noopener"); toast.success("Reminder opened in WhatsApp"); loadF(); } catch (e) { toast.error(errMsg(e)); } finally { setBusy(""); }
  };
  return (
    <div className="space-y-4">
      <Card className="overflow-x-auto" data-testid="unbilled-table"><div className="mb-2 font-semibold">Finished work not billed yet</div><table className="w-full text-sm"><thead><tr className="text-left"><Th>Client</Th><Th>Tasks</Th><Th r>Fee</Th><Th /></tr></thead>
        <tbody>{(unb || []).map((u) => <tr key={u.client_id} className="border-t" data-testid={`unbilled-row-${u.client_id}`}><Td>{u.client_name}</Td><Td>{u.tasks.map((t) => t.title).join(", ")}</Td><Td r>{inr(u.amount)}</Td>
          <Td>{meta.can_write && <Button size="sm" disabled={!!busy} onClick={() => bill({ client_id: u.client_id, task_ids: u.tasks.map((t) => t.id) }, "Fee bill made", u.client_id)} data-testid={`unbilled-bill-${u.client_id}`}>Make fee bill (+18% GST)</Button>}</Td></tr>)}
          {unb && !unb.length && <tr><td colSpan={4} className="py-6 text-center text-slate-400">Nothing to bill. Mark tasks with a fee as Done to see them here.</td></tr>}</tbody></table></Card>
      {meta.can_write && <Card className="grid gap-3 md:grid-cols-4 items-end" data-testid="extra-bill-form"><div className="md:col-span-4 font-semibold">Other fee bill</div>
        <L l="Client"><Pick value={extra.client_id} onChange={(v) => setExtra({ ...extra, client_id: v })} data-testid="extra-bill-client-select"><option value="">Select client</option>{meta.clients.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</Pick></L>
        <L l="Description"><Input value={extra.description} onChange={(e) => setExtra({ ...extra, description: e.target.value })} placeholder="Retainer - December" data-testid="extra-bill-description-input" /></L>
        <L l="Amount (before GST)"><Input type="number" value={extra.amount} onChange={(e) => setExtra({ ...extra, amount: e.target.value })} data-testid="extra-bill-amount-input" /></L>
        <Button disabled={!!busy || !extra.client_id || !extra.description || !extra.amount} onClick={() => bill({ client_id: extra.client_id, lines: [{ description: extra.description, amount: Number(extra.amount) }] }, "Fee bill made").then((ok) => ok && setExtra({ ...extra, description: "", amount: "" }))} data-testid="extra-bill-save-button">Make bill</Button></Card>}
      <Card className="overflow-x-auto" data-testid="fees-due-table"><div className="mb-2 font-semibold">Fees due from clients</div><table className="w-full text-sm"><thead><tr className="text-left"><Th>Client</Th><Th r>Due</Th><Th r>Oldest bill</Th><Th>Last reminder</Th><Th /></tr></thead>
        <tbody>{(fees || []).map((r) => <tr key={r.client_id} className="border-t" data-testid={`fee-row-${r.client_id}`}><Td>{r.client_name}</Td><Td r>{inr(r.due)}</Td><Td r className={r.oldest_days > 30 ? "text-red-600" : ""}>{r.oldest_days} days</Td><Td>{r.last_reminder ? dmy(r.last_reminder) : "-"}</Td>
          <Td>{meta.can_write && <Button size="sm" variant="outline" disabled={!!busy} onClick={() => remind(r)} data-testid={`fee-remind-${r.client_id}`}><MessageCircle className="h-4 w-4 mr-1" />Remind</Button>}</Td></tr>)}
          {fees && !fees.length && <tr><td colSpan={5} className="py-6 text-center text-slate-400">No fees due</td></tr>}</tbody></table></Card>
    </div>
  );
};

const TONE = { expired: "bg-red-50 text-red-700", expiring: "bg-amber-50 text-amber-700", ok: "bg-emerald-50 text-emerald-700" };

export const DscTab = ({ meta, reloadSummary }) => {
  const [rows, load] = useList("/practice/dsc");
  const b = { client_id: "", holder_name: "", pan: "", dsc_class: "Class 3", issued_by: "", valid_from: "", valid_to: todayIso(), kept_at: "" };
  const [f, setF] = useState(b);
  const [editId, setEditId] = useState(null);
  const pick = ({ client_id, holder_name, pan, dsc_class, issued_by, valid_from, valid_to, kept_at }) => ({ client_id, holder_name, pan, dsc_class, issued_by, valid_from: valid_from || "", valid_to, kept_at });
  const save = async () => {
    try { editId ? await api.put(`/practice/dsc/${editId}`, f) : await api.post("/practice/dsc", f); toast.success(editId ? "DSC updated" : "DSC saved"); setF(b); setEditId(null); load(); reloadSummary(); }
    catch (e) { toast.error(errMsg(e)); }
  };
  const del = async (d) => {
    if (!window.confirm(`Delete the DSC of ${d.holder_name}?`)) return;
    try { await api.delete(`/practice/dsc/${d.id}`); toast.success("DSC deleted"); load(); reloadSummary(); } catch (e) { toast.error(errMsg(e)); }
  };
  return (
    <div className="space-y-4">
      {meta.can_write && <Card className="grid gap-3 md:grid-cols-4 items-end" data-testid="dsc-form">
        <L l="Client"><Pick value={f.client_id} onChange={(v) => setF({ ...f, client_id: v })} data-testid="dsc-client-select"><option value="">Select client</option>{meta.clients.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</Pick></L>
        <L l="Holder name"><Input value={f.holder_name} onChange={(e) => setF({ ...f, holder_name: e.target.value })} data-testid="dsc-holder-input" /></L>
        <L l="PAN"><Input value={f.pan} maxLength={10} onChange={(e) => setF({ ...f, pan: e.target.value })} data-testid="dsc-pan-input" /></L>
        <L l="Issued by"><Input value={f.issued_by} onChange={(e) => setF({ ...f, issued_by: e.target.value })} placeholder="eMudhra" data-testid="dsc-issuer-input" /></L>
        <L l="Valid from"><DateInput value={f.valid_from} onChange={(v) => setF({ ...f, valid_from: v })} testid="dsc-valid-from-input" /></L>
        <L l="Valid to"><DateInput value={f.valid_to} onChange={(v) => setF({ ...f, valid_to: v })} testid="dsc-valid-to-input" /></L>
        <L l="Token kept at"><Input value={f.kept_at} onChange={(e) => setF({ ...f, kept_at: e.target.value })} placeholder="Office drawer 2" data-testid="dsc-kept-input" /></L>
        <div className="flex justify-end gap-2">{editId && <Button variant="outline" onClick={() => { setEditId(null); setF(b); }} data-testid="dsc-cancel-edit-button">Cancel</Button>}
          <Button onClick={save} disabled={!f.client_id || !f.holder_name} data-testid="dsc-save-button">{editId ? "Update DSC" : "Save DSC"}</Button></div></Card>}
      <Card className="overflow-x-auto" data-testid="dsc-table"><table className="w-full text-sm"><thead><tr className="text-left"><Th>Holder</Th><Th>Client</Th><Th>Issued by</Th><Th>Valid from</Th><Th>Valid to</Th><Th>Status</Th><Th /></tr></thead>
        <tbody>{(rows || []).map((d) => <tr key={d.id} className="border-t" data-testid={`dsc-row-${d.id}`}><Td>{d.holder_name}<div className="text-xs text-slate-500">{d.pan} · {d.dsc_class}{d.kept_at && ` · ${d.kept_at}`}</div></Td><Td>{d.client_name}</Td><Td>{d.issued_by}</Td><Td data-testid={`dsc-valid-from-${d.id}`}>{d.valid_from ? dmy(d.valid_from) : "-"}</Td><Td>{dmy(d.valid_to)}</Td>
          <Td><span className={`rounded px-2 py-0.5 text-xs ${TONE[d.status]}`} data-testid={`dsc-status-${d.id}`}>{d.status === "expired" ? `Expired ${-d.days_left} days ago` : d.status === "expiring" ? `Expires in ${d.days_left} days` : `${d.days_left} days left`}</span></Td>
          <Td><div className="flex gap-1">{meta.can_write && <Button size="sm" variant="ghost" onClick={() => { setEditId(d.id); setF(pick(d)); }} data-testid={`dsc-edit-${d.id}`}>Edit</Button>}
            {meta.is_admin && <Button size="sm" variant="ghost" className="text-red-600" onClick={() => del(d)} data-testid={`dsc-delete-${d.id}`}>Delete</Button>}</div></Td></tr>)}
          {rows && !rows.length && <tr><td colSpan={7} className="py-6 text-center text-slate-400">No DSCs yet</td></tr>}</tbody></table></Card>
    </div>
  );
};
