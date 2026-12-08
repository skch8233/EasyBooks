import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { Plus, Search } from "lucide-react";
import { api, errMsg } from "@/lib/api";
import { dmy } from "@/lib/format";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { STATE } from "@/components/ca/MembershipCard";
import { MembershipDialog, NewOfflineMembership } from "./MembershipDialogs";

const FILTERS = [["", "All"], ["trial", "Trial"], ["trial_expired", "Trial ended"], ["paid", "Paid"], ["free5y", "5-year free"], ["applied", "5-year applications"], ["expired", "Expired"], ["offline", "Offline only"]];

export const SuperMemberships = () => {
  const [st, setSt] = useState("");
  const [q, setQ] = useState("");
  const [d, setD] = useState(null);
  const [open, setOpen] = useState(null);
  const [add, setAdd] = useState(false);
  const load = useCallback(() => api.get("/super/memberships", { params: { state: st, q } }).then((r) => setD(r.data)).catch((e) => toast.error(errMsg(e))), [st, q]);
  useEffect(() => { const t = setTimeout(load, 250); return () => clearTimeout(t); }, [load]);
  return (
    <div className="rounded-xl border bg-white" data-testid="super-memberships">
      <div className="flex flex-wrap items-center gap-2 border-b p-4">
        <h2 className="font-heading text-lg font-bold mr-auto">CA memberships {d && <span className="text-sm font-normal text-slate-500">({d.total})</span>}</h2>
        <div className="relative w-64"><Search className="absolute left-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" /><Input className="pl-8" placeholder="Firm, email, CAM no., ICAI no." value={q} onChange={(e) => setQ(e.target.value)} data-testid="super-membership-search" /></div>
        <Button size="sm" onClick={() => setAdd(true)} data-testid="super-membership-new"><Plus className="h-4 w-4 mr-1" />Offline membership</Button>
      </div>
      <div className="flex flex-wrap gap-2 px-4 pt-3">{FILTERS.map(([k, l]) => <button key={k || "all"} onClick={() => setSt(k)} data-testid={`super-membership-filter-${k || "all"}`}
        className={`rounded-full border px-3 py-1 text-sm transition-colors ${st === k ? "bg-primary text-white border-primary" : "bg-white"}`}>{l}{k && d ? ` (${d.counts[k] ?? 0})` : ""}</button>)}</div>
      <div className="overflow-x-auto p-4"><table className="w-full eb-table min-w-[1000px]">
        <thead><tr><th>Membership</th><th>CA firm</th><th>ICAI no.</th><th className="!text-right">Clients</th><th>Status</th><th>5-year free</th><th /></tr></thead>
        <tbody>{d && !d.rows.length && <tr><td colSpan={7} className="py-8 text-center text-slate-500" data-testid="super-memberships-empty">No memberships.</td></tr>}
          {(d?.rows || []).map((m) => { const [l, c] = STATE[m.state]; const ends = m.state === "trial" ? m.trial_ends : m.subscription_ends; return (
            <tr key={m.id} data-testid={`super-membership-row-${m.number}`}>
              <td><div className="font-mono text-sm">{m.number}</div><div className="text-xs text-slate-500">{dmy(m.created_at)} · {m.source}</div></td>
              <td><div className="font-medium">{m.firm_name}</div><div className="text-xs text-slate-500">{m.registered_email}{m.phone ? ` · ${m.phone}` : ""}</div></td>
              <td className="font-mono text-sm">{m.icai_no || "-"}</td><td className="text-right num">{m.clients}</td>
              <td><span className={`rounded-full px-2 py-0.5 text-xs font-semibold ${c}`}>{l}</span>{ends && <div className="text-xs text-slate-500 mt-1">until {dmy(ends)}</div>}</td>
              <td className="text-xs">{{ applied: <span className="font-semibold text-amber-700">Applied {dmy(m.five_year.applied_at)}</span>, granted: <span className="font-semibold text-violet-700">Granted till {dmy(m.five_year.ends)}</span>,
                rejected: "Rejected", revoked: "Revoked" }[m.five_year?.status] || "-"}{m.offline_key && <div className="font-mono">{m.offline_key}</div>}</td>
              <td className="text-right"><Button size="sm" variant="outline" onClick={() => setOpen(m.id)} data-testid={`super-membership-open-${m.number}`}>Manage</Button></td>
            </tr>); })}</tbody></table></div>
      {open && <MembershipDialog mid={open} onClose={() => setOpen(null)} onChange={load} />}
      {add && <NewOfflineMembership onClose={() => setAdd(false)} onDone={() => { setAdd(false); load(); }} />}
    </div>
  );
};
