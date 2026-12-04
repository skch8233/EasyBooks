import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { toast } from "sonner";
import { Factory } from "lucide-react";
import { api, errMsg } from "@/lib/api";
import { useApp } from "@/context/AppContext";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/industry/common";

export const newReq = () => (window.crypto?.randomUUID ? window.crypto.randomUUID() : `${Date.now()}-${Math.random()}`);

export const Status = ({ s }) => {
  const c = { planned: "bg-slate-100 text-slate-700", in_progress: "bg-amber-50 text-amber-700", completed: "bg-emerald-50 text-emerald-700", closed: "bg-sky-50 text-sky-700",
    cancelled: "bg-red-50 text-red-700", with_job_worker: "bg-amber-50 text-amber-700", received: "bg-emerald-50 text-emerald-700", draft: "bg-slate-100 text-slate-700", ordered: "bg-emerald-50 text-emerald-700" }[s] || "bg-slate-100";
  return <span className={`rounded-full px-2 py-0.5 text-xs font-medium whitespace-nowrap ${c}`} data-testid="mfg-status">{String(s).replace(/_/g, " ")}</span>;
};

export const Kpi = ({ label, value, testid, tone = "" }) => (
  <Card className="p-4"><div className="text-[11px] uppercase tracking-wide text-slate-500">{label}</div><div className={`num text-xl font-semibold mt-1 ${tone}`} data-testid={testid}>{value}</div></Card>
);

export const AddonCard = () => {
  const { industry, loadIndustry, isAdmin } = useApp();
  const [busy, setBusy] = useState(false);
  const [st, setSt] = useState(null);
  useEffect(() => { api.get("/mfg/status").then((r) => setSt(r.data)).catch(() => setSt(null)); }, []);
  const on = async () => {
    setBusy(true);
    try { await api.post("/mfg/addon", { enable: true }); toast.success("Manufacturing switched on"); await loadIndustry(); }
    catch (e) { toast.error(errMsg(e)); } finally { setBusy(false); }
  };
  return (
    <Card className="max-w-2xl space-y-3" data-testid="mfg-addon-card">
      <div className="flex items-center gap-3"><div className="h-10 w-10 rounded-lg bg-emerald-50 flex items-center justify-center"><Factory className="h-5 w-5 text-emerald-700" /></div>
        <div><div className="font-heading text-lg font-bold">Manufacturing add-on</div><div className="text-sm text-slate-500">₹15,000 + GST per year, added to your current plan</div></div></div>
      <p className="text-sm text-slate-600">BOM, production planning with material requirements, production orders, WIP, job work, quality control and scrap, with automatic costing that flows into your stock and final accounts.</p>
      {industry?.industry_mode === "billing" ? <p className="text-sm text-amber-700">Manufacturing needs a full-accounting plan. Billing Only plans can't add it.</p> :
        !isAdmin ? <p className="text-sm text-slate-500">Ask your admin to switch it on.</p> :
        st?.can_self_enable ? <div className="flex flex-wrap gap-2"><Button onClick={on} disabled={busy} data-testid="mfg-addon-enable">Switch on (free during trial)</Button>
          <Link to="/subscription"><Button variant="outline" data-testid="mfg-addon-subscription">See plans</Button></Link></div>
        : <div className="space-y-2" data-testid="mfg-addon-paid"><p className="text-sm text-slate-600">To add Manufacturing to your paid plan, contact us. Our team switches it on as soon as the ₹15,000 + GST payment is received.</p>
          <div className="flex flex-wrap gap-2"><a href="mailto:support@hannusoft.com?subject=Manufacturing%20add-on" data-testid="mfg-addon-email"><Button>Email support</Button></a>
            <a href="https://wa.me/?text=I%20want%20the%20EASYTALLY%20BOOKS%20Manufacturing%20add-on" target="_blank" rel="noreferrer" data-testid="mfg-addon-whatsapp"><Button variant="outline">WhatsApp us</Button></a></div></div>
}
    </Card>
  );
};

export const MfgGate = ({ children }) => {
  const { industry } = useApp();
  if (!industry) return <div className="text-slate-500">Loading...</div>;
  return industry.mfg ? children : <AddonCard />;
};
