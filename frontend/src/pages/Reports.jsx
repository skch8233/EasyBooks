import { useEffect, useState } from "react";
import { Navigate, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { FileSpreadsheet, FileText, Printer, CheckCircle2, AlertTriangle } from "lucide-react";
import { api, errMsg } from "@/lib/api";
import { useApp } from "@/context/AppContext";
import { dmy, todayIso } from "@/lib/format";
import { REPORTS } from "@/lib/reports";
import { Pick } from "@/components/industry/common";
import { exportExcel, exportPdf } from "@/lib/export";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { DateInput } from "@/components/DateInput";
import { LedgerSelect } from "@/components/LedgerSelect";
import { ReportTable } from "@/components/ReportTable";
import { VoucherDialog } from "@/components/VoucherDialog";
import { ColumnPicker, SavedFilters, usePrefs } from "@/components/ReportPrefs";

export default function Reports() {
  const { report = "trial-balance" } = useParams();
  const [sp, setSp] = useSearchParams();
  const nav = useNavigate();
  const { fy, settings, industry } = useApp();
  const billingOnly = industry?.industry_mode === "billing";
  const cfg = REPORTS.find((r) => r.id === report) || REPORTS[0];
  const monthFor = (f) => { const m = todayIso().slice(0, 7); return f && m >= f.start_date.slice(0, 7) && m <= f.end_date.slice(0, 7) ? m : f?.start_date.slice(0, 7); };
  const [p, setP] = useState({ from: fy?.start_date, to: fy?.end_date, month: monthFor(fy) });
  const [ledgers, setLedgers] = useState([]);
  const [res, setRes] = useState(null);
  const [err, setErr] = useState("");
  const [open, setOpen] = useState(null);
  const ledger = sp.get("ledger") || "";
  const [prefs, savePrefs] = usePrefs(`report:${cfg.id}`);
  const allCols = (res?.sections || []).flatMap((s) => s.columns).filter((c, i, a) => a.findIndex((x) => x.key === c.key) === i);
  const visible = (res?.sections || []).map((s) => ({ ...s, columns: s.columns.filter((c, i) => i === 0 || !prefs.hidden_columns.includes(c.key)) }));
  const applyFilter = (f) => { setP({ ...p, ...f.p }); if (f.ledger) setSp({ ledger: f.ledger }); };

  const [projects, setProjects] = useState([]);
  useEffect(() => { api.get("/ledgers").then((r) => setLedgers(r.data)); api.get("/erp/projects").then((r) => setProjects(r.data)).catch(() => {}); }, []);
  useEffect(() => { if (fy) setP({ from: fy.start_date, to: fy.end_date, month: monthFor(fy) }); }, [fy]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    if (cfg.groups && ledgers.length && !ledgers.some((l) => l.id === ledger && cfg.groups.includes(l.group))) {
      const first = ledgers.find((l) => cfg.groups.includes(l.group));
      if (first) setSp({ ledger: first.id }, { replace: true });
    }
  }, [cfg, ledgers, ledger, setSp]);
  useEffect(() => {
    if (!p.from) return;
    let alive = true;
    setErr("");
    setRes(null);
    cfg.load({ ...p, ledger, billing: billingOnly }).then((r) => alive && setRes(r)).catch((e) => alive && setErr(errMsg(e)));
    return () => { alive = false; };
  }, [cfg, p, ledger, billingOnly]);

  const sub = cfg.filter === "month" ? `Return period ${p.month?.split("-").reverse().join("-")}` : cfg.filter === "asof" ? `As on ${dmy(p.to)}` : `${dmy(p.from)} to ${dmy(p.to)}`;
  const title = `${cfg.label}${res?.note ? ` - ${res.note}` : ""}`;
  if (billingOnly && cfg.id !== "sales-register") return <Navigate to="/reports/sales-register" replace />;

  return (
    <div className="space-y-6" data-testid="reports-page">
      <div className="no-print flex flex-wrap gap-2" data-testid="report-tabs">
        {REPORTS.filter((r) => !billingOnly || r.id === "sales-register").map((r) => (
          <button key={r.id} onClick={() => nav(`/reports/${r.id}`)} data-testid={`report-tab-${r.id}`}
            className={`shrink-0 rounded-full border px-4 py-2 text-sm font-medium transition-colors ${r.id === cfg.id ? "bg-primary text-white border-primary" : "bg-white hover:bg-slate-50"}`}>{r.label}</button>
        ))}
      </div>
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="font-heading text-3xl font-extrabold tracking-tight" data-testid="report-title">{cfg.label}</h1>
          <p className="text-slate-500 mt-1">{settings?.company_name} · {sub}{cfg.project && p.project && !billingOnly ? ` · ${p.project === "none" ? "Not tagged" : projects.find((x) => x.id === p.project)?.code || ""}` : ""}{res?.note ? ` · ${res.note}` : ""}</p>
        </div>
        <div className="no-print flex flex-wrap gap-2">
          <SavedFilters prefs={prefs} save={savePrefs} current={{ p, ledger }} onApply={applyFilter} />
          {allCols.length > 2 && <ColumnPicker columns={allCols} prefs={prefs} save={savePrefs} />}
          <Button variant="outline" onClick={() => exportExcel(title, sub, visible)} data-testid="export-excel-button"><FileSpreadsheet className="h-4 w-4 mr-1" /> Excel</Button>
          <Button variant="outline" onClick={() => exportPdf(title, sub, visible, settings?.company_name)} data-testid="export-pdf-button"><FileText className="h-4 w-4 mr-1" /> PDF</Button>
          <Button variant="outline" onClick={() => window.print()} data-testid="print-report-button"><Printer className="h-4 w-4 mr-1" /> Print</Button>
        </div>
      </div>
      <div className="no-print grid gap-3 rounded-xl border bg-white p-4 sm:grid-cols-2 lg:grid-cols-[170px_170px_1fr]">
        {cfg.filter === "month" ? (
          <div><div className="text-xs font-semibold text-slate-500 mb-1">Return month</div>
            <Input type="month" className="h-11 font-mono" value={p.month || ""} onChange={(e) => e.target.value && setP({ ...p, month: e.target.value })} data-testid="report-filter-month" /></div>
        ) : <>
        {cfg.filter !== "asof" && <div><div className="text-xs font-semibold text-slate-500 mb-1">From</div><DateInput value={p.from} onChange={(from) => setP({ ...p, from })} testid="report-filter-date-from" /></div>}
        <div><div className="text-xs font-semibold text-slate-500 mb-1">{cfg.filter === "asof" ? "As on" : "To"}</div><DateInput value={p.to} onChange={(to) => setP({ ...p, to })} testid="report-filter-date-to" /></div>
        </>}
        {cfg.filter === "ledger" && <div><div className="text-xs font-semibold text-slate-500 mb-1">Ledger</div>
          <LedgerSelect ledgers={ledgers} groups={cfg.groups} value={ledger} onChange={(id) => setSp({ ledger: id })} testid="report-ledger-select" /></div>}
        {cfg.project && !billingOnly && projects.length > 0 && <div><div className="text-xs font-semibold text-slate-500 mb-1">Project</div>
          <Pick className="min-w-[260px]" value={p.project || ""} onChange={(v) => setP({ ...p, project: v })} data-testid="report-project-select">
            <option value="">Combined - whole business</option><option value="none">Not tagged to a project</option>{projects.map((x) => <option key={x.id} value={x.id}>{x.code} · {x.name}</option>)}</Pick></div>}
      </div>
      {res?.balanced !== undefined && (
        <div className={`flex items-center gap-2 rounded-lg border px-4 py-3 text-sm font-medium ${res.balanced ? "bg-emerald-50 border-emerald-200 text-emerald-800" : "bg-red-50 border-red-200 text-red-800"}`} data-testid="report-balanced-status">
          {res.balanced ? <CheckCircle2 className="h-4 w-4" /> : <AlertTriangle className="h-4 w-4" />} {res.balanced ? "Totals match. Books are balanced." : "Totals do not match."}
        </div>
      )}
      {err && <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">{err}</div>}
      {res && res.sections.length === 0 && <div className="rounded-xl border bg-white p-10 text-center text-slate-500">{res.note}</div>}
      <div className={res?.side ? "grid gap-6 lg:grid-cols-2" : "space-y-6"}>
        {res?.sections.map((s, i) => <ReportTable key={i} section={s} onRowClick={setOpen} hidden={prefs.hidden_columns} testid={`report-table-${i}`}
          onLedgerClick={cfg.id === "ledger" ? undefined : (lid) => nav(`/reports/ledger?ledger=${lid}`)} />)}
      </div>
      <VoucherDialog id={open} onClose={() => setOpen(null)} onChanged={() => setP({ ...p })} />
    </div>
  );
}
