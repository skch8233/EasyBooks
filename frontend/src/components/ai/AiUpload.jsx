import { useRef, useState } from "react";
import { toast } from "sonner";
import { FileUp, Trash2 } from "lucide-react";
import { api, errMsg } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Card } from "@/components/industry/common";

const DS = { processing: "text-sky-700", done: "text-emerald-700", failed: "text-red-700" };

export const AiUpload = ({ bid, ro, docs, onChange, toBank }) => {
  const ref = useRef(null);
  const [files, setFiles] = useState([]);
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const send = async () => {
    const fd = new FormData();
    files.forEach((f) => fd.append("files", f));
    fd.append("note", note);
    setBusy(true);
    try {
      const { data } = await api.post(`/ca/clients/${bid}/ai/docs`, fd);
      toast.success(`${data.docs.length} document(s) sent to AI · ${data.credits_used} credits used`);
      setFiles([]); setNote(""); if (ref.current) ref.current.value = ""; onChange();
    } catch (e) { toast.error(errMsg(e)); } finally { setBusy(false); }
  };
  const del = async (d) => { try { await api.delete(`/ca/clients/${bid}/ai/docs/${d.id}`); onChange(); } catch (e) { toast.error(errMsg(e)); } };
  return (
    <div className="grid gap-4 lg:grid-cols-5">
      <Card className="lg:col-span-2 space-y-3" data-testid="ai-upload-card">
        <div className="font-semibold">Upload documents</div>
        <p className="text-sm text-slate-500">Invoices, bills, receipts, vouchers, handwritten notes, scans, Excel or CSV. Up to 20 files at a time, 1 credit per page.</p>
        {!ro && <>
          <input ref={ref} type="file" multiple accept=".pdf,.jpg,.jpeg,.png,.webp,.xlsx,.csv" onChange={(e) => setFiles([...e.target.files])} className="block w-full text-sm" data-testid="ai-upload-input" />
          <Input placeholder="Note for the AI (optional), e.g. all bills are for the Pune branch" value={note} onChange={(e) => setNote(e.target.value)} data-testid="ai-upload-note" />
          <Button onClick={send} disabled={!files.length || busy} data-testid="ai-upload-submit"><FileUp className="h-4 w-4 mr-1" />{busy ? "Uploading..." : `Read ${files.length || ""} file(s) with AI`}</Button>
        </>}
        <p className="text-xs text-slate-500">Bank statements? Use <button className="text-primary font-semibold underline" onClick={toBank} data-testid="ai-to-bank">Bank Statement Upload</button> - it reads every bank's layout for free and feeds reconciliation here.</p>
      </Card>
      <Card className="lg:col-span-3 overflow-x-auto" data-testid="ai-docs-card">
        <div className="font-semibold mb-2">Documents ({(docs || []).length})</div>
        {!docs?.length ? <div className="text-sm text-slate-500" data-testid="ai-docs-empty">No documents yet.</div> :
          <table className="w-full text-sm" data-testid="ai-docs-table"><tbody>{docs.map((d) =>
            <tr key={d.id} className="border-t" data-testid={`ai-doc-${d.id}`}>
              <td className="py-2 pr-3"><div className="font-medium break-all">{d.name}</div><div className="text-xs text-slate-500">{d.summary || d.error || `${d.pages} page(s)`}</div></td>
              <td className="py-2 pr-3 text-xs capitalize">{(d.doc_type || "").replace(/_/g, " ")}</td>
              <td className={`py-2 pr-3 text-xs font-semibold ${DS[d.status]}`} data-testid={`ai-doc-status-${d.id}`}>{d.status === "processing" ? "Reading..." : d.status === "done" ? `${d.entries} entr${d.entries === 1 ? "y" : "ies"}` : "Failed"}</td>
              <td className="py-2 text-right">{!ro && <Button size="sm" variant="ghost" className="text-red-600" onClick={() => del(d)} data-testid={`ai-doc-delete-${d.id}`}><Trash2 className="h-4 w-4" /></Button>}</td>
            </tr>)}</tbody></table>}
      </Card>
    </div>
  );
};
