import { LogOut, Printer } from "lucide-react";
import { useApp } from "@/context/AppContext";
import { inr } from "@/lib/format";
import { Button } from "@/components/ui/button";
import { Card, Td, Th, useList } from "@/components/industry/common";
import { EasyTallyLogo } from "@/components/Hannusoft";
import { LeaveForm, LeaveTable } from "@/components/hr/AttLeave";
import { printSlip } from "@/components/hr/SalaryTab";

export default function EmployeeHome() {
  const { logout } = useApp();
  const [me, load] = useList("/hr/me");
  if (!me || Array.isArray(me)) return <div className="p-8 text-slate-400" data-testid="ess-page">Loading...</div>;
  const e = me.employee;
  return (
    <div className="mx-auto max-w-5xl space-y-6 p-4 md:p-8" data-testid="ess-page">
      <div className="flex items-center gap-3"><EasyTallyLogo className="h-10 w-10" testid="ess-logo" /><div className="mr-auto"><div className="font-heading text-2xl font-bold" data-testid="ess-name">{e.name}</div>
        <div className="text-sm text-slate-500">{me.company?.company_name} · {e.designation}{e.emp_code && ` · ${e.emp_code}`}</div></div>
        <Button variant="outline" onClick={logout} data-testid="ess-logout-button"><LogOut className="h-4 w-4 mr-1" />Sign out</Button></div>
      <div className="grid gap-3 grid-cols-2 md:grid-cols-4" data-testid="ess-balance">{["CL", "SL", "EL", "LOP"].map((k) => <Card key={k} className="p-4"><div className="text-xs text-slate-500">{k === "LOP" ? "LOP taken (incl. absent days)" : `${k} left`}</div>
        <div className="num text-xl font-semibold">{k === "LOP" ? me.balance[k].used : `${me.balance[k].left} / ${me.balance[k].quota}`}</div></Card>)}</div>
      <div className="font-semibold">My salary slips</div>
      <Card className="overflow-x-auto" data-testid="ess-slips"><table className="w-full text-sm"><thead><tr className="text-left"><Th>Month</Th><Th r>Gross</Th><Th r>Deductions</Th><Th r>Net pay</Th><Th /></tr></thead>
        <tbody>{me.slips.map((s) => <tr key={s.month} className="border-t"><Td>{s.month}</Td><Td r>{inr(s.gross)}</Td><Td r>{inr(s.total_deductions ?? s.deductions)}</Td><Td r className="font-semibold">{inr(s.net)}</Td>
          <Td><Button size="sm" variant="ghost" onClick={() => printSlip({ ...s, pf_employee: s.pf_employee || 0, esi_employee: s.esi_employee || 0, other_deductions: s.other_deductions ?? s.deductions ?? 0 }, me.company)} data-testid={`ess-slip-print-${s.month}`}><Printer className="h-4 w-4 mr-1" />Slip</Button></Td></tr>)}
          {!me.slips.length && <tr><td colSpan={5} className="py-6 text-center text-slate-400">No salary slips yet</td></tr>}</tbody></table></Card>
      <div className="font-semibold">My leave</div>
      <LeaveForm url="/hr/me/leave" onDone={load} />
      <LeaveTable rows={me.leaves} />
    </div>
  );
}
