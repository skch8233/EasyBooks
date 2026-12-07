import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { amt, dmy } from "@/lib/format";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";

export const LinkDialog = ({ base, run, r, onClose, call }) => {
  const [list, setList] = useState(null);
  useEffect(() => { api.get(`${base}/runs/${run.id}/candidates`, { params: { key: r.key } }).then((x) => setList(x.data)); }, [base, run.id, r.key]);
  const pick = async (b) => { await call("link", { key: r.key, voucher_id: b.voucher_id }, `Linked to ${b.voucher_no}`); onClose(); };
  return (
    <Dialog open onOpenChange={onClose}>
      <DialogContent className="max-w-2xl" data-testid="recon-link-dialog">
        <DialogHeader><DialogTitle>Link {r.portal.num} ({r.portal.name}) to a bill</DialogTitle></DialogHeader>
        <p className="text-sm text-slate-500">Portal: {dmy(r.portal.date)} · taxable ₹ {amt(r.portal.taxable)} · tax ₹ {amt(r.portal.tax)}. Same-supplier bills are listed first.</p>
        <div className="max-h-96 overflow-y-auto divide-y rounded-lg border">
          {list && !list.length && <div className="p-4 text-sm text-slate-500" data-testid="recon-link-empty">No unlinked purchase bills found.</div>}
          {(list || []).map((b) => <div key={b.voucher_id} className="flex items-center gap-3 p-3">
            <div className="mr-auto text-sm"><div className="font-medium">{b.voucher_no} · {b.num || "no ref"} · {b.name}</div>
              <div className="text-xs text-slate-500">{dmy(b.date)} · {b.gstin || "no GSTIN"} · ₹ {amt(b.taxable)} + {amt(b.tax)}</div></div>
            <Button size="sm" onClick={() => pick(b)} data-testid={`recon-link-pick-${b.voucher_id}`}>Link</Button></div>)}
        </div>
      </DialogContent>
    </Dialog>
  );
};
