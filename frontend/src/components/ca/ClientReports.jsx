import { useEffect, useState } from "react";
import { toast } from "sonner";
import { api, errMsg } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { ReportViewer } from "@/components/ca/ReportViewer";
import { ReportSchedules } from "@/components/ca/ReportSchedules";

const ST = { sent: "bg-emerald-50 text-emerald-700", failed: "bg-red-50 text-red-700", one_tap: "bg-sky-50 text-sky-700", not_connected: "bg-amber-50 text-amber-700" };
const LABEL = { sent: "Sent", failed: "Failed", one_tap: "One-tap share", not_connected: "Not connected" };

const History = ({ bid, tick }) => {
  const [rows, setRows] = useState(null);
  useEffect(() => { api.get(`/ca/clients/${bid}/reports-history`).then((r) => setRows(r.data)).catch((e) => toast.error(errMsg(e))); }, [bid, tick]);
  return (
    <div className="rounded-2xl border bg-white overflow-x-auto" data-testid="report-history">
      <table className="w-full text-sm min-w-[900px]"><thead className="bg-slate-50 text-left"><tr>{["When", "Report", "Period", "Channel", "To", "Status", "By", ""].map((h) => <th key={h} className="p-3">{h}</th>)}</tr></thead>
        <tbody>
          {rows && !rows.length && <tr><td colSpan={8} className="p-6 text-center text-slate-500" data-testid="history-empty">No reports sent yet.</td></tr>}
          {(rows || []).map((h) => <tr key={h.id} className="border-t align-top" data-testid={`history-row-${h.id}`}>
            <td className="p-3 text-xs whitespace-nowrap">{new Date(h.at).toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short", timeZone: "Asia/Kolkata" })} IST</td>
            <td className="p-3">{h.title}{h.schedule_id && <div className="text-xs text-slate-500">Scheduled</div>}</td>
            <td className="p-3 text-xs">{h.period}</td><td className="p-3">{h.channel === "whatsapp" ? "WhatsApp" : "Email"} · {h.fmt?.toUpperCase()}</td><td className="p-3 text-xs">{h.to}</td>
            <td className="p-3"><span className={`rounded-full px-2 py-0.5 text-xs font-semibold ${ST[h.status]}`} data-testid={`history-status-${h.id}`}>{LABEL[h.status]}</span>
              {h.note && <div className="mt-1 text-xs text-slate-500 max-w-[260px]">{h.note}</div>}</td>
            <td className="p-3 text-xs">{h.by}</td>
            <td className="p-3 space-y-1">{(h.links || (h.link ? [{ url: h.link, name: "Open file" }] : [])).map((l, i) => <a key={l.url} href={l.url} target="_blank" rel="noreferrer" className="block text-xs text-sky-700 underline" data-testid={`history-link-${h.id}${i ? `-${i}` : ""}`}>{h.links?.length > 1 ? l.name : "Open file"}</a>)}</td>
          </tr>)}
        </tbody></table>
    </div>
  );
};

export const ClientReports = ({ bid, ro }) => {
  const [meta, setMeta] = useState(null);
  const [tab, setTab] = useState("view");
  const [tick, setTick] = useState(0);
  useEffect(() => { api.get(`/ca/clients/${bid}/reports-meta`).then((r) => setMeta(r.data)).catch((e) => toast.error(errMsg(e))); }, [bid]);
  if (!meta) return <div className="text-slate-500">Loading reports...</div>;
  const bump = () => setTick((t) => t + 1);
  return (
    <div className="space-y-4" data-testid="client-reports">
      <div className="flex flex-wrap items-center gap-2 text-xs" data-testid="sender-status">
        <span className="text-slate-500">Sending from {meta.sender.name || "your firm"}:</span>
        {["email", "whatsapp"].map((k) => <span key={k} className={`rounded-full px-2 py-0.5 font-semibold ${meta.sender[k] ? "bg-emerald-50 text-emerald-700" : "bg-amber-50 text-amber-700"}`} data-testid={`sender-${k}`}>
          {k === "email" ? "Email" : "WhatsApp"} {meta.sender[k] ? "connected" : "not connected (one-tap share)"}</span>)}
        {(!meta.sender.email || !meta.sender.whatsapp) && <Button size="sm" variant="link" className="h-auto p-0 text-xs" onClick={() => { window.location.href = "/settings?tab=messaging"; }} data-testid="sender-connect">Connect in Settings</Button>}
      </div>
      <Tabs value={tab} onValueChange={setTab}>
        <TabsList><TabsTrigger value="view" data-testid="reports-tab-view">Reports</TabsTrigger><TabsTrigger value="schedules" data-testid="reports-tab-schedules">Schedules</TabsTrigger>
          <TabsTrigger value="history" data-testid="reports-tab-history">Send history</TabsTrigger></TabsList>
        <TabsContent value="view" className="mt-4"><ReportViewer bid={bid} meta={meta} ro={ro} onSent={bump} /></TabsContent>
        <TabsContent value="schedules" className="mt-4"><ReportSchedules bid={bid} meta={meta} ro={ro} onRun={bump} /></TabsContent>
        <TabsContent value="history" className="mt-4"><History bid={bid} tick={tick} /></TabsContent>
      </Tabs>
    </div>
  );
};
