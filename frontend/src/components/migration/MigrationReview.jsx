import { useState } from "react";
import { toast } from "sonner";
import { AlertTriangle, CheckCircle2 } from "lucide-react";
import { api, errMsg } from "@/lib/api";
import { amt } from "@/lib/format";
import { Button } from "@/components/ui/button";
import { ColumnMap } from "./ColumnMap";

const sel = "h-9 rounded-md border bg-white px-2 text-sm";
const Box = ({ title, children, testid }) => <section className="rounded-xl border bg-white p-5 space-y-3" data-testid={testid}><h3 className="font-heading font-bold">{title}</h3>{children}</section>;

export const MigrationReview = ({ m, setM, meta, onDone, onClose }) => {
  const r = m.report;
  const [g, setG] = useState({});
  const [vt, setVt] = useState({});
  const [lg, setLg] = useState({});
  const [tables, setTables] = useState({});
  const [ok, setOk] = useState(false);
  const [ow, setOw] = useState(false);
  const [busy, setBusy] = useState(false);
  const save = async () => {
    setBusy(true);
    try { const { data } = await api.post(`/migration/${m.id}/mapping`, { groups: g, vtypes: vt, ledgers: lg, tables }); setM(data); setTables({}); setG({}); setVt({}); setLg({}); toast.success(data.report.ready ? "All checks passed" : `${data.report.errors.length} problem(s) left`); }
    catch (e) { toast.error(errMsg(e)); } finally { setBusy(false); }
  };
  const run = async () => {
    setBusy(true);
    try { const { data } = await api.post(`/migration/${m.id}/import`, { confirm: ok, overwrite_openings: ow }); setM(data); onDone(); toast.success("Import complete"); }
    catch (e) { toast.error(errMsg(e)); } finally { setBusy(false); }
  };
  const res = m.result;
  if (m.status === "imported" && res) return (
    <Box title="Import complete" testid="migration-result">
      <div className="flex flex-wrap gap-2 text-sm">{Object.entries(res.created).filter(([, v]) => v > 0).map(([k, v]) => <span key={k} className="rounded-full bg-emerald-50 px-3 py-1 font-semibold text-emerald-700" data-testid={`migration-created-${k}`}>{v} {k.replace("_", " ")}</span>)}
        {Object.entries(res.skipped).map(([k, v]) => <span key={k} className="rounded-full bg-slate-100 px-3 py-1 text-slate-600">{v} skipped: {k.replace(/_/g, " ")}</span>)}</div>
      <div className={`flex items-center gap-2 text-sm font-medium ${res.tb.matched ? "text-emerald-700" : "text-amber-700"}`} data-testid="migration-tb">
        {res.tb.matched ? <CheckCircle2 className="h-4 w-4" /> : <AlertTriangle className="h-4 w-4" />}Trial balance check: {res.tb.matched ? `all ${res.tb.ledgers_checked} ledgers match the source` : `${res.tb.differences.length} ledger(s) differ`}</div>
      {!res.tb.matched && <table className="w-full eb-table text-sm"><thead><tr><th>Ledger</th><th className="!text-right">Source</th><th className="!text-right">Books</th><th className="!text-right">Difference</th></tr></thead>
        <tbody>{res.tb.differences.map((d) => <tr key={d.ledger}><td>{d.ledger}</td><td className="text-right num">{amt(d.source)}</td><td className="text-right num">{amt(d.books)}</td><td className="text-right num">{amt(d.difference)}</td></tr>)}</tbody></table>}
      <p className="text-xs text-slate-500">{res.openings_updated} opening balance(s) updated. A backup was taken before the import; you can undo it from the history below.</p>
      <Button variant="outline" onClick={onClose} data-testid="migration-new">Import more files</Button>
    </Box>
  );
  const groups = meta.groups;
  return (
    <div className="space-y-5" data-testid="migration-review">
      <Box title="Summary" testid="migration-summary">
        <div className="flex flex-wrap gap-2 text-sm">{Object.entries(r.counts).map(([k, v]) => <span key={k} className="rounded-full bg-slate-100 px-3 py-1" data-testid={`migration-count-${k}`}>{k.replace(/_/g, " ")}: <b>{v}</b></span>)}</div>
        <div className="text-sm">Opening balances: Dr {amt(r.opening_tb.dr)} · Cr {amt(r.opening_tb.cr)}{r.opening_tb.difference !== 0 && <span className="text-amber-700"> · difference {amt(r.opening_tb.difference)}</span>} · Vouchers: Dr {amt(r.voucher_totals.dr)} = Cr {amt(r.voucher_totals.cr)}</div>
      </Box>
      {m.tables.some((t) => t.format === "table") && <Box title="Columns in your files" testid="migration-columns">{m.tables.filter((t) => t.format === "table").map((t) =>
        <ColumnMap key={t.file} t={t} value={tables[t.file]} onChange={(v) => setTables({ ...tables, [t.file]: v })} />)}</Box>}
      {(r.errors.length > 0 || r.warnings.length > 0) && <Box title={`Problems (${r.errors.length}) and warnings (${r.warnings.length})`} testid="migration-problems">
        <ul className="max-h-60 overflow-y-auto space-y-1 text-sm">{r.errors.map((e, i) => <li key={`e${i}`} className="text-red-700" data-testid={`migration-error-${i}`}>• {e}</li>)}{r.warnings.map((w, i) => <li key={`w${i}`} className="text-amber-700">• {w}</li>)}</ul></Box>}
      <Box title="Group mapping" testid="migration-groups">
        <div className="grid gap-2 sm:grid-cols-2 max-h-80 overflow-y-auto">{r.group_map.map((x) => <label key={x.source} className={`flex items-center gap-2 rounded-lg border px-3 py-2 text-sm ${x.key ? "" : "border-red-300 bg-red-50"}`}>
          <span className="mr-auto truncate">{x.source}</span><select className={sel} value={g[x.source] ?? x.key ?? ""} onChange={(e) => setG({ ...g, [x.source]: e.target.value })} data-testid={`migration-group-${x.source}`}>
            <option value="">Choose...</option>{groups.map((o) => <option key={o.key} value={o.key}>{o.name}</option>)}</select></label>)}</div>
      </Box>
      {r.missing_ledgers.length > 0 && <Box title="Ledgers used in vouchers but missing in masters" testid="migration-missing">
        <div className="grid gap-2 sm:grid-cols-2">{r.missing_ledgers.map((x) => <label key={x.name} className="flex items-center gap-2 rounded-lg border px-3 py-2 text-sm"><span className="mr-auto">{x.name} <span className="text-xs text-slate-500">({x.uses})</span></span>
          <select className={sel} value={lg[x.name] ?? x.key ?? ""} onChange={(e) => setLg({ ...lg, [x.name]: e.target.value })} data-testid={`migration-ledger-${x.name}`}><option value="">Choose group...</option>{groups.map((o) => <option key={o.key} value={o.key}>{o.name}</option>)}</select></label>)}</div></Box>}
      {r.vtype_map.length > 0 && <Box title="Voucher types" testid="migration-vtypes">
        <div className="grid gap-2 sm:grid-cols-3">{r.vtype_map.map((x) => <label key={x.source} className="flex items-center gap-2 rounded-lg border px-3 py-2 text-sm"><span className="mr-auto">{x.source} <span className="text-xs text-slate-500">({x.count})</span></span>
          <select className={sel} value={vt[x.source] ?? x.type} onChange={(e) => setVt({ ...vt, [x.source]: e.target.value })} data-testid={`migration-vtype-${x.source}`}>{meta.vtypes.map((v) => <option key={v} value={v}>{v === "skip" ? "Do not import" : v.replace("_", " ")}</option>)}</select></label>)}</div></Box>}
      {r.conflicts.length > 0 && <Box title="Opening balances that differ from your books" testid="migration-conflicts">
        <ul className="text-sm space-y-1">{r.conflicts.map((c) => <li key={c.ledger}>{c.ledger}: books {amt(c.books)} · file {amt(c.source)}</li>)}</ul>
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={ow} onChange={(e) => setOw(e.target.checked)} data-testid="migration-overwrite" />Replace these opening balances with the file values</label></Box>}
      <div className="flex flex-wrap items-center gap-3 rounded-xl border bg-white p-5">
        <Button variant="outline" onClick={save} disabled={busy} data-testid="migration-recheck">Save mapping & check again</Button>
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={ok} onChange={(e) => setOk(e.target.checked)} data-testid="migration-confirm" />I checked the summary. Take a backup and import.</label>
        <Button className="ml-auto" onClick={run} disabled={!r.ready || !ok || busy || Object.keys({ ...g, ...vt, ...lg, ...tables }).length > 0} data-testid="migration-import">Import All Data</Button>
        {!r.ready && <span className="text-sm text-red-700" data-testid="migration-not-ready">Fix the problems above first.</span>}
        <Button variant="ghost" onClick={onClose}>Cancel</Button>
      </div>
    </div>
  );
};
