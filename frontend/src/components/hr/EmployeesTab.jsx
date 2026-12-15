import { useState } from "react";
import { toast } from "sonner";
import { KeyRound } from "lucide-react";
import { api, errMsg } from "@/lib/api";
import { inr } from "@/lib/format";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { DateInput } from "@/components/DateInput";
import { Card, Td, Th } from "@/components/industry/common";

const BLANK = { name: "", emp_code: "", designation: "", department: "", phone: "", email: "", join_date: "", pan: "", uan: "", esic_no: "", basic: "", allowances: "", deductions: "", pf: false, esi: false, active: true };
const L = ({ l, children }) => <div className="space-y-1"><Label className="text-xs">{l}</Label>{children}</div>;
const num = (f) => ({ ...f, basic: Number(f.basic) || 0, allowances: Number(f.allowances) || 0, deductions: Number(f.deductions) || 0 });

const LoginBox = ({ e, isAdmin, reload }) => {
  const [f, setF] = useState(null);
  if (!isAdmin) return e.ess_email ? <span className="text-xs text-slate-500">{e.ess_email}</span> : null;
  if (!f) return <div className="flex items-center gap-2">{e.ess_email && <span className="text-xs text-slate-500" data-testid={`emp-login-email-${e.id}`}>{e.ess_email}</span>}{e.active && <Button size="sm" variant="ghost" onClick={() => setF({ email: e.ess_email || e.email || "", password: "" })} data-testid={`emp-login-button-${e.id}`}><KeyRound className="h-3.5 w-3.5 mr-1" />{e.ess_email ? "Reset login" : "Give login"}</Button>}</div>;
  const go = async () => { try { await api.post(`/hr/employees/${e.id}/login`, f); toast.success(`Login ready for ${f.email}`); setF(null); reload(); } catch (x) { toast.error(errMsg(x)); } };
  return (
    <div className="flex gap-1" data-testid={`emp-login-form-${e.id}`}><Input className="h-8 w-40" placeholder="email" value={f.email} onChange={(x) => setF({ ...f, email: x.target.value })} data-testid="emp-login-email-input" />
      <Input className="h-8 w-28" type="password" placeholder="password" value={f.password} onChange={(x) => setF({ ...f, password: x.target.value })} data-testid="emp-login-password-input" />
      <Button size="sm" onClick={go} data-testid="emp-login-save-button">Save</Button></div>
  );
};

export const EmployeesTab = ({ rows, reload, isAdmin }) => {
  const [f, setF] = useState(BLANK);
  const [edit, setEdit] = useState(null);
  const set = (k) => (e) => setF({ ...f, [k]: e?.target ? (e.target.type === "checkbox" ? e.target.checked : e.target.value) : e });
  const save = async () => {
    try { edit ? await api.put(`/hr/employees/${edit}`, num(f)) : await api.post("/hr/employees", num(f)); toast.success(edit ? "Employee updated" : "Employee added"); setF(BLANK); setEdit(null); reload(); }
    catch (e) { toast.error(errMsg(e)); }
  };
  const pick = (e) => { setEdit(e.id); setF(Object.fromEntries(Object.keys(BLANK).map((k) => [k, e[k] ?? BLANK[k]]))); };
  return (
    <div className="space-y-4">
      <Card className="grid gap-3 md:grid-cols-6 items-end" data-testid="emp-form">
        <L l="Name"><Input value={f.name} onChange={set("name")} data-testid="emp-name-input" /></L>
        <L l="Emp code"><Input value={f.emp_code} onChange={set("emp_code")} data-testid="emp-code-input" /></L>
        <L l="Designation"><Input value={f.designation} onChange={set("designation")} data-testid="emp-designation-input" /></L>
        <L l="Join date"><DateInput value={f.join_date} onChange={set("join_date")} testid="emp-join-input" /></L>
        <L l="PAN"><Input value={f.pan} maxLength={10} onChange={set("pan")} data-testid="emp-pan-input" /></L>
        <L l="Mobile"><Input value={f.phone} onChange={set("phone")} data-testid="emp-phone-input" /></L>
        <L l="Basic / month"><Input type="number" value={f.basic} onChange={set("basic")} data-testid="emp-basic-input" /></L>
        <L l="Allowances / month"><Input type="number" value={f.allowances} onChange={set("allowances")} data-testid="emp-allowances-input" /></L>
        <L l="Other deductions (PT, TDS)"><Input type="number" value={f.deductions} onChange={set("deductions")} data-testid="emp-deductions-input" /></L>
        <L l="UAN (12 digits)"><Input value={f.uan} onChange={set("uan")} data-testid="emp-uan-input" /></L>
        <L l="ESIC IP number"><Input value={f.esic_no} onChange={set("esic_no")} data-testid="emp-esic-input" /></L>
        <div className="flex gap-3 text-sm"><label className="flex items-center gap-1"><input type="checkbox" checked={f.pf} onChange={set("pf")} data-testid="emp-pf-checkbox" />PF</label>
          <label className="flex items-center gap-1"><input type="checkbox" checked={f.esi} onChange={set("esi")} data-testid="emp-esi-checkbox" />ESI</label>
          <label className="flex items-center gap-1"><input type="checkbox" checked={f.active} onChange={set("active")} data-testid="emp-active-checkbox" />Active</label></div>
        <div className="md:col-span-6 flex justify-end gap-2">{edit && <Button variant="outline" onClick={() => { setEdit(null); setF(BLANK); }} data-testid="emp-cancel-button">Cancel</Button>}
          <Button onClick={save} disabled={!f.name} data-testid="emp-save-button">{edit ? "Update employee" : "Add employee"}</Button></div>
      </Card>
      <Card className="overflow-x-auto" data-testid="emp-table"><table className="w-full text-sm"><thead><tr className="text-left"><Th>Employee</Th><Th r>Monthly gross</Th><Th>PF / ESI</Th><Th>Self-service login</Th><Th /></tr></thead>
        <tbody>{rows.map((e) => <tr key={e.id} className={`border-t ${e.active ? "" : "opacity-50"}`} data-testid={`emp-row-${e.id}`}><Td><div className="font-medium">{e.name}</div><div className="text-xs text-slate-500">{e.emp_code} {e.designation}</div></Td>
          <Td r>{inr((e.basic || 0) + (e.allowances || 0))}</Td><Td>{e.pf ? "PF " : ""}{e.esi ? "ESI" : ""}{!e.pf && !e.esi && "-"}</Td><Td><LoginBox e={e} isAdmin={isAdmin} reload={reload} /></Td>
          <Td><Button size="sm" variant="ghost" onClick={() => pick(e)} data-testid={`emp-edit-${e.id}`}>Edit</Button></Td></tr>)}
          {!rows.length && <tr><td colSpan={5} className="py-6 text-center text-slate-400">Add your employees</td></tr>}</tbody></table></Card>
    </div>
  );
};
