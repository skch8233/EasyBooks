import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Plus } from "lucide-react";
import { api } from "@/lib/api";
import { useApp } from "@/context/AppContext";
import { amt, inr } from "@/lib/format";

const acc = (v) => (v < 0 ? `(${inr(-v)})` : inr(v));
import { Button } from "@/components/ui/button";
import { Card, PageHead, Td, Th } from "@/components/industry/common";
import { Kpi, MfgGate, Status } from "@/components/mfg/common";

const Body = () => {
  const { fy, canWrite } = useApp();
  const [d, setD] = useState(null);
  const [fin, setFin] = useState(null);
  useEffect(() => { if (fy) api.get("/reports/analysis", { params: { from_date: fy.start_date, to_date: fy.end_date } }).then((r) => setFin(r.data)).catch(() => setFin(null)); }, [fy]);
  useEffect(() => { if (fy) api.get("/mfg/dashboard", { params: { from_date: fy.start_date, to_date: fy.end_date } }).then((r) => setD(r.data)).catch(() => setD(false)); }, [fy]);
  if (d === null) return <div className="text-slate-500" data-testid="mfg-dash-loading">Loading...</div>;
  if (!d) return <Card data-testid="mfg-dash-error">Could not load the manufacturing dashboard. Refresh to try again.</Card>;
  const p = d.period;
  return (
    <div className="space-y-6">
      {canWrite && <div className="flex flex-wrap gap-2"><Link to="/mfg/orders?new=1"><Button data-testid="mfg-new-order"><Plus className="h-4 w-4 mr-1" /> New production order</Button></Link>
        <Link to="/mfg/boms?new=1"><Button variant="outline" data-testid="mfg-new-bom">New BOM</Button></Link><Link to="/mfg/planning"><Button variant="outline" data-testid="mfg-plan-link">Plan production & MRP</Button></Link>
        <Link to="/reports/analysis"><Button variant="ghost" data-testid="mfg-analysis-link">Cash flow, fund flow & ratios</Button></Link></div>}
      <div className="grid gap-3 grid-cols-2 md:grid-cols-4 lg:grid-cols-6">
        <Kpi label="Planned" value={d.counts.planned} testid="mfg-kpi-planned" /><Kpi label="In progress" value={d.counts.in_progress} testid="mfg-kpi-inprogress" />
        <Kpi label="Completed" value={d.counts.completed} testid="mfg-kpi-completed" /><Kpi label="Overdue" value={d.overdue} testid="mfg-kpi-overdue" tone={d.overdue ? "text-red-600" : ""} />
        <Kpi label="Open job work" value={d.jobwork_open} testid="mfg-kpi-jobwork" /><Kpi label="Rejection (FY)" value={`${p.rejection_pct}%`} testid="mfg-kpi-rejection" />
      </div>
      <div className="grid gap-3 grid-cols-2 md:grid-cols-3 lg:grid-cols-6">
        <Kpi label="Raw material stock" value={inr(d.stock.raw)} testid="mfg-stock-raw" /><Kpi label="Work in progress" value={inr(d.stock.wip)} testid="mfg-stock-wip" />
        <Kpi label="With job workers" value={inr(d.stock.with_job_workers)} testid="mfg-stock-jw" /><Kpi label="Semi-finished" value={inr(d.stock.semi)} testid="mfg-stock-semi" />
        <Kpi label="Finished goods" value={inr(d.stock.finished)} testid="mfg-stock-fg" /><Kpi label="Scrap stock" value={inr(d.stock.scrap)} testid="mfg-stock-scrap" />
      </div>
      {fin && <Card data-testid="mfg-fin-card"><div className="flex items-center mb-3"><div className="font-semibold">Profitability & cash (this financial year)</div><Link to="/reports/analysis" className="ml-auto text-sm text-primary font-semibold hover:underline">Full analysis</Link></div>
        <div className="grid gap-3 grid-cols-2 md:grid-cols-6 text-sm">{[["Sales", acc(fin.profit.revenue)], ["Gross profit", acc(fin.profit.gross_profit)], ["Net profit", acc(fin.profit.net_profit)], ["Operating cash flow", acc(fin.cash_flow.operating.total)],
          ["Current ratio", ((v) => (v == null ? "—" : `${v} ×`))(fin.ratios.find((r) => r.key === "current")?.value)], ["Working capital", acc(fin.closing.working_capital)]].map(([l, v]) => <div key={l}><div className="text-xs text-slate-500">{l}</div><div className="num font-semibold" data-testid={`mfg-fin-${l.split(" ")[0].toLowerCase()}`}>{v}</div></div>)}</div></Card>}
      <div className="grid gap-4 lg:grid-cols-2">
        <Card data-testid="mfg-cost-card"><div className="font-semibold mb-3">Production this financial year</div>
          <div className="grid grid-cols-2 gap-y-2 text-sm">{[["Good quantity", p.good_qty], ["Rejected quantity", p.rejected_qty], ["Materials consumed", inr(p.material_cost)], ["Labour", inr(p.labour)], ["Overheads", inr(p.overhead)], ["Scrap recovered", `− ${inr(p.scrap_value)}`], ["Production value", inr(p.production_value)], ["Wastage written off", inr(p.wastage_value)]].map(([l, v]) =>
            <div key={l} className="contents"><div className="text-slate-500">{l}</div><div className="num text-right font-medium">{v}</div></div>)}</div></Card>
        <Card data-testid="mfg-shortage-card"><div className="font-semibold mb-3">Material shortages for planned orders</div>
          {d.shortages.length === 0 ? <p className="text-sm text-emerald-700">No shortages. All planned orders can be issued.</p> :
            <table className="w-full text-sm"><thead><tr className="text-left"><Th>Material</Th><Th r>Required</Th><Th r>Free stock</Th><Th r>Short</Th></tr></thead>
              <tbody>{d.shortages.map((m) => <tr key={m.item_id} className="border-t"><Td>{m.name}</Td><Td r>{m.required} {m.unit}</Td><Td r>{m.free}</Td><Td r><b className="text-red-600">{m.shortage}</b></Td></tr>)}</tbody></table>}</Card>
      </div>
      <div className="grid gap-4 lg:grid-cols-2">
        <Card className="overflow-x-auto"><div className="font-semibold mb-3">Cost per unit by product</div><table className="w-full text-sm" data-testid="mfg-by-product"><thead><tr className="text-left"><Th>Product</Th><Th r>Good qty</Th><Th r>Value</Th><Th r>Cost / unit</Th></tr></thead>
          <tbody>{d.by_product.length === 0 && <tr><td colSpan={4} className="py-6 text-center text-slate-500">No production yet.</td></tr>}
            {d.by_product.map((r) => <tr key={r.product} className="border-t"><Td>{r.product}</Td><Td r>{r.good_qty} {r.unit}</Td><Td r>{amt(r.value)}</Td><Td r><b>{amt(r.cost_per_unit)}</b></Td></tr>)}</tbody></table></Card>
        <Card className="overflow-x-auto"><div className="font-semibold mb-3">Recent production orders</div><table className="w-full text-sm" data-testid="mfg-recent-orders"><thead><tr className="text-left"><Th>Order</Th><Th>Product</Th><Th r>Progress</Th><Th>Status</Th></tr></thead>
          <tbody>{d.recent_orders.length === 0 && <tr><td colSpan={4} className="py-6 text-center text-slate-500">No orders yet.</td></tr>}
            {d.recent_orders.map((o) => <tr key={o.id} className="border-t"><Td><Link to={`/mfg/orders/${o.id}`} className="font-mono text-primary hover:underline" data-testid={`mfg-recent-${o.id}`}>{o.number}</Link></Td><Td>{o.product_name}</Td><Td r>{o.progress}%</Td><Td><Status s={o.status} />{o.overdue && <span className="ml-1 text-xs text-red-600">overdue</span>}</Td></tr>)}</tbody></table></Card>
      </div>
    </div>
  );
};

export default function MfgDashboard() {
  return <div className="space-y-6" data-testid="mfg-dashboard-page"><PageHead title="Manufacturing" sub="Production, stock, costs and shortages at a glance." /><MfgGate><Body /></MfgGate></div>;
}
