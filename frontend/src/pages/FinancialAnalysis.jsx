import { useCallback, useEffect, useState } from "react";
import { Download, Printer } from "lucide-react";
import { api, errMsg } from "@/lib/api";
import { useApp } from "@/context/AppContext";
import { amt, dmy } from "@/lib/format";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { DateInput } from "@/components/DateInput";
import { Card, PageHead, Pick, Td, Th } from "@/components/industry/common";
import { Tabs } from "@/components/construction/common";

const TABS = [["ratios", "Ratio Analysis"], ["cash", "Cash Flow"], ["fund", "Fund Flow"], ["wc", "Working Capital"], ["trend", "Trend"]];
const fmt = (r) => (r.value == null ? "—" : r.unit === "%" ? `${r.value}%` : `${r.value} ${r.unit === "times" ? "×" : ""}`);
const Amt = ({ v, b }) => <span className={`num ${v < 0 ? "text-red-600" : ""} ${b ? "font-semibold" : ""}`}>{v < 0 ? `(${amt(-v)})` : amt(v)}</span>;

const csv = (rows, name) => {
  const s = rows.map((r) => r.map((c) => `"${String(c ?? "").replace(/"/g, '""')}"`).join(",")).join("\n");
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob(["\ufeff" + s], { type: "text/csv" }));
  a.download = name;
  a.click();
};

const Ratios = ({ d }) => (
  <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3" data-testid="ratio-cards">
    {d.ratios.map((r) => { const prev = d.previous?.ratios?.[r.key]; return (
      <Card key={r.key} className="space-y-1" data-testid={`ratio-${r.key}`}>
        <div className="text-xs uppercase tracking-wide text-slate-500">{r.name}</div>
        <div className="flex items-baseline gap-3"><div className="num text-2xl font-semibold" data-testid={`ratio-${r.key}-value`}>{fmt(r)}</div>
          {d.previous && <div className="text-xs text-slate-500">last year {fmt({ ...r, value: prev })}</div>}</div>
        <div className="text-xs text-slate-600">{r.formula}</div><div className="text-xs text-slate-400">{r.hint}</div>
      </Card>); })}
  </div>
);

const Section = ({ title, s, testid }) => (
  <><tr className="bg-slate-50"><td colSpan={2} className="px-3 py-2 font-semibold">{title}</td></tr>
    {s.rows.map((r) => <tr key={r.label} className="border-t"><Td className="pl-6">{r.label}</Td><Td r><Amt v={r.amount} /></Td></tr>)}
    <tr className="border-t"><Td className="font-semibold">Net cash from {title.toLowerCase().replace("cash flow from ", "")}</Td><Td r><span data-testid={testid}><Amt v={s.total} b /></span></Td></tr></>
);

const CashFlow = ({ c, prev }) => (
  <Card className="overflow-x-auto max-w-3xl"><div className="font-semibold mb-1">Cash Flow Statement (indirect method, AS-3)</div>
    <table className="w-full text-sm" data-testid="cash-flow-table"><tbody>
      <Section title="Cash flow from operating activities" s={c.operating} testid="cf-operating" />
      <Section title="Cash flow from investing activities" s={c.investing} testid="cf-investing" />
      <Section title="Cash flow from financing activities" s={c.financing} testid="cf-financing" />
      <tr className="border-t-2"><Td className="font-semibold">Net increase / (decrease) in cash & bank</Td><Td r><span data-testid="cf-net"><Amt v={c.net_change} b /></span></Td></tr>
      <tr className="border-t"><Td>Cash & bank at the start</Td><Td r><Amt v={c.opening_cash} /></Td></tr>
      <tr className="border-t"><Td className="font-semibold">Cash & bank at the end</Td><Td r><span data-testid="cf-closing"><Amt v={c.closing_cash} b /></span></Td></tr>
      {Math.abs(c.difference) >= 0.01 && <tr><Td className="text-amber-700">Unreconciled difference</Td><Td r><Amt v={c.difference} /></Td></tr>}
      {prev && <tr className="border-t text-slate-500"><Td>Last year: operating / investing / financing / net</Td><Td r>{[prev.operating, prev.investing, prev.financing, prev.net_change].map(amt).join(" / ")}</Td></tr>}
    </tbody></table></Card>
);

const FundFlow = ({ f }) => (
  <div className="space-y-4">
    <Card className="overflow-x-auto"><div className="font-semibold mb-2">Schedule of changes in working capital</div>
      <table className="w-full text-sm" data-testid="ff-schedule"><thead><tr className="text-left"><Th>Item</Th><Th>Type</Th><Th r>Opening</Th><Th r>Closing</Th><Th r>Increase in WC</Th><Th r>Decrease in WC</Th></tr></thead>
        <tbody>{f.schedule.map((r) => <tr key={r.item} className="border-t"><Td>{r.item}</Td><Td className="text-xs text-slate-500">{r.kind}</Td><Td r><Amt v={r.opening} /></Td><Td r><Amt v={r.closing} /></Td><Td r>{r.increase_wc ? amt(r.increase_wc) : ""}</Td><Td r>{r.decrease_wc ? amt(r.decrease_wc) : ""}</Td></tr>)}
          <tr className="border-t font-semibold"><Td>Working capital</Td><Td /><Td r><Amt v={f.wc_opening} /></Td><Td r><Amt v={f.wc_closing} /></Td><Td r colSpan={2}><span data-testid="ff-wc-change">Change: <Amt v={f.wc_change} b /></span></Td></tr></tbody></table></Card>
    <Card className="overflow-x-auto max-w-4xl"><div className="font-semibold mb-2">Fund Flow Statement</div>
      <div className="grid gap-4 md:grid-cols-2">
        {[["Sources of funds", f.sources, f.total_sources, "ff-sources"], ["Applications of funds", [...f.applications, ...(f.net_increase_wc > 0 ? [{ label: "Net increase in working capital", amount: f.net_increase_wc }] : [])], f.total_applications + Math.max(f.net_increase_wc, 0), "ff-applications"]].map(([t, rows, tot, id]) =>
          <table key={t} className="w-full text-sm" data-testid={id}><thead><tr className="text-left"><Th>{t}</Th><Th r>₹</Th></tr></thead>
            <tbody>{rows.map((r) => <tr key={r.label} className="border-t"><Td>{r.label}</Td><Td r>{amt(r.amount)}</Td></tr>)}
              {t === "Sources of funds" && f.net_increase_wc < 0 && <tr className="border-t"><Td>Net decrease in working capital</Td><Td r>{amt(-f.net_increase_wc)}</Td></tr>}
              <tr className="border-t font-semibold"><Td>Total</Td><Td r>{amt(t === "Sources of funds" ? tot + Math.max(-f.net_increase_wc, 0) : tot)}</Td></tr></tbody></table>)}
      </div></Card>
  </div>
);

const WorkingCapital = ({ d }) => {
  const c = d.closing, y = d.cycle;
  const rows = [["Cash & bank", c.cash_bank], ["Debtors", c.debtors], ["Inventory (incl. WIP)", c.inventory], ["Other current assets", c.other_current_assets], ["Current assets", c.current_assets, 1],
    ["Creditors", c.creditors], ["Duties & taxes", c.duties_taxes], ["Other current liabilities", c.other_current_liabilities], ["Current liabilities", c.current_liabilities, 1], ["Working capital", c.working_capital, 1]];
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <Card className="overflow-x-auto"><div className="font-semibold mb-2">Working capital on {dmy(d.to_date)}</div><table className="w-full text-sm" data-testid="wc-table"><tbody>
        {rows.map(([l, v, b]) => <tr key={l} className="border-t"><Td className={b ? "font-semibold" : "pl-6"}>{l}</Td><Td r><Amt v={v} b={b} /></Td></tr>)}</tbody></table></Card>
      <Card><div className="font-semibold mb-3">Operating cycle</div><div className="grid grid-cols-2 gap-3 text-sm" data-testid="wc-cycle">
        {[["Days of stock", y.inventory_days], ["Days to collect from customers", y.debtor_days], ["Days to pay suppliers", y.creditor_days], ["Cash conversion cycle", y.cash_cycle_days]].map(([l, v]) =>
          <div key={l} className="rounded-lg border p-3"><div className="text-xs text-slate-500">{l}</div><div className="num text-xl font-semibold">{v == null ? "—" : `${v} days`}</div></div>)}</div></Card>
    </div>
  );
};

const Trend = ({ d }) => (
  <Card className="overflow-x-auto"><table className="w-full text-sm min-w-[900px]" data-testid="trend-table"><thead><tr className="text-left"><Th>Period</Th><Th r>Sales</Th><Th r>Gross profit</Th><Th r>Net profit</Th><Th r>GP %</Th><Th r>NP %</Th><Th r>Current ratio</Th><Th r>Operating cash</Th><Th r>Net cash flow</Th><Th r>Working capital</Th></tr></thead>
    <tbody>{d.periods.length === 0 && <tr><td colSpan={10} className="py-6 text-center text-slate-500">Choose Monthly or Quarterly to see the trend.</td></tr>}
      {d.periods.map((p) => <tr key={p.label} className="border-t"><Td>{p.label}</Td><Td r><Amt v={p.profit.revenue} /></Td><Td r><Amt v={p.profit.gross_profit} /></Td><Td r><Amt v={p.profit.net_profit} /></Td>
        <Td r>{p.ratios.gross_profit ?? "—"}</Td><Td r>{p.ratios.net_profit ?? "—"}</Td><Td r>{p.ratios.current ?? "—"}</Td><Td r><Amt v={p.operating_cash_flow} /></Td><Td r><Amt v={p.net_cash_flow} /></Td><Td r><Amt v={p.closing.working_capital} /></Td></tr>)}</tbody></table></Card>
);

export default function FinancialAnalysis() {
  const { fy, settings } = useApp();
  const [p, setP] = useState({ from: fy?.start_date || "", to: fy?.end_date || "", period: "year", compare: false });
  const [d, setD] = useState(null);
  const [err, setErr] = useState("");
  const [tab, setTab] = useState("ratios");
  const [all, setAll] = useState(false);
  useEffect(() => { if (fy?.start_date) setP((x) => ({ ...x, from: fy.start_date, to: fy.end_date })); }, [fy?.start_date, fy?.end_date]);
  useEffect(() => {
    if (!all) return undefined;
    const t = setTimeout(() => { window.print(); setAll(false); }, 50);
    return () => clearTimeout(t);
  }, [all]);
  const load = useCallback(() => {
    if (!p.from || !p.to) return;
    setErr("");
    api.get("/reports/analysis", { params: { from_date: p.from, to_date: p.to, period: p.period, compare: p.compare } }).then((r) => setD(r.data)).catch((e) => { setErr(errMsg(e)); setD(null); });
  }, [p]);
  useEffect(() => { load(); }, [load]);
  const exportCsv = () => {
    const rows = [[settings?.company_name || ""], [`Financial analysis ${p.from} to ${p.to}`], [], ["Ratio", "Value", "Formula"], ...d.ratios.map((r) => [r.name, r.value ?? "", r.formula]), [],
      ["Cash flow", "Amount"], ...["operating", "investing", "financing"].flatMap((k) => [...d.cash_flow[k].rows.map((r) => [r.label, r.amount]), [`Net ${k}`, d.cash_flow[k].total]]), ["Net change in cash", d.cash_flow.net_change], [],
      ["Fund flow: sources", "Amount"], ...d.fund_flow.sources.map((r) => [r.label, r.amount]), ["Fund flow: applications", ""], ...d.fund_flow.applications.map((r) => [r.label, r.amount]), ["Net change in working capital", d.fund_flow.net_increase_wc],
      ...(d.periods.length ? [[], ["Period", "Sales", "Gross profit", "Net profit", "Net cash flow", "Working capital"], ...d.periods.map((x) => [x.label, x.profit.revenue, x.profit.gross_profit, x.profit.net_profit, x.net_cash_flow, x.closing.working_capital])] : [])];
    csv(rows, `financial-analysis-${p.from}-${p.to}.csv`);
  };
  return (
    <div className="space-y-6" data-testid="analysis-page">
      <PageHead title="Cash Flow, Fund Flow & Ratio Analysis" sub="Worked out from your books, stock and work in progress: liquidity, profitability, cash and funds." />
      <Card className="flex flex-wrap items-end gap-3 print:hidden">
        <div className="space-y-1"><Label className="text-xs">From</Label><DateInput value={p.from} onChange={(v) => setP({ ...p, from: v })} testid="analysis-from" /></div>
        <div className="space-y-1"><Label className="text-xs">To</Label><DateInput value={p.to} onChange={(v) => setP({ ...p, to: v })} testid="analysis-to" /></div>
        <div className="space-y-1 w-40"><Label className="text-xs">View</Label><Pick value={p.period} onChange={(v) => setP({ ...p, period: v })} data-testid="analysis-period"><option value="year">Whole period</option><option value="quarter">Quarterly</option><option value="month">Monthly</option></Pick></div>
        <label className="flex items-center gap-2 text-sm h-10"><input type="checkbox" checked={p.compare} onChange={(e) => setP({ ...p, compare: e.target.checked })} data-testid="analysis-compare" /> Compare with last year</label>
        <div className="ml-auto flex gap-2"><Button variant="outline" onClick={() => window.print()} disabled={!d} data-testid="analysis-print"><Printer className="h-4 w-4 mr-1" /> Print this tab</Button>
          <Button variant="outline" onClick={() => setAll(true)} disabled={!d} data-testid="analysis-print-all"><Printer className="h-4 w-4 mr-1" /> Full pack (PDF)</Button>
          <Button variant="outline" onClick={exportCsv} disabled={!d} data-testid="analysis-export"><Download className="h-4 w-4 mr-1" /> Excel (CSV)</Button></div>
      </Card>
      {err && <Card className="text-red-700 bg-red-50 border-red-200" data-testid="analysis-error">{err}</Card>}
      {!d && !err && <div className="text-slate-500" data-testid="analysis-loading">Loading...</div>}
      {d && <>
        <div className="grid gap-3 grid-cols-2 md:grid-cols-6" data-testid="analysis-summary">
          {[["Sales", d.profit.revenue, d.previous?.profit.revenue], ["Gross profit", d.profit.gross_profit, d.previous?.profit.gross_profit], ["Net profit", d.profit.net_profit, d.previous?.profit.net_profit],
            ["Operating cash flow", d.cash_flow.operating.total, d.previous?.cash_flow.operating], ["Working capital", d.closing.working_capital, d.previous?.closing.working_capital], ["Net worth", d.closing.net_worth, d.previous?.closing.net_worth]].map(([l, v, pv]) =>
            <Card key={l} className="p-4"><div className="text-[11px] uppercase tracking-wide text-slate-500">{l}</div><div className="text-xl font-semibold mt-1"><Amt v={v} /></div>{pv != null && <div className="text-xs text-slate-500">last year {amt(pv)}</div>}</Card>)}
        </div>
        <div className="print:hidden"><Tabs tabs={TABS} tab={tab} setTab={setTab} /></div>
        {all ? <div className="space-y-6" data-testid="analysis-full-pack">
          {[["Ratio Analysis", <Ratios d={d} />], ["Cash Flow", <CashFlow c={d.cash_flow} prev={d.previous?.cash_flow} />], ["Fund Flow", <FundFlow f={d.fund_flow} />], ["Working Capital", <WorkingCapital d={d} />], ...(d.periods.length ? [["Trend", <Trend d={d} />]] : [])].map(([t, el]) =>
            <section key={t} className="space-y-2 break-inside-avoid"><h2 className="font-semibold text-lg">{t}</h2>{el}</section>)}
        </div> : <>
        {tab === "ratios" && <Ratios d={d} />}
        {tab === "cash" && <CashFlow c={d.cash_flow} prev={d.previous?.cash_flow} />}
        {tab === "fund" && <FundFlow f={d.fund_flow} />}
        {tab === "wc" && <WorkingCapital d={d} />}
        {tab === "trend" && <Trend d={d} />}</>}
      </>}
    </div>
  );
}
