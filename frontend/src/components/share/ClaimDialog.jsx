import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { api, errMsg } from "@/lib/api";
import { dmy } from "@/lib/format";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { CLAIM_LABEL, claimTone } from "@/components/share/History";

const ACTIONS = {
  submitted: [["verification_pending", "Mark verification pending"], ["review", "Move to review"], ["approve", "Approve claim"], ["reject", "Reject with reason"]],
  verification_pending: [["review", "Move to review"], ["approve", "Approve claim"], ["reject", "Reject with reason"]],
  under_review: [["approve", "Approve claim"], ["reject", "Reject with reason"]],
  approved: [["initiate", "Initiate bank transfer"], ["reject", "Reject with reason"]],
  payment_processing: [["paid", "Record UTR & mark paid"], ["failed", "Mark payment failed"]],
  payment_failed: [["retry", "Retry failed payment"], ["restore", "Restore credits to wallet"]],
};
const NEED_NOTE = new Set(["reject", "failed", "bank_failed"]);
const Row = ({ l, v, mono, testid }) => <div className="flex justify-between gap-4 py-1 text-sm"><span className="text-slate-500">{l}</span><span className={mono ? "font-mono" : ""} data-testid={testid}>{v || "-"}</span></div>;

export const ClaimDialog = ({ id, onClose, onChanged }) => {
  const [c, setC] = useState(null);
  const [act, setAct] = useState(null);
  const [f, setF] = useState({ note: "", utr: "", paid_on: new Date().toISOString().slice(0, 10) });
  const load = useCallback(() => api.get(`/super/share-earn/claims/${id}`).then((r) => setC(r.data)).catch((e) => toast.error(errMsg(e))), [id]);
  useEffect(() => { load(); }, [load]);
  const go = async (a) => {
    try { await api.post(`/super/share-earn/claims/${id}/action`, { action: a, ...f }); toast.success("Claim updated"); setAct(null); setF({ ...f, note: "", utr: "" }); load(); onChanged(); }
    catch (e) { toast.error(errMsg(e)); }
  };
  const open = c && !["paid", "rejected"].includes(c.status);
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-w-3xl max-h-[90vh] overflow-y-auto" data-testid="se-claim-dialog">
        <DialogHeader><DialogTitle className="font-heading text-xl">{c ? `${c.number} · ₹${c.amount.toLocaleString("en-IN")}` : "Claim"}</DialogTitle></DialogHeader>
        {c && <div className="grid gap-6 md:grid-cols-2">
          <div><div className="mb-1 text-xs font-semibold uppercase text-slate-500">Claimant</div>
            <Row l="Name" v={c.user_name} /><Row l="Membership ID" v={c.member_no} mono /><Row l="Email" v={c.email} /><Row l="Mobile" v={c.mobile} mono />
            <Row l="Credits at request" v={c.available_at_request} mono /><Row l="Balance now" v={c.balance_now} mono /><Row l="Credits requested" v={c.credits} mono />
            <Row l="Status" v={<span className={`rounded-full px-2 py-0.5 text-xs font-semibold ${claimTone(c.display_status)}`}>{CLAIM_LABEL[c.display_status]}</span>} testid="se-claim-status" />
            <Row l="Deadline" v={`${dmy(c.deadline)} ${c.deadline.slice(11, 16)}`} />{c.utr && <Row l="UTR" v={`${c.utr} · ${dmy(c.paid_on)}`} mono testid="se-claim-utr" />}</div>
          <div><div className="mb-1 text-xs font-semibold uppercase text-slate-500">Bank details (full - authorised admin only)</div>
            <Row l="Holder" v={c.bank.holder} /><Row l="Bank" v={c.bank.bank_name} /><Row l="Account no." v={c.bank.account_no} mono testid="se-claim-account-full" />
            <Row l="IFSC" v={c.bank.ifsc} mono /><Row l="Branch" v={c.bank.branch} />{c.bank.upi_id && <Row l="UPI" v={c.bank.upi_id} mono />}
            <Row l="Verification" v={<span className="capitalize" data-testid="se-claim-bank-verification">{c.bank_verification}</span>} />
            {open && <div className="mt-2 flex gap-2"><Button size="sm" variant="outline" onClick={() => go("verify_bank")} disabled={c.bank_verification === "verified"} data-testid="se-act-verify_bank">Verify bank details</Button>
              <Button size="sm" variant="outline" className="text-red-600" onClick={() => setAct("bank_failed")} data-testid="se-act-bank_failed">Bank check failed</Button></div>}</div>
        </div>}
        {c && open && <div className="flex flex-wrap gap-2 border-t pt-4">{(ACTIONS[c.status] || []).map(([a, l]) =>
          <Button key={a} size="sm" variant={a === "reject" || a === "failed" ? "outline" : "default"} className={a === "reject" || a === "failed" ? "text-red-600" : ""}
            onClick={() => (NEED_NOTE.has(a) || a === "paid" ? setAct(a) : go(a))} data-testid={`se-act-${a}`}>{l}</Button>)}</div>}
        {act && <div className="space-y-2 rounded-lg border bg-slate-50 p-4" data-testid="se-act-form">
          {act === "paid" && <div className="flex flex-wrap gap-2"><Input className="w-56 font-mono uppercase" placeholder="UTR / payment reference" value={f.utr} onChange={(e) => setF({ ...f, utr: e.target.value })} data-testid="se-act-utr" />
            <Input type="date" className="w-44" value={f.paid_on} onChange={(e) => setF({ ...f, paid_on: e.target.value })} data-testid="se-act-paid-on" /></div>}
          <Textarea rows={2} placeholder={NEED_NOTE.has(act) ? "Reason (sent to the user)" : "Note (optional)"} value={f.note} onChange={(e) => setF({ ...f, note: e.target.value })} data-testid="se-act-note" />
          <div className="flex gap-2"><Button size="sm" onClick={() => go(act)} disabled={(NEED_NOTE.has(act) && f.note.trim().length < 3) || (act === "paid" && f.utr.trim().length < 6)} data-testid="se-act-confirm">Confirm</Button>
            <Button size="sm" variant="ghost" onClick={() => setAct(null)}>Cancel</Button></div></div>}
        {c && <div className="border-t pt-4"><div className="mb-2 text-xs font-semibold uppercase text-slate-500">Redemption history</div>
          <ul className="space-y-1 text-sm" data-testid="se-claim-history">{c.history.map((h, i) => <li key={i}><span className="font-mono text-xs text-slate-500">{dmy(h.at)} {h.at.slice(11, 16)}</span> · {CLAIM_LABEL[h.status] || h.status}{h.action ? ` (${h.action.replace("_", " ")})` : ""} · {h.by}{h.note ? ` · ${h.note}` : ""}</li>)}</ul>
          {c.user_history.length > 0 && <div className="mt-3 text-xs text-slate-500">Earlier claims: {c.user_history.map((x) => `${x.number} ₹${x.amount} ${CLAIM_LABEL[x.display_status]}`).join(" · ")}</div>}</div>}
      </DialogContent>
    </Dialog>
  );
};
