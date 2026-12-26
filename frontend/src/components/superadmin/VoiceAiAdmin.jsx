import { useEffect, useState } from "react";
import { toast } from "sonner";
import { api, errMsg } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

const Settings = () => {
  const [s, setS] = useState(null);
  useEffect(() => { api.get("/platform/voice-ai").then((r) => setS(r.data)).catch((e) => toast.error(errMsg(e))); }, []);
  if (!s) return null;
  const save = async () => { try { setS({ ...s, ...(await api.put("/platform/voice-ai", { per_command: Number(s.per_command), free_credits: Number(s.free_credits), packs: s.packs.map((p) => ({ ...p, credits: Number(p.credits), price: Number(p.price) })) })).data }); toast.success("Voice AI settings saved"); } catch (e) { toast.error(errMsg(e)); } };
  const setPack = (i, k, v) => setS({ ...s, packs: s.packs.map((p, j) => (j === i ? { ...p, [k]: v } : p)) });
  return (
    <div className="space-y-3 rounded-xl border bg-white p-5" data-testid="sa-voice-settings">
      <h3 className="font-heading text-lg font-bold">Voice Accounting AI credits</h3>
      <p className="text-sm text-slate-600">{s.sessions} voice commands so far · {s.voice_used} AI credits used. These AI credits are separate from Share &amp; Earn referral credits.</p>
      <div className="grid max-w-md grid-cols-2 gap-3">
        <div className="space-y-1"><Label className="text-xs">Credits per command</Label><Input type="number" value={s.per_command} onChange={(e) => setS({ ...s, per_command: e.target.value })} data-testid="sa-voice-per-command" /></div>
        <div className="space-y-1"><Label className="text-xs">Free credits (once per owner)</Label><Input type="number" value={s.free_credits} onChange={(e) => setS({ ...s, free_credits: e.target.value })} data-testid="sa-voice-free" /></div>
      </div>
      <div className="space-y-2">{s.packs.map((p, i) => (
        <div key={i} className="flex flex-wrap items-end gap-2" data-testid={`sa-voice-pack-${i}`}>
          <div className="space-y-1"><Label className="text-xs">Key</Label><Input className="w-28" value={p.key} onChange={(e) => setPack(i, "key", e.target.value)} /></div>
          <div className="space-y-1"><Label className="text-xs">AI credits</Label><Input type="number" className="w-28" value={p.credits} onChange={(e) => setPack(i, "credits", e.target.value)} /></div>
          <div className="space-y-1"><Label className="text-xs">Price ₹ (before GST)</Label><Input type="number" className="w-32" value={p.price} onChange={(e) => setPack(i, "price", e.target.value)} /></div>
          <Button variant="outline" size="sm" onClick={() => setS({ ...s, packs: s.packs.filter((_, j) => j !== i) })} disabled={s.packs.length < 2}>Remove</Button>
        </div>))}
        <Button variant="outline" size="sm" onClick={() => setS({ ...s, packs: [...s.packs, { key: `pack${s.packs.length + 1}`, credits: 100, price: 99 }] })} data-testid="sa-voice-add-pack">Add pack</Button>
      </div>
      <Button onClick={save} data-testid="sa-voice-save">Save</Button>
    </div>
  );
};

const Grant = () => {
  const [orgs, setOrgs] = useState([]);
  const [f, setF] = useState({ business_id: "", credits: 100, reference: "", note: "" });
  useEffect(() => { api.get("/super/orgs").then((r) => setOrgs(Array.isArray(r.data) ? r.data : r.data.orgs || [])).catch(() => {}); }, []);
  const grant = async () => {
    try { const { data } = await api.post("/super/ai/credits", { ...f, credits: Number(f.credits), own_books: true }); toast.success(`Added. ${data.credited_name} now has ${data.balance} AI credits`); setF({ ...f, reference: "", note: "" }); }
    catch (e) { toast.error(errMsg(e)); }
  };
  return (
    <div className="space-y-3 rounded-xl border bg-white p-5" data-testid="sa-voice-grant">
      <h3 className="font-heading text-lg font-bold">Grant AI credits</h3>
      <div className="grid gap-3 sm:grid-cols-4">
        <div className="space-y-1 sm:col-span-2"><Label className="text-xs">Organization</Label><select className="h-10 w-full rounded-md border bg-white px-2 text-sm" value={f.business_id} onChange={(e) => setF({ ...f, business_id: e.target.value })} data-testid="sa-voice-grant-org"><option value="">Choose</option>{orgs.map((o) => <option key={o.id} value={o.id}>{o.name}{o.owner_email ? ` · ${o.owner_email}` : ""}</option>)}</select></div>
        <div className="space-y-1"><Label className="text-xs">AI credits</Label><Input type="number" value={f.credits} onChange={(e) => setF({ ...f, credits: e.target.value })} data-testid="sa-voice-grant-credits" /></div>
        <div className="space-y-1"><Label className="text-xs">Reference</Label><Input value={f.reference} onChange={(e) => setF({ ...f, reference: e.target.value })} placeholder="e.g. goodwill" data-testid="sa-voice-grant-ref" /></div>
      </div>
      <Button onClick={grant} disabled={!f.business_id || f.reference.trim().length < 2} data-testid="sa-voice-grant-submit">Add AI credits</Button>
      <p className="text-xs text-slate-500">Paid packs bought by UPI / NEFT are added automatically when you verify them in the UPI / NEFT payments tab.</p>
    </div>
  );
};

export const VoiceAiAdmin = () => (<div className="space-y-5" data-testid="sa-voice-ai"><Settings /><Grant /></div>);
