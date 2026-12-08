import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { ArrowRight, FileDown, FileSpreadsheet, Plus } from "lucide-react";
import { api, errMsg } from "@/lib/api";
import { useApp } from "@/context/AppContext";
import { dmy } from "@/lib/format";
import { exportExcel, exportPdf } from "@/lib/export";
import { Button } from "@/components/ui/button";
import { TransferDialog } from "./TransferDialog";

export const StockTransfers = ({ onChange }) => {
  const { canWrite, settings } = useApp();
  const [list, setList] = useState([]);
  const [locs, setLocs] = useState([]);
  const [loc, setLoc] = useState("");
  const [open, setOpen] = useState(false);
  const load = useCallback(() => {
    api.get("/stock-locations").then((r) => setLocs(r.data));
    api.get("/stock-locations/transfers", { params: loc ? { location_id: loc } : {} }).then((r) => setList(r.data));
  }, [loc]);
  useEffect(() => { load(); }, [load]);
  const cancel = async (t) => {
    if (!window.confirm(`Cancel ${t.number}? The stock goes back to ${t.from_name}.`)) return;
    try { await api.post(`/stock-locations/transfers/${t.id}/cancel`); toast.success("Transfer cancelled"); load(); onChange?.(); } catch (e) { toast.error(errMsg(e)); }
  };
  const rows = list.flatMap((t) => t.lines.map((l) => ({ no: t.number, date: t.date, from: t.from_name, to: t.to_name, item: l.name, qty: l.qty, unit: l.unit, vehicle: t.vehicle_no, status: t.status, note: t.note })));
  const cols = [{ key: "no", label: "No." }, { key: "date", label: "Date" }, { key: "from", label: "From" }, { key: "to", label: "To" }, { key: "item", label: "Item" },
    { key: "qty", label: "Qty", num: true }, { key: "unit", label: "Unit" }, { key: "vehicle", label: "Vehicle" }, { key: "status", label: "Status" }, { key: "note", label: "Note" }];
  const exp = (k) => { const sec = [{ title: "Stock transfers", columns: cols, rows }]; k === "x" ? exportExcel("Stock Transfers", "", sec) : exportPdf("Stock Transfers", "", sec, settings?.company_name); };
  const active = locs.filter((l) => l.active);
  return (
    <section className="rounded-xl border bg-white" data-testid="stock-transfers">
      <div className="flex flex-wrap items-center gap-2 border-b p-4"><h2 className="font-heading text-lg font-bold mr-auto">Stock transfers</h2>
        <select className="h-9 rounded-md border bg-white px-3 text-sm" value={loc} onChange={(e) => setLoc(e.target.value)} data-testid="transfer-filter-location">
          <option value="">All locations</option>{locs.map((l) => <option key={l.id} value={l.id}>{l.name}</option>)}</select>
        <Button size="sm" variant="outline" onClick={() => exp("x")} data-testid="transfers-excel"><FileSpreadsheet className="h-4 w-4 mr-1" />Excel</Button>
        <Button size="sm" variant="outline" onClick={() => exp("p")} data-testid="transfers-pdf"><FileDown className="h-4 w-4 mr-1" />PDF</Button>
        {canWrite && <Button size="sm" onClick={() => setOpen(true)} disabled={active.length < 2} title={active.length < 2 ? "Add a second location first" : ""} data-testid="transfer-new-btn"><Plus className="h-4 w-4 mr-1" />New transfer</Button>}</div>
      {active.length < 2 && <p className="px-4 pt-3 text-sm text-amber-700" data-testid="transfer-need-locations">Add at least two locations (for example a factory and a godown) in the Locations tab to record transfers.</p>}
      <div className="overflow-x-auto"><table className="w-full eb-table min-w-[800px]">
        <thead><tr><th>No.</th><th>Date</th><th>Movement</th><th>Items</th><th>Vehicle / note</th><th>Status</th><th /></tr></thead>
        <tbody>{!list.length && <tr><td colSpan={7} className="py-8 text-center text-slate-500" data-testid="transfers-empty">No transfers yet.</td></tr>}
          {list.map((t) => <tr key={t.id} className={t.status === "cancelled" ? "opacity-60" : ""} data-testid={`transfer-row-${t.number}`}>
            <td className="font-mono text-xs">{t.number}</td><td className="font-mono text-xs">{dmy(t.date)}</td>
            <td><span className="inline-flex items-center gap-1.5 font-medium">{t.from_name}<ArrowRight className="h-3.5 w-3.5 text-slate-400" />{t.to_name}</span></td>
            <td className="text-sm">{t.lines.map((l) => <div key={l.item_id}>{l.name} · <span className="num">{l.qty}</span> {l.unit}</div>)}</td>
            <td className="text-xs text-slate-600">{t.vehicle_no}{t.vehicle_no && t.note ? " · " : ""}{t.note}<div className="text-slate-400">by {t.created_by}</div></td>
            <td><span className={`rounded-full px-2 py-0.5 text-xs font-semibold ${t.status === "active" ? "bg-emerald-50 text-emerald-700" : "bg-slate-100 text-slate-500"}`} data-testid={`transfer-status-${t.number}`}>{t.status === "active" ? "Done" : "Cancelled"}</span></td>
            <td className="text-right">{canWrite && t.status === "active" && <Button size="sm" variant="ghost" className="text-red-600" onClick={() => cancel(t)} data-testid={`transfer-cancel-${t.number}`}>Cancel</Button>}</td>
          </tr>)}</tbody></table></div>
      {open && <TransferDialog locs={active} onClose={() => setOpen(false)} onSaved={() => { setOpen(false); load(); onChange?.(); }} />}
    </section>
  );
};
