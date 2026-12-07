import { useEffect, useState } from "react";
import { toast } from "sonner";
import { Plus, Trash2 } from "lucide-react";
import { api, errMsg } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { SearchSelect } from "@/components/SearchSelect";
import { Card, Td, Th, sel, useList } from "@/components/industry/common";
import { money } from "@/components/ai/common";

const Settings = ({ s, onDone }) => {
  const [f, setF] = useState(null);
  useEffect(() => { if (s) setF((x) => x || { credits_per_page: s.credits_per_page, instruction_credits: s.instruction_credits, chat_credits: s.chat_credits ?? 1, packs: s.packs.map(({ key, credits, price }) => ({ key, credits, price })) }); }, [s]);
  const reset = () => { setF(null); onDone(); };
  if (!f) return null;
  const setPack = (i, k, v) => setF({ ...f, packs: f.packs.map((p, j) => (j === i ? { ...p, [k]: v } : p)) });
  const save = async () => {
    try {
      await api.put("/super/ai/settings", { credits_per_page: Number(f.credits_per_page), instruction_credits: Number(f.instruction_credits), chat_credits: Number(f.chat_credits), packs: f.packs.map((p) => ({ key: p.key, credits: Number(p.credits), price: Number(p.price) })) });
      toast.success("AI credit settings saved"); reset();
    } catch (e) { toast.error(errMsg(e)); }
  };
  return (
    <Card className="space-y-4" data-testid="super-ai-settings">
      <div className="font-semibold">AI credit pricing</div>
      <div className="grid gap-3 sm:grid-cols-2 max-w-md">
        <div className="space-y-1"><Label className="text-xs">Credits per page read</Label><Input type="number" step="0.5" value={f.credits_per_page} onChange={(e) => setF({ ...f, credits_per_page: e.target.value })} data-testid="super-ai-per-page" /></div>
        <div className="space-y-1"><Label className="text-xs">Credits per AI instruction (2-5)</Label><Input type="number" value={f.instruction_credits} onChange={(e) => setF({ ...f, instruction_credits: e.target.value })} data-testid="super-ai-per-instruction" /></div>
        <div className="space-y-1"><Label className="text-xs">Credits per Ask Your Books question</Label><Input type="number" value={f.chat_credits} onChange={(e) => setF({ ...f, chat_credits: e.target.value })} data-testid="super-ai-per-chat" /></div>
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

const Grant = ({ firms, onDone }) => {
  const [orgs, setOrgs] = useState([]);
  const blank = { business_id: "", firm_id: "", credits: "", reference: "", amount: "", note: "", own_books: false };
  const [f, setF] = useState(blank);
  const [t, setT] = useState(null);
  const [last, setLast] = useState(null);
  useEffect(() => { api.get("/super/orgs").then((r) => setOrgs(r.data)).catch(() => {}); }, []);
  useEffect(() => {
    if (!f.business_id) { setT(null); return; }
    api.get("/super/ai/target", { params: { business_id: f.business_id, firm_id: f.firm_id } }).then((r) => setT(r.data)).catch(() => setT(null));
  }, [f.business_id, f.firm_id]);
  const fid = new Set((firms || []).map((x) => x.id));
  const opts = [...(firms || []).map((x) => ({ value: x.id, label: x.name, sub: `CA firm · ${x.clients} client${x.clients === 1 ? "" : "s"} · balance ${money(x.balance)}` })),
    ...orgs.filter((o) => !fid.has(o.id)).map((o) => ({ value: o.id, label: o.name, sub: o.owner_email }))];
  const go = async () => {
    try {
      const { data } = await api.post("/super/ai/credits", { ...f, credits: Number(f.credits), amount: Number(f.amount) || 0 });
      setLast(data); toast.success(`${f.credits} credits added to ${data.credited_name}`); setF(blank); onDone();
    } catch (e) { toast.error(errMsg(e)); }
  };
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  const many = t?.client && t.firms.length > 1;
  return (
    <Card className="grid gap-3 md:grid-cols-6 items-end" data-testid="super-ai-grant">
      <div className="md:col-span-6"><div className="font-semibold">Add credits after a cash / bank payment</div>
        <div className="text-xs text-slate-500">Credits belong to the CA firm and are shared by all its clients. Picking a client sends them to the firm that manages it.</div></div>
      <div className="space-y-1 md:col-span-2"><Label className="text-xs">CA firm (or a client business)</Label><SearchSelect options={opts} value={f.business_id} onChange={(v) => setF({ ...f, business_id: v, firm_id: "" })} testid="super-ai-grant-org" />
        <label className="flex items-center gap-2 text-xs text-slate-600 mt-1"><input type="checkbox" checked={f.own_books} onChange={(e) => setF({ ...f, own_books: e.target.checked })} data-testid="super-ai-grant-own" />For this business's own books (owner's AI wallet, not its CA firm)</label></div>
      <div className="space-y-1"><Label className="text-xs">Credits</Label><Input type="number" value={f.credits} onChange={set("credits")} data-testid="super-ai-grant-credits" /></div>
      <div className="space-y-1"><Label className="text-xs">Amount received ₹</Label><Input type="number" value={f.amount} onChange={set("amount")} data-testid="super-ai-grant-amount" /></div>
      <div className="space-y-1"><Label className="text-xs">Payment reference</Label><Input value={f.reference} onChange={set("reference")} data-testid="super-ai-grant-ref" /></div>
      <Button onClick={go} disabled={!f.business_id || !t?.target || !(Number(f.credits) > 0) || f.reference.trim().length < 2} data-testid="super-ai-grant-submit">Add credits</Button>
      {t && <div className="md:col-span-6 text-sm" data-testid="super-ai-grant-target">
        {many && <div className="flex flex-wrap items-center gap-2 text-amber-800">{t.client.name} is managed by {t.firms.length} CA firms. Credit which firm?
          <select className={sel + " !w-auto"} value={f.firm_id} onChange={set("firm_id")} data-testid="super-ai-grant-firm"><option value="">Choose firm...</option>{t.firms.map((x) => <option key={x.id} value={x.id}>{x.name}</option>)}</select></div>}
        {t.target && <div className={t.client ? "text-sky-800" : "text-slate-600"}>{t.client ? `${t.client.name} is a client - credits go to its CA firm ` : "Credits go to "}<b>{t.target.name}</b> (balance now {money(t.target.balance)}).</div>}
      </div>}
      {last && <div className="md:col-span-6 rounded-md border border-emerald-200 bg-emerald-50 px-3 py-2 text-sm text-emerald-800" data-testid="super-ai-grant-result">
        Added to <b>{last.credited_name}</b>{last.redirected_from ? ` (picked client ${last.redirected_from})` : ""}. New balance: <b className="num">{money(last.balance)}</b></div>}
    </Card>
  );
};

const Stranded = ({ rows, onDone }) => {
  const [pick, setPick] = useState({});
  if (!rows?.length) return null;
  const move = async (r) => {
    try { const { data } = await api.post("/super/ai/move", { client_bid: r.business_id, firm_id: pick[r.business_id] }); toast.success(`${data.moved} credits moved. Firm balance ${money(data.balance)}`); onDone(); }
    catch (e) { toast.error(errMsg(e)); }
  };
  return (
    <Card className="space-y-2 border-amber-300 bg-amber-50" data-testid="super-ai-stranded">
      <div className="font-semibold text-amber-900">Credits sitting on client businesses (managed by several CA firms)</div>
      {rows.map((r) => <div key={r.business_id} className="flex flex-wrap items-center gap-2 text-sm" data-testid={`super-ai-stranded-${r.business_id}`}>
        <span className="font-medium">{r.name}</span><span className="num">{money(r.balance)} credits</span>
        <select className={sel + " !w-auto"} value={pick[r.business_id] || ""} onChange={(e) => setPick({ ...pick, [r.business_id]: e.target.value })} data-testid={`super-ai-stranded-firm-${r.business_id}`}>
          <option value="">Move to firm...</option>{r.firms.map((x) => <option key={x.id} value={x.id}>{x.name}</option>)}</select>
        <Button size="sm" disabled={!pick[r.business_id]} onClick={() => move(r)} data-testid={`super-ai-stranded-move-${r.business_id}`}>Move</Button>
      </div>)}
    </Card>
  );
};

export const SuperAiCredits = () => {
  const [d, load] = useList("/super/ai");
  return (
    <div className="space-y-4" data-testid="super-ai">
      <Settings s={d?.settings} onDone={load} />
      <Grant firms={d?.firms} onDone={load} />
      <Stranded rows={d?.stranded} onDone={load} />
      <Card className="overflow-x-auto !p-3"><table className="w-full text-sm" data-testid="super-ai-wallets"><thead><tr className="text-left"><Th>Organization</Th><Th>Type</Th><Th>Owner</Th><Th r>Balance</Th><Th r>Used</Th></tr></thead>
        <tbody>{(d?.wallets || []).map((w) => <tr key={w.business_id} className="border-t" data-testid={`super-ai-wallet-${w.business_id}`}><Td>{w.name}</Td><Td>{w.is_firm ? "CA firm" : "Business"}</Td><Td>{w.email}</Td><Td r>{money(w.balance)}</Td><Td r>{money(w.used)}</Td></tr>)}
          {d && !d.wallets.length && <tr><td colSpan={5} className="py-4 text-center text-slate-500">No AI credits yet.</td></tr>}</tbody></table></Card>
    </div>
  );
};
