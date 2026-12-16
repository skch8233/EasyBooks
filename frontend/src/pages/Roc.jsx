import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { Download } from "lucide-react";
import { api, errMsg } from "@/lib/api";
import { amt, dmy } from "@/lib/format";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useApp } from "@/context/AppContext";
import { DateInput } from "@/components/DateInput";

const lastFy = () => { const d = new Date(); const y = d.getMonth() >= 3 ? d.getFullYear() - 1 : d.getFullYear() - 2; return `${y}-${String(y + 1).slice(2)}`; };
const TONE = { filed: "bg-emerald-100 text-emerald-800", overdue: "bg-rose-100 text-rose-800", due_soon: "bg-amber-100 text-amber-900", upcoming: "bg-slate-100 text-slate-700" };
const LBL = { filed: "Filed", overdue: "Overdue", due_soon: "Due soon", upcoming: "Upcoming" };
const F = [["cin", "CIN / LLPIN"], ["incorporated_on", "Date of incorporation", "date"], ["registered_office", "Registered office"], ["email", "Email"], ["authorised_capital", "Authorised capital"], ["paid_up_capital", "Paid-up capital"],
  ["shareholders", "Number of shareholders / partners"], ["board_meetings", "Board meetings held in the year"], ["agm_date", "AGM date for this year", "date"], ["auditor_name", "Auditor (firm name)"], ["auditor_frn", "Auditor FRN"]];

const Card = ({ title, children, testid }) => <div className="rounded-xl border bg-white p-5 space-y-3" data-testid={testid}><h2 className="font-heading text-lg font-bold">{title}</h2>{children}</div>;

const FiledCell = ({ r, fy, onDone }) => {
  const [srn, setSrn] = useState(r.srn);
  const [on, setOn] = useState(r.filed_on);
  const save = async () => { try { onDone((await api.put("/roc/tracker/filed", { key: r.key, srn, filed_on: on }, { params: { fy } })).data); toast.success("Saved"); } catch (e) { toast.error(errMsg(e)); } };
  const id = r.key.replace(/[^a-z0-9]/gi, "-").toLowerCase();
  return <div className="flex flex-wrap items-center gap-1"><Input className="h-8 w-32" placeholder="SRN" value={srn} onChange={(e) => setSrn(e.target.value.toUpperCase())} data-testid={`roc-srn-${id}`} /><DateInput clearable className="w-40" value={on} onChange={setOn} testid={`roc-filed-on-${id}`} /><Button size="sm" variant="outline" onClick={save} data-testid={`roc-save-${id}`}>Save</Button></div>;
};

const Profile = ({ p, fy, onSaved }) => {
  const [f, setF] = useState(p);
  useEffect(() => setF(p), [p]);
  const setD = (i, k, v) => setF({ ...f, directors: f.directors.map((x, j) => (j === i ? { ...x, [k]: v } : x)) });
  const save = async () => {
    try {
      const body = { ...f, authorised_capital: Number(f.authorised_capital) || 0, paid_up_capital: Number(f.paid_up_capital) || 0, shareholders: Number(f.shareholders) || 0, board_meetings: Number(f.board_meetings) || 0 };
      onSaved((await api.put("/roc/profile", body, { params: { fy } })).data); toast.success("ROC details saved");
    } catch (e) { toast.error(errMsg(e)); }
  };
  return (
    <Card title="Company details" testid="roc-profile">
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        <div className="space-y-1"><Label className="text-xs">Entity</Label><select className="h-10 w-full rounded-md border bg-white px-2 text-sm" value={f.entity} onChange={(e) => setF({ ...f, entity: e.target.value })} data-testid="roc-entity"><option value="company">Company</option><option value="llp">LLP</option></select></div>
        {F.map(([k, l, t]) => <div key={k} className="space-y-1"><Label className="text-xs">{l}</Label>{t === "date" ? <DateInput clearable value={f[k] || ""} onChange={(v) => setF({ ...f, [k]: v })} testid={`roc-${k}`} />
          : <Input className="h-10" value={f[k] ?? ""} onChange={(e) => setF({ ...f, [k]: e.target.value })} data-testid={`roc-${k}`} />}</div>)}
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={!!f.small_company} onChange={(e) => setF({ ...f, small_company: e.target.checked })} data-testid="roc-small" />Small company / OPC (files MGT-7A)</label>
      </div>
      <div className="space-y-2" data-testid="roc-directors">
        <div className="text-sm font-semibold">Directors / designated partners</div>
        {f.directors.map((x, i) => <div key={i} className="flex flex-wrap gap-2"><Input className="h-9 w-48" placeholder="Name" value={x.name} onChange={(e) => setD(i, "name", e.target.value)} data-testid={`roc-dir-name-${i}`} /><Input className="h-9 w-32" placeholder="DIN (8 digits)" value={x.din} maxLength={8} onChange={(e) => setD(i, "din", e.target.value)} data-testid={`roc-dir-din-${i}`} /><Input className="h-9 w-40" placeholder="Designation" value={x.designation} onChange={(e) => setD(i, "designation", e.target.value)} data-testid={`roc-dir-desig-${i}`} /><Button size="sm" variant="ghost" onClick={() => setF({ ...f, directors: f.directors.filter((_, j) => j !== i) })} data-testid={`roc-dir-remove-${i}`}>Remove</Button></div>)}
        <Button size="sm" variant="outline" onClick={() => setF({ ...f, directors: [...f.directors, { name: "", din: "", designation: "Director" }] })} data-testid="roc-dir-add">Add director</Button>
      </div>
      <Button onClick={save} data-testid="roc-profile-save">Save details</Button>
    </Card>
  );
};

export default function Roc() {
  const { fy: hdr } = useApp();
  const [fy, setFy] = useState(lastFy());
  const [p, setP] = useState(null);
  const [t, setT] = useState([]);
  const [f, setF] = useState(null);
  const load = useCallback(() => Promise.all([api.get("/roc/profile", { params: { fy } }), api.get("/roc/tracker", { params: { fy } }), api.get("/roc/forms", { params: { fy } })])
    .then(([a, b, c]) => { setP(a.data); setT(b.data); setF(c.data); }).catch((e) => toast.error(errMsg(e))), [fy]);
  useEffect(() => { load(); }, [load]);
  const fys = [...new Set([lastFy(), hdr?.name].filter((x) => /^\d{4}-\d{2}$/.test(x || "")))];
  const dl = async (form, fmt) => {
    try {
      const r = await api.get(`/roc/export/${form}`, { params: { fy, fmt }, responseType: "blob" });
      const url = URL.createObjectURL(r.data);
      Object.assign(document.createElement("a"), { href: url, download: `${form === "aoc4" ? "AOC-4" : f.mgt7.form}_FY${fy}.${fmt}` }).click();
      URL.revokeObjectURL(url);
    } catch (e) { toast.error("Download failed"); }
  };
  if (!p || !f) return <div className="text-slate-500" data-testid="roc-loading">Loading...</div>;
  const pl = f.aoc4.profit_and_loss;
  return (
    <div className="space-y-6" data-testid="roc-page">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div><h1 className="font-heading text-3xl font-extrabold tracking-tight">ROC filings</h1><p className="mt-1 text-slate-500">AOC-4 and MGT-7 data from your books, and every ROC due date in one place. File the forms on the MCA V3 portal.</p></div>
        <select className="h-10 rounded-md border bg-white px-2 text-sm" value={fy} onChange={(e) => setFy(e.target.value)} data-testid="roc-fy-select">{fys.map((x) => <option key={x} value={x}>FY {x}</option>)}</select>
      </div>
      <Card title="Due date tracker" testid="roc-tracker">
        <div className="overflow-x-auto"><table className="w-full eb-table min-w-[860px]"><thead><tr><th>Form</th><th>What</th><th>Due</th><th>Status</th><th>SRN / filed on</th></tr></thead>
          <tbody>{t.map((r) => <tr key={`${fy}|${r.key}`} data-testid={`roc-row-${r.key.replace(/[^a-z0-9]/gi, "-").toLowerCase()}`}><td className="font-semibold">{r.form}</td><td className="text-sm">{r.what}{r.basis && <div className="text-xs text-slate-400">from {r.basis}</div>}</td>
            <td>{dmy(r.due)}</td><td><span className={`rounded-full px-2 py-0.5 text-xs font-semibold ${TONE[r.status]}`}>{LBL[r.status]}{r.status !== "filed" && ` · ${r.days_left < 0 ? `${-r.days_left} days late` : `${r.days_left} days`}`}</span>{r.late_fee > 0 && <div className="text-xs text-rose-600">Late fee about {amt(r.late_fee)}</div>}</td>
            <td><FiledCell key={`${fy}|${r.key}|${r.srn}|${r.filed_on}`} r={r} fy={fy} onDone={setT} /></td></tr>)}</tbody></table></div>
        <p className="text-xs text-slate-500">Admins get an email 15, 7 and 1 days before each pending due date.</p>
      </Card>
      {f.entity === "company" && <Card title="AOC-4 and MGT-7 data" testid="roc-forms">
        {f.missing.length > 0 && <p className="rounded-md bg-amber-50 px-3 py-2 text-sm text-amber-900" data-testid="roc-missing">Still to fill in: {f.missing.join(", ")}</p>}
        <div className="grid gap-x-8 text-sm sm:grid-cols-2">
          {[["Revenue from operations", pl.revenue_from_operations], ["Other income", pl.other_income], ["Profit before tax", pl.profit_before_tax], ["Tax expense", pl.tax_expense], ["Profit after tax", pl.profit_after_tax],
            ["Trade receivables", f.aoc4.balance_sheet.current_assets.trade_receivables], ["Trade payables", f.aoc4.balance_sheet.current_liabilities.trade_payables], ["Net worth", f.mgt7.principal_business.net_worth]].map(([l, v]) =>
            <div key={l} className="flex justify-between border-b py-1.5"><span className="text-slate-600">{l}</span><span className="font-mono">{amt(v)}</span></div>)}
        </div>
        <div className="flex flex-wrap gap-2">
          <Button variant="outline" onClick={() => dl("aoc4", "xlsx")} data-testid="roc-aoc4-xlsx"><Download className="mr-1 h-4 w-4" />AOC-4 Excel</Button>
          <Button variant="outline" onClick={() => dl("aoc4", "json")} data-testid="roc-aoc4-json">AOC-4 JSON</Button>
          <Button variant="outline" onClick={() => dl("mgt7", "xlsx")} data-testid="roc-mgt7-xlsx"><Download className="mr-1 h-4 w-4" />{f.mgt7.form} Excel</Button>
          <Button variant="outline" onClick={() => dl("mgt7", "json")} data-testid="roc-mgt7-json">{f.mgt7.form} JSON</Button>
        </div>
        <p className="text-xs text-slate-500">MCA V3 forms are filled online, so these files list every value to enter. Direct filing from the app is not available.</p>
      </Card>}
      {f.entity === "llp" && <p className="rounded-xl border bg-white p-4 text-sm text-slate-600" data-testid="roc-llp-note">An LLP files Form 11 (annual return) and Form 8 (accounts and solvency); their due dates are in the tracker above.</p>}
      <Profile p={p} fy={fy} onSaved={(x) => { setP(x); load(); }} />
    </div>
  );
}
