import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { Building2, CheckCircle2, XCircle } from "lucide-react";
import { api, errMsg } from "@/lib/api";
import { amt, dmy, VT } from "@/lib/format";
import { Button } from "@/components/ui/button";

export const ClientApprovals = ({ onChange, tick }) => {
  const [groups, setGroups] = useState(null);
  const [only, setOnly] = useState(false);
  const load = useCallback(() => api.get("/approvals/clients").then((r) => setGroups(r.data)), []);
  useEffect(() => { load(); }, [load, tick]);
  if (!groups || !groups.some((g) => !g.own)) return null;
  const act = async (g, d, what) => {
    let body = {};
    if (what === "reject") { const reason = window.prompt("Reason for rejecting"); if (!reason) return; body = { reason }; }
    try { const { data } = await api.post(`/approvals/clients/${g.business_id}/${d.id}/${what}`, body); toast.success(what === "approve" ? `Approved and posted as ${data.voucher_no}` : "Rejected"); load(); onChange?.(); }
    catch (e) { toast.error(errMsg(e)); }
  };
  const shown = groups.filter((g) => !g.own).map((g) => ({ ...g, drafts: only ? g.drafts.filter((d) => d.source === "gst_recon") : g.drafts })).filter((g) => g.drafts.length);
  return (
    <section className="rounded-xl border bg-white p-5 space-y-4" data-testid="client-approvals">
      <div className="flex flex-wrap items-center gap-3"><Building2 className="h-5 w-5 text-primary" /><h2 className="font-heading text-lg font-bold mr-auto">Client-wise pending approvals</h2>
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={only} onChange={(e) => setOnly(e.target.checked)} data-testid="client-approvals-gst-only" />Only GSTR-2A/2B items</label></div>
      {!shown.length && <p className="text-sm text-slate-500" data-testid="client-approvals-empty">Nothing pending for your clients.</p>}
      {shown.map((g) => <div key={g.business_id} className="rounded-lg border" data-testid={`client-approvals-${g.business_id}`}>
        <div className="flex items-center gap-2 border-b bg-slate-50 px-4 py-2"><span className="font-semibold mr-auto">{g.name}</span>
          {g.gst_recon > 0 && <span className="rounded-full bg-sky-50 px-2 py-0.5 text-xs font-semibold text-sky-700" data-testid={`client-approvals-gst-count-${g.business_id}`}>{g.gst_recon} GSTR-2A/2B</span>}
          <span className="text-xs text-slate-500">{g.drafts.length} pending</span></div>
        <div className="divide-y">{g.drafts.map((d) => <div key={d.id} className="flex flex-wrap items-start gap-3 px-4 py-3" data-testid={`client-approval-${d.id}`}>
          <div className="mr-auto text-sm"><div className="font-medium">{VT[d.voucher_type]?.label} · {dmy(d.date)} · ₹ {amt(d.amount)}
            {d.source === "gst_recon" && <span className="ml-2 rounded bg-sky-50 px-1.5 text-[10px] font-bold text-sky-700">{d.recon_label}</span>}</div>
            <div className="text-xs text-slate-500">{d.narration || d.party_name} · by {d.submitted_by}</div></div>
          {g.role === "admin" ? <div className="space-x-1">
            <Button size="sm" onClick={() => act(g, d, "approve")} data-testid={`client-approval-approve-${d.id}`}><CheckCircle2 className="h-4 w-4 mr-1" />Approve</Button>
            <Button size="sm" variant="outline" className="text-red-600" onClick={() => act(g, d, "reject")} data-testid={`client-approval-reject-${d.id}`}><XCircle className="h-4 w-4 mr-1" />Reject</Button></div>
            : <span className="text-xs text-slate-500">Needs a client admin</span>}
        </div>)}</div>
      </div>)}
    </section>
  );
};
