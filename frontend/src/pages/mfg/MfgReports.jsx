import { useEffect, useMemo, useState } from "react";
import { api } from "@/lib/api";
import { useApp } from "@/context/AppContext";
import { amt, dmy } from "@/lib/format";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { DateInput } from "@/components/DateInput";
import { Card, PageHead, Td, Th } from "@/components/industry/common";
import { Kpi, MfgGate } from "@/components/mfg/common";

const Body = () => {
  const { fy } = useApp();
  const [p, setP] = useState({ from: fy?.start_date || "", to: fy?.end_date || "" });
  const [rows, setRows] = useState(null);
  const [q, setQ] = useState("");
  const [waste, setWaste] = useState([]);
  useEffect(() => {
    if (!p.from || !p.to) return;
    const params = { from_date: p.from, to_date: p.to };
    api.get("/mfg/entries", { params }).then((r) => setRows(r.data)).catch(() => setRows([]));
    api.get("/mfg/wastage", { params }).then((r) => setWaste(r.data)).catch(() => setWaste([]));
  }, [p]);
  const list = useMemo(() => (rows || []).filter((e) => `${e.order_no} ${e.product_name}`.toLowerCase().includes(q.toLowerCase())), [rows, q]);
  const sum = (k) => list.reduce((a, e) => a + (e[k] || 0), 0);
  const made = sum("good_qty") + sum("rejected_qty");
  return (
    <div className="space-y-4">
      <Card className="flex flex-wrap items-end gap-3"><div className="space-y-1"><Label className="text-xs">From</Label><DateInput value={p.from} onChange={(v) => setP({ ...p, from: v })} testid="mfgrep-from" /></div>
        <div className="space-y-1"><Label className="text-xs">To</Label><DateInput value={p.to} onChange={(v) => setP({ ...p, to: v })} testid="mfgrep-to" /></div>
        <Input className="h-10 max-w-xs" placeholder="Search order or product" value={q} onChange={(e) => setQ(e.target.value)} data-testid="mfgrep-search" /></Card>
      <div className="grid gap-3 grid-cols-2 md:grid-cols-7">
        <Kpi label="Materials consumed" value={amt(sum("material_cost"))} testid="mfgrep-material" /><Kpi label="Labour" value={amt(sum("labour"))} testid="mfgrep-labour" /><Kpi label="Overheads" value={amt(sum("overhead"))} testid="mfgrep-overhead" />
        <Kpi label="Scrap recovered" value={amt(sum("scrap_value"))} testid="mfgrep-scrap" /><Kpi label="Production value" value={amt(sum("fg_value"))} testid="mfgrep-value" /><Kpi label="Wastage written off" value={amt(waste.reduce((a, w) => a + w.value, 0))} testid="mfgrep-wastage" /><Kpi label="Rejection" value={`${made ? Math.round(sum("rejected_qty") / made * 10000) / 100 : 0}%`} testid="mfgrep-rejection" />
      </div>
      <Card className="overflow-x-auto"><div className="font-semibold mb-2">Production register (with quality and scrap)</div><table className="w-full text-sm min-w-[960px]" data-testid="mfgrep-table"><thead><tr className="text-left"><Th>Date</Th><Th>Order</Th><Th>Product</Th><Th r>Good</Th><Th r>Rejected</Th><Th r>Scrap</Th><Th r>Materials</Th><Th r>Labour + OH</Th><Th r>Value</Th><Th r>Cost/unit</Th><Th>QC</Th></tr></thead>
        <tbody>{rows && list.length === 0 && <tr><td colSpan={11} className="py-8 text-center text-slate-500">No production in this period.</td></tr>}
          {list.map((e) => <tr key={e.id} className="border-t"><Td>{dmy(e.date)}</Td><Td className="font-mono">{e.order_no}</Td><Td>{e.product_name}</Td><Td r>{e.good_qty} {e.unit}</Td><Td r>{e.rejected_qty}</Td><Td r>{e.scrap_qty}</Td>
            <Td r>{amt(e.material_cost)}</Td><Td r>{amt(e.labour + e.overhead)}</Td><Td r>{amt(e.fg_value)}</Td><Td r><b>{amt(e.cost_per_unit)}</b></Td><Td className="text-xs">{e.qc_status}{e.qc_note && ` · ${e.qc_note}`}</Td></tr>)}</tbody></table></Card>
      <Card className="overflow-x-auto"><div className="font-semibold mb-2">Wastage written off on closed orders</div><table className="w-full text-sm" data-testid="mfgrep-wastage-table"><thead><tr className="text-left"><Th>Date</Th><Th>Order</Th><Th>Material</Th><Th>Details</Th><Th r>Value</Th></tr></thead>
        <tbody>{waste.length === 0 && <tr><td colSpan={5} className="py-6 text-center text-slate-500">No wastage in this period.</td></tr>}
          {waste.map((w) => <tr key={w.id} className="border-t"><Td>{dmy(w.date)}</Td><Td className="font-mono">{w.ref}</Td><Td>{w.item_name}</Td><Td className="text-xs">{w.note}</Td><Td r>{amt(w.value)}</Td></tr>)}</tbody></table></Card>
    </div>
  );
};

export default function MfgReports() {
  return <div className="space-y-6" data-testid="mfg-reports-page"><PageHead title="Production Reports" sub="Production register, costs, scrap and rejection for any period." /><MfgGate><Body /></MfgGate></div>;
}
