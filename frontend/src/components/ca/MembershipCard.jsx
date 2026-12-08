import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { BadgeCheck } from "lucide-react";
import { api, errMsg } from "@/lib/api";
import { dmy } from "@/lib/format";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

export const STATE = { trial: ["Free trial", "bg-sky-50 text-sky-700"], trial_expired: ["Trial ended", "bg-red-50 text-red-700"], paid: ["Paid", "bg-emerald-50 text-emerald-700"],
  free5y: ["5-year free", "bg-violet-50 text-violet-700"], expired: ["Expired", "bg-red-50 text-red-700"], offline: ["Offline only", "bg-slate-100 text-slate-600"] };

export const MembershipCard = ({ isAdmin }) => {
  const [m, setM] = useState(undefined);
  const [icai, setIcai] = useState("");
  const load = useCallback(() => api.get("/ca/membership").then((r) => setM(r.data.membership)).catch(() => setM(null)), []);
  useEffect(() => { load(); }, [load]);
  if (!m) return null;
  const [l, c] = STATE[m.state];
  const fy = m.five_year || {};
  const ends = m.state === "trial" ? m.trial_ends : m.subscription_ends;
  const apply = async () => {
    try { await api.post("/ca/membership/five-year-apply", { icai_no: icai.trim() }); toast.success("Application sent. Super Admin will verify your ICAI membership number."); load(); } catch (e) { toast.error(errMsg(e)); }
  };
  return (
    <div className="rounded-xl border bg-white p-5 space-y-4" data-testid="ca-membership-card">
      <div className="flex flex-wrap items-center gap-3">
        <BadgeCheck className="h-5 w-5 text-primary" />
        <div className="mr-auto"><div className="font-heading font-bold">CA Membership <span className="font-mono" data-testid="ca-membership-number">{m.number}</span></div>
          <div className="text-sm text-slate-500">One {m.state === "trial" ? "30-day free trial" : "subscription"} covers your firm and all {m.clients} client{m.clients === 1 ? "" : "s"}. Adding or re-creating clients never starts a new trial.</div></div>
        <span className={`rounded-full px-3 py-1 text-sm font-semibold ${c}`} data-testid="ca-membership-state">{l}{ends && ["trial", "paid", "free5y"].includes(m.state) ? ` · until ${dmy(ends)} (${m.days_left} days)` : ""}</span>
      </div>
      <div className="rounded-lg bg-slate-50 p-4 text-sm" data-testid="ca-five-year">
        {fy.status === "granted" && <span className="font-medium text-violet-700">5-year free plan active until {dmy(fy.ends)} · ICAI {fy.icai_no}</span>}
        {fy.status === "applied" && <span data-testid="ca-five-year-applied">5-year free plan applied with ICAI no. {fy.icai_no} on {dmy(fy.applied_at)} · waiting for Super Admin verification.</span>}
        {fy.status === "revoked" && <span className="text-red-700" data-testid="ca-five-year-revoked">The 5-year free plan was revoked{fy.note ? `: ${fy.note}` : ""}. ICAI no. {fy.icai_no} has already used its one-time benefit.</span>}
        {["none", "rejected", undefined].includes(fy.status) && <div className="space-y-2">
          {fy.status === "rejected" && <div className="text-red-700" data-testid="ca-five-year-rejected">Previous application rejected: {fy.note}</div>}
          <div><b>5-year free plan for CAs:</b> enter your ICAI membership number. Super Admin verifies it and turns on 5 years free for your firm and all clients. One benefit per membership number.</div>
          {isAdmin && <div className="flex flex-wrap gap-2"><Input className="w-44 bg-white" inputMode="numeric" maxLength={6} placeholder="6-digit ICAI no." value={icai} onChange={(e) => setIcai(e.target.value.replace(/\D/g, ""))} data-testid="ca-five-year-icai" />
            <Button onClick={apply} disabled={icai.length !== 6} data-testid="ca-five-year-apply">Apply</Button></div>}
        </div>}
      </div>
    </div>
  );
};
