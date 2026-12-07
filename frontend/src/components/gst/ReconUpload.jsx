import { useState } from "react";
import { toast } from "sonner";
import { Upload } from "lucide-react";
import { api, errMsg } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

const lastMonth = () => { const d = new Date(); d.setDate(1); d.setMonth(d.getMonth() - 1); return d.toISOString().slice(0, 7); };

export const ReconUpload = ({ base, onDone }) => {
  const [kind, setKind] = useState("2B");
  const [from, setFrom] = useState(lastMonth());
  const [to, setTo] = useState(lastMonth());
  const [file, setFile] = useState(null);
  const [busy, setBusy] = useState(false);
  const go = async () => {
    const fd = new FormData();
    fd.append("kind", kind); fd.append("from_month", from); fd.append("to_month", to); fd.append("file", file);
    setBusy(true);
    try { const { data } = await api.post(`${base}/upload`, fd); toast.success(`${data.docs} documents read and matched`); onDone(data); setFile(null); }
    catch (e) { toast.error(errMsg(e)); } finally { setBusy(false); }
  };
  return (
    <section className="rounded-xl border bg-white p-5 space-y-4" data-testid="recon-upload">
      <div><h2 className="font-heading text-lg font-bold">Upload GSTR-2A / 2B</h2>
        <p className="text-sm text-slate-500">Download the JSON or Excel from the GST portal (Returns › GSTR-2A/2B) and upload it here. It is matched with your purchase bills by GSTIN, invoice number, date, taxable value and tax.</p></div>
      <div className="flex flex-wrap items-end gap-3">
        <div className="space-y-1.5"><Label>Return</Label><div className="flex rounded-lg border p-0.5">{["2A", "2B"].map((k) =>
          <button key={k} onClick={() => setKind(k)} data-testid={`recon-kind-${k}`} className={`rounded-md px-4 py-1.5 text-sm transition-colors ${kind === k ? "bg-primary text-white" : ""}`}>GSTR-{k}</button>)}</div></div>
        <div className="space-y-1.5"><Label>From month</Label><Input type="month" value={from} onChange={(e) => { setFrom(e.target.value); if (e.target.value > to) setTo(e.target.value); }} data-testid="recon-from" /></div>
        <div className="space-y-1.5"><Label>To month (quarter: up to 3)</Label><Input type="month" value={to} min={from} onChange={(e) => setTo(e.target.value)} data-testid="recon-to" /></div>
        <div className="space-y-1.5"><Label>File (.json, .xlsx, .csv)</Label><Input type="file" accept=".json,.xlsx,.xlsm,.csv" onChange={(e) => setFile(e.target.files[0] || null)} data-testid="recon-file" /></div>
        <Button onClick={go} disabled={!file || busy} data-testid="recon-upload-btn"><Upload className="h-4 w-4 mr-1" />{busy ? "Matching..." : "Upload & match"}</Button>
      </div>
    </section>
  );
};
