import { useState } from "react";
import { toast } from "sonner";
import { BadgeCheck, Receipt } from "lucide-react";
import { api, errMsg } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

const sel = "h-9 rounded-md border bg-white px-2 text-sm";
const ITC = { eligible: "ITC eligible", blocked: "ITC blocked (Sec 17(5))", check: "Check ITC", not_applicable: "No ITC" };

export const GstPanel = ({ bid, e, onDone }) => {
  const g0 = e.gst;
  const [g, setG] = useState(g0 ? { supply: g0.supply || "none", itc: g0.itc || "not_applicable", hsn: g0.hsn || "", rcm: !!g0.rcm } : null);
  if (!g0 || !g) return null;
  const confirm = async () => {
    try { await api.put(`/ca/clients/${bid}/ai/entries/${e.id}/gst`, g); toast.success("GST treatment confirmed"); onDone?.(); } catch (x) { toast.error(errMsg(x)); }
  };
  return (
    <div className="rounded-md border border-sky-200 bg-sky-50/60 p-3 space-y-2 text-sm" data-testid="ai-gst-panel">
      <div className="flex items-center gap-2 font-semibold"><Receipt className="h-4 w-4 text-sky-700" />GST suggestion{g0.rate ? ` · ${g0.rate}%` : ""}
        {g0.confirmed && <span className="ml-auto inline-flex items-center gap-1 text-xs text-emerald-700" data-testid="ai-gst-confirmed"><BadgeCheck className="h-4 w-4" />Confirmed by {g0.confirmed_by}</span>}</div>
      <div className="flex flex-wrap gap-2">
        <select className={sel} value={g.supply} onChange={(x) => setG({ ...g, supply: x.target.value })} data-testid="ai-gst-supply"><option value="intra">CGST + SGST (same state)</option><option value="inter">IGST (other state)</option><option value="none">No GST</option></select>
        <select className={sel} value={g.itc} onChange={(x) => setG({ ...g, itc: x.target.value })} data-testid="ai-gst-itc">{Object.entries(ITC).map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select>
        <Input className="h-9 w-32" placeholder="HSN / SAC" value={g.hsn} onChange={(x) => setG({ ...g, hsn: x.target.value })} data-testid="ai-gst-hsn" />
        <label className="flex items-center gap-1"><input type="checkbox" checked={g.rcm} onChange={(x) => setG({ ...g, rcm: x.target.checked })} data-testid="ai-gst-rcm" />Reverse charge</label>
      </div>
      {g0.itc_reason && <div className="text-xs text-slate-600" data-testid="ai-gst-itc-reason">{g0.itc_reason}</div>}
      {g0.rcm_reason && <div className="text-xs text-slate-600">{g0.rcm_reason}</div>}
      {(g0.notes || []).map((n) => <div key={n} className="text-xs text-amber-800">{n}</div>)}
      {g.itc === "blocked" && <div className="text-xs text-slate-600">Blocked ITC: the GST will be added to the expense instead of input tax when posted.</div>}
      <Button size="sm" variant="outline" onClick={confirm} data-testid="ai-gst-confirm">{g0.confirmed ? "Update GST" : "Confirm GST"}</Button>
    </div>
  );
};
