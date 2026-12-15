import { useState } from "react";
import { toast } from "sonner";
import { UserPlus } from "lucide-react";
import { api, errMsg } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { STATES } from "@/lib/format";
import { fillEmpty, stateFromCode, useGstinAutofill } from "@/lib/gstin";

// "+ Add client" right above a client picker: creates the customer (ERP party or Sundry Debtors ledger) and selects it.
export const QuickClient = ({ erp = false, onAdded, label, testid = "quick-add-client" }) => {
  const [open, setOpen] = useState(false);
  const BLANK = { name: "", gstin: "", mobile: "", state: "", address: "" };
  const [f, setF] = useState(BLANK);
  useGstinAutofill(open ? f.gstin : "", (d) => setF((x) => ({ ...fillEmpty(x, { name: d.name, address: d.address, mobile: d.phone }), state: d.state || x.state })));
  const setGstin = (g) => setF((x) => ({ ...x, gstin: g, state: g.length >= 2 && stateFromCode(g.slice(0, 2)) ? stateFromCode(g.slice(0, 2)) : x.state }));
  const [busy, setBusy] = useState(false);
  const save = async () => {
    setBusy(true);
    try {
      const { data } = erp ? await api.post("/erp/parties", { kind: "client", company_name: f.name, gstin: f.gstin, mobile: f.mobile, state: f.state, address: f.address })
        : await api.post("/ledgers", { name: f.name, group: "sundry_debtors", gstin: f.gstin, phone: f.mobile, state: f.state, address: f.address });
      toast.success(`Client ${f.name} added`); onAdded(data); setOpen(false); setF(BLANK);
    } catch (e) { toast.error(errMsg(e)); } finally { setBusy(false); }
  };
  const btn = <button type="button" onClick={() => setOpen(true)} className="flex items-center gap-1 text-xs font-medium text-primary hover:underline" data-testid={`${testid}-button`}><UserPlus className="h-3.5 w-3.5" />Add client</button>;
  return (
    <div>
      <div className="flex items-center justify-between">{label}{!open && btn}</div>
      {open && <div className="mb-1 grid grid-cols-1 gap-1 rounded-md border bg-slate-50 p-2 sm:grid-cols-2" data-testid={`${testid}-form`}>
      <Input className="h-9" placeholder="Client name" value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} data-testid={`${testid}-name`} />
      <Input className="h-9" placeholder="GSTIN (optional)" value={f.gstin} maxLength={15} onChange={(e) => setGstin(e.target.value.toUpperCase())} data-testid={`${testid}-gstin`} />
      <select className="h-9 rounded-md border bg-white px-2 text-sm" value={f.state} onChange={(e) => setF({ ...f, state: e.target.value })} data-testid={`${testid}-state`}><option value="">State</option>{STATES.map((x) => <option key={x} value={x}>{x}</option>)}</select>
      <Input className="h-9" placeholder="Address (optional)" value={f.address} onChange={(e) => setF({ ...f, address: e.target.value })} data-testid={`${testid}-address`} />
      <Input className="h-9" placeholder="Mobile" value={f.mobile} onChange={(e) => setF({ ...f, mobile: e.target.value })} data-testid={`${testid}-mobile`} />
      <div className="flex gap-1"><Button size="sm" disabled={busy || !f.name.trim()} onClick={save} data-testid={`${testid}-save`}>Add</Button><Button size="sm" variant="ghost" onClick={() => setOpen(false)}>Cancel</Button></div>
      </div>}
    </div>
  );
};
