import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { FileDown, FileSpreadsheet, Trash2 } from "lucide-react";
import { api, errMsg } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { ReconUpload } from "./ReconUpload";
import { ReconSummary } from "./ReconSummary";
import { ReconTable } from "./ReconTable";
import { ReconSuppliers } from "./ReconSuppliers";
import { exportRecon } from "./reconExport";

export const GstRecon = ({ bid = "own", ro, company }) => {
  const base = `/gst-recon/${bid}`;
  const [runs, setRuns] = useState([]);
  const [run, setRun] = useState(null);
  const loadRuns = useCallback(() => api.get(`${base}/runs`).then((r) => setRuns(r.data)), [base]);
  const open = useCallback((id) => api.get(`${base}/runs/${id}`).then((r) => setRun(r.data)).catch((e) => toast.error(errMsg(e))), [base]);
  useEffect(() => { loadRuns().then(() => {}); }, [loadRuns]);
  useEffect(() => { if (!run && runs[0]) open(runs[0].id); }, [runs, run, open]);
  const uploaded = (r) => { setRun(r); loadRuns(); };
  const del = async () => {
    if (!window.confirm(`Delete the GSTR-${run.kind} ${run.period} reconciliation? Your books are not changed.`)) return;
    try { await api.delete(`${base}/runs/${run.id}`); setRun(null); toast.success("Deleted"); loadRuns(); } catch (e) { toast.error(errMsg(e)); }
  };
  return (
    <div className="space-y-6" data-testid="gst-recon">
      {!ro && <ReconUpload base={base} onDone={uploaded} />}
      <section className="rounded-xl border bg-white p-5 space-y-3" data-testid="recon-history">
        <h2 className="font-heading text-lg font-bold">History</h2>
        {!runs.length && <p className="text-sm text-slate-500" data-testid="recon-history-empty">No GSTR-2A/2B uploaded yet.</p>}
        <div className="flex flex-wrap gap-2">{runs.map((r) => <button key={r.id} onClick={() => open(r.id)} data-testid={`recon-run-${r.id}`}
          className={`rounded-full border px-3 py-1.5 text-sm transition-colors ${run?.id === r.id ? "bg-primary text-white border-primary" : "bg-white hover:bg-slate-50"}`}>
          GSTR-{r.kind} · {r.period}<span className="ml-1.5 text-xs opacity-75">{new Date(r.uploaded_at).toLocaleDateString("en-IN")}</span></button>)}</div>
      </section>
      {run && <>
        <div className="flex flex-wrap items-center gap-2">
          <div className="mr-auto"><h2 className="font-heading text-xl font-bold" data-testid="recon-title">GSTR-{run.kind} · {run.period}</h2>
            <p className="text-xs text-slate-500">{run.file_name} · {run.docs} documents · uploaded by {run.uploaded_by}</p></div>
          <Button variant="outline" size="sm" onClick={() => exportRecon(run, "xlsx", company)} data-testid="recon-export-excel"><FileSpreadsheet className="h-4 w-4 mr-1" />Excel</Button>
          <Button variant="outline" size="sm" onClick={() => exportRecon(run, "pdf", company)} data-testid="recon-export-pdf"><FileDown className="h-4 w-4 mr-1" />PDF</Button>
          {!ro && <Button variant="outline" size="sm" className="text-red-600" onClick={del} data-testid="recon-delete"><Trash2 className="h-4 w-4" /></Button>}
        </div>
        <ReconSummary run={run} />
        <ReconTable base={base} run={run} ro={ro} setRun={setRun} />
        <ReconSuppliers base={base} run={run} ro={ro} reload={() => open(run.id)} />
      </>}
    </div>
  );
};
