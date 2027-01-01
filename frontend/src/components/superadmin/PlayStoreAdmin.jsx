import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { Copy, Download, ExternalLink } from "lucide-react";
import { api, errMsg } from "@/lib/api";
import { ASSETS, LISTING, STEPS } from "@/lib/playListing";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";

const rich = (t) => t.split("**").map((x, i) => (i % 2 ? <b key={i} className="text-slate-900">{x}</b> : x));

const copy = (t) => { navigator.clipboard?.writeText(t); toast.success("Copied"); };

const Fingerprints = () => {
  const [d, setD] = useState(null);
  const [txt, setTxt] = useState("");
  const load = useCallback(() => api.get("/platform/play-store").then((r) => { setD(r.data); setTxt(r.data.sha256.join("\n")); }).catch((e) => toast.error(errMsg(e))), []);
  useEffect(() => { load(); }, [load]);
  const save = async () => {
    try { const { data } = await api.put("/platform/play-store", { sha256: txt.split(/[\n,]+/).map((s) => s.trim()).filter(Boolean) }); toast.success(data.file_updated ? "Saved. Redeploy to publish it on hannusoft.com" : "Saved"); load(); }
    catch (e) { toast.error(errMsg(e)); }
  };
  if (!d) return null;
  const same = d.live.ok && d.live.fingerprints.join() === d.sha256.join();
  return (
    <div className="space-y-3 rounded-xl border bg-white p-5" data-testid="play-fingerprints">
      <h3 className="font-heading text-lg font-bold">Signing fingerprints (Digital Asset Links)</h3>
      <p className="text-sm text-slate-600">Package <b className="font-mono">{d.package}</b>. Paste the SHA-256 certificate fingerprints from Play Console &gt; App integrity, one per line.</p>
      <Textarea rows={3} className="font-mono text-xs" placeholder="AB:CD:EF:...:12" value={txt} onChange={(e) => setTxt(e.target.value)} data-testid="play-fp-input" />
      <div className="flex flex-wrap items-center gap-3">
        <Button onClick={save} data-testid="play-fp-save">Save fingerprints</Button>
        <a href={d.live.url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-sm font-semibold text-primary underline" data-testid="play-assetlinks-link">assetlinks.json <ExternalLink className="h-3.5 w-3.5" /></a>
      </div>
      <p className={`text-sm font-medium ${same ? "text-emerald-700" : "text-amber-700"}`} data-testid="play-fp-status">
        {!d.live.ok ? "The live file could not be read yet. It appears after the next Redeploy." : same ? `Live file matches (${d.sha256.length} fingerprint${d.sha256.length === 1 ? "" : "s"}).` : "The live file is different from what is saved. Redeploy to publish the saved fingerprints."}
      </p>
    </div>
  );
};

const TextBlock = ({ label, text, max, testid }) => (
  <div className="space-y-1" data-testid={testid}>
    <div className="flex items-center justify-between text-xs text-slate-500"><span className="font-semibold uppercase tracking-wide">{label}</span>
      <span className="flex items-center gap-2"><span className={[...text].length > max ? "text-rose-600" : ""}>{[...text].length}/{max}</span><button type="button" onClick={() => copy(text)} aria-label={`Copy ${label}`} data-testid={`${testid}-copy`}><Copy className="h-3.5 w-3.5" /></button></span></div>
    <div className="max-h-56 overflow-auto whitespace-pre-wrap rounded-lg border bg-slate-50 p-3 text-sm">{text}</div>
  </div>
);

const Kit = () => (
  <div className="space-y-4 rounded-xl border bg-white p-5" data-testid="play-kit">
    <h3 className="font-heading text-lg font-bold">Store listing kit</h3>
    <div className="grid gap-4 lg:grid-cols-2">{[["en", "English"], ["hi", "Hindi"]].map(([k, l]) => (
      <div key={k} className="space-y-3"><div className="font-semibold">{l}</div>
        <TextBlock label="App name" text={LISTING[k].title} max={30} testid={`play-${k}-title`} />
        <TextBlock label="Short description" text={LISTING[k].short} max={80} testid={`play-${k}-short`} />
        <TextBlock label="Full description" text={LISTING[k].full} max={4000} testid={`play-${k}-full`} />
      </div>))}</div>
    <div className="font-semibold">Graphics</div>
    <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">{ASSETS.map((a) => (
      <a key={a.href} href={a.href} download className="group space-y-1 rounded-lg border p-2 text-xs hover:bg-slate-50" data-testid={`play-asset-${a.href.split("/").pop().split(".")[0]}`}>
        <img src={a.href} alt={a.label} className={`w-full rounded bg-slate-100 object-contain ${a.shot ? "aspect-[9/16]" : a.href.includes("feature") ? "aspect-[1024/500]" : "aspect-square"}`} loading="lazy" />
        <span className="flex items-center gap-1 font-medium"><Download className="h-3.5 w-3.5" />{a.label}</span>
      </a>))}</div>
  </div>
);

const Guide = () => (
  <div className="space-y-3 rounded-xl border bg-white p-5" data-testid="play-guide">
    <h3 className="font-heading text-lg font-bold">Step-by-step: publish on Google Play</h3>
    <ol className="space-y-3">{STEPS.map(([t, d], i) => (
      <li key={t} className="flex gap-3"><span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-emerald-700 text-sm font-bold text-white">{i + 1}</span><div><div className="font-semibold">{t}</div><p className="text-sm text-slate-600">{rich(d)}</p></div></li>))}</ol>
  </div>
);

const Deletions = () => {
  const [rows, setRows] = useState([]);
  const load = useCallback(() => api.get("/platform/account-deletions").then((r) => setRows(r.data)).catch(() => {}), []);
  useEffect(() => { load(); }, [load]);
  const act = async (id, status) => { try { await api.post(`/platform/account-deletions/${id}`, { status }); toast.success("Updated"); load(); } catch (e) { toast.error(errMsg(e)); } };
  return (
    <div className="space-y-3 rounded-xl border bg-white p-5" data-testid="play-deletions">
      <h3 className="font-heading text-lg font-bold">Account deletion requests</h3>
      <p className="text-sm text-slate-600">From hannusoft.com/delete-account. Verify with the customer, then delete or archive the business from Organizations / Client deletions (accounting records keep their 8-year retention copy) and mark the request done.</p>
      <div className="overflow-x-auto"><table className="eb-table w-full min-w-[760px] text-sm"><thead><tr><th>Received</th><th>Customer</th><th>Scope</th><th>Reason</th><th>Status</th></tr></thead>
        <tbody>{rows.map((r) => <tr key={r.id} data-testid={`play-del-${r.id}`}><td className="text-xs">{r.created_at.slice(0, 10)}</td><td>{r.name}<div className="text-xs text-slate-500">{r.email}{r.phone ? ` · ${r.phone}` : ""}{r.has_account ? "" : " · no account found"}</div></td>
          <td className="text-xs">{r.scope === "account" ? "User account only" : "Account + data"}{r.business_name ? <div className="text-slate-500">{r.business_name}</div> : null}</td><td className="max-w-xs text-xs">{r.reason}</td>
          <td>{r.status === "pending" ? <div className="flex gap-1"><Button size="sm" onClick={() => act(r.id, "done")} data-testid={`play-del-done-${r.id}`}>Mark done</Button><Button size="sm" variant="outline" onClick={() => act(r.id, "rejected")} data-testid={`play-del-reject-${r.id}`}>Reject</Button></div> : <span className="text-xs font-semibold capitalize">{r.status}</span>}</td></tr>)}
          {!rows.length && <tr><td colSpan={5} className="text-center text-slate-500">No requests yet.</td></tr>}</tbody></table></div>
    </div>
  );
};

export const PlayStoreAdmin = () => (
  <div className="space-y-5" data-testid="play-store-admin">
    <Fingerprints />
    <Guide />
    <Kit />
    <Deletions />
  </div>
);
