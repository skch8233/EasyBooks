import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { api, errMsg } from "@/lib/api";
import { dmy } from "@/lib/format";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { DEL_STATUS } from "@/components/ca/DeletionRequests";

const Decide = ({ r, mode, onClose, onDone }) => {
  const [note, setNote] = useState("");
  const [action, setAction] = useState(r.action);
  const go = async () => {
    try { await api.post(`/super/deletion-requests/${r.id}/${mode}`, mode === "approve" ? { note, action } : { note }); toast.success(mode === "approve" ? "Approved - CA notified" : "Rejected - CA notified"); onDone(); }
    catch (e) { toast.error(errMsg(e)); }
  };
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-w-lg" data-testid="super-deletion-dialog">
        <DialogHeader><DialogTitle className="font-heading text-xl">{mode === "approve" ? "Approve" : "Reject"} {r.number}</DialogTitle></DialogHeader>
        <p className="text-sm text-slate-600">{r.client_name} · requested by {r.requested_by.name} ({r.ca_membership_no})</p>
        {mode === "approve" && <div className="flex gap-2">{[["archive", "Archive (keep data)"], ["delete", "Delete permanently"]].map(([k, l]) =>
          <button key={k} onClick={() => setAction(k)} className={`rounded-full border px-3 py-1.5 text-sm transition-colors ${action === k ? "bg-primary text-white border-primary" : ""}`} data-testid={`super-deletion-action-${k}`}>{l}</button>)}</div>}
        {mode === "approve" && action === "delete" && <p className="rounded-lg bg-red-50 p-3 text-sm text-red-700">Live data will be removed. A retention copy of every record is kept for 8 years (Companies Act / GST). Audit logs are kept.</p>}
        <Textarea rows={3} placeholder={mode === "reject" ? "Reason (sent to the CA)" : "Note to the CA (optional)"} value={note} onChange={(e) => setNote(e.target.value)} data-testid="super-deletion-note" />
        <DialogFooter><Button variant="outline" onClick={onClose}>Cancel</Button>
          <Button className={mode === "reject" || action === "delete" ? "bg-red-600 hover:bg-red-700" : ""} disabled={mode === "reject" && note.trim().length < 3} onClick={go} data-testid="super-deletion-confirm">{mode === "approve" ? "Approve" : "Reject"}</Button></DialogFooter>
      </DialogContent>
    </Dialog>
  );
};

export const SuperDeletions = () => {
  const [st, setSt] = useState("pending");
  const [d, setD] = useState(null);
  const [dlg, setDlg] = useState(null);
  const load = useCallback(() => api.get("/super/deletion-requests", { params: st ? { status: st } : {} }).then((r) => setD(r.data)), [st]);
  useEffect(() => { load(); }, [load]);
  const restore = async (r) => {
    if (!window.confirm(`Restore ${r.client_name} to the CA?`)) return;
    try { await api.post(`/super/deletion-requests/${r.id}/restore`); toast.success("Client restored"); load(); } catch (e) { toast.error(errMsg(e)); }
  };
  return (
    <div className="rounded-xl border bg-white" data-testid="super-deletions">
      <div className="flex flex-wrap items-center gap-2 border-b p-4"><h2 className="font-heading text-lg font-bold mr-auto">CA client deletion requests</h2>
        {[["pending", "Pending"], ["approved", "Approved"], ["rejected", "Rejected"], ["withdrawn", "Withdrawn"], ["", "All"]].map(([k, l]) =>
          <button key={k || "all"} onClick={() => setSt(k)} className={`rounded-full border px-3 py-1 text-sm transition-colors ${st === k ? "bg-primary text-white border-primary" : "bg-white"}`} data-testid={`super-deletion-filter-${k || "all"}`}>{l}{k && d ? ` (${d.counts[k] ?? 0})` : ""}</button>)}</div>
      <div className="overflow-x-auto"><table className="w-full eb-table min-w-[1000px]">
        <thead><tr><th>Request</th><th>Client</th><th>CA</th><th>Reason</th><th>Status</th><th>Administrator</th><th /></tr></thead>
        <tbody>{d && !d.requests.length && <tr><td colSpan={7} className="py-8 text-center text-slate-500" data-testid="super-deletions-empty">No requests.</td></tr>}
          {(d?.requests || []).map((r) => { const [l, c] = DEL_STATUS[r.status]; return (
            <tr key={r.id} className="align-top" data-testid={`super-deletion-row-${r.number}`}>
              <td><div className="font-mono text-xs">{r.number}</div><div className="text-xs text-slate-500">{dmy(r.requested_at)}</div><div className="text-xs font-semibold">{r.action === "delete" ? "Delete" : "Archive"}</div></td>
              <td><div className="font-medium">{r.client_name}</div><div className="font-mono text-[11px] text-slate-500">ID {r.client_id.slice(0, 8)}{r.client_gstin ? ` · ${r.client_gstin}` : ""}</div><div className="text-xs text-slate-500">{r.vouchers} entries</div></td>
              <td><div className="text-sm">{r.ca_firm_name || r.requested_by.name}</div><div className="text-xs text-slate-500">{r.requested_by.email}</div><div className="text-xs">Membership {r.ca_membership_no}</div></td>
              <td className="text-sm max-w-[260px]">{r.reason}</td>
              <td><span className={`rounded-full px-2 py-0.5 text-xs font-semibold ${c}`}>{l}</span>{r.decision?.action_taken && <div className="text-xs mt-1">{r.decision.action_taken === "delete" ? `Deleted · kept until ${dmy(r.decision.retain_until)}` : r.restored ? "Archived · restored" : "Archived"}</div>}</td>
              <td className="text-xs">{r.decision ? <>{r.decision.by}<div className="text-slate-500">{r.decision.email} · {dmy(r.decision.at)}</div>{r.decision.note && <div>"{r.decision.note}"</div>}</> : "-"}</td>
              <td className="text-right whitespace-nowrap space-x-1">{r.status === "pending" && <>
                <Button size="sm" onClick={() => setDlg({ r, mode: "approve" })} data-testid={`super-deletion-approve-${r.number}`}>Approve</Button>
                <Button size="sm" variant="outline" className="text-red-600" onClick={() => setDlg({ r, mode: "reject" })} data-testid={`super-deletion-reject-${r.number}`}>Reject</Button></>}
                {r.status === "approved" && r.decision?.action_taken === "archive" && !r.restored && <Button size="sm" variant="outline" onClick={() => restore(r)} data-testid={`super-deletion-restore-${r.number}`}>Restore</Button>}</td>
            </tr>); })}</tbody></table></div>
      {dlg && <Decide {...dlg} onClose={() => setDlg(null)} onDone={() => { setDlg(null); load(); }} />}
    </div>
  );
};
