import { useState } from "react";
import { useApp } from "@/context/AppContext";
import { PageHead, useList } from "@/components/industry/common";
import { Tabs } from "@/components/construction/common";
import { EmployeesTab } from "@/components/hr/EmployeesTab";
import { AttendanceTab, LeaveTab } from "@/components/hr/AttLeave";
import { SalaryTab } from "@/components/hr/SalaryTab";

export default function Hr() {
  const { isAdmin, settings, canWrite } = useApp();
  const [emps, load] = useList("/hr/employees");
  const [tab, setTab] = useState("employees");
  if (!canWrite) return <div className="text-slate-500" data-testid="hr-page">HR is for the Admin and Accountant.</div>;
  return (
    <div className="space-y-6" data-testid="hr-page">
      <PageHead title="HR & Payroll" sub="Employees, attendance, leave, salary with PF and ESI, challan and ECR files, salary slips and employee logins." />
      <Tabs tabs={[["employees", "Employees"], ["attendance", "Attendance"], ["leave", "Leave"], ["salary", "Salary & PF/ESI"]]} tab={tab} setTab={setTab} />
      {tab === "employees" && <EmployeesTab rows={emps || []} reload={load} isAdmin={isAdmin} />}
      {tab === "attendance" && <AttendanceTab emps={emps || []} />}
      {tab === "leave" && <LeaveTab emps={emps || []} />}
      {tab === "salary" && <SalaryTab settings={settings} />}
    </div>
  );
}
