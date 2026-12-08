import { useState } from "react";
import { toast } from "sonner";
import { api, errMsg } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

const BLANK = { holder: "", bank_name: "", account_no: "", ifsc: "", branch: "", upi_id: "" };
const FIELDS = [["holder", "Account holder name"], ["bank_name", "Bank name"], ["account_no", "Account number"], ["ifsc", "IFSC code"], ["branch", "Branch"], ["upi_id", "UPI ID (optional)"]];

export const BankRedeem = ({ d, reload }) => {
  const [edit, setEdit] = useState(!d.bank);
  const [f, setF] = useState(BLANK);
  const [credits, setCredits] = useState("");
  const [busy, setBusy] = useState(false);
  const saveBank = async () => {
    setBusy(true);
    try { await api.put("/share-earn/bank", f); toast.success("Bank details saved securely"); setEdit(false); setF(BLANK); reload(); } catch (e) { toast.error(errMsg(e)); } finally { setBusy(false); }
  };
  const redeem = async () => {
    if (!window.confirm(`Redeem ${credits} credits for ₹${(credits * d.credit_value).toLocaleString("en-IN")}? The credits are locked until the payout is made.`)) return;
    setBusy(true);
    try { const { data } = await api.post("/share-earn/redeem", { credits: Number(credits) }); toast.success(`${data.number} submitted. Payout within 48 hours after verification.`); setCredits(""); reload(); }
    catch (e) { toast.error(errMsg(e)); } finally { setBusy(false); }
  };
  const avail = d.stats.available_credits;
  return (
    <div className="grid gap-5 lg:grid-cols-2">
      <div className="rounded-2xl border bg-white p-6 space-y-4" data-testid="se-bank-card">
        <div className="flex items-center justify-between"><h2 className="font-heading text-lg font-bold">Payout bank account</h2>
          {d.bank && !edit && <Button size="sm" variant="outline" onClick={() => setEdit(true)} data-testid="se-bank-edit">Change</Button>}</div>
        {d.bank && !edit ? <div className="text-sm space-y-1" data-testid="se-bank-saved">
          <div className="font-medium">{d.bank.holder}</div><div>{d.bank.bank_name} · {d.bank.branch}</div>
          <div className="font-mono">A/c {d.bank.account_masked} · IFSC {d.bank.ifsc}</div>{d.bank.upi_masked && <div>UPI {d.bank.upi_masked}</div>}
          <div className={`inline-block rounded-full px-2 py-0.5 text-xs font-semibold ${d.bank.verification === "verified" ? "bg-emerald-50 text-emerald-700" : d.bank.verification === "failed" ? "bg-red-50 text-red-700" : "bg-amber-50 text-amber-700"}`} data-testid="se-bank-verification">
            {d.bank.verification === "verified" ? "Verified" : d.bank.verification === "failed" ? "Verification failed - please update" : "Verified by our team before the first payout"}</div></div>
          : <div className="grid gap-3 sm:grid-cols-2">{FIELDS.map(([k, l]) => <div key={k} className="space-y-1"><Label>{l}</Label>
            <Input value={f[k]} onChange={(e) => setF({ ...f, [k]: k === "ifsc" ? e.target.value.toUpperCase() : e.target.value })} className={k === "account_no" || k === "ifsc" ? "font-mono" : ""} data-testid={`se-bank-${k}`} /></div>)}
            <p className="sm:col-span-2 text-xs text-slate-500">Stored encrypted. You and our support only ever see the last 4 digits; the full number is visible only to the payout administrator.</p>
            <div className="sm:col-span-2 flex gap-2"><Button disabled={busy || !f.holder || !f.account_no || f.ifsc.length !== 11 || !f.bank_name} onClick={saveBank} data-testid="se-bank-save">Save bank details</Button>
              {d.bank && <Button variant="outline" onClick={() => setEdit(false)}>Cancel</Button>}</div></div>}
      </div>
      <div className="rounded-2xl border bg-white p-6 space-y-4" data-testid="se-redeem-card">
        <h2 className="font-heading text-lg font-bold">Redeem credits</h2>
        <div className="text-sm text-slate-600">Available: <b className="font-mono" data-testid="se-redeem-available">{avail}</b> credits = ₹{(Math.max(avail, 0) * d.credit_value).toLocaleString("en-IN")} · minimum {d.min_redeem_credits} credits</div>
        <div className="flex flex-wrap items-end gap-2"><div className="space-y-1"><Label>Credits to redeem</Label>
          <Input type="number" min={d.min_redeem_credits} max={avail} value={credits} onChange={(e) => setCredits(e.target.value.replace(/\D/g, ""))} className="w-40 font-mono" data-testid="se-redeem-input" /></div>
          <Button disabled={busy || !d.bank || !credits || Number(credits) < d.min_redeem_credits || Number(credits) > avail} onClick={redeem} data-testid="se-redeem-submit">Request payout{credits ? ` ₹${(credits * d.credit_value).toLocaleString("en-IN")}` : ""}</Button></div>
        {!d.bank && <p className="text-xs text-amber-700">Add your bank account first.</p>}
        <p className="text-xs text-slate-500">Paid by NEFT/UPI within 48 hours after verification. You get an email with the UTR when it's paid.</p>
      </div>
    </div>
  );
};
