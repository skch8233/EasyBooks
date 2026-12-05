import { useEffect, useState } from "react";
import { toast } from "sonner";
import { api, errMsg } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";

export const BlockDialog = ({ ledger, isAdmin, onClose, onDone }) => {
  const [reason, setReason] = useState("");
  const [hist, setHist] = useState([]);
  useEffect(() => { setReason(""); if (ledger) api.get(`/ledgers/${ledger.id}/block-history`).then((r) => setHist(r.data)).catch(() => setHist([])); }, [ledger]);
  if (!ledger) return null;
  const unblock = !!ledger.blocked;
  const go = async () => {
    try { await api.post(`/ledgers/${ledger.id}/${unblock ? "unblock" : "block"}`, { reason }); toast.success(`${ledger.name} ${unblock ? "unblocked" : "blocked"}`); onDone(); }
    catch (e) { toast.error(errMsg(e)); }
  };
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent data-testid="party-block-dialog">
        <DialogHeader><DialogTitle>{unblock ? "Unblock" : "Block"} {ledger.name}</DialogTitle></DialogHeader>
        {unblock ? <p className="text-sm text-slate-600">Blocked by {ledger.blocked_by} on {new Date(ledger.blocked_at).toLocaleDateString("en-IN")}: <b>{ledger.block_reason}</b></p>
          : <p className="text-sm text-slate-600">A blocked party can't be used in any new voucher, invoice, quotation or purchase document. Old entries and reports stay as they are.</p>}
        {unblock && !isAdmin ? <div className="rounded-md bg-amber-50 border border-amber-200 px-3 py-2 text-sm text-amber-800" data-testid="party-unblock-admin-only">Only an admin can unblock a party.</div>
          : <Input placeholder={unblock ? "Reason for unblocking" : "Reason for blocking (e.g. payment default, legal dispute)"} value={reason} onChange={(e) => setReason(e.target.value)} data-testid="party-block-reason" />}
        {hist.length > 0 && <div data-testid="party-block-history"><div className="text-xs uppercase text-slate-500 mb-1">History</div>
          <ul className="space-y-1 text-sm max-h-40 overflow-y-auto">{hist.map((h) => <li key={h.id}><b className={h.action === "block" ? "text-red-700" : "text-emerald-700"}>{h.action === "block" ? "Blocked" : "Unblocked"}</b> · {h.reason} · <span className="text-slate-500">{h.by}, {new Date(h.at).toLocaleString("en-IN")}</span></li>)}</ul></div>}
        <DialogFooter><Button variant="outline" onClick={onClose} data-testid="party-block-cancel">Close</Button>
          {(!unblock || isAdmin) && <Button variant={unblock ? "default" : "destructive"} disabled={reason.trim().length < 3} onClick={go} data-testid="party-block-confirm">{unblock ? "Unblock" : "Block party"}</Button>}</DialogFooter>
      </DialogContent>
    </Dialog>
  );
};

const KIND = [["client", "Client"], ["vendor", "Vendor"], ["both", "Both"]];

export const BulkGstin = ({ open, onClose, onDone }) => {
  const [text, setText] = useState("");
  const [rows, setRows] = useState(null);
  const [kind, setKind] = useState("client");
  const [res, setRes] = useState(null);
  useEffect(() => { if (open) { setText(""); setRows(null); setRes(null); } }, [open]);
  const preview = async () => {
    try { const { data } = await api.post("/gstin/bulk-preview", { text }); setRows(data.rows.map((r) => ({ ...r, kind, pick: r.valid && r.status === "new", name: r.name || "" }))); }
    catch (e) { toast.error(errMsg(e)); }
  };
  const upd = (i, k, v) => setRows(rows.map((r, j) => (j === i ? { ...r, [k]: v } : r)));
  const picked = (rows || []).filter((r) => r.pick);
  const save = async () => {
    if (picked.some((r) => !r.name.trim())) return toast.error("Enter a name for every selected GSTIN");
    try { const { data } = await api.post("/gstin/bulk-save", { rows: picked.map((r) => ({ gstin: r.gstin, name: r.name, kind: r.kind, address: r.address || "" })) }); setRes(data); onDone(); }
    catch (e) { toast.error(errMsg(e)); }
  };
  return (
    <Dialog open={open} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-w-4xl max-h-[90vh] overflow-y-auto" data-testid="bulk-gstin-dialog">
        <DialogHeader><DialogTitle>Add parties from GSTINs</DialogTitle></DialogHeader>
        {!rows && <>
          <p className="text-sm text-slate-600">Paste GSTINs - one per line, or separated by commas or spaces. Each is checked for format, state code and check digit.</p>
          <textarea className="w-full min-h-[160px] rounded-md border p-3 font-mono text-sm" value={text} onChange={(e) => setText(e.target.value)} placeholder={"27AAPFU0939F1ZV\n29AAACB2894G1ZJ"} data-testid="bulk-gstin-input" />
          <div className="flex items-center gap-3 text-sm">Save as
            {KIND.map(([k, l]) => <label key={k} className="flex items-center gap-1"><input type="radio" checked={kind === k} onChange={() => setKind(k)} data-testid={`bulk-gstin-kind-${k}`} />{l}</label>)}</div>
          <DialogFooter><Button onClick={preview} disabled={!text.trim()} data-testid="bulk-gstin-preview">Check GSTINs</Button></DialogFooter>
        </>}
        {rows && !res && <>
          <div className="text-sm text-slate-600" data-testid="bulk-gstin-counts">{rows.filter((r) => r.valid).length} valid · {rows.filter((r) => !r.valid && r.status !== "repeat").length} invalid · {rows.filter((r) => r.status === "repeat").length} repeated · {rows.filter((r) => r.status === "exists").length} already saved. Enter or check the legal name for each.</div>
          <table className="w-full text-sm" data-testid="bulk-gstin-table"><thead><tr className="text-left text-xs uppercase text-slate-500"><th /><th>GSTIN</th><th>State</th><th>Name</th><th>Save as</th><th>Status</th></tr></thead>
            <tbody>{rows.map((r, i) => <tr key={r.gstin + i} className="border-t" data-testid={`bulk-gstin-row-${i}`}>
              <td className="py-1.5 pr-2"><input type="checkbox" disabled={!r.valid} checked={r.pick} onChange={(e) => upd(i, "pick", e.target.checked)} data-testid={`bulk-gstin-pick-${i}`} /></td>
              <td className="font-mono text-xs pr-2">{r.gstin}</td><td className="text-xs pr-2">{r.state_name || "-"}</td>
              <td className="pr-2">{r.valid ? <Input className="h-8" value={r.name} onChange={(e) => upd(i, "name", e.target.value)} placeholder="Legal / trade name" data-testid={`bulk-gstin-name-${i}`} /> : "-"}</td>
              <td className="pr-2">{r.valid && <select className="h-8 rounded border px-1 text-xs" value={r.kind} onChange={(e) => upd(i, "kind", e.target.value)} data-testid={`bulk-gstin-rowkind-${i}`}>{KIND.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select>}</td>
              <td className={`text-xs ${r.valid ? (r.status === "exists" ? "text-amber-700" : "text-emerald-700") : "text-red-600"}`} data-testid={`bulk-gstin-status-${i}`}>
                {!r.valid ? r.error : r.status === "exists" ? `Already saved: ${r.existing.map((x) => x.name).join(", ")}` : "New"}</td>
            </tr>)}</tbody></table>
          <DialogFooter><Button variant="outline" onClick={() => setRows(null)} data-testid="bulk-gstin-back">Back</Button><Button onClick={save} disabled={!picked.length} data-testid="bulk-gstin-save">Save {picked.length} part{picked.length === 1 ? "y" : "ies"}</Button></DialogFooter>
        </>}
        {res && <div className="space-y-2" data-testid="bulk-gstin-result">
          <div className="font-semibold">{res.saved} saved · {res.skipped} skipped · {res.failed} failed</div>
          <ul className="text-sm space-y-0.5">{res.results.map((r) => <li key={r.gstin}><span className="font-mono">{r.gstin}</span>: {r.status === "saved" ? `created ${r.created.join(", ")}` : r.status === "skipped" ? `skipped (${r.skipped.join(", ")} already exists)` : r.error}{r.status === "saved" && r.skipped.length ? `; skipped ${r.skipped.join(", ")}` : ""}</li>)}</ul>
          <DialogFooter><Button onClick={onClose} data-testid="bulk-gstin-done">Done</Button></DialogFooter></div>}
      </DialogContent>
    </Dialog>
  );
};
