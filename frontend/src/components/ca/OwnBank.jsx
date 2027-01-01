import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { api, errMsg } from "@/lib/api";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { BankUpload } from "@/components/ca/BankUpload";
import { BankReview } from "@/components/ca/BankReview";
import { BankReconcile } from "@/components/ca/BankReconcile";

// The same bank statement engine as CA Clients, used on your own books
export const OwnBank = ({ bid, ro }) => {
  const [p, setP] = useState(null);
  const [tab, setTab] = useState("upload");
  const [sid, setSid] = useState(null);
  const load = useCallback(() => api.get(`/ca/clients/${bid}/profile`).then((r) => setP(r.data)).catch((e) => toast.error(errMsg(e))), [bid]);
  useEffect(() => { load(); }, [load]);
  if (!p) return <div className="text-sm text-slate-500">Loading…</div>;
  return (
    <div className="space-y-4" data-testid="own-bank">
      <p className="text-sm text-slate-600">Upload a bank statement (CSV, Excel, PDF or a scan). Entries are suggested with ledgers and matched to your invoices and bills; nothing is posted until you approve it. {p.pending_review ? <b>{p.pending_review} entries are waiting for review.</b> : null}</p>
      <Tabs value={tab} onValueChange={setTab}>
        <TabsList className="h-auto flex-wrap bg-slate-100 p-1">{[["upload", "Upload statement"], ["review", "Review & post"], ["recon", "Reconciliation"]].map(([v, l]) =>
          <TabsTrigger key={v} value={v} className="px-4 py-2" data-testid={`own-bank-tab-${v}`}>{l}</TabsTrigger>)}</TabsList>
        <TabsContent value="upload" className="mt-4"><BankUpload bid={bid} ro={ro} bankLedgers={p.bank_ledgers} onPick={(id, t) => { setSid(id); setTab(t === "recon" ? "recon" : "review"); }} onChange={load} /></TabsContent>
        <TabsContent value="review" className="mt-4"><BankReview bid={bid} ro={ro} sid={sid} setSid={setSid} onChange={load} /></TabsContent>
        <TabsContent value="recon" className="mt-4"><BankReconcile bid={bid} ro={ro} sid={sid} setSid={setSid} /></TabsContent>
      </Tabs>
    </div>
  );
};
