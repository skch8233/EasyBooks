import { useEffect, useState } from "react";
import { toast } from "sonner";
import { Columns3, Bookmark, Trash2 } from "lucide-react";
import { api, errMsg } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";

// Per-user column choices and saved filters for one screen (stored on the server, so they follow the user to any device).
export const usePrefs = (key) => {
  const [prefs, setPrefs] = useState({ hidden_columns: [], filters: [] });
  useEffect(() => { setPrefs({ hidden_columns: [], filters: [] }); api.get(`/prefs/${key}`).then((r) => setPrefs(r.data)).catch(() => {}); }, [key]);
  const save = async (n) => { setPrefs(n); try { await api.put(`/prefs/${key}`, n); } catch (e) { toast.error(errMsg(e)); } };
  return [prefs, save];
};

export const ColumnPicker = ({ columns, prefs, save }) => {
  const hidden = new Set(prefs.hidden_columns);
  const tog = (k) => save({ ...prefs, hidden_columns: hidden.has(k) ? prefs.hidden_columns.filter((x) => x !== k) : [...prefs.hidden_columns, k] });
  return (
    <Popover>
      <PopoverTrigger asChild><Button variant="outline" data-testid="column-picker-button"><Columns3 className="h-4 w-4 mr-1" /> Columns{hidden.size ? ` (${hidden.size} hidden)` : ""}</Button></PopoverTrigger>
      <PopoverContent className="w-60 space-y-2" data-testid="column-picker">
        <div className="text-xs font-semibold uppercase text-slate-500">Show columns</div>
        {columns.map((c, i) => <label key={c.key} className="flex items-center gap-2 text-sm"><Checkbox checked={!hidden.has(c.key)} disabled={i === 0} onCheckedChange={() => tog(c.key)} data-testid={`column-toggle-${c.key}`} />{c.label}</label>)}
      </PopoverContent>
    </Popover>
  );
};

export const SavedFilters = ({ prefs, save, current, onApply }) => {
  const [name, setName] = useState("");
  const add = () => {
    if (!name.trim()) return;
    save({ ...prefs, filters: [...prefs.filters.filter((f) => f.name !== name.trim()), { name: name.trim(), params: current }] });
    toast.success(`Filter "${name.trim()}" saved`);
    setName("");
  };
  return (
    <Popover>
      <PopoverTrigger asChild><Button variant="outline" data-testid="saved-filters-button"><Bookmark className="h-4 w-4 mr-1" /> Saved filters{prefs.filters.length ? ` (${prefs.filters.length})` : ""}</Button></PopoverTrigger>
      <PopoverContent className="w-72 space-y-3" data-testid="saved-filters">
        {prefs.filters.length ? prefs.filters.map((f) => <div key={f.name} className="flex items-center gap-2">
          <button className="flex-1 text-left text-sm rounded px-2 py-1 hover:bg-slate-100" onClick={() => onApply(f.params)} data-testid={`saved-filter-${f.name}`}>{f.name}</button>
          <button className="text-slate-400 hover:text-red-600" onClick={() => save({ ...prefs, filters: prefs.filters.filter((x) => x.name !== f.name) })} data-testid={`saved-filter-delete-${f.name}`}><Trash2 className="h-3 w-3" /></button>
        </div>) : <p className="text-xs text-slate-500">No saved filters yet.</p>}
        <div className="flex gap-2 border-t pt-3"><Input className="h-9" placeholder="Name for current filters" value={name} onChange={(e) => setName(e.target.value)} data-testid="saved-filter-name" />
          <Button size="sm" className="h-9" onClick={add} disabled={!name.trim()} data-testid="saved-filter-save">Save</Button></div>
      </PopoverContent>
    </Popover>
  );
};
