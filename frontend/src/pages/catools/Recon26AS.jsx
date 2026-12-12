import { useCallback, useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { Upload } from "lucide-react";
import { api, errMsg } from "@/lib/api";
import { useApp } from "@/context/AppContext";
import { Button } from "@/components/ui/button";
import { ToolHead, inr, useFyCode } from "@/components/catools/common";
import { dmy } from "@/lib/format";

const TONE = { matched: ["Matched", "bg-emerald-50 text-emerald-700"], mismatch: ["Mismatch", "bg-red-50 text-red-700"], only_26as: ["Only in 26AS", "bg-amber-50 text-amber-700"] };

export default function Recon26AS() {
  const { canWrite } = useApp();
  const fy = useFyCode();
  const [d, setD] = useState(null);
  const [busy, setBusy] = useState(false);
  const ref = useRef();
  const load = useCallback(() => api.get("/ca-tools/26as", { params: { fy } }).then((r) => setD(r.data)).catch((e) => toast.error(errMsg(e))), [fy]);
  useEffect(() => { load(); }, [load]);
  const upload = async (file) => {
    if (!file) return;
    setBusy(true);
    const fd = new FormData(); fd.append("file", file);
    try { const r = await api.post("/ca-tools/26as/import", fd, { params: { fy } }); setD(r.data); toast.success(`${r.data.rows.length} deductor(s) imported`); }
    catch (e) { toast.error(errMsg(e)); } finally { setBusy(false); ref.current.value = ""; }
  };
  const s = d?.summary;
  return (
    <div className="space-y-6" data-testid="ca-26as-page">
      <ToolHead title="26AS / AIS reconciliation" sub={`FY ${fy}. Download Form 26AS from TRACES (View Form 26AS → Export as Text) or the AIS/26AS Excel/CSV, upload it here, and TDS is matched deductor by deductor with the TDS Receivable entries in the books - by TAN first, then by name.`}>
        <input ref={ref} type="file" accept=".txt,.csv,.xlsx,.xls" className="hidden" onChange={(e) => upload(e.target.files[0])} data-testid="26as-file-input" />
        {canWrite && <Button disabled={busy} onClick={() => ref.current.click()} data-testid="26as-upload-button"><Upload className="h-4 w-4 mr-1" />{busy ? "Reading..." : "Upload 26AS / AIS file"}</Button>}
      </ToolHead>
      {d && !d.imported && <div className="rounded-xl border border-dashed bg-white p-8 text-center text-slate-500" data-testid="26as-empty">No file imported for FY {fy} yet.</div>}
      {s && <div className="grid grid-cols-2 gap-3 md:grid-cols-6" data-testid="26as-summary">
        {[["TDS as per 26AS", inr(s.tds_26as)], ["TDS as per books", inr(s.tds_books)], ["Matched", s.matched], ["Mismatch", s.mismatch], ["Only in 26AS", s.only_26as], ["Only in books", s.only_books]].map(([l, v]) =>
          <div key={l} className="rounded-xl border bg-white px-4 py-3"><div className="text-xs uppercase text-slate-500">{l}</div><div className="font-mono font-bold">{v}</div></div>)}</div>}
      {d?.imported && <p className="text-xs text-slate-500">File {d.imported.file} imported {dmy(d.imported.at)}</p>}
      {d?.rows?.length > 0 && <div className="rounded-xl border bg-white overflow-x-auto"><table className="w-full eb-table text-sm">
        <thead><tr><th>Deductor (26AS)</th><th>TAN</th><th className="text-right">Credited</th><th className="text-right">TDS 26AS</th><th>Books ledger</th><th className="text-right">TDS books</th><th className="text-right">Difference</th><th>Status</th></tr></thead>
        <tbody>{d.rows.map((r) => <tr key={r.tan} data-testid={`26as-row-${r.tan}`}><td>{r.deductor}</td><td className="font-mono text-xs">{r.tan}</td><td className="text-right font-mono">{inr(r.amount)}</td>
          <td className="text-right font-mono">{inr(r.tds)}</td><td>{r.books_ledger || "-"}</td><td className="text-right font-mono">{inr(r.books_tds)}</td>
          <td className={`text-right font-mono ${Math.abs(r.diff_tds) > 1 ? "text-red-600" : ""}`}>{inr(r.diff_tds)}</td>
          <td><span className={`rounded-full px-2 py-0.5 text-xs font-semibold ${TONE[r.status][1]}`}>{TONE[r.status][0]}</span></td></tr>)}</tbody></table></div>}
      {d?.imported && d.books_only?.length > 0 && <div className="rounded-xl border bg-white"><div className="border-b px-4 py-2 font-semibold text-sm">TDS in the books but not in 26AS ({d.books_only.length})</div>
        <table className="w-full eb-table text-sm"><tbody>{d.books_only.map((b) => <tr key={b.ledger} data-testid="26as-books-only-row"><td>{b.ledger}</td><td className="text-right font-mono">{inr(b.tds)}</td></tr>)}</tbody></table></div>}
    </div>
  );
}
