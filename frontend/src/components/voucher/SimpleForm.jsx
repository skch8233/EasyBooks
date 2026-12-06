import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { LedgerSelect } from "@/components/LedgerSelect";
import { SIMPLE } from "./voucherUtils";
import { BillsButton, CostCentrePick } from "./BillAlloc";

export const SimpleForm = ({ type, ledgers, value, onChange, centres, voucherId }) => {
  const cfg = SIMPLE[type];
  const led = ledgers.find((l) => l.id === value.b);
  const bSide = cfg.aSide === "debit" ? "credit" : "debit";
  return (
    <div className="grid gap-5 md:grid-cols-[1fr_1fr_220px]" data-testid="simple-voucher-form">
      <div className="space-y-2">
        <Label>{cfg.a}</Label>
        <LedgerSelect ledgers={ledgers} groups={cfg.aGroups} value={value.a} onChange={(a) => onChange({ ...value, a })} testid="simple-ledger-a" placeholder="Select cash / bank" />
      </div>
      <div className="space-y-2">
        <Label>{cfg.b}</Label>
        <LedgerSelect ledgers={ledgers.filter((l) => l.id !== value.a)} groups={cfg.bGroups} value={value.b} onChange={(b) => onChange({ ...value, b, bill_refs: [], cost_centre_id: null })} testid="simple-ledger-b" />
        <div className="flex flex-wrap gap-2">
          <CostCentrePick centres={centres} led={led} value={value.cost_centre_id} onChange={(cost_centre_id) => onChange({ ...value, cost_centre_id })} testid="simple-cost-centre" />
          <BillsButton led={led} side={bSide} amount={Number(value.amount) || 0} refs={value.bill_refs} voucherId={voucherId} onChange={(bill_refs) => onChange({ ...value, bill_refs })} testid="simple-bills" />
        </div>
      </div>
      <div className="space-y-2">
        <Label>Amount (₹)</Label>
        <Input type="number" min="0" step="0.01" value={value.amount} onChange={(e) => onChange({ ...value, amount: e.target.value, bill_refs: [] })} className="h-11 text-right num text-lg" data-testid="simple-amount-input" />
      </div>
    </div>
  );
};
