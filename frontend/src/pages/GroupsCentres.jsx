import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { FolderTree, Target, Trash2, Plus } from "lucide-react";
import { api, errMsg } from "@/lib/api";
import { useApp } from "@/context/AppContext";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

const sel = "h-10 w-full rounded-md border bg-white px-3 text-sm";

const Subgroups = ({ groups, canWrite }) => {
  const [rows, setRows] = useState([]);
  const [f, setF] = useState({ name: "", parent_group: "indirect_expense", parent_id: "" });
  const load = useCallback(() => api.get("/subgroups").then((r) => setRows(r.data)), []);
  useEffect(() => { load(); }, [load]);
  const add = async () => {
    try { await api.post("/subgroups", { ...f, parent_id: f.parent_id || null }); toast.success(`Subgroup "${f.name}" created`); setF({ ...f, name: "", parent_id: "" }); load(); } catch (e) { toast.error(errMsg(e)); }
  };
  const del = async (s) => { if (!window.confirm(`Delete subgroup "${s.name}"?`)) return; try { await api.delete(`/subgroups/${s.id}`); load(); } catch (e) { toast.error(errMsg(e)); } };
  return (
    <section className="rounded-xl border bg-white p-6 space-y-4" data-testid="subgroups-section">
      <div className="flex items-center gap-2"><FolderTree className="h-5 w-5 text-primary" /><h2 className="font-heading text-lg font-bold">Ledger groups & subgroups</h2></div>
      <p className="text-sm text-slate-500">The 15 primary groups keep the balance sheet and P&L correct. Add your own subgroups (and subgroups inside them) under any primary group, then pick one in the ledger form.</p>
      {canWrite && <div className="grid gap-3 md:grid-cols-[1fr_1fr_1fr_auto] items-end">
        <div className="space-y-1.5"><Label>Subgroup name</Label><Input value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} placeholder="e.g. Office Expenses" data-testid="subgroup-name" /></div>
        <div className="space-y-1.5"><Label>Primary group</Label><select className={sel} value={f.parent_group} onChange={(e) => setF({ ...f, parent_group: e.target.value, parent_id: "" })} data-testid="subgroup-parent-group">
          {groups.map((g) => <option key={g.key} value={g.key}>{g.name}</option>)}</select></div>
        <div className="space-y-1.5"><Label>Inside subgroup (optional)</Label><select className={sel} value={f.parent_id} onChange={(e) => setF({ ...f, parent_id: e.target.value })} data-testid="subgroup-parent-id">
          <option value="">— none —</option>{rows.filter((r) => r.parent_group === f.parent_group).map((r) => <option key={r.id} value={r.id}>{r.path}</option>)}</select></div>
        <Button onClick={add} disabled={!f.name.trim()} data-testid="subgroup-add"><Plus className="h-4 w-4 mr-1" />Add</Button>
      </div>}
      <table className="w-full eb-table"><thead><tr><th>Subgroup</th><th>Under</th><th className="!text-right">Ledgers</th><th /></tr></thead>
        <tbody>
          {!rows.length && <tr><td colSpan={4} className="text-center text-slate-500 py-6" data-testid="subgroups-empty">No subgroups yet.</td></tr>}
          {rows.map((r) => <tr key={r.id} data-testid={`subgroup-row-${r.id}`}><td className="font-medium">{r.path}</td><td className="text-slate-600">{r.group_name}</td><td className="text-right num">{r.ledgers}</td>
            <td className="text-right">{canWrite && <Button size="sm" variant="ghost" className="text-red-600" onClick={() => del(r)} data-testid={`subgroup-delete-${r.id}`}><Trash2 className="h-4 w-4" /></Button>}</td></tr>)}
        </tbody></table>
    </section>
  );
};

const CostCentres = ({ canWrite }) => {
  const [d, setD] = useState({ categories: [], centres: [] });
  const [cat, setCat] = useState("");
  const [f, setF] = useState({ name: "", category_id: "", parent_id: "" });
  const load = useCallback(() => api.get("/cost-centres").then((r) => { setD(r.data); setF((x) => ({ ...x, category_id: x.category_id || r.data.categories[0]?.id || "" })); }), []);
  useEffect(() => { load(); }, [load]);
  const addCat = async () => { try { await api.post("/cost-categories", { name: cat }); setCat(""); toast.success("Cost category added"); load(); } catch (e) { toast.error(errMsg(e)); } };
  const add = async () => { try { await api.post("/cost-centres", { ...f, parent_id: f.parent_id || null }); toast.success(`Cost centre "${f.name}" added`); setF({ ...f, name: "" }); load(); } catch (e) { toast.error(errMsg(e)); } };
  const del = async (c) => { if (!window.confirm(`Delete cost centre "${c.name}"?`)) return; try { await api.delete(`/cost-centres/${c.id}`); load(); } catch (e) { toast.error(errMsg(e)); } };
  const delCat = async (c) => { try { await api.delete(`/cost-categories/${c.id}`); load(); } catch (e) { toast.error(errMsg(e)); } };
  return (
    <section className="rounded-xl border bg-white p-6 space-y-4" data-testid="cost-centres-section">
      <div className="flex items-center gap-2"><Target className="h-5 w-5 text-primary" /><h2 className="font-heading text-lg font-bold">Cost categories & cost centres</h2></div>
      <p className="text-sm text-slate-500">Track income and expenses by branch, department, vehicle or anything else. Choose a cost centre on income / expense lines while entering vouchers; see the Cost Centre report.</p>
      {canWrite && <div className="grid gap-3 md:grid-cols-2">
        <div className="flex items-end gap-2"><div className="flex-1 space-y-1.5"><Label>New cost category</Label><Input value={cat} onChange={(e) => setCat(e.target.value)} placeholder="e.g. Branches" data-testid="cost-category-name" /></div>
          <Button variant="outline" onClick={addCat} disabled={!cat.trim()} data-testid="cost-category-add">Add category</Button></div>
        {d.categories.length > 0 && <div className="grid grid-cols-[1fr_1fr_auto] gap-2 items-end">
          <div className="space-y-1.5"><Label>Cost centre</Label><Input value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} placeholder="e.g. Pune branch" data-testid="cost-centre-name" /></div>
          <div className="space-y-1.5"><Label>Category</Label><select className={sel} value={f.category_id} onChange={(e) => setF({ ...f, category_id: e.target.value, parent_id: "" })} data-testid="cost-centre-category">
            {d.categories.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</select></div>
          <Button onClick={add} disabled={!f.name.trim()} data-testid="cost-centre-add"><Plus className="h-4 w-4 mr-1" />Add</Button></div>}
      </div>}
      <div className="grid gap-4 md:grid-cols-2">
        {d.categories.map((c) => <div key={c.id} className="rounded-lg border p-4" data-testid={`cost-category-${c.id}`}>
          <div className="flex items-center mb-2"><b className="mr-auto">{c.name}</b>{canWrite && !d.centres.some((x) => x.category_id === c.id) && <Button size="sm" variant="ghost" className="text-red-600 h-7" onClick={() => delCat(c)} data-testid={`cost-category-delete-${c.id}`}><Trash2 className="h-3 w-3" /></Button>}</div>
          {d.centres.filter((x) => x.category_id === c.id).map((x) => <div key={x.id} className="flex items-center text-sm py-1 border-t" data-testid={`cost-centre-row-${x.id}`}><span className="mr-auto">{x.name}</span>
            {canWrite && <Button size="sm" variant="ghost" className="h-7 text-red-600" onClick={() => del(x)} data-testid={`cost-centre-delete-${x.id}`}><Trash2 className="h-3 w-3" /></Button>}</div>)}
          {!d.centres.some((x) => x.category_id === c.id) && <p className="text-xs text-slate-400">No cost centres yet.</p>}
        </div>)}
      </div>
    </section>
  );
};

export default function GroupsCentres() {
  const { canWrite } = useApp();
  const [groups, setGroups] = useState([]);
  useEffect(() => { api.get("/groups").then((r) => setGroups(r.data)); }, []);
  return (
    <div className="space-y-6" data-testid="groups-centres-page">
      <div><h1 className="font-heading text-3xl font-extrabold tracking-tight">Groups & Cost Centres</h1><p className="text-slate-500 mt-1">Organise ledgers your way and analyse results by cost centre.</p></div>
      <Subgroups groups={groups} canWrite={canWrite} />
      <CostCentres canWrite={canWrite} />
    </div>
  );
}
