import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { Upload, Trash2 } from "lucide-react";
import { api, errMsg } from "@/lib/api";
import { dmy } from "@/lib/format";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { SearchSelect } from "@/components/SearchSelect";
import { InstructionBox } from "@/components/ca/InstructionBox";

export const useStatements = (bid) => {
  const [rows, setRows] = useState(null);
  const load = useCallback(() => api.get(`/ca/clients/${bid}/bank/statements`).then((r) => setRows(r.data)).catch((e) => toast.error(errMsg(e))), [bid]);
  useEffect(() => { load(); }, [load]);
  return [rows, load];
};

export const StatementPicker = ({ bid, sid, setSid }) => {
  const [rows] = useStatements(bid);
  useEffect(() => { if (!sid && rows?.length) setSid(rows[0].id); }, [rows, sid, setSid]);
  return <div className="max-w-xl"><SearchSelect testid="statement-picker" value={sid || ""} onChange={setSid} placeholder="Choose an uploaded statement"
    options={(rows || []).map((r) => ({ value: r.id, label: `${r.bank_name} · ${dmy(r.period_from)} to ${dmy(r.period_to)}`, sub: `${r.file_name} · ${r.count} entries` }))} /></div>;
};

export const BankUpload = ({ bid, ro, bankLedgers, onPick, onChange }) => {
  const [banks, setBanks] = useState([]);
  const [bank, setBank] = useState("");
  const [led, setLed] = useState("");
  const [file, setFile] = useState(null);
  const [busy, setBusy] = useState(false);
  const [ins, setIns] = useState({ text: "", save: true });
  const [rows, load] = useStatements(bid);
  useEffect(() => { api.get("/ca/banks").then((r) => setBanks(r.data)); }, []);
  const upload = async () => {
    const fd = new FormData();
    fd.append("file", file); fd.append("bank_key", bank); fd.append("bank_ledger_id", led);
    fd.append("instructions", ins.text); fd.append("save_instructions", ins.save ? "true" : "false");
    setBusy(true);
    try {
      const { data } = await api.post(`/ca/clients/${bid}/bank/statements`, fd, { timeout: 180000 });
      const used = (data.instructions?.rules || []).reduce((a, r) => a + r.count, 0);
      toast.success(`${data.count} entries read (${data.layout}, ${data.method === "ocr" ? "OCR" : data.method})${data.instructions?.rules?.length ? ` · instructions applied to ${used} entr${used === 1 ? "y" : "ies"}` : ""}`);
      setFile(null); load(); onChange(); onPick(data.id, "review");
    } catch (e) { toast.error(errMsg(e)); } finally { setBusy(false); }
  };
  const del = async (r) => {
    if (!window.confirm(`Delete statement ${r.file_name}? Pending entries will be removed.`)) return;
    try { await api.delete(`/ca/clients/${bid}/bank/statements/${r.id}`); load(); onChange(); } catch (e) { toast.error(errMsg(e)); }
  };
  return (
    <div className="space-y-6">
      {!ro && <div className="rounded-2xl border bg-white p-5 space-y-4" data-testid="bank-upload-card">
        <div><h2 className="font-heading text-lg font-bold">Upload a bank statement</h2><p className="text-sm text-slate-500">Select the bank first, so its statement layout is used. PDF, scanned PDF, Excel, CSV, JPG or PNG. Scans are read with free OCR.</p></div>
        <div className="grid gap-4 md:grid-cols-3">
          <div className="space-y-1.5"><Label>1. Bank</Label><SearchSelect testid="bank-picker" value={bank} onChange={setBank} placeholder="Select bank" options={banks.map((b) => ({ value: b.key, label: b.name }))} /></div>
          <div className="space-y-1.5"><Label>2. Bank ledger in client books</Label><SearchSelect testid="bank-ledger-picker" value={led} onChange={setLed} placeholder="Create / find automatically"
            options={[{ value: "", label: "Create / find automatically" }, ...bankLedgers.map((b) => ({ value: b.id, label: b.name }))]} /></div>
          <div className="space-y-1.5"><Label>3. Statement file</Label>
            <label className={`flex h-10 cursor-pointer items-center gap-2 rounded-md border border-dashed px-3 text-sm ${bank ? "bg-white hover:border-emerald-500" : "bg-slate-50 text-slate-400 pointer-events-none"}`} data-testid="bank-file-label">
              <Upload className="h-4 w-4" /><span className="truncate">{file ? file.name : bank ? "Choose file..." : "Select the bank first"}</span>
              <input type="file" className="hidden" accept=".pdf,.xlsx,.xls,.csv,.jpg,.jpeg,.png" disabled={!bank} onChange={(e) => setFile(e.target.files[0] || null)} data-testid="bank-file-input" /></label></div>
        </div>
        <InstructionBox bid={bid} value={ins} onChange={setIns} />
        <Button onClick={upload} disabled={!bank || !file || busy} data-testid="bank-upload-button"><Upload className="h-4 w-4 mr-1" />{busy ? "Reading statement..." : "Upload & read"}</Button>
      </div>}
      <div className="rounded-2xl border bg-white overflow-x-auto" data-testid="statements-table">
        <table className="w-full text-sm min-w-[900px]"><thead className="bg-slate-50 text-left"><tr>{["Bank", "File", "Read as", "Period", "Entries", "Checks", "Pending / posted / rejected", ""].map((h) => <th key={h} className="p-3">{h}</th>)}</tr></thead>
          <tbody>
            {rows && !rows.length && <tr><td colSpan={8} className="p-6 text-center text-slate-500" data-testid="statements-empty">No statements uploaded for this client yet.</td></tr>}
            {(rows || []).map((r) => <tr key={r.id} className="border-t" data-testid={`statement-row-${r.id}`}>
              <td className="p-3 font-semibold">{r.bank_name}<div className="text-xs font-normal text-slate-500">{r.bank_ledger_name}{r.account_no && ` · ${r.account_no}`}</div></td>
              <td className="p-3 max-w-[200px] truncate">{r.file_name}</td>
              <td className="p-3 text-xs">{r.layout}<div className="uppercase text-slate-500">{r.method}</div></td>
              <td className="p-3 font-mono text-xs">{dmy(r.period_from)} - {dmy(r.period_to)}</td><td className="p-3">{r.count}</td>
              <td className="p-3">{r.validation.ok ? <span className="text-emerald-700 font-semibold">Balances OK</span> : <span className="text-amber-700 font-semibold">{r.validation.issues.length} issue(s)</span>}
                {r.duplicates > 0 && <div className="text-xs text-red-600">{r.duplicates} possible duplicate(s)</div>}
                {r.instructions?.rules?.length > 0 && <div className="text-xs text-sky-700" data-testid={`statement-instructions-${r.id}`} title={r.instructions.rules.map((x) => `${x.line} (${x.count})`).join("\n")}>
                  {r.instructions.rules.length} instruction(s), {r.instructions.rules.reduce((a, x) => a + x.count, 0)} entries</div>}</td>
              <td className="p-3 font-mono">{r.by_status.pending} / {r.by_status.posted} / {r.by_status.rejected}</td>
              <td className="p-3 whitespace-nowrap space-x-1"><Button size="sm" onClick={() => onPick(r.id, "review")} data-testid={`statement-review-${r.id}`}>Review</Button>
                <Button size="sm" variant="outline" onClick={() => onPick(r.id, "recon")} data-testid={`statement-recon-${r.id}`}>Reconcile</Button>
                {!ro && <Button size="sm" variant="ghost" className="text-red-600" onClick={() => del(r)} data-testid={`statement-delete-${r.id}`}><Trash2 className="h-4 w-4" /></Button>}</td>
            </tr>)}
          </tbody></table>
      </div>
    </div>
  );
};
