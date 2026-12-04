import { useState } from "react";
import { toast } from "sonner";
import { CheckCircle2, Circle, Lock, Unlock } from "lucide-react";
import { api, errMsg } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/industry/common";
import { money } from "@/components/ai/common";

const REPORTS = [["Trial Balance", "/reports/trial-balance"], ["Trading, P&L & Balance Sheet", "/final-accounts"], ["Cash Flow, Fund Flow & Ratios", "/reports/analysis"],
  ["Profit & Loss", "/reports/profit-loss"], ["Balance Sheet", "/reports/balance-sheet"], ["General Ledger", "/reports/ledger"], ["Day Book", "/reports/day-book"],
  ["Debtors summary", "/reports/receivables"], ["Creditors summary", "/reports/payables"], ["GSTR-1", "/reports/gstr-1"], ["GSTR-3B", "/reports/gstr-3b"]];

const Stat = ({ l, v, t, warn }) => <div className={`rounded-lg border px-4 py-3 ${warn && v ? "border-amber-300 bg-amber-50" : "bg-white"}`}><div className="text-[11px] uppercase tracking-wide text-slate-500">{l}</div><div className="num text-xl font-semibold" data-testid={t}>{v}</div></div>;

export const AiStats = ({ s }) => !s ? null : (
  <div className="grid gap-3 grid-cols-2 md:grid-cols-4 xl:grid-cols-8" data-testid="ai-summary">
    <Stat l="Documents read" v={s.documents} t="ai-stat-docs" /><Stat l="Entries posted" v={s.entries.approved} t="ai-stat-posted" />
    <Stat l="Ready to post" v={s.entries.ready} t="ai-stat-ready" /><Stat l="Need clarification" v={s.needs_clarification} t="ai-stat-ask" warn />
    <Stat l="Ledgers created" v={s.ledgers_created} t="ai-stat-ledgers" /><Stat l="Unmatched bank" v={s.unmatched_bank} t="ai-stat-bank" warn />
    <Stat l="Missing documents" v={s.missing_documents} t="ai-stat-missing" warn /><Stat l="Warnings / errors" v={s.warnings + s.documents_failed} t="ai-stat-warn" warn />
  </div>
);

export const AiFinal = ({ bid, s, isAdmin, open, onChange }) => {
  const [busy, setBusy] = useState(false);
  if (!s) return null;
  const approved = s.final?.status === "approved";
  const go = async (what) => {
    setBusy(true);
    try { await api.post(`/ca/clients/${bid}/ai/final/${what}`, { fy_id: s.fy.id }); toast.success(what === "approve" ? `Final accounts ${s.fy.name} approved and the year is locked` : "Reopened - the year is unlocked"); onChange(); }
    catch (e) { toast.error(errMsg(e)); } finally { setBusy(false); }
  };
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <Card className="space-y-3" data-testid="ai-final-card">
        <div className="font-semibold">Final accounts {s.fy.name}</div>
        <ul className="space-y-1.5 text-sm">{s.checks.map((c) => <li key={c.key} className="flex items-center gap-2" data-testid={`ai-check-${c.key}`}>
          {c.ok ? <CheckCircle2 className="h-4 w-4 text-emerald-600" /> : <Circle className="h-4 w-4 text-slate-300" />}{c.label}{c.optional && <span className="text-xs text-slate-400">(if applicable)</span>}
          {c.key === "tb" && !c.ok && <span className="text-xs text-red-600">difference {money(s.tb_difference)}</span>}</li>)}</ul>
        {approved ? <div className="rounded-md bg-emerald-50 border border-emerald-200 px-3 py-2 text-sm text-emerald-800" data-testid="ai-final-approved">Approved by {s.final.approved_by} on {new Date(s.final.approved_at).toLocaleDateString("en-IN")}. The year is locked.</div>
          : <div className="text-sm text-slate-500" data-testid="ai-final-pending">Nothing is locked or submitted until you approve.</div>}
        {isAdmin && (approved ? <Button variant="outline" disabled={busy} onClick={() => go("reopen")} data-testid="ai-final-reopen"><Unlock className="h-4 w-4 mr-1" />Reopen</Button>
          : <Button disabled={busy || !s.ready_for_final} onClick={() => go("approve")} data-testid="ai-final-approve"><Lock className="h-4 w-4 mr-1" />Approve final accounts & lock year</Button>)}
      </Card>
      <Card data-testid="ai-reports-card"><div className="font-semibold mb-2">Reports (Excel / PDF from each report)</div>
        <div className="grid grid-cols-2 gap-2">{REPORTS.map(([l, to]) => <Button key={to} variant="outline" size="sm" className="justify-start" onClick={() => open(to)} data-testid={`ai-report-${to.split("/").pop()}`}>{l}</Button>)}
          <Button variant="outline" size="sm" className="justify-start" onClick={() => open("bank")} data-testid="ai-report-brs">Bank Reconciliation</Button></div></Card>
    </div>
  );
};
