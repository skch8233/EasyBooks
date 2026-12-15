import { useState } from "react";
import { toast } from "sonner";
import { Printer } from "lucide-react";
import { api, errMsg } from "@/lib/api";
import { inr } from "@/lib/format";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Input } from "@/components/ui/input";
import { DateInput } from "@/components/DateInput";
import { Card, Pick, Td, Th, todayIso, useList, useMoneyLedgers } from "@/components/industry/common";
import { XlsxButton } from "@/components/catools/common";

const lastMonth = () => { const d = new Date(); d.setDate(1); d.setMonth(d.getMonth() - 1); return d.toISOString().slice(0, 7); };

export const printSlip = (s, company) => {
  const w = window.open("", "_blank");
  if (!w) return toast.error("Allow pop-ups to print the salary slip");
  const row = (a, b) => `<tr><td>${a}</td><td style="text-align:right">${b}</td></tr>`;
  w.document.write(`<html><head><title>Salary slip ${s.month} ${s.name}</title><style>body{font-family:Arial;padding:24px;font-size:13px}table{width:100%;border-collapse:collapse}td{border:1px solid #ccc;padding:6px}h2{margin:0}</style></head><body>
    <h2>${company?.company_name || ""}</h2><div>${company?.address || ""}</div><h3>Salary slip for ${s.month}</h3>
    <p>${s.name} ${s.emp_code ? "(" + s.emp_code + ")" : ""} ${s.designation || ""}<br/>PAN ${s.pan || "-"} · UAN ${s.uan || "-"} · ESIC ${s.esic_no || "-"}<br/>Days ${s.days_in_month} · LOP ${s.lop_days} · Paid days ${s.paid_days}</p>
    <table>${row("Basic", inr(s.basic))}${row("Allowances", inr(s.allowances))}${row("<b>Gross earnings</b>", "<b>" + inr(s.gross) + "</b>")}${row("PF (employee 12%)", inr(s.pf_employee))}${row("ESI (employee 0.75%)", inr(s.esi_employee))}${row("Other deductions", inr(s.other_deductions))}${row("<b>Net pay</b>", "<b>" + inr(s.net) + "</b>")}</table>
    <p style="color:#666">Employer PF ${inr((s.eps_employer || 0) + (s.epf_employer || 0))} · Employer ESI ${inr(s.esi_employer)} (not deducted from pay). Computer-generated slip.</p></body></html>`);
  w.document.close();
  w.print();
};

const SlipTable = ({ slips, company, testid }) => (
  <Card className="overflow-x-auto" data-testid={testid}><table className="w-full text-sm"><thead><tr className="text-left"><Th>Employee</Th><Th r>Paid days</Th><Th r>Gross</Th><Th r>PF</Th><Th r>ESI</Th><Th r>Other</Th><Th r>Net</Th><Th /></tr></thead>
    <tbody>{slips.map((s) => <tr key={s.staff_id} className="border-t"><Td>{s.name}</Td><Td r>{s.paid_days} / {s.days_in_month}</Td><Td r>{inr(s.gross)}</Td><Td r>{inr(s.pf_employee)}</Td><Td r>{inr(s.esi_employee)}</Td><Td r>{inr(s.other_deductions)}</Td><Td r className="font-semibold">{inr(s.net)}</Td>
      <Td>{company && <Button size="sm" variant="ghost" onClick={() => printSlip(s, company)} data-testid={`slip-print-${s.staff_id}`}><Printer className="h-4 w-4" /></Button>}</Td></tr>)}</tbody></table></Card>
);

const Challan = ({ rid }) => {
  const [c] = useList(`/hr/payroll/challan?rid=${rid}`);
  if (!c || Array.isArray(c)) return null;
  return <div className="text-xs text-slate-600" data-testid={`challan-${rid}`}>PF challan: A/c 1 {inr(c.pf.ac1_epf)} · A/c 10 {inr(c.pf.ac10_eps)} · A/c 2 {inr(c.pf.ac2_admin)} · A/c 21 {inr(c.pf.ac21_edli)} · ESI {inr(c.esi.employee + c.esi.employer)} · due by the {c.due.pf}</div>;
};

export const SalaryTab = ({ settings }) => {
  const money = useMoneyLedgers();
  const [month, setMonth] = useState(lastMonth());
  const [pv] = useList(`/hr/payroll/preview?month=${month}`);
  const [runs, loadRuns] = useList("/hr/payroll/runs");
  const [f, setF] = useState({ date: todayIso(), ledger_id: "" });
  const [busy, setBusy] = useState(false);
  const [open, setOpen] = useState(null);
  const posted = (runs || []).some((r) => r.month === month);
  const run = async () => {
    setBusy(true);
    try { const { data } = await api.post("/hr/payroll/run", { month, date: f.date, ledger_id: f.ledger_id || money[0]?.id }); toast.success(`Salary posted · ${data.voucher_no}`); loadRuns(); }
    catch (e) { toast.error(errMsg(e)); } finally { setBusy(false); }
  };
  const t = pv?.totals || {};
  return (
    <div className="space-y-4">
      <Card className="flex flex-wrap items-end gap-3" data-testid="payroll-form">
        <div className="space-y-1"><Label className="text-xs">Month</Label><Input type="month" value={month} onChange={(e) => setMonth(e.target.value)} data-testid="payroll-month-input" /></div>
        <div className="space-y-1"><Label className="text-xs">Pay date</Label><DateInput value={f.date} onChange={(v) => setF({ ...f, date: v })} testid="payroll-date-input" /></div>
        <div className="space-y-1 w-48"><Label className="text-xs">Paid from</Label><Pick value={f.ledger_id || money[0]?.id || ""} onChange={(v) => setF({ ...f, ledger_id: v })} data-testid="payroll-money-select">{money.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}</Pick></div>
        <Button onClick={run} disabled={busy || posted || !pv?.slips?.length} data-testid="payroll-run-button">{posted ? "Already posted" : "Post salary"}</Button>
        <div className="ml-auto text-sm text-slate-600" data-testid="payroll-preview-totals">Gross <b>{inr(t.gross)}</b> · PF {inr(t.pf_employee)} · ESI {inr(t.esi_employee)} · Net <b>{inr(t.net)}</b></div>
      </Card>
      {!posted && <SlipTable slips={pv?.slips || []} testid="payroll-preview-table" />}
      <div className="font-semibold">Posted salary</div>
      {(runs || []).map((r) => <Card key={r.id} className="space-y-2" data-testid={`run-${r.month}`}>
        <div className="flex flex-wrap items-center gap-2"><b className="mr-auto">{r.month} · {r.voucher_no} · Net {inr(r.net)}</b>
          {r.kind === "hr" && <><XlsxButton url={`/hr/payroll/runs/${r.id}/esi`} name={`ESI_${r.month}.xlsx`} testid={`run-esi-${r.month}`} />
            <Button size="sm" variant="outline" onClick={async () => { try { const x = await api.get(`/hr/payroll/runs/${r.id}/ecr`, { responseType: "blob" }); const a = document.createElement("a"); a.href = URL.createObjectURL(x.data); a.download = `ECR_${r.month}.txt`; a.click(); } catch (e) { toast.error("No PF employees in this salary run"); } }} data-testid={`run-ecr-${r.month}`}>PF ECR file</Button></>}
          <Button size="sm" variant="ghost" onClick={() => setOpen(open === r.id ? null : r.id)} data-testid={`run-toggle-${r.month}`}>{open === r.id ? "Hide slips" : "Salary slips"}</Button></div>
        {r.kind === "hr" && <Challan rid={r.id} />}
        {open === r.id && <SlipTable slips={r.slips.map((s) => ({ ...s, month: r.month, pf_employee: s.pf_employee || 0, esi_employee: s.esi_employee || 0, other_deductions: s.other_deductions ?? s.deductions ?? 0, paid_days: s.paid_days ?? "-", days_in_month: s.days_in_month ?? "-" }))} company={settings} testid={`run-slips-${r.month}`} />}
      </Card>)}
    </div>
  );
};
