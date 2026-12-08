import { useState } from "react";
import { toast } from "sonner";
import { api, errMsg } from "@/lib/api";
import { OFFLINE } from "@/lib/offline";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";

const TITLE = { approve: "Approve", reject: "Reject", restore: "Restore" };

export const FirmDecide = ({ r, mode, onClose, onDone }) => {
  const [note, setNote] = useState("");
  const [action, setAction] = useState(r.action);
  const [pw, setPw] = useState("");
  const [busy, setBusy] = useState(false);
  const go = async () => {
    setBusy(true);
    const body = mode === "approve" ? { password: pw, note, action } : mode === "reject" ? { password: pw, note } : { password: pw };
    try {
      const { data } = await api.post(`/ca/deletion-requests/${r.id}/${mode}`, body);
      toast.success(mode === "restore" ? "Client restored" : `${mode === "approve" ? "Approved" : "Rejected"} - ${data.decision?.notified ? "requester notified by email" : "email to requester could not be sent"}`);
      onDone();
    }
    catch (e) { toast.error(errMsg(e)); setPw(""); } finally { setBusy(false); }
  };
  const red = mode === "reject" || (mode === "approve" && action === "delete");
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-w-lg" data-testid="firm-deletion-dialog">
        <DialogHeader><DialogTitle className="font-heading text-xl">{TITLE[mode]} {r.number}</DialogTitle></DialogHeader>
        <p className="text-sm text-slate-600">{r.client_name} · requested by {r.requested_by.name} · {r.reason}</p>
        {mode === "approve" && <div className="flex gap-2">{[["archive", "Archive (keep data)"], ["delete", "Delete permanently"]].map(([k, l]) =>
          <button key={k} onClick={() => setAction(k)} className={`rounded-full border px-3 py-1.5 text-sm transition-colors ${action === k ? "bg-primary text-white border-primary" : ""}`} data-testid={`firm-deletion-action-${k}`}>{l}</button>)}</div>}
        {mode === "approve" && action === "delete" && <p className="rounded-lg bg-red-50 p-3 text-sm text-red-700">Live data will be removed. A retention copy of every record is kept for 8 years (Companies Act / GST). Audit logs are kept.</p>}
        {mode !== "restore" && <Textarea rows={2} placeholder={mode === "reject" ? "Reason (sent to the requester)" : "Note to the requester (optional)"} value={note} onChange={(e) => setNote(e.target.value)} data-testid="firm-deletion-note" />}
        <div className="space-y-1"><Label>{OFFLINE ? "Start-up password" : "Your login password"}</Label>
          <Input type="password" autoComplete="current-password" value={pw} onChange={(e) => setPw(e.target.value)} onKeyDown={(e) => e.key === "Enter" && pw && go()} data-testid="firm-deletion-password" />
          <p className="text-xs text-slate-500">{OFFLINE ? "The start-up password set on the Licence page." : "Re-enter the password you use to sign in."} A wrong password changes nothing.</p></div>
        <DialogFooter><Button variant="outline" onClick={onClose} data-testid="firm-deletion-cancel">Cancel</Button>
          <Button className={red ? "bg-red-600 hover:bg-red-700" : ""} disabled={busy || !pw || (mode === "reject" && note.trim().length < 3)} onClick={go} data-testid="firm-deletion-confirm">{TITLE[mode]}</Button></DialogFooter>
      </DialogContent>
    </Dialog>
  );
};
