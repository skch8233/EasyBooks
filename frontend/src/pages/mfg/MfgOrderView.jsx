import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { toast } from "sonner";
import { ArrowLeft } from "lucide-react";
import { api, errMsg } from "@/lib/api";
import { useApp } from "@/context/AppContext";
import { amt, dmy, inr } from "@/lib/format";
import { Button } from "@/components/ui/button";
import { Card, PageHead, Td, Th } from "@/components/industry/common";
import { Kpi, MfgGate, Status } from "@/components/mfg/common";
import { IssueForm, ProduceForm, CloseForm } from "@/components/mfg/OrderForms";

const Body = () => {
  const { id } = useParams();
  const { canWrite } = useApp();
  const [o, setO] = useState(null);
  const [mode, setMode] = useState("");
  const load = useCallback(() => api.get(`/mfg/orders/${id}`).then((r) => setO(r.data)).catch(() => setO(false)), [id]);
  useEffect(() => { load(); }, [load]);
  if (o === null) return <div className="text-slate-500">Loading...</div>;
  if (!o) return <Card>Production order not found.</Card>;
  const open = ["planned", "in_progress"].includes(o.status);
  const done = (d) => { setO(d); setMode(""); };
  const wip = o.materials.reduce((a, m) => a + (m.issued_value - m.returned_value - m.consumed_value), 0);
  return (
    <div className="space-y-5" data-testid="order-view">
      <div className="flex flex-wrap items-center gap-3"><Link to="/mfg/orders" className="text-slate-500 hover:text-slate-800"><ArrowLeft className="h-5 w-5" /></Link>
        <div className="font-heading text-2xl font-bold" data-testid="order-number">{o.number}</div><Status s={o.status} />{o.overdue && <span className="text-sm text-red-600 font-semibold">overdue</span>}
        <div className="text-slate-600">{o.product_name} · {o.qty} {o.unit} · due {dmy(o.due_date)}</div>
        {canWrite && <div className="ml-auto flex flex-wrap gap-2">
          {open && <><Button variant="outline" onClick={() => setMode("issue")} data-testid="order-issue-button">Issue materials</Button><Button variant="outline" onClick={() => setMode("return")} data-testid="order-return-button">Return</Button>
            <Button onClick={() => setMode("produce")} data-testid="order-produce-button">Record production</Button></>}
          {["planned", "in_progress", "completed"].includes(o.status) && <Button variant="ghost" onClick={() => setMode("close")} data-testid="order-close-button">Close order</Button>}</div>}
      </div>
      <div className="grid gap-3 grid-cols-2 md:grid-cols-6">
        <Kpi label="Progress" value={`${o.progress}%`} testid="order-progress" /><Kpi label="Good" value={`${o.good_qty} ${o.unit}`} testid="order-good" /><Kpi label="Rejected" value={`${o.rejected_qty} (${o.rejection_pct}%)`} testid="order-rejected" />
        <Kpi label="In WIP" value={inr(wip)} testid="order-wip" /><Kpi label="Finished value" value={inr(o.fg_value)} testid="order-fg-value" /><Kpi label="Cost per unit" value={inr(o.cost_per_unit)} testid="order-cpu" />
      </div>
      {mode === "issue" && <IssueForm o={o} kind="issue" onDone={done} onCancel={() => setMode("")} />}
      {mode === "return" && <IssueForm o={o} kind="return" onDone={done} onCancel={() => setMode("")} />}
      {mode === "produce" && <ProduceForm o={o} onDone={done} onCancel={() => setMode("")} />}
      {mode === "close" && <CloseForm o={o} onDone={done} onCancel={() => setMode("")} />}
      <Card className="overflow-x-auto"><div className="font-semibold mb-2">Materials</div><table className="w-full text-sm min-w-[860px]" data-testid="order-materials"><thead><tr className="text-left"><Th>Material</Th><Th r>Required</Th><Th r>Issued</Th><Th r>Returned</Th><Th r>Consumed</Th><Th r>In WIP</Th><Th r>Still to issue</Th><Th r>In stock</Th></tr></thead>
        <tbody>{o.materials.map((m) => <tr key={m.item_id} className="border-t" data-testid={`order-mat-${m.item_id}`}><Td>{m.name}</Td><Td r>{m.required} {m.unit}</Td><Td r>{m.issued}</Td><Td r>{m.returned}</Td><Td r>{m.consumed}</Td><Td r>{m.in_wip}</Td>
          <Td r>{m.balance_to_issue}</Td><Td r><span className={m.on_hand < m.balance_to_issue ? "text-red-600 font-semibold" : ""}>{m.on_hand}</span></Td></tr>)}</tbody></table></Card>
      <Card className="overflow-x-auto"><div className="font-semibold mb-2">Production entries & quality</div><table className="w-full text-sm min-w-[860px]" data-testid="order-entries"><thead><tr className="text-left"><Th>Date</Th><Th r>Good</Th><Th r>Rejected</Th><Th r>Scrap</Th><Th r>Materials</Th><Th r>Labour</Th><Th r>Overheads</Th><Th r>Value</Th><Th r>Cost/unit</Th><Th>QC</Th></tr></thead>
        <tbody>{o.entries.length === 0 && <tr><td colSpan={10} className="py-6 text-center text-slate-500">No production recorded yet.</td></tr>}
          {o.entries.map((e) => <tr key={e.id} className="border-t"><Td>{dmy(e.date)}</Td><Td r>{e.good_qty}</Td><Td r>{e.rejected_qty}</Td><Td r>{e.scrap_qty}</Td><Td r>{amt(e.material_cost)}</Td><Td r>{amt(e.labour)}</Td><Td r>{amt(e.overhead)}</Td><Td r>{amt(e.fg_value)}</Td><Td r><b>{amt(e.cost_per_unit)}</b></Td><Td className="text-xs">{e.qc_status}{e.qc_note && ` · ${e.qc_note}`}</Td></tr>)}</tbody></table></Card>
      <Card className="overflow-x-auto"><div className="font-semibold mb-2">Stock movements</div><table className="w-full text-sm" data-testid="order-moves"><thead><tr className="text-left"><Th>Date</Th><Th>Type</Th><Th>Item</Th><Th r>Qty</Th><Th r>Value</Th></tr></thead>
        <tbody>{o.moves.map((m) => <tr key={m.id} className="border-t"><Td>{dmy(m.date)}</Td><Td>{m.kind.replace("_", " ")}</Td><Td>{m.item_name}</Td><Td r>{m.qty}</Td><Td r>{amt(m.value)}</Td></tr>)}</tbody></table></Card>
    </div>
  );
};

export default function MfgOrderView() {
  return <div className="space-y-6" data-testid="mfg-order-page"><PageHead title="Production Order" /><MfgGate><Body /></MfgGate></div>;
}
