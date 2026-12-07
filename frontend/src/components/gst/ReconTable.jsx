import { useState } from "react";
import { toast } from "sonner";
import { api, errMsg } from "@/lib/api";
import { amt, dmy } from "@/lib/format";
import { STATUS } from "./ReconSummary";
import { RowActions } from "./RowActions";

const Doc = ({ d, books }) => !d ? <span className="text-xs text-slate-400">—</span> : (
  <div className="text-xs"><div className="font-mono">{d.num || (books ? "no ref" : "")}{books && <span className="ml-1 text-slate-400">{d.voucher_no}</span>}</div>
    <div className="text-slate-500">{dmy(d.date)} · ₹ {amt(d.taxable)} + {amt(d.tax)}</div></div>
);

export const ReconTable = ({ base, run, ro, setRun }) => {
  const [f, setF] = useState("open");
  const rows = run.rows.filter((r) => f === "all" || (f === "open" ? r.status !== "matched" && !r.accepted : r.status === f));
  const call = async (path, body, msg) => {
    try { const { data } = await api.post(`${base}/runs/${run.id}/${path}`, body); if (data.rows) setRun(data); else setRun((await api.get(`${base}/runs/${run.id}`)).data); toast.success(msg); }
    catch (e) { toast.error(errMsg(e)); }
  };
  return (
    <section className="rounded-xl border bg-white" data-testid="recon-table">
      <div className="flex flex-wrap gap-2 p-4 border-b">{[["open", "Needs action"], ["all", "All"], ...Object.entries(STATUS).map(([k, [l]]) => [k, l])].map(([k, l]) =>
        <button key={k} onClick={() => setF(k)} data-testid={`recon-filter-${k}`} className={`rounded-full border px-3 py-1 text-sm transition-colors ${f === k ? "bg-primary text-white border-primary" : "bg-white hover:bg-slate-50"}`}>{l}</button>)}</div>
      <div className="overflow-x-auto"><table className="w-full eb-table min-w-[1000px]">
        <thead><tr><th>Supplier</th><th>Status</th><th>GSTR-{run.kind}</th><th>Books</th><th className="!text-right">Tax diff</th><th>Notes</th><th /></tr></thead>
        <tbody>
          {!rows.length && <tr><td colSpan={7} className="py-8 text-center text-slate-500" data-testid="recon-rows-empty">Nothing to show.</td></tr>}
          {rows.map((r) => { const d = r.portal || r.books; const [l, c] = STATUS[r.status]; return (
            <tr key={r.key} className="align-top" data-testid={`recon-row-${r.key}`}>
              <td><div className="font-medium">{d.name || "-"}{r.flagged && <span className="ml-1 rounded bg-red-50 px-1.5 text-[10px] font-bold text-red-600">FLAGGED</span>}</div><div className="font-mono text-xs text-slate-500">{d.gstin || "no GSTIN"}</div></td>
              <td><span className={`rounded-full px-2 py-0.5 text-xs font-semibold ${c}`} data-testid={`recon-status-${r.key}`}>{l}</span>
                {r.manual && <div className="text-[10px] text-slate-500 mt-1">manual link</div>}
                {r.accepted && <div className="text-[10px] font-semibold text-emerald-700 mt-1" data-testid={`recon-accepted-${r.key}`}>Accepted by {r.accepted.by}</div>}
                {r.draft && <div className="text-[10px] font-semibold text-amber-700 mt-1" data-testid={`recon-draft-${r.key}`}>{r.draft.action === "hold" ? "ITC hold" : "Bill"} {r.draft.status}{r.draft.voucher_no ? ` · ${r.draft.voucher_no}` : ""}</div>}</td>
              <td><Doc d={r.portal} /></td><td><Doc d={r.books} books /></td>
              <td className={`text-right num text-sm ${r.diff.tax > 0 ? "text-red-600" : ""}`}>{r.portal && r.books ? amt(r.diff.tax) : ""}</td>
              <td className="text-xs text-slate-600 max-w-[260px]">{r.reasons.map((w, i) => <div key={i}>{w}</div>)}{r.accepted?.note && <div className="italic">“{r.accepted.note}”</div>}</td>
              <td className="text-right">{!ro && <RowActions base={base} run={run} r={r} call={call} />}</td>
            </tr>); })}
        </tbody></table></div>
    </section>
  );
};
