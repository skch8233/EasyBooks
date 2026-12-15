import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Plus, Search } from "lucide-react";
import { api, errMsg } from "@/lib/api";
import { toast } from "sonner";
import { amt, dmy } from "@/lib/format";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { useErp, Badge } from "@/pages/erp/ErpShell";
import { useApp } from "@/context/AppContext";
import { isBillingOnly } from "@/lib/industry";

export default function DocRegister({ kind }) {
  const inv = kind === "invoices";
  const { perm } = useErp();
  const [projCount, setProjCount] = useState(null);
  useEffect(() => { api.get("/erp/projects").then((r) => setProjCount(r.data.length)).catch(() => setProjCount(0)); }, []);
  const simple = isBillingOnly(useApp().industry) || projCount === 0;
  const nav = useNavigate();
  const [rows, setRows] = useState([]);
  const [status, setStatus] = useState(() => new URLSearchParams(window.location.search).get("status") || "");
  const [q, setQ] = useState("");
  const [payLedger, setPayLedger] = useState(null);
  useEffect(() => { if (inv) api.get("/ledgers").then((r) => setPayLedger((r.data.find((l) => l.group === "bank") || r.data.find((l) => l.group === "cash"))?.id || null)).catch(() => {}); }, [inv]);
  const pay = async (e, r, part) => {
    e.stopPropagation();
    const amount = part ? Number(window.prompt(`Amount received against ${r.number} (balance ${amt(r.balance)})`, "")) : r.balance;
    if (!amount || amount <= 0) return;
    try { await api.post(`/erp/invoices/${r.id}/payments`, { date: new Date().toISOString().slice(0, 10), amount: Math.min(amount, r.balance), ledger_id: payLedger, reference: part ? "Part payment" : "Marked paid" });
      toast.success(part ? "Part payment recorded" : "Marked as paid"); load(); } catch (er) { toast.error(errMsg(er)); }
  };
  const statuses = inv ? ["", "draft", "finalized", "cancelled", "overdue"] : ["", "draft", "sent", "accepted", "rejected", "expired", "converted", "cancelled"];
  const load = useCallback(() => api.get(`/erp/${kind}`, { params: { status: status && status !== "overdue" ? status : undefined, overdue: status === "overdue" || undefined, q: q || undefined } })
    .then((r) => setRows(r.data)), [kind, status, q]);
  useEffect(() => { load(); }, [load]);
  return (
    <div className="space-y-4" data-testid={`erp-${kind}-page`}>
      <div className="flex flex-wrap gap-2 items-center">
        {statuses.map((s) => <button key={s || "all"} onClick={() => setStatus(s)} className={`rounded-full border px-3 py-1.5 text-sm capitalize ${status === s ? "bg-slate-900 text-white" : "bg-white"}`} data-testid={`${kind}-filter-${s || "all"}`}>{s || "All"}</button>)}
        <div className="relative ml-auto"><Search className="h-4 w-4 absolute left-3 top-3 text-slate-400" /><Input className="h-10 pl-9 w-60" placeholder={simple ? "Search number, client" : "Search number, client, project"} value={q} onChange={(e) => setQ(e.target.value)} data-testid={`${kind}-search`} /></div>
        {perm("create") && <Link to={`/erp/${kind}/new`}><Button data-testid={`${kind}-new-button`}><Plus className="h-4 w-4 mr-1" /> New {inv ? "invoice" : "quotation"}</Button></Link>}
      </div>
      <div className="rounded-xl border bg-white overflow-x-auto">
        <table className="w-full eb-table min-w-[900px]" data-testid={`${kind}-table`}>
          <thead><tr><th>Number</th><th>Date</th><th>Client</th>{!simple && <th>Project</th>}<th className="text-right">{inv ? "Net payable" : "Total"}</th>{inv && <th className="text-right">Balance</th>}<th>Status</th></tr></thead>
          <tbody>
            {rows.length === 0 && <tr><td colSpan={7} className="text-center py-8 text-slate-500">Nothing here yet.</td></tr>}
            {rows.map((r) => <tr key={r.id} className="cursor-pointer hover:bg-slate-50" onClick={() => nav(`/erp/${kind}/${r.id}`)} data-testid={`${kind}-row-${r.id}`}>
              <td className="font-mono font-semibold text-primary">{r.number || "Draft"}</td><td className="font-mono text-xs">{dmy(r.date)}{inv && r.due_date ? ` → ${dmy(r.due_date)}` : ""}</td>
              <td>{r.client_name}</td>{!simple && <td>{r.project_code ? `${r.project_code} ${r.project_name}` : <span className="text-slate-400">General</span>}</td>}<td className="text-right font-mono">{amt(inv ? r.totals.net_payable : r.totals.total)}</td>
              {inv && <td className="text-right font-mono">{r.status === "finalized" ? amt(r.balance) : "-"}</td>}
              <td className="space-x-1"><Badge s={r.status} />{r.pay_status && <Badge s={r.pay_status} />}{r.overdue && <Badge s="overdue" />}
                {inv && r.status === "finalized" && r.balance > 0.005 && perm("finalize") && payLedger && <span className="inline-flex gap-1 ml-1">
                  <Button size="sm" className="h-7 px-2 text-xs bg-emerald-600 hover:bg-emerald-700" onClick={(e) => pay(e, r, false)} data-testid={`invoice-mark-paid-${r.id}`}>Mark paid</Button>
                  <Button size="sm" variant="outline" className="h-7 px-2 text-xs" onClick={(e) => pay(e, r, true)} data-testid={`invoice-part-paid-${r.id}`}>Part paid</Button></span>}</td></tr>)}
          </tbody>
        </table>
      </div>
    </div>
  );
}
