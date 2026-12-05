import { useEffect, useState } from "react";
import { toast } from "sonner";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { api, errMsg } from "@/lib/api";
import { useApp } from "@/context/AppContext";
import { DateInput } from "@/components/DateInput";

const EMPTY = { name: "", hsn: "", unit: "Nos", gst_rate: 18, sale_rate: "", purchase_rate: "", opening_qty: 0, opening_rate: "", reorder_level: 0, barcode: "", mrp: "", item_type: "goods", expiry_date: "" };
const FIELDS = [
  ["name", "Item name", "text", "sm:col-span-2"], ["hsn", "HSN / SAC", "text"], ["unit", "Unit (Nos, Kg, Ltr, Box...)", "text"],
  ["sale_rate", "Sale rate (₹)", "number"], ["purchase_rate", "Purchase rate (₹)", "number"],
  ["opening_qty", "Opening quantity", "number"], ["opening_rate", "Opening rate (₹ per unit)", "number"], ["reorder_level", "Low stock alert at (qty)", "number"], ["barcode", "Barcode (optional)", "text"], ["mrp", "MRP (₹, optional)", "number"],
];

export const StockDialog = ({ open, item, onClose, onSaved }) => {
  const { settings, industry } = useApp();
  const retail = industry?.industry_type === "retail";
  const [f, setF] = useState(EMPTY);
  const [busy, setBusy] = useState(false);
  useEffect(() => { if (open) setF(item ? { ...EMPTY, ...item } : EMPTY); }, [open, item]);
  const rates = settings?.gst_rates || [0, 5, 12, 18, 28];

  const save = async () => {
    if (retail && !f.expiry_date) return toast.error("Enter the expiry date - it is required for every Retail item");
    setBusy(true);
    const num = (k) => Number(f[k]) || 0;
    const body = { ...f, gst_rate: Number(f.gst_rate), sale_rate: num("sale_rate"), purchase_rate: num("purchase_rate"), opening_qty: num("opening_qty"), opening_rate: num("opening_rate"), reorder_level: num("reorder_level"), mrp: num("mrp"), barcode: (f.barcode || "").trim() };
    try {
      item ? await api.put(`/stock-items/${item.id}`, body) : await api.post("/stock-items", body);
      toast.success(`Item "${f.name}" saved`);
      onSaved();
    } catch (e) { toast.error(errMsg(e)); } finally { setBusy(false); }
  };

  return (
    <Dialog open={open} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-w-2xl max-h-[90vh] overflow-y-auto" data-testid="stock-dialog">
        <DialogHeader><DialogTitle className="font-heading text-xl">{item ? "Edit Stock Item" : "New Stock Item"}</DialogTitle></DialogHeader>
        <div className="grid gap-4 sm:grid-cols-2">
          {FIELDS.map(([k, l, t, cls]) => (
            <div key={k} className={`space-y-1.5 ${cls || ""}`}><Label>{l}</Label>
              <Input className={`h-11 ${t === "number" ? "num text-right" : ""} ${k === "hsn" ? "font-mono" : ""}`} type={t} step="any" min={k === "opening_qty" ? undefined : "0"} value={f[k]} onChange={(e) => setF({ ...f, [k]: e.target.value })} data-testid={`stock-${k}-input`} /></div>
          ))}
          {retail && <div className="space-y-1.5"><Label>Expiry date <span className="text-red-600">*</span></Label>
            <DateInput value={f.expiry_date || ""} onChange={(v) => setF({ ...f, expiry_date: v })} testid="stock-expiry-input" />
            {item && !item.expiry_date && <div className="text-xs text-amber-700" data-testid="stock-expiry-missing-note">This item has no expiry date yet - please add it.</div>}</div>}
          <div className="space-y-1.5"><Label>Item type</Label>
            <div className="flex flex-wrap gap-2" data-testid="stock-item-type">
              {[["goods", "Trading goods"], ["raw", "Raw material"], ["semi", "Semi-finished"], ["finished", "Finished goods"], ["scrap", "Scrap"]].map(([k, l]) =>
                <button type="button" key={k} onClick={() => setF({ ...f, item_type: k })} data-testid={`stock-type-${k}`}
                  className={`h-9 px-3 rounded-md border text-xs ${(f.item_type || "goods") === k ? "bg-primary text-white border-primary" : "bg-white hover:bg-slate-50"}`}>{l}</button>)}
            </div></div>
          <div className="space-y-1.5"><Label>GST rate</Label>
            <div className="flex flex-wrap gap-2" data-testid="stock-gst-rate">
              {rates.map((r) => <button type="button" key={r} onClick={() => setF({ ...f, gst_rate: r })} data-testid={`stock-gst-${r}`}
                className={`h-11 px-4 rounded-md border text-sm font-mono ${Number(f.gst_rate) === r ? "bg-primary text-white border-primary" : "bg-white hover:bg-slate-50"}`}>{r}%</button>)}
            </div></div>
        </div>
        <div className="flex justify-end gap-2 pt-2">
          <Button variant="outline" onClick={onClose}>Cancel</Button>
          <Button onClick={save} disabled={busy || !f.name.trim()} className="px-6" data-testid="stock-save-button">Save Item</Button>
        </div>
      </DialogContent>
    </Dialog>
  );
};
