import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { Download, Landmark, QrCode, Trash2 } from "lucide-react";
import { api, errMsg } from "@/lib/api";
import { amt, dmy, todayIso } from "@/lib/format";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { DateInput } from "@/components/DateInput";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";

const Card = ({ title, children, testid }) => <div className="rounded-xl border bg-white p-5 space-y-3" data-testid={testid}>{title && <h2 className="font-heading text-lg font-bold">{title}</h2>}{children}</div>;
const useBanks = () => { const [b, setB] = useState([]); useEffect(() => { api.get("/ledgers").then((r) => setB(r.data.filter((l) => ["bank", "cash"].includes(l.group)))); }, []); return b; };

const NewLoan = ({ onAdded }) => {
  const [f, setF] = useState({ lender: "", principal: "", rate: "", months: "", first_emi: todayIso() });
  const save = async () => {
    try { await api.post("/banking/loans", { ...f, principal: Number(f.principal), rate: Number(f.rate), months: Number(f.months) }); toast.success("Loan added"); setF({ lender: "", principal: "", rate: "", months: "", first_emi: todayIso() }); onAdded(); }
    catch (e) { toast.error(errMsg(e)); }
  };
  return (
    <Card title="Add a loan" testid="loan-new">
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
        {[["lender", "Lender (bank / NBFC)"], ["principal", "Loan amount"], ["rate", "Interest % a year"], ["months", "Tenure (months)"]].map(([k, l]) =>
          <div key={k} className="space-y-1"><Label className="text-xs">{l}</Label><Input value={f[k]} type={k === "lender" ? "text" : "number"} onChange={(e) => setF({ ...f, [k]: e.target.value })} data-testid={`loan-${k}`} /></div>)}
        <div className="space-y-1"><Label className="text-xs">First EMI date</Label><DateInput value={f.first_emi} onChange={(v) => setF({ ...f, first_emi: v })} testid="loan-first-emi" /></div>
      </div>
      <Button onClick={save} disabled={!f.lender || !f.principal || !f.months} data-testid="loan-save">Add loan and build EMI schedule</Button>
      <p className="text-xs text-slate-500">A "Loan - lender" ledger (Loans) and an "Interest on Loans" ledger are created if they do not exist.</p>
    </Card>
  );
};

const LoanCard = ({ l, banks, onChange }) => {
  const [open, setOpen] = useState(false);
  const [bank, setBank] = useState("");
  const [busy, setBusy] = useState(false);
  const pay = async (r) => {
    if (!bank) return toast.error("Choose the bank the EMI was paid from");
    setBusy(true);
    try { await api.post(`/banking/loans/${l.id}/emis/${r.n}/pay`, { date: r.due <= todayIso() ? r.due : todayIso(), bank_ledger_id: bank }); toast.success(`EMI ${r.n} posted`); onChange(); }
    catch (e) { toast.error(errMsg(e)); } finally { setBusy(false); }
  };
  const del = async () => { try { await api.delete(`/banking/loans/${l.id}`); onChange(); } catch (e) { toast.error(errMsg(e)); } };
  return (
    <Card testid={`loan-${l.id}`}>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div><div className="font-heading text-lg font-bold">{l.lender}</div><div className="text-sm text-slate-500">{amt(l.principal)} at {l.rate}% for {l.months} months · EMI <b className="font-mono">{amt(l.emi)}</b></div></div>
        <div className="flex gap-6 text-sm">
          <div><div className="text-xs text-slate-500">Outstanding</div><div className="font-mono font-bold" data-testid={`loan-outstanding-${l.id}`}>{amt(l.outstanding)}</div></div>
          <div><div className="text-xs text-slate-500">Next EMI</div><div className="font-mono" data-testid={`loan-next-${l.id}`}>{l.next ? dmy(l.next.due) : "Closed"}</div></div>
          {l.overdue_count > 0 && <div className="text-rose-600 font-semibold" data-testid={`loan-overdue-${l.id}`}>{l.overdue_count} EMI overdue</div>}
        </div>
        <div className="flex gap-2"><Button size="sm" variant="outline" onClick={() => setOpen(!open)} data-testid={`loan-toggle-${l.id}`}>{open ? "Hide" : "EMI schedule"}</Button>{l.paid_count === 0 && <Button size="sm" variant="ghost" onClick={del} data-testid={`loan-delete-${l.id}`}><Trash2 className="h-4 w-4" /></Button>}</div>
      </div>
      {open && <>
        <div className="flex items-center gap-2 text-sm"><span>Pay EMIs from</span><select className="h-9 rounded-md border bg-white px-2" value={bank} onChange={(e) => setBank(e.target.value)} data-testid={`loan-bank-${l.id}`}><option value="">Choose bank</option>{banks.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}</select></div>
        <div className="max-h-96 overflow-auto"><table className="w-full eb-table text-sm"><thead><tr><th>#</th><th>Due</th><th className="text-right">EMI</th><th className="text-right">Interest</th><th className="text-right">Principal</th><th className="text-right">Balance</th><th></th></tr></thead>
          <tbody>{l.schedule.map((r) => <tr key={r.n} className={r.overdue ? "bg-rose-50" : ""}><td>{r.n}</td><td>{dmy(r.due)}</td><td className="text-right font-mono">{amt(r.emi)}</td><td className="text-right font-mono">{amt(r.interest)}</td><td className="text-right font-mono">{amt(r.principal)}</td><td className="text-right font-mono">{amt(r.balance)}</td>
            <td>{r.paid ? <span className="text-xs text-emerald-700">Posted {r.voucher_no}</span> : r.n === l.next?.n && <Button size="sm" disabled={busy} onClick={() => pay(r)} data-testid={`loan-pay-${l.id}-${r.n}`}>Post EMI</Button>}</td></tr>)}</tbody></table></div>
      </>}
    </Card>
  );
};

const Loans = () => {
  const [rows, setRows] = useState(null);
  const banks = useBanks();
  const load = useCallback(() => api.get("/banking/loans").then((r) => setRows(r.data)).catch((e) => toast.error(errMsg(e))), []);
  useEffect(() => { load(); }, [load]);
  return <div className="space-y-4"><NewLoan onAdded={load} />{rows?.map((l) => <LoanCard key={l.id} l={l} banks={banks} onChange={load} />)}{rows?.length === 0 && <p className="text-slate-500" data-testid="loans-empty">No loans yet.</p>}</div>;
};

const Payee = ({ p, onSaved }) => {
  const [f, setF] = useState({ beneficiary: p.beneficiary || p.name, account_no: p.account_no, ifsc: p.ifsc, email: p.email });
  const save = async () => { try { await api.put("/banking/payees", { ledger_id: p.ledger_id, ...f }); toast.success("Bank details saved"); onSaved(); } catch (e) { toast.error(errMsg(e)); } };
  return <div className="flex flex-wrap gap-2"><Input className="h-8 w-40" placeholder="Beneficiary name" value={f.beneficiary} onChange={(e) => setF({ ...f, beneficiary: e.target.value })} data-testid={`payee-name-${p.ledger_id}`} /><Input className="h-8 w-40" placeholder="Account no." value={f.account_no} onChange={(e) => setF({ ...f, account_no: e.target.value })} data-testid={`payee-acc-${p.ledger_id}`} /><Input className="h-8 w-32" placeholder="IFSC" value={f.ifsc} onChange={(e) => setF({ ...f, ifsc: e.target.value.toUpperCase() })} data-testid={`payee-ifsc-${p.ledger_id}`} /><Button size="sm" variant="outline" onClick={save} data-testid={`payee-save-${p.ledger_id}`}>Save</Button></div>;
};

const Bulk = () => {
  const [rows, setRows] = useState([]);
  const [pick, setPick] = useState({});
  const [f, setF] = useState({ debit_account: "", value_date: todayIso(), layout: "generic" });
  const [batches, setBatches] = useState([]);
  const [post, setPost] = useState({ bank: "", date: todayIso() });
  const banks = useBanks();
  const load = useCallback(() => { api.get("/banking/payees").then((r) => setRows(r.data)); api.get("/banking/batches").then((r) => setBatches(r.data)); }, []);
  useEffect(() => { load(); }, [load]);
  const lines = Object.entries(pick).filter(([, v]) => Number(v) > 0).map(([ledger_id, v]) => ({ ledger_id, amount: Number(v) }));
  const make = async () => {
    try {
      const r = await api.post("/banking/bulk-file", { ...f, lines }, { responseType: "blob" });
      const url = URL.createObjectURL(r.data);
      Object.assign(document.createElement("a"), { href: url, download: `bulk_${f.layout}_${f.value_date}.csv` }).click();
      URL.revokeObjectURL(url); toast.success("Bulk payment file downloaded"); setPick({}); load();
    } catch (e) { toast.error(e.response?.data instanceof Blob ? JSON.parse(await e.response.data.text()).detail : errMsg(e)); }
  };
  const postBatch = async (b) => { try { const { data } = await api.post(`/banking/batches/${b.id}/post`, { bank_ledger_id: post.bank, date: post.date }); toast.success(`Posted ${data.voucher_nos.length} payments`); load(); } catch (e) { toast.error(errMsg(e)); } };
  return (
    <div className="space-y-4">
      <Card title="Suppliers to pay" testid="bulk-payees">
        <div className="overflow-x-auto"><table className="w-full eb-table min-w-[900px] text-sm"><thead><tr><th>Supplier</th><th className="text-right">Payable</th><th>Bank details</th><th className="text-right">Pay now</th></tr></thead>
          <tbody>{rows.map((p) => <tr key={p.ledger_id}><td>{p.name}</td><td className="text-right font-mono">{amt(p.payable)}</td><td><Payee p={p} onSaved={load} /></td>
            <td className="text-right"><Input className="ml-auto h-8 w-32 text-right" type="number" value={pick[p.ledger_id] ?? ""} onChange={(e) => setPick({ ...pick, [p.ledger_id]: e.target.value })} data-testid={`bulk-amount-${p.ledger_id}`} /></td></tr>)}
            {!rows.length && <tr><td colSpan={4} className="text-center text-slate-500">No supplier ledgers yet.</td></tr>}</tbody></table></div>
        <div className="grid gap-3 sm:grid-cols-4">
          <div className="space-y-1"><Label className="text-xs">Your debit account no.</Label><Input value={f.debit_account} onChange={(e) => setF({ ...f, debit_account: e.target.value })} data-testid="bulk-debit-account" /></div>
          <div className="space-y-1"><Label className="text-xs">Value date</Label><DateInput value={f.value_date} onChange={(v) => setF({ ...f, value_date: v })} testid="bulk-value-date" /></div>
          <div className="space-y-1"><Label className="text-xs">File layout</Label><select className="h-10 w-full rounded-md border bg-white px-2 text-sm" value={f.layout} onChange={(e) => setF({ ...f, layout: e.target.value })} data-testid="bulk-layout"><option value="generic">Generic CSV</option><option value="hdfc">HDFC Bank</option><option value="icici">ICICI Bank</option><option value="sbi">SBI</option></select></div>
          <div className="flex items-end"><Button onClick={make} disabled={!lines.length || !f.debit_account} data-testid="bulk-download"><Download className="mr-1 h-4 w-4" />Download file ({lines.length})</Button></div>
        </div>
        <p className="text-xs text-slate-500">Rs 2 lakh and above goes as RTGS, below as NEFT. Bank templates change from time to time, so check the columns with your bank's corporate net banking once.</p>
      </Card>
      <Card title="Files made" testid="bulk-batches">
        <div className="flex flex-wrap items-center gap-2 text-sm"><span>Post confirmed payments from</span><select className="h-9 rounded-md border bg-white px-2" value={post.bank} onChange={(e) => setPost({ ...post, bank: e.target.value })} data-testid="batch-bank"><option value="">Choose bank</option>{banks.filter((b) => b.group === "bank").map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}</select><DateInput className="w-40" value={post.date} onChange={(v) => setPost({ ...post, date: v })} testid="batch-date" /></div>
        <ul className="text-sm">{batches.map((b) => <li key={b.id} className="flex flex-wrap items-center justify-between gap-2 border-b py-2" data-testid={`batch-${b.id}`}><span>{dmy(b.value_date)} · {b.layout.toUpperCase()} · {b.lines.length} payments · <b className="font-mono">{amt(b.total)}</b></span>
          {b.posted === true ? <span className="text-xs text-emerald-700">Posted {b.voucher_nos?.join(", ")}</span> : <Button size="sm" disabled={!post.bank} onClick={() => postBatch(b)} data-testid={`batch-post-${b.id}`}>Post payments</Button>}</li>)}
          {!batches.length && <li className="text-slate-500">No files yet.</li>}</ul>
      </Card>
    </div>
  );
};

export default function Banking() {
  return (
    <div className="space-y-6" data-testid="banking-page">
      <div><h1 className="font-heading text-3xl font-extrabold tracking-tight">Banking</h1><p className="mt-1 text-slate-500">Loans and EMIs, bulk supplier payments, and UPI collections.</p></div>
      <Tabs defaultValue="loans">
        <TabsList><TabsTrigger value="loans" data-testid="banking-tab-loans"><Landmark className="mr-1 h-4 w-4" />Loans & EMI</TabsTrigger><TabsTrigger value="bulk" data-testid="banking-tab-bulk">Bulk NEFT / RTGS</TabsTrigger><TabsTrigger value="upi" data-testid="banking-tab-upi"><QrCode className="mr-1 h-4 w-4" />UPI QR</TabsTrigger></TabsList>
        <TabsContent value="loans" className="mt-5"><Loans /></TabsContent>
        <TabsContent value="bulk" className="mt-5"><Bulk /></TabsContent>
        <TabsContent value="upi" className="mt-5"><Card title="UPI QR on invoices" testid="banking-upi">
          <p className="text-sm text-slate-700">Every invoice print and shared link carries a standard UPI QR with the amount and the invoice number (UPI note and reference). Add your UPI ID in Settings → Company.</p>
          <p className="text-sm text-slate-700">When the bank statement is uploaded (CA Clients → client → Bank statement upload), a receipt whose narration quotes the invoice number is matched to that invoice automatically and posted against it.</p>
          <p className="text-xs text-slate-500">Live bank feeds through an Account Aggregator need a licensed partner and are not available yet.</p>
        </Card></TabsContent>
      </Tabs>
    </div>
  );
}
