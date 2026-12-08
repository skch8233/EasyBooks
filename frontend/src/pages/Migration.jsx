import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { History, Undo2, Upload } from "lucide-react";
import { api, errMsg } from "@/lib/api";
import { useApp } from "@/context/AppContext";
import { dmy } from "@/lib/format";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { MigrationReview } from "@/components/migration/MigrationReview";

const SOURCES = [["tally", "Tally ERP 9 / Tally Prime", "XML export"], ["busy", "BUSY Accounting", "Excel / XML export"], ["marg", "Marg ERP", "Excel export"], ["generic", "Any other software", "Excel, CSV, XML or JSON"]];

export default function Migration() {
  const { isAdmin } = useApp();
  const [meta, setMeta] = useState(null);
  const [src, setSrc] = useState("tally");
  const [files, setFiles] = useState([]);
  const [busy, setBusy] = useState(false);
  const [m, setM] = useState(null);
  const [hist, setHist] = useState([]);
  const loadHist = useCallback(() => api.get("/migration").then((r) => setHist(r.data)).catch(() => {}), []);
  useEffect(() => { api.get("/migration/guides").then((r) => setMeta(r.data)).catch(() => {}); loadHist(); }, [loadHist]);
  if (!isAdmin) return <p className="text-slate-500" data-testid="migration-admin-only">Only an admin can import data.</p>;
  const analyse = async () => {
    const fd = new FormData();
    fd.append("source", src);
    files.forEach((f) => fd.append("files", f));
    setBusy(true);
    try { const { data } = await api.post("/migration/analyse", fd); setM(data); loadHist(); toast.success("Files read. Check the mapping below."); }
    catch (e) { toast.error(errMsg(e)); } finally { setBusy(false); }
  };
  const rollback = async (h) => {
    if (!window.confirm("Undo this import? Everything it created is removed and changed opening balances go back.")) return;
    try { await api.post(`/migration/${h.id}/rollback`); toast.success("Import undone"); loadHist(); } catch (e) { toast.error(errMsg(e)); }
  };
  return (
    <div className="space-y-6" data-testid="migration-page">
      <div><h1 className="font-heading text-3xl font-extrabold tracking-tight">Switch to EASYTALLY BOOKS</h1>
        <p className="text-slate-500 mt-1">Import your complete accounting data from your old software: masters, opening balances, vouchers, stock and godowns. A backup is taken first and you can undo the import.</p></div>
      {!m && <section className="rounded-xl border bg-white p-5 space-y-5" data-testid="migration-start">
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">{SOURCES.map(([k, l, d]) => <button key={k} onClick={() => setSrc(k)} data-testid={`migration-source-${k}`}
          className={`rounded-xl border p-4 text-left transition-colors ${src === k ? "border-primary bg-primary/5 ring-1 ring-primary" : "hover:bg-slate-50"}`}><div className="font-semibold">{l}</div><div className="text-xs text-slate-500">{d}</div></button>)}</div>
        {meta && <div className="rounded-lg bg-slate-50 p-4 text-sm" data-testid="migration-guide"><b>How to export: </b>{meta.guides[src]}</div>}
        <div className="flex flex-wrap items-end gap-3"><Input type="file" multiple accept=".xml,.xlsx,.xlsm,.csv,.json,.zip" className="max-w-md" onChange={(e) => setFiles([...e.target.files])} data-testid="migration-files" />
          <Button onClick={analyse} disabled={!files.length || busy} data-testid="migration-analyse"><Upload className="h-4 w-4 mr-1" />{busy ? "Reading files..." : "Upload & analyse"}</Button></div>
      </section>}
      {m && meta && <MigrationReview m={m} setM={setM} meta={meta} onDone={loadHist} onClose={() => { setM(null); setFiles([]); }} />}
      <section className="rounded-xl border bg-white" data-testid="migration-history">
        <h2 className="flex items-center gap-2 border-b p-4 font-heading text-lg font-bold"><History className="h-4 w-4" />Migration history</h2>
        {!hist.length && <p className="p-4 text-sm text-slate-500">No imports yet.</p>}
        <div className="divide-y">{hist.map((h) => <div key={h.id} className="flex flex-wrap items-center gap-3 px-4 py-3 text-sm" data-testid={`migration-history-${h.id}`}>
          <div className="mr-auto"><div className="font-medium">{SOURCES.find((s) => s[0] === h.source)?.[1]} · {h.files.join(", ")}</div>
            <div className="text-xs text-slate-500">{dmy(h.created_at)} by {h.created_by}{h.result ? ` · ${h.result.created.vouchers || 0} vouchers, ${h.result.created.ledgers || 0} ledgers, ${h.result.created.items || 0} items` : ""}</div></div>
          <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-semibold capitalize" data-testid={`migration-status-${h.id}`}>{h.status.replace("_", " ")}</span>
          {h.status === "analysed" && <Button size="sm" variant="outline" onClick={() => api.get(`/migration/${h.id}`).then((r) => setM(r.data))} data-testid={`migration-resume-${h.id}`}>Continue</Button>}
          {h.status === "imported" && <Button size="sm" variant="outline" className="text-red-600" onClick={() => rollback(h)} data-testid={`migration-rollback-${h.id}`}><Undo2 className="h-4 w-4 mr-1" />Undo import</Button>}
        </div>)}</div>
      </section>
    </div>
  );
}
