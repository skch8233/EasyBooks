import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { api, errMsg } from "@/lib/api";
import { dmy } from "@/lib/format";
import { Button } from "@/components/ui/button";

const TONE = { pending: "bg-amber-50 text-amber-700", converted: "bg-emerald-50 text-emerald-700", reversed: "bg-red-50 text-red-700" };

export const SuperReferrals = () => {
  const [rows, setRows] = useState([]);
  const [st, setSt] = useState("");
  const load = useCallback(() => api.get("/super/share-earn/referrals", { params: st ? { status: st } : {} }).then((r) => setRows(r.data)).catch((e) => toast.error(errMsg(e))), [st]);
  useEffect(() => { load(); }, [load]);
  const reverse = async (r) => {
    const reason = window.prompt(`Reverse the 100-credit reward for ${r.referred_email}? Reason (refund / dispute):`);
    if (!reason || reason.trim().length < 3) return;
    try { await api.post(`/super/share-earn/referrals/${r.id}/reverse`, { reason }); toast.success("Reward reversed"); load(); } catch (e) { toast.error(errMsg(e)); }
  };
  return (
    <div className="rounded-xl border bg-white" data-testid="se-admin-referrals">
      <div className="flex flex-wrap items-center gap-2 border-b p-4"><h2 className="font-heading text-lg font-bold mr-auto">Referrals</h2>
        {[["", "All"], ["pending", "Pending"], ["converted", "Rewarded"], ["reversed", "Reversed"]].map(([k, l]) =>
          <button key={k || "all"} onClick={() => setSt(k)} className={`rounded-full border px-3 py-1 text-sm transition-colors ${st === k ? "bg-primary text-white border-primary" : ""}`} data-testid={`se-admin-ref-filter-${k || "all"}`}>{l}</button>)}</div>
      <div className="overflow-x-auto"><table className="w-full eb-table text-sm">
        <thead><tr><th>Referrer</th><th>Code</th><th>Referred</th><th>Channel</th><th>Joined</th><th>Status</th><th>Paid via</th><th /></tr></thead>
        <tbody>{!rows.length && <tr><td colSpan={8} className="py-6 text-center text-slate-500">No referrals.</td></tr>}
          {rows.map((r) => <tr key={r.id} data-testid={`se-admin-ref-${r.referred_email}`}>
            <td>{r.referrer?.name}<div className="text-xs text-slate-500">{r.referrer?.email}</div></td><td className="font-mono">{r.code}</td>
            <td>{r.referred_name}<div className="text-xs text-slate-500">{r.referred_email}</div></td><td className="capitalize">{r.channel}</td><td>{dmy(r.created_at)}</td>
            <td><span className={`rounded-full px-2 py-0.5 text-xs font-semibold ${TONE[r.status]}`}>{r.status}</span>{r.reversed && <div className="text-[11px] text-red-600">{r.reversed.reason}</div>}</td>
            <td className="text-xs">{r.conversion ? `${r.conversion.source} · ${dmy(r.converted_at)}` : "-"}</td>
            <td>{r.status === "converted" && <Button size="sm" variant="outline" className="text-red-600" onClick={() => reverse(r)} data-testid={`se-admin-reverse-${r.referred_email}`}>Reverse (refund)</Button>}</td></tr>)}</tbody></table></div>
    </div>
  );
};
