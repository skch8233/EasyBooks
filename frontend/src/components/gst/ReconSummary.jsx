import { amt } from "@/lib/format";

export const STATUS = {
  matched: ["Matched", "bg-emerald-50 text-emerald-700"], mismatch: ["Mismatch", "bg-amber-50 text-amber-700"],
  missing_in_books: ["Missing in books", "bg-sky-50 text-sky-700"], missing_in_portal: ["Not in portal", "bg-red-50 text-red-700"], duplicate: ["Duplicate", "bg-violet-50 text-violet-700"],
};

const CARDS = [["portal_itc", "ITC available in portal"], ["books_itc", "ITC claimed in books"], ["matched_itc", "Matched ITC"],
  ["to_hold", "To reverse / hold"], ["held_itc", "Held (approved)"], ["claimable_not_booked", "In portal, not booked"]];

export const ReconSummary = ({ run }) => (
  <div className="space-y-3" data-testid="recon-summary">
    <div className="grid gap-3 grid-cols-2 md:grid-cols-6">{CARDS.map(([k, l]) =>
      <div key={k} className={`rounded-lg border bg-white px-4 py-3 ${k === "to_hold" && run.itc[k] > 0 ? "border-red-200" : ""}`}>
        <div className="text-[11px] uppercase tracking-wide text-slate-500">{l}</div>
        <div className={`mt-1 font-semibold num ${k === "to_hold" && run.itc[k] > 0 ? "text-red-600" : ""}`} data-testid={`recon-itc-${k}`}>₹ {amt(run.itc[k])}</div></div>)}</div>
    <div className="flex flex-wrap gap-2 text-xs">{Object.entries(STATUS).map(([k, [l, c]]) =>
      <span key={k} className={`rounded-full px-2.5 py-1 font-semibold ${c}`} data-testid={`recon-count-${k}`}>{l}: {run.counts[k]}</span>)}
      {run.itc.portal_ineligible !== 0 && <span className="rounded-full bg-slate-100 px-2.5 py-1 text-slate-600">Ineligible ITC in portal: ₹ {amt(run.itc.portal_ineligible)}</span>}</div>
  </div>
);
