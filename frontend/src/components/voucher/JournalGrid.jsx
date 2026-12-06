import { Plus, Trash2 } from "lucide-react";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { LedgerSelect } from "@/components/LedgerSelect";
import { amt } from "@/lib/format";
import { emptyLine, linesTotals } from "./voucherUtils";
import { BillsButton, CostCentrePick } from "./BillAlloc";

export const JournalGrid = ({ ledgers, lines, setLines, centres, voucherId }) => {
  const t = linesTotals(lines);
  const set = (i, k, v) => setLines(lines.map((l, j) => (j === i ? { ...l, [k]: v, ...(k === "debit" && v ? { credit: "" } : {}), ...(k === "credit" && v ? { debit: "" } : {}),
    ...(["ledger_id", "debit", "credit"].includes(k) ? { bill_refs: [] } : {}), ...(k === "ledger_id" ? { cost_centre_id: null } : {}) } : l)));
  const byId = Object.fromEntries(ledgers.map((l) => [l.id, l]));
  const balanced = t.diff === 0 && t.dr > 0;

  return (
    <div className="space-y-3" data-testid="journal-grid">
      <div className="hidden md:grid grid-cols-[1fr_180px_180px_44px] gap-3 text-xs font-semibold uppercase text-slate-500 px-1">
        <span>Ledger / Particulars</span><span className="text-right">Debit (₹)</span><span className="text-right">Credit (₹)</span><span />
      </div>
      {lines.map((l, i) => (
        <div key={i} className="grid grid-cols-2 md:grid-cols-[1fr_180px_180px_44px] gap-3 items-center">
          <div className="col-span-2 md:col-span-1">
            <LedgerSelect ledgers={ledgers} value={l.ledger_id} onChange={(v) => set(i, "ledger_id", v)} testid={`line-${i}-ledger`} />
          </div>
          <Input type="number" min="0" step="0.01" placeholder="Dr" value={l.debit} onChange={(e) => set(i, "debit", e.target.value)} className="h-11 text-right num" data-testid={`line-${i}-debit`} />
          <Input type="number" min="0" step="0.01" placeholder="Cr" value={l.credit} onChange={(e) => set(i, "credit", e.target.value)} className="h-11 text-right num" data-testid={`line-${i}-credit`} />
          <button type="button" disabled={lines.length <= 2} onClick={() => setLines(lines.filter((_, j) => j !== i))} className="h-11 w-11 hidden md:flex items-center justify-center rounded-md text-slate-400 hover:text-red-600 hover:bg-red-50 disabled:opacity-30" data-testid={`line-${i}-remove`}>
            <Trash2 className="h-4 w-4" />
          </button>
          {(() => { const led = byId[l.ledger_id]; const side = Number(l.debit) > 0 ? "debit" : "credit"; const amount = Number(l.debit) || Number(l.credit) || 0;
            return (led && (centres?.length || ["sundry_debtors", "sundry_creditors"].includes(led.group))) ? <div className="col-span-2 md:col-span-4 -mt-1 flex flex-wrap gap-2 md:pl-1 empty:hidden">
              <CostCentrePick centres={centres} led={led} value={l.cost_centre_id} onChange={(v) => set(i, "cost_centre_id", v)} testid={`line-${i}-cost-centre`} />
              <BillsButton led={led} side={side} amount={amount} refs={l.bill_refs} voucherId={voucherId} onChange={(r) => set(i, "bill_refs", r)} testid={`line-${i}-bills`} />
            </div> : null; })()}
        </div>
      ))}
      <Button type="button" variant="outline" onClick={() => setLines([...lines, emptyLine()])} data-testid="add-line-button"><Plus className="h-4 w-4 mr-1" /> Add line</Button>
      <div className={`flex flex-wrap items-center justify-end gap-6 rounded-lg px-4 py-3 border ${balanced ? "bg-emerald-50 border-emerald-200" : "bg-amber-50 border-amber-200"}`} data-testid="balance-indicator">
        <span className="text-sm">Total Dr <b className="num ml-1" data-testid="total-debit">{amt(t.dr)}</b></span>
        <span className="text-sm">Total Cr <b className="num ml-1" data-testid="total-credit">{amt(t.cr)}</b></span>
        <span className={`text-sm font-semibold ${balanced ? "text-emerald-700" : "text-amber-700"}`} data-testid="balance-status">
          {balanced ? "Balanced" : `Difference ${amt(Math.abs(t.diff))} ${t.diff > 0 ? "Dr" : "Cr"}`}
        </span>
      </div>
    </div>
  );
};
