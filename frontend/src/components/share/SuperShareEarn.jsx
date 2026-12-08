import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { AlertTriangle } from "lucide-react";
import { api, errMsg } from "@/lib/api";
import { dmy } from "@/lib/format";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { ClaimDialog } from "@/components/share/ClaimDialog";
import { CLAIM_LABEL, claimTone } from "@/components/share/History";
import { SuperReferrals } from "@/components/share/SuperReferrals";

const dt = (s) => (s ? `${dmy(s)} ${s.slice(11, 16)}` : "-");
const HEAD = ["Request ID", "User", "Membership ID", "Email", "Mobile", "Credits available", "Credits requested", "Payable", "Account holder", "Bank", "Account no.", "IFSC", "Branch",
  "Bank verification", "Requested", "48-hour deadline", "Status", "UTR", "Paid on", "Handled by"];
const F0 = { status: "", q: "", member: "", date_from: "", date_to: "", min_amount: "", max_amount: "" };

const MinConfig = ({ value, onSaved }) => {
  const [v, setV] = useState(value);
  useEffect(() => setV(value), [value]);
  const save = async () => { try { await api.put("/super/share-earn/config", { min_redeem_credits: Number(v) }); toast.success("Minimum updated"); onSaved(); } catch (e) { toast.error(errMsg(e)); } };
  return <div className="flex items-center gap-2 text-sm">Minimum redeem <Input className="h-9 w-24 font-mono" value={v} onChange={(e) => setV(e.target.value.replace(/\D/g, ""))} data-testid="se-admin-min-input" /> credits
    <Button size="sm" variant="outline" disabled={!v || Number(v) === value} onClick={save} data-testid="se-admin-min-save">Save</Button></div>;
};

export const SuperShareEarn = () => {
  const [f, setF] = useState(F0);
  const [d, setD] = useState(null);
  const [open, setOpen] = useState(null);
  const load = useCallback(() => api.get("/super/share-earn/claims", { params: Object.fromEntries(Object.entries(f).filter(([, v]) => v)) }).then((r) => setD(r.data)).catch((e) => toast.error(errMsg(e))), [f]);
  useEffect(() => { const t = setTimeout(load, 250); return () => clearTimeout(t); }, [load]);
  const inp = (k, ph, w = "w-40", type = "text") => <Input type={type} className={`h-9 ${w}`} placeholder={ph} value={f[k]} onChange={(e) => setF({ ...f, [k]: e.target.value })} data-testid={`se-admin-filter-${k}`} />;
  return (
    <div className="space-y-5" data-testid="super-share-earn">
      <div className="rounded-xl border bg-white">
        <div className="flex flex-wrap items-center gap-3 border-b p-4"><h2 className="font-heading text-lg font-bold mr-auto">SHARE & EARN – CREDIT CLAIMS & PAYOUT MANAGEMENT</h2>{d && <MinConfig value={d.min_redeem_credits} onSaved={load} />}</div>
        {d?.overdue > 0 && <button onClick={() => setF({ ...F0, status: "overdue" })} className="flex w-full items-center gap-2 bg-red-50 px-4 py-2 text-sm font-medium text-red-700" data-testid="se-admin-overdue-alert">
          <AlertTriangle className="h-4 w-4" />{d.overdue} claim{d.overdue > 1 ? "s are" : " is"} past the 48-hour deadline - show</button>}
        <div className="flex flex-wrap items-center gap-2 border-b p-4">
          <select className="h-9 rounded-md border bg-white px-2 text-sm" value={f.status} onChange={(e) => setF({ ...f, status: e.target.value })} data-testid="se-admin-filter-status">
            <option value="">All statuses</option>{Object.entries(CLAIM_LABEL).map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select>
          {inp("q", "User / email / mobile / ID", "w-56")}{inp("member", "Membership ID")}{inp("date_from", "", "w-40", "date")}{inp("date_to", "", "w-40", "date")}
          {inp("min_amount", "Min ₹", "w-24")}{inp("max_amount", "Max ₹", "w-24")}
          <Button size="sm" variant="ghost" onClick={() => setF(F0)} data-testid="se-admin-filter-clear">Clear</Button>
        </div>
        <div className="overflow-x-auto"><table className="w-full eb-table min-w-[2200px] text-sm">
          <thead><tr>{HEAD.map((h, i) => <th key={h}><span className="text-slate-400 mr-1">{i + 1}</span>{h}</th>)}<th /></tr></thead>
          <tbody>{d && !d.claims.length && <tr><td colSpan={21} className="py-8 text-center text-slate-500" data-testid="se-admin-empty">No claims.</td></tr>}
            {(d?.claims || []).map((c) => <tr key={c.id} className={c.overdue ? "bg-red-50/40" : ""} data-testid={`se-admin-row-${c.number}`}>
              <td className="font-mono text-xs">{c.number}</td><td>{c.user_name}</td><td className="font-mono text-xs">{c.member_no}</td><td className="text-xs">{c.email}</td><td className="font-mono text-xs">{c.mobile || "-"}</td>
              <td className="font-mono text-right">{c.available_at_request}</td><td className="font-mono text-right">{c.credits}</td><td className="font-mono text-right">₹{c.amount.toLocaleString("en-IN")}</td>
              <td>{c.bank.holder}</td><td>{c.bank.bank_name}</td><td className="font-mono">{c.bank.account_masked}</td><td className="font-mono">{c.bank.ifsc}</td><td>{c.bank.branch || "-"}</td>
              <td className="capitalize">{c.bank_verification}</td><td className="whitespace-nowrap">{dt(c.requested_at)}</td><td className={`whitespace-nowrap ${c.overdue ? "text-red-600 font-semibold" : ""}`}>{dt(c.deadline)}</td>
              <td><span className={`rounded-full px-2 py-0.5 text-xs font-semibold whitespace-nowrap ${claimTone(c.display_status)}`}>{CLAIM_LABEL[c.display_status]}</span></td>
              <td className="font-mono text-xs">{c.utr || "-"}</td><td>{c.paid_on ? dmy(c.paid_on) : "-"}</td><td className="text-xs">{c.handled_by || "-"}</td>
              <td><Button size="sm" onClick={() => setOpen(c.id)} data-testid={`se-admin-view-${c.number}`}>View claim</Button></td></tr>)}</tbody></table></div>
      </div>
      <SuperReferrals />
      {open && <ClaimDialog id={open} onClose={() => setOpen(null)} onChanged={load} />}
    </div>
  );
};
