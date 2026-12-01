import { useState } from "react";
import { useApp } from "@/context/AppContext";
import { PageHead } from "@/components/industry/common";
import { useConProject, ProjectBar, Tabs } from "@/components/construction/common";
import { BoqTab } from "@/components/construction/BoqTab";
import { MeasureTab } from "@/components/construction/MeasureTab";
import { RaBillsTab } from "@/components/construction/RaBillsTab";
import { SubBillsTab, TdsTab } from "@/components/construction/SubBillsTab";

const TABS = [["boq", "BOQ"], ["measure", "Measurement Book"], ["ra", "RA Bills"], ["sub", "Sub-contractor Bills"], ["tds", "TDS & Cess"]];

export default function ConBilling() {
  const { canWrite, user } = useApp();
  const site = canWrite || ["project_manager", "data_entry"].includes(user?.role);
  const { projects, pid, setPid } = useConProject();
  const [tab, setTab] = useState("boq");
  return (
    <div className="space-y-6" data-testid="con-billing-page">
      <PageHead title="BOQ & RA Bills" sub="Bill of quantities, site measurements and running account bills with TDS, labour cess and retention." />
      <ProjectBar projects={projects} pid={pid} setPid={setPid} />
      {(pid || tab === "tds") && <><Tabs tabs={TABS} tab={tab} setTab={setTab} />
        {tab === "boq" && <BoqTab key={pid} pid={pid} canWrite={canWrite} />}
        {tab === "measure" && <MeasureTab key={pid} pid={pid} canWrite={site} />}
        {tab === "ra" && <RaBillsTab key={pid} pid={pid} canWrite={canWrite} />}
        {tab === "sub" && <SubBillsTab key={pid} pid={pid} canWrite={canWrite} />}
        {tab === "tds" && <TdsTab />}</>}
    </div>
  );
}
