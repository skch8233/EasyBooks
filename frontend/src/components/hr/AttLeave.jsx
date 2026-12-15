import { useState } from "react";
import { toast } from "sonner";
import { api, errMsg } from "@/lib/api";
import { dmy } from "@/lib/format";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { DateInput } from "@/components/DateInput";
import { Card, Pick, Td, Th, todayIso, useList } from "@/components/industry/common";

const MARKS = [["P", "Present"], ["A", "Absent"], ["H", "Half day"], ["WO", "Week off"], ["L", "On leave"]];
const TONE = { P: "bg-emerald-100 text-emerald-800", A: "bg-red-100 text-red-700", H: "bg-amber-100 text-amber-800", L: "bg-sky-100 text-sky-800", WO: "bg-slate-100 text-slate-500" };

export const AttendanceTab = ({ emps }) => {
  const [day, setDay] = useState(todayIso());
  const [att, load] = useList(`/hr/attendance?month=${day.slice(0, 7)}`);
  const [marks, setMarks] = useState({});
  const active = emps.filter((e) => e.active);
  const cur = (id) => marks[id] || att?.[id]?.[day] || "P";
  const save = async () => {
    try { await api.post("/hr/attendance", { date: day, rows: active.map((e) => ({ staff_id: e.id, mark: cur(e.id) })) }); toast.success(`Attendance saved for ${dmy(day)}`); setMarks({}); load(); }
    catch (e) { toast.error(errMsg(e)); }
  };
  const month = Object.values(att || {});
  return (
    <div className="space-y-4">
      <div className="flex items-end gap-3"><div className="space-y-1"><Label className="text-xs">Date</Label><DateInput value={day} onChange={(v) => { setDay(v); setMarks({}); }} testid="att-date-input" /></div>
        <Button onClick={save} disabled={!active.length} data-testid="att-save-button">Save attendance</Button><span className="text-xs text-slate-500">{month.length} employee(s) marked this month</span></div>
      <Card className="overflow-x-auto" data-testid="att-table"><table className="w-full text-sm"><thead><tr className="text-left"><Th>Employee</Th><Th>Mark</Th><Th r>This month: absent / half / leave</Th></tr></thead>
        <tbody>{active.map((e) => { const m = Object.values(att?.[e.id] || {}); return (
          <tr key={e.id} className="border-t"><Td>{e.name}</Td>
            <Td><div className="flex flex-wrap gap-1">{MARKS.map(([k, l]) => <button key={k} onClick={() => setMarks({ ...marks, [e.id]: k })} data-testid={`att-${k}-${e.id}`}
              className={`rounded px-2 py-1 text-xs font-medium ${cur(e.id) === k ? TONE[k] + " ring-1 ring-current" : "bg-white border text-slate-500"}`}>{l}</button>)}</div></Td>
            <Td r className="num">{m.filter((x) => x === "A").length} / {m.filter((x) => x === "H").length} / {m.filter((x) => x === "L").length}</Td></tr>); })}</tbody></table></Card>
    </div>
  );
};

const ST = { pending: "bg-amber-50 text-amber-700", approved: "bg-emerald-50 text-emerald-700", rejected: "bg-red-50 text-red-600" };

export const LeaveForm = ({ emps, url, onDone }) => {
  const [f, setF] = useState({ staff_id: "", leave_type: "CL", from_date: todayIso(), to_date: todayIso(), reason: "" });
  const go = async () => { try { await api.post(url, f); toast.success("Leave applied"); setF({ ...f, reason: "" }); onDone(); } catch (e) { toast.error(errMsg(e)); } };
  return (
    <Card className="grid gap-3 md:grid-cols-6 items-end" data-testid="leave-form">
      {emps && <div className="space-y-1"><Label className="text-xs">Employee</Label><Pick value={f.staff_id} onChange={(v) => setF({ ...f, staff_id: v })} data-testid="leave-staff-select"><option value="">Select</option>{emps.map((e) => <option key={e.id} value={e.id}>{e.name}</option>)}</Pick></div>}
      <div className="space-y-1"><Label className="text-xs">Type</Label><Pick value={f.leave_type} onChange={(v) => setF({ ...f, leave_type: v })} data-testid="leave-type-select"><option value="CL">Casual (CL)</option><option value="SL">Sick (SL)</option><option value="EL">Earned (EL)</option><option value="LOP">Without pay (LOP)</option></Pick></div>
      <div className="space-y-1"><Label className="text-xs">From</Label><DateInput value={f.from_date} onChange={(v) => setF({ ...f, from_date: v })} testid="leave-from-input" /></div>
      <div className="space-y-1"><Label className="text-xs">To</Label><DateInput value={f.to_date} onChange={(v) => setF({ ...f, to_date: v })} testid="leave-to-input" /></div>
      <div className="space-y-1"><Label className="text-xs">Reason</Label><Input value={f.reason} onChange={(e) => setF({ ...f, reason: e.target.value })} data-testid="leave-reason-input" /></div>
      <Button onClick={go} disabled={emps && !f.staff_id} data-testid="leave-apply-button">Apply leave</Button>
    </Card>
  );
};

export const LeaveTable = ({ rows, decide }) => (
  <Card className="overflow-x-auto" data-testid="leave-table"><table className="w-full text-sm"><thead><tr className="text-left"><Th>Employee</Th><Th>Type</Th><Th>Dates</Th><Th r>Days</Th><Th>Status</Th>{decide && <Th />}</tr></thead>
    <tbody>{rows.map((l) => <tr key={l.id} className="border-t" data-testid={`leave-row-${l.id}`}><Td>{l.staff_name}<div className="text-xs text-slate-500">{l.reason}</div></Td><Td>{l.leave_type}</Td><Td>{dmy(l.from_date)} - {dmy(l.to_date)}</Td><Td r>{l.days}</Td>
      <Td><span className={`rounded px-2 py-0.5 text-xs ${ST[l.status]}`} data-testid={`leave-status-${l.id}`}>{l.status}</span></Td>
      {decide && <Td>{l.status === "pending" && <div className="flex gap-1"><Button size="sm" onClick={() => decide(l, "approved")} data-testid={`leave-approve-${l.id}`}>Approve</Button><Button size="sm" variant="ghost" onClick={() => decide(l, "rejected")} data-testid={`leave-reject-${l.id}`}>Reject</Button></div>}</Td>}</tr>)}
      {!rows.length && <tr><td colSpan={6} className="py-6 text-center text-slate-400">No leave requests</td></tr>}</tbody></table></Card>
);

export const LeaveTab = ({ emps }) => {
  const [rows, load] = useList("/hr/leaves");
  const decide = async (l, decision) => { try { await api.post(`/hr/leaves/${l.id}/decide`, { decision }); toast.success(`Leave ${decision}`); load(); } catch (e) { toast.error(errMsg(e)); } };
  return <div className="space-y-4"><LeaveForm emps={emps.filter((e) => e.active)} url="/hr/leaves" onDone={load} /><LeaveTable rows={rows || []} decide={decide} /></div>;
};
