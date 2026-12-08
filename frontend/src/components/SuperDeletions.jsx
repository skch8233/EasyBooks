import { useCallback, useEffect, useState } from "react";
import { api } from "@/lib/api";
import { dmy } from "@/lib/format";
import { DEL_STATUS } from "@/components/ca/DeletionRequests";

export const SuperDeletions = () => {
  const [st, setSt] = useState("pending");
  const [d, setD] = useState(null);
  const load = useCallback(() => api.get("/super/deletion-requests", { params: st ? { status: st } : {} }).then((r) => setD(r.data)), [st]);
  useEffect(() => { load(); }, [load]);
  return (
    <div className="rounded-xl border bg-white" data-testid="super-deletions">
      <div className="flex flex-wrap items-center gap-2 border-b p-4"><div className="mr-auto"><h2 className="font-heading text-lg font-bold">CA client deletion requests</h2>
          <p className="text-xs text-slate-500" data-testid="super-deletions-readonly-note">Read-only audit view. Each CA firm's own Admin approves or rejects with their login password.</p></div>
        {[["pending", "Pending"], ["approved", "Approved"], ["rejected", "Rejected"], ["withdrawn", "Withdrawn"], ["", "All"]].map(([k, l]) =>
          <button key={k || "all"} onClick={() => setSt(k)} className={`rounded-full border px-3 py-1 text-sm transition-colors ${st === k ? "bg-primary text-white border-primary" : "bg-white"}`} data-testid={`super-deletion-filter-${k || "all"}`}>{l}{k && d ? ` (${d.counts[k] ?? 0})` : ""}</button>)}</div>
      <div className="overflow-x-auto"><table className="w-full eb-table min-w-[1000px]">
        <thead><tr><th>Request</th><th>Client</th><th>CA</th><th>Reason</th><th>Status</th><th>Decided by (firm Admin)</th></tr></thead>
        <tbody>{d && !d.requests.length && <tr><td colSpan={6} className="py-8 text-center text-slate-500" data-testid="super-deletions-empty">No requests.</td></tr>}
          {(d?.requests || []).map((r) => { const [l, c] = DEL_STATUS[r.status]; return (
            <tr key={r.id} className="align-top" data-testid={`super-deletion-row-${r.number}`}>
              <td><div className="font-mono text-xs">{r.number}</div><div className="text-xs text-slate-500">{dmy(r.requested_at)}</div><div className="text-xs font-semibold">{r.action === "delete" ? "Delete" : "Archive"}</div></td>
              <td><div className="font-medium">{r.client_name}</div><div className="font-mono text-[11px] text-slate-500">ID {r.client_id.slice(0, 8)}{r.client_gstin ? ` · ${r.client_gstin}` : ""}</div><div className="text-xs text-slate-500">{r.vouchers} entries</div></td>
              <td><div className="text-sm">{r.ca_firm_name || r.requested_by.name}</div><div className="text-xs text-slate-500">{r.requested_by.email}</div><div className="text-xs">Membership {r.ca_membership_no}</div></td>
              <td className="text-sm max-w-[260px]">{r.reason}</td>
              <td><span className={`rounded-full px-2 py-0.5 text-xs font-semibold ${c}`}>{l}</span>{r.decision?.action_taken && <div className="text-xs mt-1">{r.decision.action_taken === "delete" ? `Deleted · kept until ${dmy(r.decision.retain_until)}` : r.restored ? "Archived · restored" : "Archived"}</div>}</td>
              <td className="text-xs">{r.decision ? <>{r.decision.by}<div className="text-slate-500">{r.decision.email} · {dmy(r.decision.at)}</div>{r.decision.note && <div>"{r.decision.note}"</div>}</> : "-"}</td>
            </tr>); })}</tbody></table></div>
    </div>
  );
};
