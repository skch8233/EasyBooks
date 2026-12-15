import { useEffect, useState } from "react";
import { toast } from "sonner";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { api, errMsg } from "@/lib/api";
import { STATES } from "@/lib/format";
import { fillEmpty, useGstinAutofill } from "@/lib/gstin";

const EMPTY = { name: "", group: "sundry_debtors", opening_balance: 0, opening_type: "Dr", gstin: "", state: "", phone: "", email: "", address: "", credit_days: "", dep_method: "none", dep_rate: 0, dep_cost: 0, expense_kind: "", pan: "", tds_section: "", deductee_type: "others", subgroup_id: "", msme_udyam: "", msme_category: "", msme_agreed_days: "", msme_written_agreement: false };
const NATURE_DEFAULT = { asset: "Dr", expense: "Dr", liability: "Cr", income: "Cr" };

const F = ({ label, children }) => <div className="space-y-1.5"><Label>{label}</Label>{children}</div>;

export const LedgerDialog = ({ open, ledger, groups, onClose, onSaved, defaultGroup }) => {
  const [f, setF] = useState(EMPTY);
  const [tdsSecs, setTdsSecs] = useState([]);
  const [subs, setSubs] = useState([]);
  useEffect(() => { if (open) api.get("/subgroups").then((r) => setSubs(r.data)).catch(() => {}); }, [open]);
  useEffect(() => { if (open) api.get("/tds/config").then((r) => setTdsSecs(r.data.sections)).catch(() => {}); }, [open]);
  const [busy, setBusy] = useState(false);
  useEffect(() => { setF(open && ledger ? { ...EMPTY, ...ledger } : { ...EMPTY, ...(defaultGroup ? { group: defaultGroup } : {}) }); }, [open, ledger, defaultGroup]);
  const set = (k) => (e) => setF({ ...f, [k]: e?.target ? e.target.value : e });
  useGstinAutofill(!open || (ledger && f.gstin === ledger.gstin) ? "" : f.gstin, (d) => setF((x) => ({ ...fillEmpty(x, { name: d.name, address: d.address, phone: d.phone, email: d.email }), state: d.state || x.state })));
  const party = ["sundry_debtors", "sundry_creditors"].includes(f.group);

  const save = async () => {
    setBusy(true);
    try {
      const body = { ...f, subgroup_id: f.subgroup_id || null, opening_balance: Number(f.opening_balance) || 0, credit_days: f.credit_days === "" || f.credit_days == null ? null : Number(f.credit_days), msme_udyam: (f.msme_udyam || "").toUpperCase().trim(), msme_category: f.msme_category || "", msme_written_agreement: !!f.msme_written_agreement, msme_agreed_days: !f.msme_written_agreement || f.msme_agreed_days === "" || f.msme_agreed_days == null ? null : Number(f.msme_agreed_days), dep_method: f.dep_method || "none", dep_rate: Number(f.dep_rate) || 0, dep_cost: Number(f.dep_cost) || 0, expense_kind: ["indirect_expense", "direct_expense"].includes(f.group) ? f.expense_kind || "" : "" };
      const { data } = ledger ? await api.put(`/ledgers/${ledger.id}`, body) : await api.post("/ledgers", body);
      toast.success(`Ledger "${f.name}" saved`);
      onSaved(data);
    } catch (e) { toast.error(errMsg(e)); } finally { setBusy(false); }
  };

  return (
    <Dialog open={open} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-w-2xl max-h-[90vh] overflow-y-auto" data-testid="ledger-dialog">
        <DialogHeader><DialogTitle className="font-heading text-xl">{ledger ? "Edit Ledger" : "Create Ledger"}</DialogTitle></DialogHeader>
        <div className="grid gap-4 sm:grid-cols-2">
          <F label="Ledger name"><Input className="h-11" value={f.name} onChange={set("name")} data-testid="ledger-name-input" autoFocus /></F>
          <F label="Group (Under)">
            <Select value={f.group} onValueChange={(g) => setF({ ...f, group: g, subgroup_id: "", opening_type: ledger ? f.opening_type : NATURE_DEFAULT[groups.find((x) => x.key === g)?.nature] || "Dr" })} disabled={!!ledger?.system_key}>
              <SelectTrigger className="h-11" data-testid="ledger-group-select"><SelectValue /></SelectTrigger>
              <SelectContent>{groups.map((g) => <SelectItem key={g.key} value={g.key} data-testid={`ledger-group-option-${g.key}`}>{g.name}</SelectItem>)}</SelectContent>
            </Select>
          </F>
          {subs.some((s) => s.parent_group === f.group) && <F label="Subgroup (optional)"><select className="h-11 w-full rounded-md border px-3 bg-white text-sm" value={f.subgroup_id || ""} onChange={set("subgroup_id")} data-testid="ledger-subgroup-select">
            <option value="">— Directly under the group —</option>{subs.filter((s) => s.parent_group === f.group).map((s) => <option key={s.id} value={s.id}>{s.path}</option>)}</select></F>}
          <F label="Opening balance (₹)"><Input className="h-11 num text-right" type="number" min="0" step="0.01" value={f.opening_balance} onChange={set("opening_balance")} data-testid="ledger-opening-input" /></F>
          <F label="Dr / Cr">
            <Select value={f.opening_type} onValueChange={set("opening_type")}>
              <SelectTrigger className="h-11" data-testid="ledger-opening-type-select"><SelectValue /></SelectTrigger>
              <SelectContent><SelectItem value="Dr">Dr (Debit)</SelectItem><SelectItem value="Cr">Cr (Credit)</SelectItem></SelectContent>
            </Select>
          </F>
            {["indirect_expense", "direct_expense"].includes(f.group) && <F label="In cash flow, treat this expense as"><select className="h-11 w-full rounded-md border px-3 bg-white text-sm" value={f.expense_kind || ""} onChange={set("expense_kind")} data-testid="ledger-expense-kind">
              <option value="">Normal operating expense</option><option value="interest">Interest / finance cost (financing)</option><option value="depreciation">Depreciation (non-cash)</option></select></F>}
            {(party || ["indirect_expense", "direct_expense"].includes(f.group)) && <>
              <F label="TDS section (for payments)"><select className="h-11 w-full rounded-md border px-3 bg-white text-sm" value={f.tds_section || ""} onChange={set("tds_section")} data-testid="ledger-tds-section">
                <option value="">No TDS</option>{tdsSecs.map((s) => <option key={s.code} value={s.code}>{s.code} · {s.name}</option>)}</select></F>
              {f.tds_section && <F label="Deductee type"><select className="h-11 w-full rounded-md border px-3 bg-white text-sm" value={f.deductee_type || "others"} onChange={set("deductee_type")} data-testid="ledger-deductee-type">
                <option value="individual">Individual</option><option value="huf">HUF</option><option value="company">Company</option><option value="firm">Firm / LLP</option><option value="others">Others</option></select></F>}
              {f.tds_section && <F label="PAN (blank = taken from GSTIN; none = 20%)"><Input className="h-11 font-mono uppercase" maxLength={10} value={f.pan || ""} onChange={(e) => setF({ ...f, pan: e.target.value.toUpperCase() })} data-testid="ledger-pan-input" /></F>}
            </>}
            {f.group === "fixed_assets" && <>
              <F label="Depreciation method"><select className="h-11 w-full rounded-md border px-3 bg-white text-sm" value={f.dep_method || "none"} onChange={set("dep_method")} data-testid="ledger-dep-method">
                <option value="none">No depreciation (e.g. land)</option><option value="wdv">Written down value (WDV)</option><option value="slm">Straight line (SLM)</option></select></F>
              {f.dep_method && f.dep_method !== "none" && <F label="Rate % per year (e.g. 15 plant, 40 computers, 10 furniture)"><Input className="h-11 num" type="number" min="0" max="100" step="any" value={f.dep_rate ?? 0} onChange={set("dep_rate")} data-testid="ledger-dep-rate" /></F>}
              {f.dep_method === "slm" && <F label="Original cost of the opening balance (blank = opening value; later purchases and sales are tracked automatically)"><Input className="h-11 num" type="number" min="0" step="any" value={f.dep_cost || ""} onChange={set("dep_cost")} data-testid="ledger-dep-cost" /></F>}
            </>}
          {party && <>
            <F label="GSTIN (optional)"><Input className="h-11 font-mono uppercase" maxLength={15} value={f.gstin} onChange={(e) => setF({ ...f, gstin: e.target.value.toUpperCase() })} data-testid="ledger-gstin-input" /></F>
            <F label="State">
              <Select value={f.state || "none"} onValueChange={(v) => setF({ ...f, state: v === "none" ? "" : v })}>
                <SelectTrigger className="h-11" data-testid="ledger-state-select"><SelectValue /></SelectTrigger>
                <SelectContent><SelectItem value="none">Not set</SelectItem>{STATES.map((s) => <SelectItem key={s} value={s}>{s}</SelectItem>)}</SelectContent>
              </Select>
            </F>
            <F label="Phone (WhatsApp)"><Input className="h-11" value={f.phone} onChange={set("phone")} data-testid="ledger-phone-input" /></F>
            {f.group === "sundry_creditors" && <>
              <F label="MSME category (Udyam)"><select className="h-11 w-full rounded-md border bg-white px-3 text-sm" value={f.msme_category || ""} onChange={set("msme_category")} data-testid="ledger-msme-category-select">
                <option value="">Not MSME</option><option value="micro">Micro</option><option value="small">Small</option><option value="medium">Medium (no 45-day rule)</option></select></F>
              {f.msme_category && <F label="Udyam registration no."><Input className="h-11 font-mono uppercase" maxLength={19} placeholder="UDYAM-MH-01-0012345" value={f.msme_udyam || ""} onChange={set("msme_udyam")} data-testid="ledger-msme-udyam-input" /></F>}
              {["micro", "small"].includes(f.msme_category) && <F label="Payment terms"><label className="flex h-11 items-center gap-2 text-sm"><input type="checkbox" checked={!!f.msme_written_agreement} onChange={(e) => setF({ ...f, msme_written_agreement: e.target.checked })} data-testid="ledger-msme-written-checkbox" />Agreed in writing (else 15 days, MSMED Act s.15)</label></F>}
              {["micro", "small"].includes(f.msme_category) && f.msme_written_agreement && <F label="Agreed payment days (max 45, blank = 45)"><Input className="h-11 num" type="number" min="0" max="45" value={f.msme_agreed_days ?? ""} onChange={set("msme_agreed_days")} data-testid="ledger-msme-days-input" /></F>}
            </>}
            {f.group === "sundry_debtors" && <F label="Credit days (blank = company default)"><Input className="h-11 num" type="number" min="0" max="365" value={f.credit_days ?? ""} onChange={set("credit_days")} data-testid="ledger-credit-days-input" /></F>}
            <F label="Email"><Input className="h-11" value={f.email} onChange={set("email")} data-testid="ledger-email-input" /></F>
            <div className="sm:col-span-2"><F label="Address"><Input className="h-11" value={f.address} onChange={set("address")} data-testid="ledger-address-input" /></F></div>
          </>}
        </div>
        <div className="flex justify-end gap-2 pt-2">
          <Button variant="outline" onClick={onClose} data-testid="ledger-dialog-cancel">Cancel</Button>
          <Button onClick={save} disabled={busy || !f.name.trim()} className="px-6" data-testid="ledger-save-button">Save Ledger</Button>
        </div>
      </DialogContent>
    </Dialog>
  );
};
