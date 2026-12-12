import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { api, errMsg } from "@/lib/api";
import { useApp } from "@/context/AppContext";
import { dmy } from "@/lib/format";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { ToolHead, XlsxButton, inr } from "@/components/catools/common";

const BLANK = { udin: "", date: new Date().toISOString().slice(0, 10), client_name: "", doc_type: "", fy: "", fees: "", notes: "" };

export default function UdinRegister() {
  const { canWrite } = useApp();
  const [d, setD] = useState(null);
  const [q, setQ] = useState("");
  const [f, setF] = useState(BLANK);
  const load = useCallback(() => api.get("/ca-tools/udin", { params: { q } }).then((r) => setD(r.data)).catch((e) => toast.error(errMsg(e))), [q]);
  useEffect(() => { const t = setTimeout(load, 250); return () => clearTimeout(t); }, [load]);
  const add = async () => {
    try { await api.post("/ca-tools/udin", { ...f, udin: f.udin.trim().toUpperCase(), fees: Number(f.fees || 0) }); toast.success("UDIN added"); setF({ ...BLANK, doc_type: f.doc_type }); load(); } catch (e) { toast.error(errMsg(e)); }
  };
  const revoke = async (r) => {
    const reason = window.prompt(`Mark UDIN ${r.udin} as revoked? Reason:`);
    if (!reason || reason.trim().length < 3) return;
    try { await api.post(`/ca-tools/udin/${r.id}/revoke`, { reason }); load(); } catch (e) { toast.error(errMsg(e)); }
  };
  const inp = (k, ph, cls = "", type = "text") => <Input type={type} className={`h-10 ${cls}`} placeholder={ph} value={f[k]} onChange={(e) => setF({ ...f, [k]: e.target.value })} data-testid={`udin-${k}-input`} />;
  return (
    <div className="space-y-6" data-testid="ca-udin-page">
      <ToolHead title="UDIN register" sub="Record every UDIN you generate on the ICAI UDIN portal against the report or certificate you sign. Kept for your whole firm, across all clients.">
        <XlsxButton url="/ca-tools/udin/xlsx" name="UDIN_register.xlsx" testid="udin-xlsx" />
      </ToolHead>
      {canWrite && <div className="rounded-xl border bg-white p-4 grid gap-2 md:grid-cols-4" data-testid="udin-form">
        {inp("udin", "UDIN (18 characters)", "font-mono uppercase")}{inp("date", "", "", "date")}{inp("client_name", "Client name")}
        <select className="h-10 rounded-md border bg-white px-2 text-sm" value={f.doc_type} onChange={(e) => setF({ ...f, doc_type: e.target.value })} data-testid="udin-doc_type-select">
          <option value="">Document type</option>{(d?.doc_types || []).map((t) => <option key={t}>{t}</option>)}</select>
        {inp("fy", "FY (e.g. 2025-26)")}{inp("fees", "Fees ₹", "font-mono")}{inp("notes", "Notes")}
        <Button disabled={f.udin.trim().length !== 18 || !f.client_name || !f.doc_type} onClick={add} data-testid="udin-add-button">Add to register</Button>
      </div>}
      <Input className="h-10 max-w-sm" placeholder="Search UDIN, client, document, FY" value={q} onChange={(e) => setQ(e.target.value)} data-testid="udin-search" />
      <div className="rounded-xl border bg-white overflow-x-auto"><table className="w-full eb-table text-sm">
        <thead><tr><th>UDIN</th><th>Date</th><th>Client</th><th>Document</th><th>FY</th><th className="text-right">Fees</th><th>Status</th><th /></tr></thead>
        <tbody>{d && !d.rows.length && <tr><td colSpan={8} className="py-6 text-center text-slate-500">No UDINs recorded.</td></tr>}
          {(d?.rows || []).map((r) => <tr key={r.id} data-testid={`udin-row-${r.udin}`}><td className="font-mono text-xs">{r.udin}</td><td>{dmy(r.date)}</td><td>{r.client_name}</td><td>{r.doc_type}</td><td>{r.fy}</td>
            <td className="text-right font-mono">{inr(r.fees)}</td><td><span className={`rounded-full px-2 py-0.5 text-xs font-semibold ${r.status === "active" ? "bg-emerald-50 text-emerald-700" : "bg-red-50 text-red-700"}`}>{r.status}</span>
              {r.revoked && <div className="text-[11px] text-red-600">{r.revoked.reason}</div>}</td>
            <td>{canWrite && r.status === "active" && <Button size="sm" variant="ghost" className="text-red-600" onClick={() => revoke(r)} data-testid={`udin-revoke-${r.udin}`}>Revoke</Button>}</td></tr>)}</tbody></table></div>
    </div>
  );
}
