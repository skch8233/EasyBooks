import { useEffect, useState } from "react";
import { toast } from "sonner";
import { Download, Eye, Send } from "lucide-react";
import { api, errMsg } from "@/lib/api";
import { amt } from "@/lib/format";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { SearchSelect } from "@/components/SearchSelect";
import { SendReportDialog } from "@/components/ca/SendReportDialog";

const today = () => new Date().toISOString().slice(0, 10);
const sel = "h-10 w-full rounded-md border bg-white px-3 text-sm";

const Section = ({ s, i }) => (
  <div className="rounded-xl border bg-white overflow-x-auto" data-testid={`report-section-${i}`}>
    {s.title && <div className="border-b bg-slate-50 px-4 py-2 font-semibold text-sm">{s.title}</div>}
    <table className="w-full text-sm"><thead><tr className="text-left text-slate-500">{s.columns.map((c) => <th key={c.key} className={`px-4 py-2 font-medium ${c.num ? "text-right" : ""}`}>{c.label}</th>)}</tr></thead>
      <tbody>
        {!s.rows.length && <tr><td colSpan={s.columns.length} className="px-4 py-4 text-center text-slate-500">No entries</td></tr>}
        {s.rows.map((r, j) => <tr key={j} className="border-t">{s.columns.map((c) => <td key={c.key} className={`px-4 py-1.5 ${c.num ? "text-right num" : ""}`}>{c.num ? (r[c.key] === "" || r[c.key] == null ? "" : amt(r[c.key])) : r[c.key]}</td>)}</tr>)}
        {s.footer && <tr className="border-t bg-slate-50 font-semibold">{s.columns.map((c) => <td key={c.key} className={`px-4 py-2 ${c.num ? "text-right num" : ""}`}>{c.num ? (s.footer[c.key] == null ? "" : amt(s.footer[c.key])) : s.footer[c.key]}</td>)}</tr>}
      </tbody></table>
  </div>
);

export const ReportViewer = ({ bid, meta, ro, onSent }) => {
  const [kind, setKind] = useState("pl");
  const [period, setPeriod] = useState("month");
  const [on, setOn] = useState(today());
  const [fr, setFr] = useState(today().slice(0, 8) + "01");
  const [to, setTo] = useState(today());
  const [led, setLed] = useState("");
  const [rep, setRep] = useState(null);
  const [busy, setBusy] = useState(false);
  const [send, setSend] = useState(false);
  const q = { kind, period, on: period === "month" ? on.slice(0, 7) : on, from_date: fr, to_date: to, ledger_id: led };
  const params = { period: q.period, on: q.on, from_date: fr, to_date: to, ledger_id: led };
  const view = async () => {
    setBusy(true);
    try { setRep((await api.get(`/ca/clients/${bid}/reports/${kind}`, { params })).data); } catch (e) { toast.error(errMsg(e)); setRep(null); } finally { setBusy(false); }
  };
  useEffect(() => { setRep(null); }, [kind, period, on, fr, to, led]);
  const download = async (fmt) => {
    try {
      const r = await api.get(`/ca/clients/${bid}/reports/${kind}/file`, { params: { ...params, fmt }, responseType: "blob" });
      const name = (r.headers["content-disposition"] || "").match(/filename="(.+)"/)?.[1] || `report.${fmt}`;
      const a = document.createElement("a"); a.href = URL.createObjectURL(r.data); a.download = name; a.click(); URL.revokeObjectURL(a.href);
    } catch (e) { toast.error(errMsg(e)); }
  };
  const ready = kind !== "ledger" || led;
  return (
    <div className="space-y-5" data-testid="report-viewer">
      <div className="rounded-2xl border bg-white p-5 grid gap-4 md:grid-cols-4">
        <div className="space-y-1.5"><Label>Report</Label><select className={sel} value={kind} onChange={(e) => setKind(e.target.value)} data-testid="report-kind">{Object.entries(meta.kinds).map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></div>
        <div className="space-y-1.5"><Label>Period</Label><select className={sel} value={period} onChange={(e) => setPeriod(e.target.value)} data-testid="report-period"><option value="day">Day-wise</option><option value="week">Week-wise</option><option value="month">Month-wise</option><option value="custom">Custom range</option></select></div>
        {period === "custom" ? <>
          <div className="space-y-1.5"><Label>From</Label><Input type="date" value={fr} onChange={(e) => setFr(e.target.value)} data-testid="report-from" /></div>
          <div className="space-y-1.5"><Label>To</Label><Input type="date" value={to} onChange={(e) => setTo(e.target.value)} data-testid="report-to" /></div>
        </> : <div className="space-y-1.5"><Label>{period === "day" ? "Date" : period === "week" ? "Any date in the week (Mon-Sun)" : "Month"}</Label>
          {period === "month" ? <Input type="month" value={on.slice(0, 7)} onChange={(e) => setOn(`${e.target.value}-01`)} data-testid="report-month" />
            : <Input type="date" value={on} onChange={(e) => setOn(e.target.value)} data-testid="report-date" />}</div>}
        {kind === "ledger" && <div className="space-y-1.5 md:col-span-2"><Label>Ledger</Label><SearchSelect testid="report-ledger" value={led} onChange={setLed} placeholder="Choose a ledger"
          options={meta.ledgers.map((l) => ({ value: l.id, label: l.name, sub: l.group }))} /></div>}
        <div className="md:col-span-4 flex flex-wrap gap-2">
          <Button onClick={view} disabled={!ready || busy} data-testid="report-view"><Eye className="h-4 w-4 mr-1" />{busy ? "Loading..." : "View report"}</Button>
          <Button variant="outline" disabled={!ready} onClick={() => download("pdf")} data-testid="report-download-pdf"><Download className="h-4 w-4 mr-1" />PDF</Button>
          <Button variant="outline" disabled={!ready} onClick={() => download("xlsx")} data-testid="report-download-xlsx"><Download className="h-4 w-4 mr-1" />Excel</Button>
          {!ro && <Button variant="outline" disabled={!ready} onClick={() => setSend(true)} data-testid="report-send"><Send className="h-4 w-4 mr-1" />Email / WhatsApp</Button>}
        </div>
      </div>
      {rep && <div className="space-y-3" data-testid="report-output">
        <div><h3 className="font-heading text-lg font-bold" data-testid="report-title">{rep.title}</h3><p className="text-sm text-slate-500" data-testid="report-subtitle">{rep.company} · {rep.subtitle}</p></div>
        {rep.sections.map((s, i) => <Section key={i} s={s} i={i} />)}
      </div>}
      {send && <SendReportDialog bid={bid} q={q} meta={meta} title={meta.kinds[kind]} onClose={() => setSend(false)} onSent={onSent} />}
    </div>
  );
};
