import { useEffect, useState } from "react";
import { toast } from "sonner";
import { CheckCircle2, AlertTriangle, Lock, Unlock } from "lucide-react";
import { api, errMsg } from "@/lib/api";
import { useApp } from "@/context/AppContext";
import { amt } from "@/lib/format";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";

export default function YearClosing() {
  const { fys, fy, user, loadMeta } = useApp();
  const [fid, setFid] = useState(fy?.id || "");
  const [p, setP] = useState(null);
  const [cap, setCap] = useState("");
  const [busy, setBusy] = useState(false);
  const admin = user?.role === "admin";
  const load = () => fid && api.get(`/year-end/${fid}/preview`).then((r) => { setP(r.data); setCap((c) => c || r.data.capital_ledgers[0]?.id || ""); }).catch((e) => toast.error(errMsg(e)));
  useEffect(() => { setP(null); load(); }, [fid]); // eslint-disable-line react-hooks/exhaustive-deps
  const close = async () => {
    if (!window.confirm(`Close FY ${p.fy.name}? A closing journal will move net ${p.net_profit >= 0 ? "profit" : "loss"} of ₹${amt(Math.abs(p.net_profit))} to the capital ledger and the year will be locked.`)) return;
    setBusy(true);
    try { const { data } = await api.post(`/year-end/${fid}/close`, { transfer_ledger_id: cap }); toast.success(`FY ${p.fy.name} closed${data.next_year_created ? `; FY ${data.next_year_created} created` : ""}`); loadMeta?.(); load(); }
    catch (e) { toast.error(errMsg(e)); } finally { setBusy(false); }
  };
  const reopen = async () => {
    const reason = window.prompt("Reason for re-opening this year"); if (!reason) return;
    try { await api.post(`/year-end/${fid}/reopen`, { reason }); toast.success("Year re-opened; the closing entry was cancelled"); loadMeta?.(); load(); } catch (e) { toast.error(errMsg(e)); }
  };
  return (
    <div className="space-y-6" data-testid="year-closing-page">
      <div><h1 className="font-heading text-3xl font-extrabold tracking-tight">Year-end Closing</h1>
        <p className="text-slate-500 mt-1">Checks the year, transfers profit or loss to capital with one closing journal, opens the next year and locks the closed one.</p></div>
      <div className="max-w-xs space-y-1.5"><Label>Financial year</Label><select className="h-11 w-full rounded-md border bg-white px-3 text-sm" value={fid} onChange={(e) => setFid(e.target.value)} data-testid="year-closing-fy">
        {fys.map((f) => <option key={f.id} value={f.id}>FY {f.name}{f.closed ? " (closed)" : f.locked ? " (locked)" : ""}</option>)}</select></div>
      {p && <>
        <section className="rounded-xl border bg-white p-6 space-y-3" data-testid="year-closing-checks">
          <h2 className="font-heading text-lg font-bold">Checklist</h2>
          {p.checks.map((c) => <div key={c.key} className={`flex items-center gap-2 text-sm ${c.ok ? "text-emerald-700" : c.warn_only ? "text-amber-700" : "text-red-700"}`} data-testid={`year-check-${c.key}`}>
            {c.ok ? <CheckCircle2 className="h-4 w-4" /> : <AlertTriangle className="h-4 w-4" />}{c.label}</div>)}
          <div className="text-sm text-slate-600">Next year: {p.next_year ? `FY ${p.next_year} exists` : "will be created automatically"}</div>
        </section>
        <section className="rounded-xl border bg-white p-6 space-y-4" data-testid="year-closing-summary">
          <div className="flex flex-wrap items-center gap-4"><h2 className="font-heading text-lg font-bold mr-auto">Closing entry</h2>
            <span className={`text-lg font-bold num ${p.net_profit >= 0 ? "text-emerald-700" : "text-red-700"}`} data-testid="year-net-profit">Net {p.net_profit >= 0 ? "profit" : "loss"} ₹{amt(Math.abs(p.net_profit))}</span></div>
          {p.closed ? <div className="rounded-lg bg-slate-50 p-4 text-sm" data-testid="year-closed-info"><Lock className="inline h-4 w-4 mr-1" />Closed by {p.closing?.closed_by} on {new Date(p.closing?.closed_at).toLocaleString("en-IN")} — ₹{amt(Math.abs(p.closing?.net_profit || 0))} transferred to {p.closing?.transfer_ledger}.
            {admin && <Button size="sm" variant="outline" className="ml-3" onClick={reopen} data-testid="year-reopen"><Unlock className="h-4 w-4 mr-1" />Re-open year</Button>}</div> : <>
            <div className="max-h-72 overflow-y-auto rounded border"><table className="w-full eb-table"><thead><tr><th>Ledger</th><th>Group</th><th className="!text-right">Dr</th><th className="!text-right">Cr</th></tr></thead>
              <tbody>{p.lines.map((l) => <tr key={l.ledger_id}><td>{l.ledger}</td><td className="text-slate-500">{l.group}</td><td className="text-right num">{l.debit ? amt(l.debit) : ""}</td><td className="text-right num">{l.credit ? amt(l.credit) : ""}</td></tr>)}
                {Math.abs(p.net_profit) >= 0.005 && <tr className="font-semibold bg-slate-50" data-testid="year-capital-line"><td>{p.capital_ledgers.find((l) => l.id === cap)?.name || "Capital ledger"}</td><td className="text-slate-500">Capital Account — {p.net_profit >= 0 ? "profit" : "loss"} transferred</td>
                  <td className="text-right num">{p.net_profit < 0 ? amt(-p.net_profit) : ""}</td><td className="text-right num">{p.net_profit > 0 ? amt(p.net_profit) : ""}</td></tr>}
                {!p.lines.length && <tr><td colSpan={4} className="text-center text-slate-500 py-4">No income or expense in this year.</td></tr>}</tbody></table></div>
            {admin ? <div className="flex flex-wrap items-end gap-3">
              <div className="space-y-1.5 min-w-[260px]"><Label>Transfer profit / loss to (capital ledger)</Label><select className="h-11 w-full rounded-md border bg-white px-3 text-sm" value={cap} onChange={(e) => setCap(e.target.value)} data-testid="year-capital-ledger">
                {!p.capital_ledgers.length && <option value="">Create a Capital Account ledger first</option>}{p.capital_ledgers.map((l) => <option key={l.id} value={l.id}>{l.name}</option>)}</select></div>
              <Button disabled={!p.can_close || !cap || busy} onClick={close} data-testid="year-close-button"><Lock className="h-4 w-4 mr-1" />{busy ? "Closing..." : `Close FY ${p.fy.name}`}</Button>
            </div> : <p className="text-sm text-slate-500">Only an admin can close the year.</p>}
          </>}
        </section>
      </>}
    </div>
  );
}
