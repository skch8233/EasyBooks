import { useState } from "react";
import { toast } from "sonner";
import { Plus, ShoppingBag } from "lucide-react";
import { api, errMsg } from "@/lib/api";
import { useApp } from "@/context/AppContext";
import { inr } from "@/lib/format";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Card, PageHead, useList } from "@/components/industry/common";
import { Tabs } from "@/components/construction/common";
import { MenuTab } from "@/components/hotel/MenuTab";
import { OrderPanel } from "@/components/hotel/OrderPanel";

const AddTable = ({ reload }) => {
  const [f, setF] = useState({ name: "", seats: 4 });
  const go = async () => { try { await api.post("/hotel/tables", { name: f.name, seats: Number(f.seats) }); setF({ name: "", seats: 4 }); reload(); } catch (e) { toast.error(errMsg(e)); } };
  return (
    <div className="flex items-end gap-2" data-testid="table-add-form"><Input className="w-28" placeholder="T1" value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} data-testid="table-name-input" />
      <Input className="w-20" type="number" value={f.seats} onChange={(e) => setF({ ...f, seats: e.target.value })} data-testid="table-seats-input" />
      <Button variant="outline" onClick={go} disabled={!f.name} data-testid="table-add-button"><Plus className="h-4 w-4 mr-1" />Table</Button></div>
  );
};

export default function HotelTables() {
  const { canWrite } = useApp();
  const [tables, loadTables] = useList("/hotel/tables");
  const [takeaways, loadTake] = useList("/hotel/orders");
  const [menu, loadMenu] = useList("/hotel/menu");
  const [tab, setTab] = useState("tables");
  const [orderId, setOrderId] = useState(null);
  const refresh = (closed) => { loadTables(); loadTake(); if (closed === true) setOrderId(null); };
  const openTable = async (t, takeaway = false) => {
    if (t?.order_id) return setOrderId(t.order_id);
    if (!canWrite) return;
    try { const { data } = await api.post("/hotel/orders", { table_id: takeaway ? "" : t.id, covers: 1 }); setOrderId(data.id); refresh(); } catch (e) { toast.error(errMsg(e)); }
  };
  const take = (takeaways || []).filter((o) => !o.table_id);
  return (
    <div className="space-y-6" data-testid="hotel-tables-page">
      <PageHead title="Tables & Billing" sub="Open a table, send dishes to the kitchen, then bill the table, take payment or charge it to a room.">
        {canWrite && tab === "tables" && <><AddTable reload={loadTables} /><Button onClick={() => openTable(null, true)} data-testid="takeaway-new-button"><ShoppingBag className="h-4 w-4 mr-1" />Takeaway</Button></>}
      </PageHead>
      <Tabs tabs={[["tables", "Tables"], ["menu", "Menu"]]} tab={tab} setTab={setTab} />
      {tab === "menu" && <MenuTab menu={menu || []} reload={loadMenu} canWrite={canWrite} />}
      {tab === "tables" && <div className="grid gap-5 lg:grid-cols-[1fr_440px]">
        <div className="space-y-4">
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 xl:grid-cols-4" data-testid="tables-grid">
            {(tables || []).map((t) => <button key={t.id} onClick={() => openTable(t)} data-testid={`table-card-${t.name}`}
              className={`rounded-xl border p-4 text-left transition-colors ${t.order_id === orderId && orderId ? "ring-2 ring-primary" : ""} ${t.status === "occupied" ? "border-amber-300 bg-amber-50" : "bg-white hover:bg-slate-50"}`}>
              <div className="font-heading text-lg font-bold">{t.name}</div><div className="text-xs text-slate-500">{t.seats} seats · {t.status === "occupied" ? t.order_no : "free"}</div>
              {t.status === "occupied" && <div className="num mt-1 font-semibold" data-testid={`table-total-${t.name}`}>{inr(t.running_total)}</div>}</button>)}
            {tables && !tables.length && <Card className="col-span-full text-center text-slate-400">Add your tables (T1, T2...) to start</Card>}
          </div>
          {take.length > 0 && <Card data-testid="takeaway-list"><div className="mb-2 text-sm font-semibold">Open takeaway orders</div><div className="flex flex-wrap gap-2">{take.map((o) => <Button key={o.id} size="sm" variant="outline" onClick={() => setOrderId(o.id)} data-testid={`takeaway-${o.number}`}>{o.number} · {inr(o.totals.total)}</Button>)}</div></Card>}
        </div>
        {orderId ? <OrderPanel orderId={orderId} menu={menu || []} canWrite={canWrite} onChanged={refresh} /> : <Card className="text-slate-400">Pick a table to see or start its order</Card>}
      </div>}
    </div>
  );
}
