import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { FileDown, FileSpreadsheet, Pencil, Plus, Star, Trash2 } from "lucide-react";
import { api, errMsg } from "@/lib/api";
import { useApp } from "@/context/AppContext";
import { amt } from "@/lib/format";
import { exportExcel, exportPdf } from "@/lib/export";
import { Button } from "@/components/ui/button";
import { DateInput } from "@/components/DateInput";
import { LocationDialog, KIND_LABEL } from "./LocationDialog";

export const StockLocations = () => {
  const { canWrite, settings } = useApp();
  const [locs, setLocs] = useState([]);
  const [sum, setSum] = useState(null);
  const [date, setDate] = useState("");
  const [dlg, setDlg] = useState(null);
  const load = useCallback(() => {
    api.get("/stock-locations").then((r) => setLocs(r.data));
    api.get("/stock-locations/summary", { params: date ? { to_date: date } : {} }).then((r) => setSum(r.data));
  }, [date]);
  useEffect(() => { load(); }, [load]);
  const act = async (fn, msg) => { try { const { data } = await fn(); toast.success(data?.deactivated ? "Location has past entries, so it was made inactive" : msg); load(); } catch (e) { toast.error(errMsg(e)); } };
  const cols = sum ? [{ key: "name", label: "Item" }, { key: "unit", label: "Unit" }, ...sum.locations.map((l) => ({ key: l.id, label: l.name, num: true })), { key: "total", label: "Total", num: true }, { key: "value", label: "Value", num: true }] : [];
  const flat = sum ? sum.rows.map((r) => ({ ...r, ...r.qty })) : [];
  const exp = (k) => { const sec = [{ title: "Stock by location", columns: cols, rows: flat }]; const sub = date ? `As on ${date}` : "Today"; k === "x" ? exportExcel("Stock by Location", sub, sec) : exportPdf("Stock by Location", sub, sec, settings?.company_name); };
  return (
    <div className="space-y-6" data-testid="stock-locations">
      <section className="rounded-xl border bg-white">
        <div className="flex items-center gap-2 border-b p-4"><h2 className="font-heading text-lg font-bold mr-auto">Locations</h2>
          {canWrite && <Button size="sm" onClick={() => setDlg({})} data-testid="location-add-btn"><Plus className="h-4 w-4 mr-1" />Add location</Button>}</div>
        <div className="divide-y">{locs.map((l) => <div key={l.id} className={`flex flex-wrap items-center gap-3 px-4 py-3 ${l.active ? "" : "opacity-50"}`} data-testid={`location-row-${l.id}`}>
          <div className="mr-auto"><div className="font-medium">{l.name}{l.is_main && <span className="ml-2 rounded bg-primary/10 px-1.5 py-0.5 text-[10px] font-bold text-primary" data-testid="location-main-badge">MAIN</span>}{!l.active && <span className="ml-2 text-xs">(inactive)</span>}</div>
            <div className="text-xs text-slate-500">{KIND_LABEL[l.kind]}{l.address ? ` · ${l.address}` : ""}</div></div>
          {canWrite && l.active && <>
            {!l.is_main && <Button size="sm" variant="ghost" title="Make main location" onClick={() => window.confirm(`Make ${l.name} the main location? New entries without a location will count here. Past entries stay where they are.`) && act(() => api.post(`/stock-locations/${l.id}/main`), "Main location changed")} data-testid={`location-main-${l.id}`}><Star className="h-4 w-4" /></Button>}
            <Button size="sm" variant="ghost" onClick={() => setDlg(l)} data-testid={`location-edit-${l.id}`}><Pencil className="h-4 w-4" /></Button>
            {!l.is_main && <Button size="sm" variant="ghost" className="text-red-600" onClick={() => window.confirm(`Remove ${l.name}?`) && act(() => api.delete(`/stock-locations/${l.id}`), "Location removed")} data-testid={`location-delete-${l.id}`}><Trash2 className="h-4 w-4" /></Button>}
          </>}
        </div>)}</div>
        <p className="px-4 pb-4 text-xs text-slate-500">Opening stock and entries without a location count at the main location.</p>
      </section>
      {sum && <section className="rounded-xl border bg-white" data-testid="stock-by-location">
        <div className="flex flex-wrap items-end gap-2 border-b p-4"><h2 className="font-heading text-lg font-bold mr-auto">Stock by location</h2>
          <div className="w-44"><DateInput value={date} onChange={setDate} testid="stock-by-location-date" /></div>
          <Button size="sm" variant="outline" onClick={() => exp("x")} data-testid="stock-by-location-excel"><FileSpreadsheet className="h-4 w-4 mr-1" />Excel</Button>
          <Button size="sm" variant="outline" onClick={() => exp("p")} data-testid="stock-by-location-pdf"><FileDown className="h-4 w-4 mr-1" />PDF</Button></div>
        <div className="overflow-x-auto"><table className="w-full eb-table">
          <thead><tr><th>Item</th>{sum.locations.map((l) => <th key={l.id} className="!text-right">{l.name}</th>)}<th className="!text-right">Total</th><th className="!text-right">Value (₹)</th></tr></thead>
          <tbody>{sum.rows.map((r) => <tr key={r.item_id} data-testid={`stock-loc-row-${r.item_id}`}><td className="font-medium">{r.name} <span className="text-xs text-slate-500">{r.unit}</span></td>
            {sum.locations.map((l) => <td key={l.id} className={`text-right num ${r.qty[l.id] < 0 ? "text-red-600" : r.qty[l.id] ? "" : "text-slate-300"}`} data-testid={`stock-loc-qty-${r.item_id}-${l.id}`}>{r.qty[l.id]}</td>)}
            <td className="text-right num font-semibold">{r.total}</td><td className="text-right num">{amt(r.value)}</td></tr>)}
            {!sum.rows.length && <tr><td colSpan={sum.locations.length + 3} className="py-8 text-center text-slate-500">No stock items yet.</td></tr>}</tbody>
          <tfoot><tr><td>Value at avg cost</td>{sum.locations.map((l) => <td key={l.id} className="text-right num" data-testid={`stock-loc-value-${l.id}`}>{amt(sum.location_value[l.id])}</td>)}<td /><td className="text-right num">{amt(sum.total_value)}</td></tr></tfoot>
        </table></div>
      </section>}
      {dlg && <LocationDialog loc={dlg} onClose={() => setDlg(null)} onSaved={() => { setDlg(null); load(); }} />}
    </div>
  );
};
