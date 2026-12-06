import { useEffect, useState } from "react";
import { ListChecks } from "lucide-react";
import { api } from "@/lib/api";
import { amt, dmy, round2 } from "@/lib/format";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";

export const PL_GROUPS = ["sales", "purchase", "direct_income", "indirect_income", "direct_expense", "indirect_expense"];
const SETTLE = { sundry_debtors: "credit", sundry_creditors: "debit" };

// true when this side of a party line settles bills (customer credited / supplier debited)
export const settles = (led, side) => !!led && SETTLE[led.group] === side;

export const CostCentrePick = ({ centres, led, value, onChange, testid }) => {
  if (!centres?.length || !led || !PL_GROUPS.includes(led.group)) return null;
  return (
    <select className="h-9 rounded-md border bg-white px-2 text-xs max-w-[220px]" value={value || ""} onChange={(e) => onChange(e.target.value || null)} data-testid={testid}>
      <option value="">Cost centre: none</option>{centres.map((c) => <option key={c.id} value={c.id}>{c.category} › {c.name}</option>)}
    </select>
  );
};

const BillDialog = ({ led, amount, refs, voucherId, onClose, onSave }) => {
  const [d, setD] = useState(null);
  const [a, setA] = useState(() => Object.fromEntries((refs || []).filter((r) => r.type === "against").map((r) => [r.ref_id, r.amount])));
  useEffect(() => { api.get("/bills/open", { params: { ledger_id: led.id, exclude_voucher_id: voucherId || undefined } }).then((r) => setD(r.data)); }, [led.id, voucherId]);
  const used = round2(Object.values(a).reduce((s, x) => s + (Number(x) || 0), 0));
  const auto = () => { let left = amount; const n = {}; (d?.bills || []).filter((b) => b.voucher_id).forEach((b) => { const u = Math.min(left, b.pending); if (u > 0) { n[b.voucher_id] = round2(u); left -= u; } }); setA(n); };
  const save = () => onSave(Object.entries(a).filter(([, v]) => Number(v) > 0).map(([id, v]) => ({ type: "against", ref_id: id, amount: Number(v) })));
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-w-2xl" data-testid="bill-alloc-dialog">
        <DialogHeader><DialogTitle>Bill-wise allocation — {led.name}</DialogTitle></DialogHeader>
        <p className="text-sm text-slate-500">Choose the bills this ₹{amt(amount)} settles. Anything not allocated is adjusted against the oldest bills (or kept as an advance).</p>
        {!d ? <div className="text-slate-500">Loading bills...</div> : <div className="max-h-80 overflow-y-auto rounded border"><table className="w-full eb-table">
          <thead><tr><th>Bill</th><th>Date</th><th>Due</th><th className="!text-right">Pending</th><th className="!text-right">Allocate</th></tr></thead>
          <tbody>
            {!d.bills.length && <tr><td colSpan={5} className="text-center text-slate-500 py-6" data-testid="bill-alloc-empty">No open bills for this party.</td></tr>}
            {d.bills.map((b) => <tr key={b.voucher_id || "ob"} data-testid={`bill-row-${b.voucher_no}`}>
              <td className="font-mono text-xs">{b.voucher_no}{b.ref_no !== b.voucher_no && <div className="text-slate-400">{b.ref_no}</div>}</td><td className="text-xs">{b.date ? dmy(b.date) : "-"}</td>
              <td className={`text-xs ${b.overdue ? "text-red-600" : ""}`}>{b.due_date ? dmy(b.due_date) : "-"}</td><td className="text-right num">{amt(b.pending)}</td>
              <td className="text-right">{b.voucher_id ? <Input type="number" min="0" step="0.01" className="h-9 w-32 ml-auto text-right num" value={a[b.voucher_id] ?? ""} onChange={(e) => setA({ ...a, [b.voucher_id]: e.target.value })} data-testid={`bill-alloc-${b.voucher_no}`} />
                : <span className="text-xs text-slate-400">auto</span>}</td></tr>)}
          </tbody></table></div>}
        <div className={`text-sm ${used > amount + 0.005 ? "text-red-600" : "text-slate-600"}`} data-testid="bill-alloc-summary">Allocated ₹{amt(used)} of ₹{amt(amount)} · on account ₹{amt(Math.max(amount - used, 0))}</div>
        <DialogFooter className="gap-2"><Button variant="outline" onClick={auto} data-testid="bill-alloc-auto">Oldest first</Button><Button variant="ghost" onClick={onClose}>Cancel</Button>
          <Button disabled={used > amount + 0.005} onClick={save} data-testid="bill-alloc-save">Save allocation</Button></DialogFooter>
      </DialogContent>
    </Dialog>
  );
};

export const BillsButton = ({ led, side, amount, refs, voucherId, onChange, testid }) => {
  const [open, setOpen] = useState(false);
  if (!settles(led, side) || !(amount > 0)) return null;
  const n = (refs || []).length;
  return (
    <>
      <Button type="button" size="sm" variant="outline" className="h-9 text-xs" onClick={() => setOpen(true)} data-testid={testid}><ListChecks className="h-3 w-3 mr-1" />{n ? `${n} bill${n > 1 ? "s" : ""} allocated` : "Against bills"}</Button>
      {open && <BillDialog led={led} amount={amount} refs={refs} voucherId={voucherId} onClose={() => setOpen(false)} onSave={(r) => { onChange(r); setOpen(false); }} />}
    </>
  );
};
