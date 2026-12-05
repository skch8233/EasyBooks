import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { api, errMsg } from "@/lib/api";
import { amt, dmy } from "@/lib/format";
import { useApp } from "@/context/AppContext";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

const COLS = [["rate_individual", "Rate % (Indiv/HUF)"], ["rate_other", "Rate % (others)"], ["single_limit", "Single payment ₹"], ["annual_limit", "Yearly ₹"], ["monthly_limit", "Monthly ₹"]];

export default function TdsRules() {
  const { isAdmin } = useApp();
  const [cfg, setCfg] = useState(null);
  const [dec, setDec] = useState([]);
  const load = useCallback(() => {
    api.get("/tds/config").then((r) => setCfg(r.data));
    api.get("/tds/decisions").then((r) => setDec(r.data));
  }, []);
  useEffect(() => { load(); }, [load]);
  const set = (i, k, v) => setCfg({ ...cfg, sections: cfg.sections.map((s, j) => (j === i ? { ...s, [k]: v } : s)) });
  const save = async () => {
    try { const { data } = await api.put("/tds/config", { no_pan_rate: Number(cfg.no_pan_rate), sections: cfg.sections.map((s) => ({ ...s, ...Object.fromEntries(COLS.map(([k]) => [k, Number(s[k]) || 0])) })) }); setCfg(data); toast.success("TDS rules saved"); }
    catch (e) { toast.error(errMsg(e)); }
  };
  const reset = async () => { try { setCfg((await api.delete("/tds/config")).data); toast.success("Reset to the standard rules"); } catch (e) { toast.error(errMsg(e)); } };
  const approve = async (d) => { try { await api.post(`/tds/decisions/${d.id}/approve`); toast.success(`TDS skip on ${d.voucher_no} approved`); load(); } catch (e) { toast.error(errMsg(e)); } };
  if (!cfg) return <div className="p-8 text-slate-500">Loading...</div>;
  return (
    <div className="space-y-6" data-testid="tds-rules-page">
      <div><h1 className="font-heading text-3xl font-bold">TDS rules & warnings</h1>
        <p className="text-sm text-slate-500 mt-1">Set a TDS section on supplier or expense ledgers. Every payment is then checked against these limits and you are asked to deduct TDS, proceed with a reason, or cancel.</p></div>
      <div className="rounded-xl border bg-white p-5 overflow-x-auto" data-testid="tds-config">
        <table className="w-full text-sm min-w-[900px]"><thead><tr className="text-left text-xs uppercase text-slate-500"><th className="pb-2">Section</th>{COLS.map(([k, l]) => <th key={k} className="pb-2">{l}</th>)}</tr></thead>
          <tbody>{cfg.sections.map((s, i) => <tr key={s.code} className="border-t" data-testid={`tds-sec-${s.code}`}>
            <td className="py-2 pr-3"><b>{s.code}</b><div className="text-xs text-slate-500">{s.name}</div></td>
            {COLS.map(([k]) => <td key={k} className="pr-2"><Input className="h-9 w-28 num" type="number" disabled={!isAdmin} value={s[k]} onChange={(e) => set(i, k, e.target.value)} data-testid={`tds-${s.code}-${k}`} /></td>)}
          </tr>)}</tbody></table>
        <div className="mt-4 flex flex-wrap items-center gap-3 text-sm">Rate when PAN is missing (206AA) <Input className="h-9 w-20 num" type="number" disabled={!isAdmin} value={cfg.no_pan_rate} onChange={(e) => setCfg({ ...cfg, no_pan_rate: e.target.value })} data-testid="tds-no-pan-rate" />%
          {isAdmin && <><Button size="sm" onClick={save} data-testid="tds-config-save">Save rules</Button>{cfg.custom && <Button size="sm" variant="outline" onClick={reset} data-testid="tds-config-reset">Reset to standard</Button>}</>}
          <span className="text-xs text-slate-500">0 = no limit of that kind. Standard values follow the Finance Act 2025.</span></div>
      </div>
      <div className="rounded-xl border bg-white p-5 overflow-x-auto" data-testid="tds-decisions">
        <div className="font-semibold mb-2">TDS decisions on payments</div>
        {!dec.length ? <div className="text-sm text-slate-500">No TDS decisions yet.</div> :
          <table className="w-full text-sm"><thead><tr className="text-left text-xs uppercase text-slate-500"><th className="pb-2 pr-3">Date</th><th className="pr-3">Voucher</th><th className="pr-3">Party</th><th className="pr-3">Section</th><th className="text-right pr-3">Payment</th><th className="text-right pr-3">TDS</th><th className="pl-3">Decision</th><th /></tr></thead>
            <tbody>{dec.map((d) => <tr key={d.id} className="border-t" data-testid={`tds-decision-${d.id}`}>
              <td className="py-2 pr-3 font-mono text-xs">{dmy(d.date)}</td><td className="pr-3 font-mono text-xs">{d.voucher_no}</td><td className="pr-3">{d.party || "-"}</td><td className="pr-3">{d.section}</td>
              <td className="text-right num pr-3">{amt(d.amount)}</td><td className="text-right num pr-3">{d.action === "deduct" ? amt(d.tds) : "-"}</td>
              <td className="text-xs pl-3">{d.action === "deduct" ? <span className="text-emerald-700 font-semibold">Deducted</span> : <><span className={d.status === "pending_approval" ? "text-amber-700 font-semibold" : "text-slate-700"}>{d.status === "pending_approval" ? "Skipped - needs admin approval" : "Skipped (approved)"}</span><div className="text-slate-500">{d.reason} · {d.by}</div></>}</td>
              <td className="text-right">{isAdmin && d.status === "pending_approval" && <Button size="sm" variant="outline" onClick={() => approve(d)} data-testid={`tds-approve-${d.id}`}>Approve</Button>}</td>
            </tr>)}</tbody></table>}
      </div>
    </div>
  );
}
