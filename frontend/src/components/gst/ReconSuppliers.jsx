import { toast } from "sonner";
import { Flag } from "lucide-react";
import { api, errMsg } from "@/lib/api";
import { amt } from "@/lib/format";
import { Button } from "@/components/ui/button";

export const ReconSuppliers = ({ base, run, ro, reload }) => {
  const flag = async (s) => {
    const note = s.flagged ? "" : window.prompt(`Flag ${s.name} for follow-up. Note (optional):`, "");
    if (note === null) return;
    try { await api.post(`${base}/flags`, { gstin: s.gstin, flagged: !s.flagged, note }); toast.success(s.flagged ? "Flag removed" : "Supplier flagged"); reload(); } catch (e) { toast.error(errMsg(e)); }
  };
  return (
    <section className="rounded-xl border bg-white" data-testid="recon-suppliers">
      <h2 className="font-heading text-lg font-bold p-4 border-b">Supplier-wise summary</h2>
      <div className="overflow-x-auto"><table className="w-full eb-table min-w-[900px]">
        <thead><tr><th>Supplier</th><th className="!text-right">Portal tax</th><th className="!text-right">Books tax</th><th className="!text-right">Difference</th><th>Matched</th><th>Mismatch</th><th>Missing in books</th><th>Not in portal</th><th>Dup.</th><th /></tr></thead>
        <tbody>{run.suppliers.map((s) => <tr key={s.gstin || s.name} data-testid={`recon-sup-${s.gstin || "none"}`}>
          <td><div className="font-medium">{s.name}{s.flagged && <span className="ml-1 rounded bg-red-50 px-1.5 text-[10px] font-bold text-red-600">FLAGGED</span>}</div><div className="font-mono text-xs text-slate-500">{s.gstin || "no GSTIN"}</div></td>
          <td className="text-right num">{amt(s.portal_tax)}</td><td className="text-right num">{amt(s.books_tax)}</td>
          <td className={`text-right num ${s.difference > 0 ? "text-red-600" : ""}`}>{amt(s.difference)}</td>
          <td>{s.matched}</td><td>{s.mismatch}</td><td>{s.missing_in_books}</td><td>{s.missing_in_portal}</td><td>{s.duplicate}</td>
          <td className="text-right">{!ro && s.gstin && <Button size="sm" variant="outline" className={s.flagged ? "text-red-600" : ""} onClick={() => flag(s)} data-testid={`recon-flag-${s.gstin}`}>
            <Flag className="h-3.5 w-3.5 mr-1" />{s.flagged ? "Unflag" : "Flag"}</Button>}</td></tr>)}</tbody></table></div>
    </section>
  );
};
