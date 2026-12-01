import { useState } from "react";
import { useApp } from "@/context/AppContext";
import { PageHead } from "@/components/industry/common";
import { useConProject, ProjectBar, Tabs } from "@/components/construction/common";
import { WorkersTab, AttendanceTab, WagesTab } from "@/components/construction/LabourTabs";

const TABS = [["attendance", "Daily Attendance"], ["wages", "Wages"], ["workers", "Workers"]];

export default function ConLabour() {
  const { canWrite, user } = useApp();
  const site = canWrite || ["project_manager", "data_entry"].includes(user?.role);
  const { projects, pid, setPid } = useConProject();
  const [tab, setTab] = useState("attendance");
  return (
    <div className="space-y-6" data-testid="con-labour-page">
      <PageHead title="Site Labour" sub="Daily attendance by site, overtime and wage payments posted to Site Labour Wages." />
      {tab !== "workers" && <ProjectBar projects={projects} pid={pid} setPid={setPid} />}
      <Tabs tabs={TABS} tab={tab} setTab={setTab} />
      {tab === "workers" && <WorkersTab canWrite={canWrite} />}
      {tab === "attendance" && pid && <AttendanceTab key={pid} pid={pid} canWrite={site} />}
      {tab === "wages" && pid && <WagesTab key={pid} pid={pid} canWrite={canWrite} />}
    </div>
  );
}
