import { useEffect, useState } from "react";
import { toast } from "sonner";
import { Plus, Trash2 } from "lucide-react";
import { api, errMsg } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { SearchSelect } from "@/components/SearchSelect";
import { Card, Td, Th, useList } from "@/components/industry/common";
import { money } from "@/components/ai/common";

const Settings = ({ s, onDone }) => {
  const [f, setF] = useState(null);
  useEffect(() => { if (s) setF((x) => x || { credits_per_page: s.credits_per_page, instruction_credits: s.instruction_credits, packs: s.packs.map(({ key, credits, price }) => ({ key, credits, price })) }); }, [s]);
  const reset = () => { setF(null); onDone(); };
  if (!f) return null;
  const setPack = (i, k, v) => setF({ ...f, packs: f.packs.map((p, j) => (j === i ? { ...p, [k]: v } : p)) });
  const save = async () => {
    try {
      await api.put("/super/ai/settings", { credits_per_page: Number(f.credits_per_page), instruction_credits: Number(f.instruction_credits), packs: f.packs.map((p) => ({ key: p.key, credits: Number(p.credits), price: Number(p.price) })) });
      toast.success("AI credit settings saved"); reset();
    } catch (e) { toast.error(errMsg(e)); }
  };
  return (
    <Card className="space-y-4" data-testid="super-ai-settings">
      <div className="font-semibold">AI credit pricing</div>
      <div className="grid gap-3 sm:grid-cols-2 max-w-md">
        <div className="space-y-1"><Label className="text-xs">Credits per page read</Label><Input type="number" step="0.5" value={f.credits_per_page} onChange={(e) => setF({ ...f, credits_per_page: e.target.value })} data-testid="super-ai-per-page" /></div>
        <div className="space-y-1"><Label className="text-xs">Credits per AI instruction (2-5)</Label><Input type="number" value={f.instruction_credits} onChange={(e) => setF({ ...f, instruction_credits: e.target.value })} data-testid="super-ai-per-instruction" /></div>
      </div>
      <table className="text-sm"><thead><tr className="text-left"><Th>Pack key</Th><Th>Credits</Th><Th>Price ₹ (+18% GST)</Th><Th /></tr></thead>
        <tbody>{f.packs.map((p, i) => <tr key={i} data-testid={`super-ai-pack-${i}`}>
          <Td><Input className="h-9 w-28" value={p.key} onChange={(e) => setPack(i, "key", e.target.value.toLowerCase())} data-testid={`super-ai-pack-key-${i}`} /></Td>
          <Td><Input className="h-9 w-28 num" type="number" value={p.credits} onChange={(e) => setPack(i, "credits", e.target.value)} data-testid={`super-ai-pack-credits-${i}`} /></Td>
          <Td><Input className="h-9 w-28 num" type="number" value={p.price} onChange={(e) => setPack(i, "price", e.target.value)} data-testid={`super-ai-pack-price-${i}`} /></Td>
          <Td><Button size="sm" variant="ghost" disabled={f.packs.length < 2} onClick={() => setF({ ...f, packs: f.packs.filter((_, j) => j !== i) })} data-testid={`super-ai-pack-remove-${i}`}><Trash2 className="h-4 w-4" /></Button></Td>
        </tr>)}</tbody></table>
      <div className="flex gap-2"><Button variant="outline" size="sm" onClick={() => setF({ ...f, packs: [...f.packs, { key: `p${f.packs.length + 1}`, credits: 1000, price: 999 }] })} data-testid="super-ai-pack-add"><Plus className="h-4 w-4 mr-1" />Add pack</Button>
        <Button size="sm" onClick={save} data-testid="super-ai-save">Save pricing</Button></div>
    </Card>
  );
};

const Grant = ({ onDone }) => {
  const [orgs, setOrgs] = useState([]);
  const [f, setF] = useState({ business_id: "", credits: "", reference: "", amount: "", note: "" });
  useEffect(() => { api.get("/super/orgs").then((r) => setOrgs(r.data)).catch(() => {}); }, []);
  const go = async () => {
    try { const { data } = await api.post("/super/ai/credits", { ...f, credits: Number(f.credits), amount: Number(f.amount) || 0 }); toast.success(`Credits added. New balance ${data.balance}`); setF({ business_id: "", credits: "", reference: "", amount: "", note: "" }); onDone(); }
    catch (e) { toast.error(errMsg(e)); }
  };
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  return (
    <Card className="grid gap-3 md:grid-cols-6 items-end" data-testid="super-ai-grant">
      <div className="md:col-span-6 font-semibold">Add credits after a cash / bank payment</div>
      <div className="space-y-1 md:col-span-2"><Label className="text-xs">CA firm / organization</Label><SearchSelect options={orgs.map((o) => ({ value: o.id, label: o.name, sub: o.owner_email }))} value={f.business_id} onChange={(v) => setF({ ...f, business_id: v })} testid="super-ai-grant-org" /></div>
      <div className="space-y-1"><Label className="text-xs">Credits</Label><Input type="number" value={f.credits} onChange={set("credits")} data-testid="super-ai-grant-credits" /></div>
      <div className="space-y-1"><Label className="text-xs">Amount received ₹</Label><Input type="number" value={f.amount} onChange={set("amount")} data-testid="super-ai-grant-amount" /></div>
      <div className="space-y-1"><Label className="text-xs">Payment reference</Label><Input value={f.reference} onChange={set("reference")} data-testid="super-ai-grant-ref" /></div>
      <Button onClick={go} disabled={!f.business_id || !(Number(f.credits) > 0) || f.reference.trim().length < 2} data-testid="super-ai-grant-submit">Add credits</Button>
    </Card>
  );
};

export const SuperAiCredits = () => {
  const [d, load] = useList("/super/ai");
  return (
    <div className="space-y-4" data-testid="super-ai">
      <Settings s={d?.settings} onDone={load} />
      <Grant onDone={load} />
      <Card className="overflow-x-auto !p-3"><table className="w-full text-sm" data-testid="super-ai-wallets"><thead><tr className="text-left"><Th>Organization</Th><Th>Owner</Th><Th r>Balance</Th><Th r>Used</Th></tr></thead>
        <tbody>{(d?.wallets || []).map((w) => <tr key={w.business_id} className="border-t" data-testid={`super-ai-wallet-${w.business_id}`}><Td>{w.name}</Td><Td>{w.email}</Td><Td r>{money(w.balance)}</Td><Td r>{money(w.used)}</Td></tr>)}
          {d && !d.wallets.length && <tr><td colSpan={4} className="py-4 text-center text-slate-500">No AI credits yet.</td></tr>}</tbody></table></Card>
    </div>
  );
};
