import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { toast } from "sonner";
import { ArrowLeft, Banknote, BarChart3, BookOpen, FileSpreadsheet, LogIn, Scale, Sparkles, Landmark } from "lucide-react";
import { api, errMsg } from "@/lib/api";
import { useApp } from "@/context/AppContext";
import { Button } from "@/components/ui/button";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { BankUpload } from "@/components/ca/BankUpload";
import { BankReview } from "@/components/ca/BankReview";
import { BankReconcile } from "@/components/ca/BankReconcile";
import { ClientLedgers } from "@/components/ca/ClientLedgers";
import { AiAssistant } from "@/components/ai/AiAssistant";
import { ClientReports } from "@/components/ca/ClientReports";
import { GstRecon } from "@/components/gst/GstRecon";

const Fact = ({ l, v, t }) => <div className="rounded-lg border bg-white px-4 py-3"><div className="text-[11px] uppercase tracking-wide text-slate-500">{l}</div><div className="mt-1 font-semibold" data-testid={t}>{v === "" || v == null ? "-" : v}</div></div>;

export default function ClientProfile() {
  const { bid } = useParams();
  const { switchBusiness } = useApp();
  const nav = useNavigate();
  const [p, setP] = useState(null);
  const [tab, setTab] = useState("ai");
  const [sid, setSid] = useState(null);
  const load = useCallback(() => api.get(`/ca/clients/${bid}/profile`).then((r) => setP(r.data)).catch((e) => { toast.error(errMsg(e)); nav("/ca"); }), [bid, nav]);
  useEffect(() => { load(); }, [load]);
  const open = async (to) => { try { await switchBusiness(bid); nav(to); } catch (e) { toast.error(errMsg(e)); } };
  const pick = (id, t) => { setSid(id); setTab(t); };
  if (!p) return <div className="text-slate-500">Loading client...</div>;
  const ro = p.role === "viewer";
  return (
    <div className="space-y-6" data-testid="ca-client-profile">
      <div className="flex flex-wrap items-start gap-3">
        <div className="mr-auto">
          <Link to="/ca" className="inline-flex items-center gap-1 text-sm text-slate-500 hover:text-slate-800" data-testid="client-profile-back"><ArrowLeft className="h-4 w-4" />CA Clients</Link>
          <h1 className="font-heading text-3xl font-extrabold tracking-tight mt-1" data-testid="client-profile-name">{p.name}</h1>
          <p className="text-slate-500 text-sm">Client profile · Smart Accounting, bank statements, review, ledgers, bank and GSTR-2A/2B reconciliation, and reports</p>
        </div>
        <Button variant="outline" onClick={() => open("/")} data-testid="client-open-books"><LogIn className="h-4 w-4 mr-1" />Open books</Button>
        <Button variant="outline" onClick={() => open("/final-accounts")} data-testid="client-open-final"><FileSpreadsheet className="h-4 w-4 mr-1" />Final accounts</Button>
      </div>
      <div className="grid gap-3 grid-cols-2 md:grid-cols-6">
        <Fact l="Type" v={p.business_type} t="client-type" /><Fact l="GSTIN" v={p.gstin} t="client-gstin" /><Fact l="Financial year" v={p.fy} t="client-fy" />
        <Fact l="Vouchers" v={p.vouchers} t="client-vouchers" /><Fact l="Statements" v={p.statements} t="client-statements" /><Fact l="Waiting for review" v={p.pending_review} t="client-pending" />
      </div>
      <Tabs value={tab} onValueChange={setTab}>
        <TabsList className="h-auto bg-slate-100 p-1 flex-wrap">
          {[["ai", "Smart Accounting Assistant", Sparkles], ["bank", "Bank Statement Upload", Banknote], ["review", "Review & post", BookOpen], ["ledgers", "Ledgers & rules", BookOpen], ["recon", "Reconciliation", Scale], ["gst2b", "GSTR-2A/2B", Landmark], ["reports", "Reports & sharing", BarChart3]].map(([v, l, I]) =>
            <TabsTrigger key={v} value={v} className="px-4 py-2" data-testid={`client-tab-${v}`}><I className="h-4 w-4 mr-1.5" />{l}</TabsTrigger>)}
        </TabsList>
        <TabsContent value="ai" className="mt-5"><AiAssistant bid={bid} ro={ro} role={p.role} openBooks={open} toBank={(t) => setTab(t || "bank")} /></TabsContent>
        <TabsContent value="bank" className="mt-5"><BankUpload bid={bid} ro={ro} bankLedgers={p.bank_ledgers} onPick={pick} onChange={load} /></TabsContent>
        <TabsContent value="review" className="mt-5"><BankReview bid={bid} ro={ro} sid={sid} setSid={setSid} onChange={load} /></TabsContent>
        <TabsContent value="ledgers" className="mt-5"><ClientLedgers bid={bid} ro={ro} /></TabsContent>
        <TabsContent value="reports" className="mt-5"><ClientReports bid={bid} ro={ro} /></TabsContent>
        <TabsContent value="gst2b" className="mt-5"><GstRecon bid={bid} ro={ro} company={p.name} /></TabsContent>
        <TabsContent value="recon" className="mt-5"><BankReconcile bid={bid} ro={ro} sid={sid} setSid={setSid} /></TabsContent>
      </Tabs>
    </div>
  );
}
