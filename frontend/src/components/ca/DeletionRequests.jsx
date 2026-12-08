import { toast } from "sonner";
import { api, errMsg } from "@/lib/api";
import { dmy } from "@/lib/format";
import { Button } from "@/components/ui/button";

export const DEL_STATUS = { pending: ["Waiting for Super Admin", "bg-amber-50 text-amber-700"], processing: ["Processing", "bg-amber-50 text-amber-700"],
  approved: ["Approved", "bg-emerald-50 text-emerald-700"], rejected: ["Rejected", "bg-red-50 text-red-700"], withdrawn: ["Withdrawn", "bg-slate-100 text-slate-600"] };

export const DeletionRequests = ({ requests, reload }) => {
  if (!requests.length) return null;
  const withdraw = async (r) => {
    if (!window.confirm(`Withdraw ${r.number}?`)) return;
    try { await api.post(`/ca/deletion-requests/${r.id}/withdraw`); toast.success("Request withdrawn"); reload(); } catch (e) { toast.error(errMsg(e)); }
  };
  return (
    <div className="rounded-xl border bg-white" data-testid="ca-deletion-requests">
      <h2 className="font-heading text-lg font-bold border-b p-4">Client deletion requests</h2>
      <div className="divide-y">{requests.map((r) => { const [l, c] = DEL_STATUS[r.status]; return (
        <div key={r.id} className="flex flex-wrap items-start gap-3 px-4 py-3" data-testid={`ca-deletion-${r.number}`}>
          <div className="mr-auto text-sm"><div className="font-medium">{r.number} · {r.client_name} · {r.action === "delete" ? "Delete permanently" : "Archive"}</div>
            <div className="text-xs text-slate-500">Requested {dmy(r.requested_at)} by {r.requested_by.name} · {r.reason}</div>
            {r.decision && <div className="text-xs mt-1" data-testid={`ca-deletion-decision-${r.number}`}>{r.status === "withdrawn" ? `Withdrawn on ${dmy(r.decision.at)}` : `${r.status === "approved" ? "Approved" : "Rejected"} by ${r.decision.by} on ${dmy(r.decision.at)}`}
              {r.decision.action_taken === "delete" && ` · Deleted, retention copy kept until ${dmy(r.decision.retain_until)}`}{r.decision.action_taken === "archive" && " · Archived"}
              {r.status !== "withdrawn" && r.decision.note ? ` · "${r.decision.note}"` : ""}{r.restored ? " · later restored" : ""}</div>}</div>
          <span className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${c}`} data-testid={`ca-deletion-status-${r.number}`}>{l}</span>
          {r.status === "pending" && <Button size="sm" variant="outline" onClick={() => withdraw(r)} data-testid={`ca-deletion-withdraw-${r.number}`}>Withdraw</Button>}
        </div>); })}</div>
    </div>
  );
};
