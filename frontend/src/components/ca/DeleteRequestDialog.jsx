import { useState } from "react";
import { toast } from "sonner";
import { api, errMsg } from "@/lib/api";
import { OFFLINE } from "@/lib/offline";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";

export const DeleteRequestDialog = ({ client, membershipNo, onClose, onDone }) => {
  const [f, setF] = useState({ reason: "", action: "archive", ca_membership_no: membershipNo || "" });
  const [busy, setBusy] = useState(false);
  const send = async () => {
    setBusy(true);
    try { const { data } = await api.post(`/ca/clients/${client.id}/deletion-request`, f); toast.success(OFFLINE ? `${data.number} created. Approve it below with the start-up password.` : `${data.number} sent to your firm Admin for approval`); onDone(); }
    catch (e) { toast.error(errMsg(e)); } finally { setBusy(false); }
  };
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-w-lg" data-testid="ca-delete-dialog">
        <DialogHeader><DialogTitle className="font-heading text-xl">Request deletion of {client.name}</DialogTitle></DialogHeader>
        <div className="space-y-4">
          <p className="text-sm text-slate-600">{OFFLINE ? "Approve this request in the deletion requests list with the start-up password set on the Licence page. Until then the client stays fully available." : <>Your firm's Admin must approve this request with their login password (if you are the Admin, you approve it yourself below). Until then the client stays fully available to you. You will get an email with the decision.</>}</p>
          <div className="space-y-2">{[["archive", "Archive", "Hide the client and stop access. All data is kept and can be restored."],
            ["delete", "Delete permanently", "Remove the client's books. A legal retention copy is kept for 8 years and is not accessible to you."]].map(([k, l, d]) =>
            <label key={k} className={`flex cursor-pointer gap-3 rounded-lg border p-3 transition-colors ${f.action === k ? "border-primary bg-primary/5" : ""}`} data-testid={`ca-delete-action-${k}`}>
              <input type="radio" checked={f.action === k} onChange={() => setF({ ...f, action: k })} className="mt-1" />
              <div><div className="font-medium">{l}</div><div className="text-xs text-slate-500">{d}</div></div></label>)}</div>
          <div className="space-y-1"><Label>CA Membership No. (ICAI)</Label><Input value={f.ca_membership_no} onChange={(e) => setF({ ...f, ca_membership_no: e.target.value })} placeholder="e.g. 123456" data-testid="ca-delete-membership-input" /></div>
          <div className="space-y-1"><Label>Reason (at least 10 characters)</Label><Textarea rows={3} value={f.reason} onChange={(e) => setF({ ...f, reason: e.target.value })} data-testid="ca-delete-reason-input" /></div>
        </div>
        <DialogFooter><Button variant="outline" onClick={onClose}>Cancel</Button>
          <Button className="bg-red-600 hover:bg-red-700" disabled={busy || f.reason.trim().length < 10 || f.ca_membership_no.trim().length < 4} onClick={send} data-testid="ca-delete-submit">Send request</Button></DialogFooter>
      </DialogContent>
    </Dialog>
  );
};
