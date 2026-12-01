import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { api, errMsg } from "@/lib/api";
import { amt, dmy, inr } from "@/lib/format";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { DateInput } from "@/components/DateInput";
import { Card, Td, Th, Pick, todayIso, useList, useMoneyLedgers } from "@/components/industry/common";

const TRADES = ["Mason", "Helper", "Carpenter", "Bar bender", "Electrician", "Plumber", "Painter", "Welder", "Operator", "Supervisor", "Other"];
const BLANK = { name: "", trade: "Mason", daily_wage: "", ot_rate: "", phone: "", gang: "" };

export const WorkersTab = ({ canWrite }) => {
  const [rows, load] = useList("/con/workers");
  const [f, setF] = useState(BLANK);
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  const save = async () => {
    try { await api.post("/con/workers", { ...f, daily_wage: Number(f.daily_wage), ot_rate: Number(f.ot_rate || 0) }); toast.success("Worker added"); setF(BLANK); load(); } catch (e) { toast.error(errMsg(e)); }
  };
  const toggle = async (w) => { try { await api.put(`/con/workers/${w.id}`, { ...w, active: !w.active }); load(); } catch (e) { toast.error(errMsg(e)); } };
  return (
    <div className="space-y-4" data-testid="con-workers-tab">
      {canWrite && <Card className="grid gap-3 md:grid-cols-7 items-end" data-testid="worker-form">
        <div className="space-y-1 md:col-span-2"><Label className="text-xs">Name *</Label><Input className="h-10" value={f.name} onChange={set("name")} data-testid="worker-name-input" /></div>
        <div className="space-y-1"><Label className="text-xs">Trade</Label><Pick value={f.trade} onChange={(v) => setF({ ...f, trade: v })} data-testid="worker-trade-select">{TRADES.map((t) => <option key={t}>{t}</option>)}</Pick></div>
        <div className="space-y-1"><Label className="text-xs">Daily wage (₹) *</Label><Input className="h-10" type="number" value={f.daily_wage} onChange={set("daily_wage")} data-testid="worker-wage-input" /></div>
        <div className="space-y-1"><Label className="text-xs">OT per hour (₹)</Label><Input className="h-10" type="number" value={f.ot_rate} onChange={set("ot_rate")} data-testid="worker-ot-input" /></div>
        <div className="space-y-1"><Label className="text-xs">Gang / labour contractor</Label><Input className="h-10" value={f.gang} onChange={set("gang")} data-testid="worker-gang-input" /></div>
        <Button onClick={save} disabled={!f.name.trim() || !(Number(f.daily_wage) > 0)} data-testid="worker-save-button">Add worker</Button>
      </Card>}
      <Card className="overflow-x-auto"><table className="w-full text-sm" data-testid="workers-table"><thead><tr className="text-left"><Th>Name</Th><Th>Trade</Th><Th>Gang</Th><Th r>Daily wage</Th><Th r>OT / hour</Th><Th>Status</Th></tr></thead>
        <tbody>{(rows || []).length === 0 && <tr><td colSpan={6} className="py-8 text-center text-slate-500">No workers yet.</td></tr>}
          {(rows || []).map((w) => <tr key={w.id} className="border-t" data-testid={`worker-row-${w.id}`}><Td>{w.name}</Td><Td>{w.trade}</Td><Td>{w.gang}</Td><Td r>{amt(w.daily_wage)}</Td><Td r>{amt(w.ot_rate)}</Td>
            <Td>{canWrite ? <button onClick={() => toggle(w)} className={`rounded-full px-2 py-0.5 text-xs ${w.active ? "bg-emerald-50 text-emerald-700" : "bg-slate-100 text-slate-500"}`} data-testid={`worker-toggle-${w.id}`}>{w.active ? "Active" : "Left"}</button> : w.active ? "Active" : "Left"}</Td></tr>)}</tbody></table></Card>
    </div>
  );
};

export const AttendanceTab = ({ pid, canWrite }) => {
  const [date, setDate] = useState(todayIso());
  const [rows, setRows] = useState([]);
  const load = useCallback(() => api.get("/con/attendance", { params: { project_id: pid, date } }).then((r) => setRows(r.data)).catch(() => setRows([])), [pid, date]);
  useEffect(() => { load(); }, [load]);
  const mark = (id, k, v) => setRows((rs) => rs.map((r) => (r.worker_id === id ? { ...r, [k]: v } : r)));
  const all = (s) => setRows((rs) => rs.map((r) => (r.paid ? r : { ...r, status: s })));
  const save = async () => {
    try { const { data } = await api.post("/con/attendance", { project_id: pid, date, rows: rows.filter((r) => r.status && !r.paid).map((r) => ({ worker_id: r.worker_id, status: r.status, ot_hours: Number(r.ot_hours || 0) })) });
      toast.success(`Attendance saved for ${data.saved} workers`); load(); } catch (e) { toast.error(errMsg(e)); }
  };
  const count = (s) => rows.filter((r) => r.status === s).length;
  return (
    <div className="space-y-4" data-testid="con-attendance-tab">
      <Card className="flex flex-wrap items-end gap-3">
        <div className="space-y-1"><Label className="text-xs">Date</Label><DateInput value={date} onChange={setDate} testid="att-date-input" /></div>
        {canWrite && <><Button variant="outline" onClick={() => all("P")} data-testid="att-all-present">All present</Button><Button variant="outline" onClick={() => all("A")} data-testid="att-all-absent">All absent</Button></>}
        <div className="text-sm text-slate-600" data-testid="att-summary">Present {count("P")} · Half day {count("H")} · Absent {count("A")}</div>
        {canWrite && <Button className="ml-auto" onClick={save} disabled={!rows.some((r) => r.status && !r.paid)} data-testid="att-save-button">Save attendance</Button>}
      </Card>
      <Card className="overflow-x-auto"><table className="w-full text-sm" data-testid="att-table"><thead><tr className="text-left"><Th>Worker</Th><Th>Trade</Th><Th>Attendance</Th><Th>OT hours</Th></tr></thead>
        <tbody>{rows.length === 0 && <tr><td colSpan={4} className="py-8 text-center text-slate-500">Add workers in the Workers tab first.</td></tr>}
          {rows.map((r) => <tr key={r.worker_id} className="border-t" data-testid={`att-row-${r.worker_id}`}><Td>{r.name}</Td><Td>{r.trade}</Td>
            <Td><div className="flex gap-1">{[["P", "Present"], ["H", "Half day"], ["A", "Absent"]].map(([s, l]) =>
              <button key={s} disabled={!canWrite || r.paid} onClick={() => mark(r.worker_id, "status", s)} data-testid={`att-${s}-${r.worker_id}`}
                className={`rounded-md border px-2.5 py-1 text-xs transition-colors ${r.status === s ? (s === "A" ? "bg-red-600 text-white border-red-600" : "bg-emerald-600 text-white border-emerald-600") : "bg-white hover:bg-slate-50"}`}>{l}</button>)}
              {r.paid && <span className="text-xs text-slate-500 self-center ml-1">wages paid</span>}</div></Td>
            <Td><Input className="h-9 w-20" type="number" min="0" value={r.ot_hours} disabled={!canWrite || r.paid || r.status === "A"} onChange={(e) => mark(r.worker_id, "ot_hours", e.target.value)} data-testid={`att-ot-${r.worker_id}`} /></Td></tr>)}</tbody></table></Card>
    </div>
  );
};

const monthStart = () => `${todayIso().slice(0, 8)}01`;

export const WagesTab = ({ pid, canWrite }) => {
  const money = useMoneyLedgers();
  const [p, setP] = useState({ from_date: monthStart(), to_date: todayIso(), pay_date: todayIso(), ledger_id: "" });
  const [d, setD] = useState(null);
  const load = useCallback(() => api.get("/con/wages", { params: { project_id: pid, from_date: p.from_date, to_date: p.to_date } }).then((r) => setD(r.data)).catch(() => setD(null)), [pid, p.from_date, p.to_date]);
  useEffect(() => { load(); }, [load]);
  const pay = async () => {
    try { const { data } = await api.post("/con/wages/pay", { ...p, project_id: pid, ledger_id: p.ledger_id || money[0]?.id }); toast.success(`Wages ${inr(data.total)} paid (${data.voucher_no})`); load(); } catch (e) { toast.error(errMsg(e)); }
  };
  return (
    <div className="space-y-4" data-testid="con-wages-tab">
      <Card className="flex flex-wrap items-end gap-3">
        <div className="space-y-1"><Label className="text-xs">From</Label><DateInput value={p.from_date} onChange={(v) => setP({ ...p, from_date: v })} testid="wages-from-input" /></div>
        <div className="space-y-1"><Label className="text-xs">To</Label><DateInput value={p.to_date} onChange={(v) => setP({ ...p, to_date: v })} testid="wages-to-input" /></div>
        {canWrite && <><div className="space-y-1"><Label className="text-xs">Pay date</Label><DateInput value={p.pay_date} onChange={(v) => setP({ ...p, pay_date: v })} testid="wages-paydate-input" /></div>
          <div className="space-y-1 min-w-[180px]"><Label className="text-xs">Paid from</Label><Pick value={p.ledger_id || money[0]?.id || ""} onChange={(v) => setP({ ...p, ledger_id: v })} data-testid="wages-ledger-select">{money.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}</Pick></div>
          <Button onClick={pay} disabled={!d || d.total <= 0} data-testid="wages-pay-button">Pay {inr(d?.total || 0)}</Button></>}
      </Card>
      <Card className="overflow-x-auto"><div className="font-semibold mb-2">Unpaid wages for this site</div><table className="w-full text-sm" data-testid="wages-table"><thead><tr className="text-left"><Th>Worker</Th><Th>Trade</Th><Th r>Present</Th><Th r>Half days</Th><Th r>Days</Th><Th r>Wages</Th><Th r>OT hours</Th><Th r>OT amount</Th><Th r>Total</Th></tr></thead>
        <tbody>{(d?.rows || []).length === 0 && <tr><td colSpan={9} className="py-8 text-center text-slate-500">No unpaid attendance in this period.</td></tr>}
          {(d?.rows || []).map((r) => <tr key={r.worker_id} className="border-t" data-testid={`wages-row-${r.worker_id}`}><Td>{r.name}</Td><Td>{r.trade}</Td><Td r>{r.present}</Td><Td r>{r.half}</Td><Td r>{r.days}</Td><Td r>{amt(r.wages)}</Td><Td r>{r.ot_hours}</Td><Td r>{amt(r.ot_amount)}</Td><Td r><b>{amt(r.total)}</b></Td></tr>)}</tbody>
        {d?.rows?.length > 0 && <tfoot><tr className="border-t font-semibold"><Td>Total</Td><Td /><Td /><Td /><Td /><Td /><Td /><Td /><Td r><span data-testid="wages-total">{amt(d.total)}</span></Td></tr></tfoot>}</table></Card>
      <Card className="overflow-x-auto"><div className="font-semibold mb-2">Wage payments</div><table className="w-full text-sm" data-testid="wage-runs-table"><thead><tr className="text-left"><Th>Paid on</Th><Th>Period</Th><Th r>Workers</Th><Th r>Amount</Th><Th>Voucher</Th></tr></thead>
        <tbody>{(d?.runs || []).map((r) => <tr key={r.id} className="border-t"><Td>{dmy(r.pay_date)}</Td><Td>{dmy(r.from_date)} – {dmy(r.to_date)}</Td><Td r>{r.rows.length}</Td><Td r>{amt(r.total)}</Td><Td className="font-mono text-xs">{r.voucher_no}</Td></tr>)}</tbody></table></Card>
    </div>
  );
};
