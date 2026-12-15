import { useState } from "react";
import { inr } from "@/lib/format";
import { Card, PageHead, useList } from "@/components/industry/common";
import { Tabs } from "@/components/construction/common";
import { TasksTab, TimeTab } from "@/components/practice/TasksTime";
import { BillingTab, DscTab } from "@/components/practice/BillingDsc";

const Stat = ({ id, l, v, tone = "" }) => <Card className={`p-4 ${tone}`} data-testid={`practice-stat-${id}`}><div className="text-xs uppercase text-slate-500">{l}</div><div className="num text-xl font-semibold mt-1">{v}</div></Card>;

export default function Practice() {
  const [meta] = useList("/practice/meta");
  const [s, loadS] = useList("/practice/summary");
  const [tab, setTab] = useState("tasks");
  if (!meta || Array.isArray(meta)) return <div className="text-slate-400" data-testid="practice-page">Loading...</div>;
  return (
    <div className="space-y-6" data-testid="practice-page">
      <PageHead title="Practice management" sub="Allot work for your CA clients, record staff time, bill fees, send reminders and watch DSC expiry." />
      {s && !Array.isArray(s) && <div className="grid gap-3 grid-cols-2 lg:grid-cols-6">
        <Stat id="open" l="Open tasks" v={s.open_tasks} /><Stat id="overdue" l="Overdue" v={s.overdue} tone={s.overdue ? "border-red-300" : ""} /><Stat id="week" l="Due in 7 days" v={s.due_this_week} />
        <Stat id="mine" l="My open tasks" v={s.my_open} /><Stat id="dsc" l="DSC expiring / expired" v={`${s.dsc_expiring} / ${s.dsc_expired}`} tone={s.dsc_expired ? "border-red-300" : s.dsc_expiring ? "border-amber-300" : ""} /><Stat id="fees" l="Fees due" v={inr(s.fees_due)} />
      </div>}
      {!meta.clients.length && <Card className="text-sm text-slate-600" data-testid="practice-no-clients">Add your client businesses in CA clients first. They appear here automatically.</Card>}
      <Tabs tabs={[["tasks", "Tasks"], ["time", "Timesheets"], ["billing", "Client billing & fees"], ["dsc", "DSC register"]]} tab={tab} setTab={setTab} />
      {tab === "tasks" && <TasksTab meta={meta} reloadSummary={loadS} />}
      {tab === "time" && <TimeTab meta={meta} />}
      {tab === "billing" && <BillingTab meta={meta} reloadSummary={loadS} />}
      {tab === "dsc" && <DscTab meta={meta} reloadSummary={loadS} />}
    </div>
  );
}
