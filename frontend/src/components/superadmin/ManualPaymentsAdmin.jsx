import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { api, errMsg } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

const DetailsEditor = () => {
  const [f, setF] = useState(null);
  const [o, setO] = useState(null);
  useEffect(() => { api.get("/public/payment-details").then((r) => { const { offer, ...rest } = r.data; setF(rest); setO(offer); }); }, []);
  if (!f) return null;
  const save = async () => { try { await api.put("/platform/payment-details", f); toast.success("Payment details saved"); } catch (e) { toast.error(errMsg(e)); } };
  const saveOffer = async () => { try { setO((await api.put("/platform/launch-offer", { enabled: o.enabled, limit: Number(o.limit) })).data); toast.success("Launch offer saved"); } catch (e) { toast.error(errMsg(e)); } };
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <div className="space-y-3 rounded-xl border bg-white p-5" data-testid="sa-payment-details">
        <h3 className="font-heading text-lg font-bold">Company payment details</h3>
        <div className="grid gap-2 sm:grid-cols-2">{[["holder", "Account holder"], ["bank", "Bank"], ["account_no", "Account no."], ["ifsc", "IFSC"], ["account_type", "Account type"], ["upi_id", "UPI ID"], ["branch", "Branch"]].map(([k, l]) =>
          <div key={k} className={`space-y-1 ${k === "branch" ? "sm:col-span-2" : ""}`}><Label className="text-xs">{l}</Label><Input value={f[k] || ""} onChange={(e) => setF({ ...f, [k]: e.target.value })} data-testid={`sa-pay-${k}`} /></div>)}</div>
        <Button onClick={save} data-testid="sa-pay-save">Save details</Button>
      </div>
      <div className="space-y-3 rounded-xl border bg-white p-5" data-testid="sa-launch-offer">
        <h3 className="font-heading text-lg font-bold">Launch offer</h3>
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={!!o.enabled} onChange={(e) => setO({ ...o, enabled: e.target.checked })} data-testid="sa-offer-enabled" />Offer is on</label>
        <div className="max-w-xs space-y-1"><Label className="text-xs">Number of paid users who get it</Label><Input type="number" value={o.limit} onChange={(e) => setO({ ...o, limit: e.target.value })} data-testid="sa-offer-limit" /></div>
        <p className="text-sm text-slate-600" data-testid="sa-offer-used">{o.used} paid so far · {o.left} seats left · {o.active ? "showing on the Pricing page" : "not showing"}</p>
        <Button onClick={saveOffer} data-testid="sa-offer-save">Save offer</Button>
      </div>
    </div>
  );
};

const Request = ({ r, onDone }) => {
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const act = async (what) => {
    setBusy(true);
    try { const { data } = await api.post(`/platform/manual-payments/${r.id}/${what}`, { note }); toast.success(what === "approve" ? `Activated${data.licence_key ? ` - key ${data.licence_key}` : ""}` : "Rejected, customer emailed"); onDone(); }
    catch (e) { toast.error(errMsg(e)); } finally { setBusy(false); }
  };
  const view = async () => {
    const w = window.open("", "_blank");
    try { const { data } = await api.get(`/platform/manual-payments/${r.id}/proof`, { responseType: "blob" }); const u = URL.createObjectURL(data); if (w) w.location.href = u; else window.location.href = u; }
    catch (e) { w?.close(); toast.error(errMsg(e)); }
  };
  return (
    <tr data-testid={`sa-manual-${r.id}`}>
      <td className="text-xs">{r.created_at?.slice(0, 16).replace("T", " ")}</td><td>{r.kind === "online" ? "Online" : "Offline"}<div className="text-xs text-slate-500">{r.quote.name}</div></td>
      <td>{r.email}<div className="text-xs text-slate-500">{r.name || r.business_id?.slice(0, 8)}</div></td><td className="font-mono">Rs {r.quote.total.toLocaleString("en-IN")}</td><td className="font-mono">{r.method} {r.utr}{r.proof ? <button type="button" onClick={view} className="block text-xs font-sans font-semibold text-primary underline" data-testid={`sa-manual-proof-${r.id}`}>View screenshot</button> : <div className="text-xs font-sans text-slate-400">No screenshot</div>}</td>
      <td>{r.status === "pending" ? <div className="flex flex-wrap gap-1"><Input className="h-8 w-40" placeholder="Note / reject reason" value={note} onChange={(e) => setNote(e.target.value)} data-testid={`sa-manual-note-${r.id}`} />
        <Button size="sm" disabled={busy} onClick={() => act("approve")} data-testid={`sa-manual-approve-${r.id}`}>Verify & activate</Button><Button size="sm" variant="outline" disabled={busy} onClick={() => act("reject")} data-testid={`sa-manual-reject-${r.id}`}>Reject</Button></div>
        : <span className={`text-xs font-semibold capitalize ${r.status === "approved" ? "text-emerald-700" : "text-rose-600"}`}>{r.status}{r.result?.licence_key ? ` · ${r.result.licence_key}` : ""}{r.note ? ` · ${r.note}` : ""}</span>}</td>
    </tr>
  );
};

export const ManualPaymentsAdmin = () => {
  const [rows, setRows] = useState([]);
  const [st, setSt] = useState("pending");
  const load = useCallback(() => api.get("/platform/manual-payments", { params: { status: st || undefined } }).then((r) => setRows(r.data)).catch((e) => toast.error(errMsg(e))), [st]);
  useEffect(() => { load(); }, [load]);
  return (
    <div className="space-y-5" data-testid="sa-manual-payments">
      <div className="rounded-xl border bg-white p-5">
        <div className="mb-3 flex items-center justify-between"><h3 className="font-heading text-lg font-bold">UPI / NEFT payments to verify</h3>
          <select className="h-9 rounded-md border bg-white px-2 text-sm" value={st} onChange={(e) => setSt(e.target.value)} data-testid="sa-manual-status"><option value="pending">Pending</option><option value="approved">Approved</option><option value="rejected">Rejected</option><option value="">All</option></select></div>
        <div className="overflow-x-auto"><table className="w-full eb-table min-w-[980px] text-sm"><thead><tr><th>Sent</th><th>For</th><th>Customer</th><th>Amount</th><th>UTR</th><th>Action</th></tr></thead>
          <tbody>{rows.map((r) => <Request key={r.id} r={r} onDone={load} />)}{!rows.length && <tr><td colSpan={6} className="text-center text-slate-500">Nothing here.</td></tr>}</tbody></table></div>
        <p className="mt-2 text-xs text-slate-500">Check the UTR and amount in the bank statement first. Activating uses the normal Extend / licence issue, so referral credits and invoices work as usual.</p>
      </div>
      <DetailsEditor />
    </div>
  );
};
