import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { AlertTriangle, CheckCircle2, Download, ExternalLink, FileJson, Info } from "lucide-react";
import { api, errMsg } from "@/lib/api";
import { amt } from "@/lib/format";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

const STATUS = [["individual", "Individual / proprietor"], ["huf", "HUF"], ["firm", "Partnership firm"], ["llp", "LLP"], ["aop", "AOP"], ["boi", "BOI"], ["company", "Company"], ["trust", "Charitable / religious trust"], ["society", "Registered society / NGO"], ["institution", "College / educational institution"], ["political_party", "Political party"]];
const FIELDS = [["pan", "PAN"], ["name", "Name as per PAN"], ["first_name", "First name (individuals)"], ["dob", "Date of birth / incorporation (YYYY-MM-DD)"], ["father_name", "Father's name of the person signing"],
  ["flat", "Flat / door no."], ["area", "Area / locality"], ["city", "City"], ["pincode", "PIN code"], ["email", "Email"], ["mobile", "Mobile"], ["verifier_name", "Person signing"], ["verifier_pan", "PAN of the person signing"], ["place", "Place"]];

const Row = ({ l, v, b, testid }) => <div className={`flex justify-between py-1.5 text-sm ${b ? "border-t font-semibold" : ""}`}><span className="text-slate-600">{l}</span><span className="font-mono" data-testid={testid}>{v}</span></div>;
const Card = ({ title, children, testid }) => <div className="rounded-xl border bg-white p-5 space-y-3" data-testid={testid}><h2 className="font-heading text-lg font-bold">{title}</h2>{children}</div>;

const Vehicles = ({ list, onChange }) => {
  const set = (i, k, v) => onChange(list.map((x, j) => (j === i ? { ...x, [k]: v } : x)));
  return (
    <div className="space-y-2" data-testid="itr-vehicles">
      <div className="text-sm font-semibold">Goods vehicles (only for presumptive tax u/s 44AE)</div>
      {list.length > 0 && <div className="flex flex-wrap gap-2 text-xs font-semibold text-slate-500"><span className="w-36">Registration no.</span><span className="w-28">Capacity (tonnes)</span><span className="w-24">Months held</span><span>Owned / leased / hired</span></div>}
      {list.map((x, i) => <div key={i} className="flex flex-wrap items-center gap-2">
        <Input className="h-9 w-36" placeholder="Reg. no." value={x.reg_no} maxLength={11} onChange={(e) => set(i, "reg_no", e.target.value.toUpperCase())} data-testid={`itr-vehicle-reg-${i}`} />
        <Input className="h-9 w-28" type="number" placeholder="Tonnes" value={x.tonnage} onChange={(e) => set(i, "tonnage", Number(e.target.value))} data-testid={`itr-vehicle-tons-${i}`} />
        <Input className="h-9 w-24" type="number" placeholder="Months" value={x.months} onChange={(e) => set(i, "months", Number(e.target.value))} data-testid={`itr-vehicle-months-${i}`} />
        <select className="h-9 rounded-md border bg-white px-2 text-sm" value={x.ownership} onChange={(e) => set(i, "ownership", e.target.value)} data-testid={`itr-vehicle-own-${i}`}><option value="OWN">Owned</option><option value="LEASE">Leased</option><option value="HIRED">Hired</option></select>
        <Button size="sm" variant="ghost" onClick={() => onChange(list.filter((_, j) => j !== i))} data-testid={`itr-vehicle-remove-${i}`}>Remove</Button>
      </div>)}
      {list.length < 10 && <Button size="sm" variant="outline" onClick={() => onChange([...list, { reg_no: "", tonnage: 0, months: 12, ownership: "OWN" }])} data-testid="itr-vehicle-add">Add vehicle</Button>}
      <p className="text-xs text-slate-500">Rs 1,000 per tonne per month for vehicles over 12 tonnes; Rs 7,500 per month for others.</p>
    </div>
  );
};

const UTILITY = "https://www.incometax.gov.in/iec/foportal/downloads";
const UtilityLink = ({ testid }) => <a href={UTILITY} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 font-semibold text-emerald-700 hover:underline" data-testid={testid}><ExternalLink className="h-3.5 w-3.5" />Download official offline utility (Income Tax Department)</a>;
const STEPS = ["Check the form, figures and the schema check above; fix anything listed.", "Download the JSON file.", "Optional: download the official offline utility for AY 2026-27 and the same ITR form, then import the JSON there to check it or complete the remaining schedules.", "Log in at incometax.gov.in with the PAN.", "Go to e-File → Income Tax Returns → File Income Tax Return.", "Pick AY 2026-27, Online mode, and choose 'upload JSON' / Offline utility for the same ITR form.", "Upload the file, check the pre-filled data and any schedules still blank, then submit.", "E-verify within 30 days (Aadhaar OTP, net banking or DSC). For a tax audit case, the CA must file Form 3CA/3CB-3CD first."];
const Checklist = () => <div className="rounded-lg border p-3" data-testid="itr-upload-checklist"><div className="mb-2 text-sm font-semibold">Upload checklist</div><ol className="list-decimal space-y-1 pl-5 text-sm text-slate-700">{STEPS.map((x, i) => <li key={i} data-testid={`itr-step-${i}`}>{x}{i === 2 && <div className="mt-1"><UtilityLink testid="itr-checklist-utility-link" /></div>}</li>)}</ol></div>;

const Profile = ({ p, onSaved }) => {
  const [f, setF] = useState(p);
  const [busy, setBusy] = useState(false);
  useEffect(() => setF(p), [p]);
  const save = async () => {
    setBusy(true);
    try { const { data } = await api.put("/itr/profile", { ...f, add_back: Number(f.add_back) || 0, deductions: Number(f.deductions) || 0, cash_receipts: f.cash_receipts === "" || f.cash_receipts == null ? null : Number(f.cash_receipts) }); toast.success("ITR profile saved"); onSaved(data); }
    catch (e) { toast.error(errMsg(e)); } finally { setBusy(false); }
  };
  return (
    <Card title="ITR profile" testid="itr-profile">
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        <div className="space-y-1"><Label className="text-xs">Legal status</Label><select className="h-10 w-full rounded-md border bg-white px-2 text-sm" value={f.status} onChange={(e) => setF({ ...f, status: e.target.value })} data-testid="itr-status-select">{STATUS.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></div>
        {FIELDS.map(([k, l]) => <div key={k} className="space-y-1"><Label className="text-xs">{l}</Label><Input className="h-10" value={f[k] || ""} onChange={(e) => setF({ ...f, [k]: ["pan", "verifier_pan"].includes(k) ? e.target.value.toUpperCase() : e.target.value })} data-testid={`itr-${k}`} /></div>)}
        <div className="space-y-1"><Label className="text-xs">Add back (disallowed expenses, Rs)</Label><Input className="h-10" type="number" value={f.add_back ?? 0} onChange={(e) => setF({ ...f, add_back: e.target.value })} data-testid="itr-add-back" /></div>
        <div className="space-y-1"><Label className="text-xs">Deductions (Chapter VI-A etc., Rs)</Label><Input className="h-10" type="number" value={f.deductions ?? 0} onChange={(e) => setF({ ...f, deductions: e.target.value })} data-testid="itr-deductions" /></div>
      </div>
      <div className="flex flex-wrap gap-6 text-sm">
        <label className="flex items-center gap-2"><input type="checkbox" checked={!!f.cash_le_5pct} onChange={(e) => setF({ ...f, cash_le_5pct: e.target.checked })} data-testid="itr-cash-5pct" />Cash receipts and cash payments are each 5% or less of the total</label>
        <label className="flex items-center gap-2"><input type="checkbox" checked={!!f.profession} onChange={(e) => setF({ ...f, profession: e.target.checked })} data-testid="itr-profession" />This is a profession (doctor, CA, lawyer, architect...)</label>
      </div>
      <div className="max-w-sm space-y-1"><Label className="text-xs">44AD: turnover received in cash (blank = from the books)</Label><Input type="number" value={f.cash_receipts ?? ""} onChange={(e) => setF({ ...f, cash_receipts: e.target.value })} data-testid="itr-cash-receipts" /></div>
      <Vehicles list={f.vehicles || []} onChange={(vehicles) => setF({ ...f, vehicles })} />
      <Button onClick={save} disabled={busy} data-testid="itr-profile-save">Save profile</Button>
    </Card>
  );
};

export default function Itr() {
  const [form, setForm] = useState("");
  const [pres, setPres] = useState("");
  const [d, setD] = useState(null);
  const load = useCallback(() => api.get("/itr/prepare", { params: { form: form || undefined, presumptive: pres || undefined } }).then((r) => setD(r.data)).catch((e) => { toast.error(errMsg(e)); setForm(""); setPres(""); }), [form, pres]);
  useEffect(() => { load(); }, [load]);
  const download = async () => {
    try {
      const r = await api.get("/itr/json", { params: { form: form || undefined, presumptive: pres || undefined }, responseType: "blob" });
      const url = URL.createObjectURL(r.data);
      Object.assign(document.createElement("a"), { href: url, download: `${d.form}_AY2026-27_${d.profile.pan || "PAN"}.json` }).click();
      URL.revokeObjectURL(url);
      toast.success("JSON downloaded");
    } catch (e) { toast.error("Fix the items shown before downloading"); }
  };
  if (!d) return <div className="text-slate-500" data-testid="itr-loading">Loading...</div>;
  const c = d.calc, b = d.books, ind = ["individual", "huf", "firm"].includes(d.status);
  return (
    <div className="space-y-6" data-testid="itr-page">
      <div><h1 className="font-heading text-3xl font-extrabold tracking-tight">ITR JSON & tax audit data</h1>
        <p className="mt-1 text-slate-500">FY {d.fy} (AY {d.ay}). Prepared from your books in the official e-filing JSON schema. Upload it at incometax.gov.in → e-File → Income Tax Return → upload JSON.</p></div>
      <Card title="Which ITR form" testid="itr-form-card">
        <div className="flex flex-wrap items-end gap-3">
          <div><div className="text-2xl font-extrabold text-emerald-700" data-testid="itr-form">{d.form}</div><div className="text-xs text-slate-500" data-testid="itr-schema-version">Schema {d.schema_version} · AY {d.ay}</div></div>
          <div className="space-y-1"><Label className="text-xs">Change form</Label><select className="h-10 rounded-md border bg-white px-2 text-sm" value={form} onChange={(e) => setForm(e.target.value)} data-testid="itr-form-select"><option value="">Automatic ({d.auto_form})</option>{d.allowed.map((x) => <option key={x} value={x}>{x}</option>)}</select></div>
          {ind && <div className="space-y-1"><Label className="text-xs">Presumptive tax</Label><select className="h-10 rounded-md border bg-white px-2 text-sm" value={pres} onChange={(e) => { setPres(e.target.value); setForm(""); }} data-testid="itr-presumptive-select"><option value="">No - regular books</option><option value="44AD">44AD (business, 6% / 8%)</option>{d.status !== "huf" && <option value="44ADA">44ADA (profession, 50%)</option>}<option value="44AE">44AE (goods vehicles)</option></select></div>}
        </div>
        {d.draft_schema && <p className="rounded-md bg-amber-50 px-3 py-2 text-sm text-amber-900" data-testid="itr-draft-note"><AlertTriangle className="mr-1 inline h-4 w-4" />Draft schema ({d.schema_version}) - check against the latest utility before filing.</p>}
        <p className="text-sm text-slate-600" data-testid="itr-reason"><Info className="mr-1 inline h-4 w-4 text-slate-400" />{d.reason}</p>
      </Card>
      <div className="grid gap-6 lg:grid-cols-2">
        <Card title="From the books" testid="itr-books">
          <Row l="Turnover / gross receipts" v={amt(b.turnover)} testid="itr-turnover" /><Row l="Gross profit" v={amt(b.gross_profit)} /><Row l="Profit before tax" v={amt(b.pbt)} testid="itr-pbt" />
          <Row l="Capital" v={amt(b.capital)} /><Row l="Sundry debtors" v={amt(b.debtors)} /><Row l="Sundry creditors" v={amt(b.creditors)} /><Row l="Cash and bank" v={amt(b.cash + b.bank)} />
        </Card>
        <Card title="Tax computation" testid="itr-tax">
          <Row l="Total income" v={amt(c.income)} testid="itr-income" /><Row l={c.basis} v={amt(c.tax)} />{c.rebate > 0 && <Row l="Rebate u/s 87A" v={`- ${amt(c.rebate)}`} />}
          {c.surcharge > 0 && <Row l="Surcharge" v={amt(c.surcharge)} />}<Row l="Health & education cess 4%" v={amt(c.cess)} /><Row l="Tax liability" v={amt(c.total)} b testid="itr-liability" />
          <Row l="TDS (books)" v={amt(c.tds)} /><Row l="Advance tax paid" v={amt(c.advance_tax)} />
          <Row l={c.refund > 0 ? "Refund due" : "Balance tax payable"} v={amt(c.refund > 0 ? c.refund : c.payable)} b testid="itr-balance" />
          <p className={`rounded-md px-3 py-2 text-xs ${c.tax_audit ? "bg-amber-50 text-amber-900" : "bg-slate-50 text-slate-600"}`} data-testid="itr-audit-reason">{c.tax_audit_reason}</p>
          {c.vehicles?.length > 0 && d.presumptive === "44AE" && <p className="text-xs text-slate-500" data-testid="itr-44ae">44AE: {c.vehicles.map((v) => `${v.reg_no} ${amt(v.income)}`).join(", ")}</p>}
          {c.split_44ad && d.form === "ITR-4" && <p className="text-xs text-slate-500" data-testid="itr-44ad-split">44AD: 6% on digital / bank receipts {amt(c.split_44ad.digital)} + 8% on cash receipts {amt(c.split_44ad.cash)} ({c.split_44ad.source === "books" ? "cash taken from the books" : "cash as you entered"}).</p>}
          <p className="text-xs text-slate-500">Interest u/s 234A/B/C is not included.</p>
        </Card>
      </div>
      <Profile p={d.profile} onSaved={() => load()} />
      <Card title="Check against the official schema" testid="itr-validation">
        {d.valid ? <p className="flex items-center gap-2 text-emerald-700" data-testid="itr-valid"><CheckCircle2 className="h-5 w-5" />The {d.form} JSON passes the official AY 2026-27 schema ({d.schema_version}{d.draft_schema ? ", draft" : ""}).</p>
          : <ul className="space-y-1 text-sm" data-testid="itr-errors">{d.errors.map((e, i) => <li key={i} className="flex gap-2"><AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" /><span><b>{e.message}</b> <span className="text-slate-400">({e.field})</span></span></li>)}</ul>}
        <div className="grid gap-4 md:grid-cols-[auto_1fr] md:items-start">
          <Button onClick={download} disabled={!d.valid} data-testid="itr-download-json"><Download className="mr-1 h-4 w-4" />Download {d.form} JSON</Button>
          <Checklist />
        </div>
        <div className="rounded-lg bg-slate-50 p-3 text-xs text-slate-600 space-y-1">
          <p className="text-sm"><UtilityLink testid="itr-utility-link" /></p>
          <p data-testid="itr-utility-note">Download the offline utility for the same AY (2026-27) and ITR form ({d.form}), then import this JSON there to check it or complete the remaining schedules before uploading.</p>
          <p><FileJson className="mr-1 inline h-3.5 w-3.5" />Only the main schedules are filled from the books. The portal also runs its own consistency checks, so open the JSON in the official offline utility to complete any other schedules before you upload.</p>
          <p>Direct e-filing from this app is not available: it needs ERI registration with the Income Tax Department.{!d.software_id_set && " The software ID in the file is a placeholder until Hannusoft's software registration is added."}</p>
        </div>
      </Card>
      {d.tax_audit_data && <Card title="Tax audit data (Form 3CD)" testid="itr-3cd">
        <div className="grid gap-x-8 sm:grid-cols-2">
          <Row l="Turnover" v={amt(d.tax_audit_data.turnover)} /><Row l="Gross profit %" v={`${d.tax_audit_data.gp_pct}%`} /><Row l="Net profit %" v={`${d.tax_audit_data.np_pct}%`} />
          <Row l="Current ratio" v={d.tax_audit_data.current_ratio ?? "-"} /><Row l="Cash payments over Rs 10,000 (40A(3))" v={(d.tax_audit_data.cash_40a3 || []).length} /><Row l="TDS ledgers" v={(d.tax_audit_data.tds || []).length} />
        </div>
        <p className="text-xs text-slate-500">{d.tax_audit_data.audit_44ab}. The full clause-wise schedule is in CA tools → Audit schedules.</p>
      </Card>}
    </div>
  );
}
