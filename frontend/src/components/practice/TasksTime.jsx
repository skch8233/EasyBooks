import { useState } from "react";
import { toast } from "sonner";
import { api, errMsg } from "@/lib/api";
import { inr, dmy } from "@/lib/format";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { DateInput } from "@/components/DateInput";
import { Card, Pick, Td, Th, todayIso, useList } from "@/components/industry/common";

const ST = { todo: "To do", in_progress: "In progress", review: "For review", done: "Done" };
const L = ({ l, children, className = "" }) => <div className={`space-y-1 ${className}`}><Label className="text-xs">{l}</Label>{children}</div>;
const blank = (meta) => ({ client_id: "", title: "", kind: "GST return", period: "", assigned_to: meta.me, due_date: todayIso(), priority: "normal", status: "todo", fee: "", notes: "" });

export const TasksTab = ({ meta, reloadSummary }) => {
  const [who, setWho] = useState("");
  const [rows, load] = useList(`/practice/tasks${who ? `?assigned_to=${who}` : ""}`);
  const [f, setF] = useState(blank(meta));
  const save = async () => {
    try { await api.post("/practice/tasks", { ...f, fee: Number(f.fee) || 0 }); toast.success("Task allotted"); setF(blank(meta)); load(); reloadSummary(); } catch (e) { toast.error(errMsg(e)); }
  };
  const del = async (t) => {
    if (!window.confirm(`Delete the task "${t.title}"?`)) return;
    try { await api.delete(`/practice/tasks/${t.id}`); toast.success("Task deleted"); load(); reloadSummary(); } catch (e) { toast.error(errMsg(e)); }
  };
  const move = async (t, status) => {
    const { client_name, staff_name, hours, overdue, id, firm_id, business_id, billed, created_by, created_at, updated_at, done_at, bill_voucher_no, ...body } = t;
    try { await api.put(`/practice/tasks/${t.id}`, { ...body, status }); load(); reloadSummary(); } catch (e) { toast.error(errMsg(e)); }
  };
  return (
    <div className="space-y-4">
      {meta.can_write && <Card className="grid gap-3 md:grid-cols-4 items-end" data-testid="task-form">
        <L l="Client"><Pick value={f.client_id} onChange={(v) => setF({ ...f, client_id: v })} data-testid="task-client-select"><option value="">Select client</option>{meta.clients.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</Pick></L>
        <L l="Work" className="md:col-span-2"><Input value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} placeholder="GSTR-3B for November" data-testid="task-title-input" /></L>
        <L l="Type"><Pick value={f.kind} onChange={(v) => setF({ ...f, kind: v })} data-testid="task-kind-select">{meta.kinds.map((k) => <option key={k} value={k}>{k}</option>)}</Pick></L>
        <L l="Allot to"><Pick value={f.assigned_to} onChange={(v) => setF({ ...f, assigned_to: v })} data-testid="task-staff-select">{meta.staff.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}</Pick></L>
        <L l="Due date"><DateInput value={f.due_date} onChange={(v) => setF({ ...f, due_date: v })} testid="task-due-input" /></L>
        <L l="Period"><Input value={f.period} onChange={(e) => setF({ ...f, period: e.target.value })} placeholder="Nov 2026" data-testid="task-period-input" /></L>
        <L l="Fee (for billing)"><Input type="number" value={f.fee} onChange={(e) => setF({ ...f, fee: e.target.value })} data-testid="task-fee-input" /></L>
        <div className="md:col-span-4 flex justify-end"><Button onClick={save} disabled={!f.client_id || !f.title} data-testid="task-save-button">Allot task</Button></div>
      </Card>}
      <div className="flex items-center gap-2"><span className="text-sm text-slate-500">Show</span><Pick className="w-56" value={who} onChange={setWho} data-testid="task-filter-staff"><option value="">Everyone</option><option value={meta.me}>My tasks</option>{meta.staff.filter((s) => s.id !== meta.me).map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}</Pick></div>
      <Card className="overflow-x-auto" data-testid="tasks-table"><table className="w-full text-sm"><thead><tr className="text-left"><Th>Client / work</Th><Th>Staff</Th><Th>Due</Th><Th r>Hours</Th><Th r>Fee</Th><Th>Status</Th><Th /></tr></thead>
        <tbody>{(rows || []).map((t) => <tr key={t.id} className="border-t" data-testid={`task-row-${t.id}`}><Td><div className="font-medium">{t.title}</div><div className="text-xs text-slate-500">{t.client_name} · {t.kind}{t.period && ` · ${t.period}`}</div></Td>
          <Td>{t.staff_name}</Td><Td className={t.overdue ? "text-red-600 font-semibold" : ""}>{dmy(t.due_date)}{t.overdue && " · overdue"}</Td><Td r>{t.hours}</Td><Td r>{t.fee ? inr(t.fee) : "-"}{t.billed && <div className="text-xs text-emerald-700">billed</div>}</Td>
          <Td><Pick className="w-36" value={t.status} onChange={(v) => move(t, v)} data-testid={`task-status-${t.id}`}>{Object.entries(ST).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</Pick></Td>
          <Td>{meta.is_admin && !t.billed && <Button size="sm" variant="ghost" className="text-red-600" onClick={() => del(t)} data-testid={`task-delete-${t.id}`}>Delete</Button>}</Td></tr>)}
          {rows && !rows.length && <tr><td colSpan={7} className="py-6 text-center text-slate-400">No tasks yet</td></tr>}</tbody></table></Card>
    </div>
  );
};

const monthStart = () => todayIso().slice(0, 8) + "01";

export const TimeTab = ({ meta }) => {
  const [range, setRange] = useState({ from: monthStart(), to: todayIso() });
  const [data, load] = useList(`/practice/time?from_date=${range.from}&to_date=${range.to}`);
  const [tasks] = useList(`/practice/tasks?assigned_to=${meta.me}`);
  const [f, setF] = useState({ date: todayIso(), task_id: "", client_id: "", hours: "", note: "" });
  const delTime = async (r) => { if (!window.confirm("Delete this time entry?")) return; try { await api.delete(`/practice/time/${r.id}`); toast.success("Time entry deleted"); load(); } catch (e) { toast.error(errMsg(e)); } };
  const save = async () => { try { await api.post("/practice/time", { ...f, hours: Number(f.hours) }); toast.success("Time saved"); setF({ ...f, hours: "", note: "" }); load(); } catch (e) { toast.error(errMsg(e)); } };
  return (
    <div className="space-y-4">
      <Card className="grid gap-3 md:grid-cols-6 items-end" data-testid="time-form">
        <L l="Date"><DateInput value={f.date} onChange={(v) => setF({ ...f, date: v })} testid="time-date-input" /></L>
        <L l="My task" className="md:col-span-2"><Pick value={f.task_id} onChange={(v) => setF({ ...f, task_id: v, client_id: "" })} data-testid="time-task-select"><option value="">No task (choose client)</option>{(tasks || []).filter((t) => t.status !== "done").map((t) => <option key={t.id} value={t.id}>{t.client_name} · {t.title}</option>)}</Pick></L>
        {!f.task_id && <L l="Client"><Pick value={f.client_id} onChange={(v) => setF({ ...f, client_id: v })} data-testid="time-client-select"><option value="">Select client</option>{meta.clients.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</Pick></L>}
        <L l="Hours"><Input type="number" step="0.25" value={f.hours} onChange={(e) => setF({ ...f, hours: e.target.value })} data-testid="time-hours-input" /></L>
        <Button onClick={save} disabled={!f.hours || (!f.task_id && !f.client_id)} data-testid="time-save-button">Save time</Button>
        <L l="Note" className="md:col-span-6"><Input value={f.note} onChange={(e) => setF({ ...f, note: e.target.value })} data-testid="time-note-input" /></L>
      </Card>
      <div className="flex flex-wrap items-end gap-3"><L l="From"><DateInput value={range.from} onChange={(v) => setRange({ ...range, from: v })} testid="time-from-input" /></L><L l="To"><DateInput value={range.to} onChange={(v) => setRange({ ...range, to: v })} testid="time-to-input" /></L>
        <div className="text-sm text-slate-600" data-testid="time-total">Total <b className="num">{data?.total || 0}</b> hours</div></div>
      <div className="grid gap-4 lg:grid-cols-[1fr_300px]">
        <Card className="overflow-x-auto" data-testid="time-table"><table className="w-full text-sm"><thead><tr className="text-left"><Th>Date</Th><Th>Staff</Th><Th>Client / task</Th><Th r>Hours</Th><Th /></tr></thead>
          <tbody>{(data?.rows || []).map((r) => <tr key={r.id} className="border-t"><Td>{dmy(r.date)}</Td><Td>{r.staff_name}</Td><Td>{r.client_name}<div className="text-xs text-slate-500">{r.task_title || r.note}</div></Td><Td r>{r.hours}</Td><Td>{meta.is_admin && !r.billed && <Button size="sm" variant="ghost" className="text-red-600" onClick={() => delTime(r)} data-testid={`time-delete-${r.id}`}>Delete</Button>}</Td></tr>)}</tbody></table></Card>
        <Card data-testid="time-by-staff"><div className="mb-2 font-semibold">Hours by staff</div>{(data?.by_staff || []).map((x) => <div key={x.name} className="flex justify-between text-sm"><span>{x.name}</span><span className="num">{x.hours}</span></div>)}
          <div className="mb-2 mt-4 font-semibold">Hours by client</div>{(data?.by_client || []).map((x) => <div key={x.name} className="flex justify-between text-sm"><span>{x.name}</span><span className="num">{x.hours}</span></div>)}</Card>
      </div>
    </div>
  );
};
