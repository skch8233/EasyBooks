import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { Play, Plus, Trash2, Pencil, AlertTriangle } from "lucide-react";
import { api, errMsg } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Checkbox } from "@/components/ui/checkbox";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";

const SKINDS = { pl: "Profit & Loss", bs: "Balance Sheet", tb: "Trial Balance", receivables: "Receivables", payables: "Payables" };
const FREQ = { daily: "Daily (yesterday's figures)", weekly: "Weekly on Monday (last Mon-Sun)", monthly: "Monthly on the 1st (last month)" };
const sel = "h-10 w-full rounded-md border bg-white px-3 text-sm";
const list = (s) => s.split(/[,\n;]/).map((x) => x.trim()).filter(Boolean);
const when = (s) => (s ? `${new Date(s).toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short", timeZone: "Asia/Kolkata" })} IST` : "-");

const Editor = ({ bid, init, meta, onClose, onSaved }) => {
  const [f, setF] = useState(init ? { ...init, emails: init.emails.join(", "), phones: init.phones.join(", ") }
    : { name: "", reports: ["pl", "bs"], frequency: "monthly", hour: 8, fmt: "pdf", emails: meta.client.email || "", phones: "", active: true });
  const tog = (k) => setF({ ...f, reports: f.reports.includes(k) ? f.reports.filter((x) => x !== k) : [...f.reports, k] });
  const save = async () => {
    const body = { ...f, hour: Number(f.hour), emails: list(f.emails), phones: list(f.phones) };
    try { init ? await api.put(`/ca/clients/${bid}/report-schedules/${init.id}`, body) : await api.post(`/ca/clients/${bid}/report-schedules`, body); toast.success("Schedule saved"); onSaved(); onClose(); }
    catch (e) { toast.error(errMsg(e)); }
  };
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-w-lg" data-testid="schedule-dialog">
        <DialogHeader><DialogTitle>{init ? "Edit schedule" : "New report schedule"}</DialogTitle></DialogHeader>
        <div className="space-y-1.5"><Label>Name (optional)</Label><Input value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} placeholder="e.g. Monthly pack for owner" data-testid="schedule-name" /></div>
        <div className="space-y-1.5"><Label>Reports</Label><div className="grid grid-cols-2 gap-2">{Object.entries(SKINDS).map(([k, l]) => <label key={k} className="flex items-center gap-2 text-sm">
          <Checkbox checked={f.reports.includes(k)} onCheckedChange={() => tog(k)} data-testid={`schedule-report-${k}`} />{l}</label>)}</div></div>
        <div className="grid grid-cols-3 gap-3">
          <div className="space-y-1.5 col-span-3"><Label>How often</Label><select className={sel} value={f.frequency} onChange={(e) => setF({ ...f, frequency: e.target.value })} data-testid="schedule-frequency">{Object.entries(FREQ).map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></div>
          <div className="space-y-1.5"><Label>Time (IST)</Label><select className={sel} value={f.hour} onChange={(e) => setF({ ...f, hour: e.target.value })} data-testid="schedule-hour">{Array.from({ length: 24 }, (_, h) => <option key={h} value={h}>{String(h).padStart(2, "0")}:00</option>)}</select></div>
          <div className="space-y-1.5"><Label>Format</Label><select className={sel} value={f.fmt} onChange={(e) => setF({ ...f, fmt: e.target.value })} data-testid="schedule-format"><option value="pdf">PDF</option><option value="xlsx">Excel</option></select></div>
          <label className="flex items-end gap-2 pb-2 text-sm"><Checkbox checked={f.active} onCheckedChange={(v) => setF({ ...f, active: !!v })} data-testid="schedule-active" />Active</label>
        </div>
        <div className="space-y-1.5"><Label>Email to (comma separated, up to 5)</Label><Input value={f.emails} onChange={(e) => setF({ ...f, emails: e.target.value })} data-testid="schedule-emails" /></div>
        <div className="space-y-1.5"><Label>WhatsApp to (comma separated, up to 5)</Label><Input value={f.phones} onChange={(e) => setF({ ...f, phones: e.target.value })} placeholder="98xxxxxxxx" data-testid="schedule-phones" /></div>
        {(!meta.sender.email || !meta.sender.whatsapp) && <p className="text-xs text-amber-700" data-testid="schedule-connect-note">Connect your {[!meta.sender.email && "email", !meta.sender.whatsapp && "WhatsApp"].filter(Boolean).join(" and ")} in Settings &gt; Email &amp; WhatsApp to send automatically. Until then those recipients are logged as "not connected".</p>}
        <DialogFooter><Button variant="ghost" onClick={onClose} data-testid="schedule-cancel">Cancel</Button><Button disabled={!f.reports.length} onClick={save} data-testid="schedule-save">Save schedule</Button></DialogFooter>
      </DialogContent>
    </Dialog>
  );
};

export const ReportSchedules = ({ bid, meta, ro, onRun }) => {
  const [rows, setRows] = useState(null);
  const [edit, setEdit] = useState(null);
  const load = useCallback(() => api.get(`/ca/clients/${bid}/report-schedules`).then((r) => setRows(r.data)).catch((e) => toast.error(errMsg(e))), [bid]);
  useEffect(() => { load(); }, [load]);
  const run = async (s) => { try { const { data } = await api.post(`/ca/clients/${bid}/report-schedules/${s.id}/run`, {}, { timeout: 180000 }); toast.success(`Run complete: ${data.status}`); load(); onRun(); } catch (e) { toast.error(errMsg(e)); } };
  const del = async (s) => { if (!window.confirm("Delete this schedule?")) return; try { await api.delete(`/ca/clients/${bid}/report-schedules/${s.id}`); load(); } catch (e) { toast.error(errMsg(e)); } };
  return (
    <div className="space-y-4" data-testid="report-schedules">
      <div className="flex items-center"><p className="mr-auto text-sm text-slate-500">Reports are prepared and sent automatically from your firm's own email / WhatsApp.</p>
        {!ro && <Button onClick={() => setEdit({})} data-testid="schedule-add"><Plus className="h-4 w-4 mr-1" />New schedule</Button>}</div>
      <div className="rounded-2xl border bg-white overflow-x-auto"><table className="w-full text-sm min-w-[860px]"><thead className="bg-slate-50 text-left"><tr>{["Schedule", "Reports", "Recipients", "Next run", "Last run", ""].map((h) => <th key={h} className="p-3">{h}</th>)}</tr></thead>
        <tbody>
          {rows && !rows.length && <tr><td colSpan={6} className="p-6 text-center text-slate-500" data-testid="schedules-empty">No schedules yet.</td></tr>}
          {(rows || []).map((s) => <tr key={s.id} className="border-t align-top" data-testid={`schedule-row-${s.id}`}>
            <td className="p-3"><div className="font-semibold">{s.name || FREQ[s.frequency].split(" (")[0]}</div><div className="text-xs text-slate-500">{s.frequency} · {String(s.hour).padStart(2, "0")}:00 IST · {s.fmt.toUpperCase()}{!s.active && " · paused"}</div>
              {s.warnings.map((w) => <div key={w} className="mt-1 flex items-center gap-1 text-xs text-amber-700" data-testid={`schedule-warning-${s.id}`}><AlertTriangle className="h-3 w-3" />{w}</div>)}</td>
            <td className="p-3">{s.reports.map((k) => SKINDS[k]).join(", ")}</td>
            <td className="p-3 text-xs">{[...s.emails, ...s.phones].join(", ")}</td>
            <td className="p-3 text-xs">{s.active ? when(s.next_run) : "-"}</td>
            <td className="p-3 text-xs" data-testid={`schedule-last-${s.id}`}>{when(s.last_run)}<div className="text-slate-500">{s.last_status}</div></td>
            <td className="p-3 whitespace-nowrap space-x-1">{!ro && <>
              <Button size="sm" variant="outline" onClick={() => run(s)} data-testid={`schedule-run-${s.id}`}><Play className="h-4 w-4 mr-1" />Send now</Button>
              <Button size="sm" variant="ghost" onClick={() => setEdit(s)} data-testid={`schedule-edit-${s.id}`}><Pencil className="h-4 w-4" /></Button>
              <Button size="sm" variant="ghost" className="text-red-600" onClick={() => del(s)} data-testid={`schedule-delete-${s.id}`}><Trash2 className="h-4 w-4" /></Button></>}</td>
          </tr>)}
        </tbody></table></div>
      {edit && <Editor bid={bid} meta={meta} init={edit.id ? edit : null} onClose={() => setEdit(null)} onSaved={load} />}
    </div>
  );
};
