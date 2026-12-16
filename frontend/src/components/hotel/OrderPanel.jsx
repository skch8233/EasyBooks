import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { Minus, Plus, Send } from "lucide-react";
import { api, errMsg } from "@/lib/api";
import { inr } from "@/lib/format";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { DateInput } from "@/components/DateInput";
import { Card, Pick, todayIso, useList, useMoneyLedgers } from "@/components/industry/common";
import { useApp } from "@/context/AppContext";
import { QuickClient } from "@/components/QuickClient";
import { afterCashSale, getHw, useBarcodeScanner } from "@/lib/hardware";
import { printKot, printThermal } from "@/lib/receipts";

const KOT_TONE = { new: "bg-amber-50 text-amber-700", preparing: "bg-sky-50 text-sky-700", ready: "bg-emerald-50 text-emerald-700", served: "bg-slate-100 text-slate-600", cancelled: "bg-red-50 text-red-600 line-through" };

const BillBox = ({ order, onDone }) => {
  const money = useMoneyLedgers();
  const { settings, modules } = useApp();
  const [stays] = useList("/hotel/stays");
  const [ledgers, loadLedgers] = useList("/ledgers");
  const [f, setF] = useState({ date: todayIso(), discount_pct: "", mode: "paid", money_ledger_id: "", stay_id: "", party_ledger_id: "" });
  const [busy, setBusy] = useState(false);
  const debtors = (ledgers || []).filter((l) => l.group === "sundry_debtors");
  const t = order.totals;
  const disc = Number(f.discount_pct) || 0;
  const est = t.subtotal * (1 - disc / 100) + t.gst * (1 - disc / 100);
  const go = async () => {
    setBusy(true);
    try { const { data } = await api.post(`/hotel/orders/${order.id}/bill`, { ...f, discount_pct: disc, money_ledger_id: f.money_ledger_id || money[0]?.id || "" });
      toast.success(data.mode === "room" ? `Charged to room ${data.room_no}` : `Bill ${data.voucher_no} · ${inr(data.totals.total)}`);
      if (modules?.hardware?.on && data.mode !== "room") {
        const hw = getHw();
        const d = 1 - (data.discount_pct || 0) / 100;
        const t = data.totals;
        const led = money.find((m) => m.id === (f.money_ledger_id || money[0]?.id));
        if (hw.billPrint) printThermal(settings, { voucher_no: data.voucher_no, date: f.date, totals: { taxable: t.subtotal - t.discount, cgst: t.gst / 2, sgst: t.gst / 2, total: t.total } },
          order.lines.map((l) => ({ name: l.name, qty: l.qty, rate: l.rate * d, gst_rate: l.gst_rate })), data.mode === "paid" ? led?.name || "Cash" : "Credit", hw.width);
        afterCashSale(data.mode === "paid" && led?.group === "cash").then((m) => m && toast.warning(`Cash drawer: ${m}`));
      }
      onDone(); }
    catch (e) { toast.error(errMsg(e)); } finally { setBusy(false); }
  };
  return (
    <div className="grid gap-2 md:grid-cols-2 items-end border-t pt-3" data-testid="order-bill-box">
      <div><Label className="text-xs">Discount %</Label><Input type="number" min="0" max="100" value={f.discount_pct} onChange={(e) => setF({ ...f, discount_pct: e.target.value })} data-testid="order-discount-input" /></div>
      <div><Label className="text-xs">Bill date</Label><DateInput value={f.date} onChange={(v) => setF({ ...f, date: v })} testid="order-bill-date-input" /></div>
      <div><Label className="text-xs">Settle by</Label><Pick value={f.mode} onChange={(v) => setF({ ...f, mode: v })} data-testid="order-mode-select"><option value="paid">Paid now</option><option value="room">Charge to room</option><option value="credit">Credit (customer)</option></Pick></div>
      {f.mode === "paid" && <div><Label className="text-xs">Received in</Label><Pick value={f.money_ledger_id || money[0]?.id || ""} onChange={(v) => setF({ ...f, money_ledger_id: v })} data-testid="order-money-select">{money.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}</Pick></div>}
      {f.mode === "room" && <div><Label className="text-xs">Room / guest</Label><Pick value={f.stay_id} onChange={(v) => setF({ ...f, stay_id: v })} data-testid="order-stay-select"><option value="">Select room</option>{(stays || []).map((s) => <option key={s.id} value={s.id}>{s.room_no} · {s.guest_name}</option>)}</Pick></div>}
      {f.mode === "credit" && <div className="col-span-full"><QuickClient label={<Label className="text-xs">Customer</Label>} testid="order-quick-client" onAdded={(rec) => { loadLedgers(); setF((x) => ({ ...x, party_ledger_id: rec.id })); }} /><Pick value={f.party_ledger_id} onChange={(v) => setF({ ...f, party_ledger_id: v })} data-testid="order-party-select"><option value="">Select customer</option>{debtors.map((l) => <option key={l.id} value={l.id}>{l.name}</option>)}</Pick></div>}
      <div className="md:col-span-2 flex items-center justify-between"><span className="text-sm text-slate-600">To pay about <b className="num" data-testid="order-bill-estimate">{inr(est)}</b></span>
        <Button onClick={go} disabled={busy} data-testid="order-bill-button">Make bill</Button></div>
    </div>
  );
};

export const OrderPanel = ({ orderId, menu, canWrite, onChanged }) => {
  const { modules } = useApp();
  const [o, setO] = useState(null);
  const [cart, setCart] = useState({});
  const [q, setQ] = useState("");
  const [billing, setBilling] = useState(false);
  const load = useCallback(() => api.get(`/hotel/orders/${orderId}`).then((r) => setO(r.data)), [orderId]);
  useEffect(() => { load(); setCart({}); setBilling(false); }, [load]);
  useBarcodeScanner((code) => {
    const m = menu.find((x) => x.active && x.code && x.code === code);
    if (m) { setCart((c) => ({ ...c, [m.id]: (c[m.id] || 0) + 1 })); toast.success(`${m.name} added`); } else toast.error(`No menu item with code ${code}`);
  }, !!modules?.hardware?.on && getHw().scanner && o?.status === "open");
  if (!o) return <Card>Loading...</Card>;
  const add = (id, d) => setCart((c) => { const n = Math.max(0, (c[id] || 0) + d); const x = { ...c, [id]: n }; if (!n) delete x[id]; return x; });
  const shown = menu.filter((m) => m.active && m.name.toLowerCase().includes(q.toLowerCase()));
  const send = async () => {
    try { const { data } = await api.post(`/hotel/orders/${o.id}/kot`, { items: Object.entries(cart).map(([menu_id, qty]) => ({ menu_id, qty })) }); toast.success(`${data.number} sent to the kitchen`); setCart({}); load(); onChanged();
      const hw = getHw();
      if (modules?.hardware?.on && hw.kot === "send") printKot(data, hw.width, hw.kotCats); }
    catch (e) { toast.error(errMsg(e)); }
  };
  const open = o.status === "open";
  return (
    <Card className="space-y-3" data-testid="order-panel">
      <div className="flex items-center justify-between"><div><div className="font-heading text-xl font-bold" data-testid="order-title">{o.table_name} · {o.number}</div><div className="text-xs text-slate-500">{o.covers} guest(s) · {o.status}</div></div>
        <div className="text-right"><div className="text-xs text-slate-500">Running bill</div><div className="num text-xl font-semibold" data-testid="order-total">{inr(o.totals.total)}</div></div></div>
      {open && canWrite && <><Input placeholder="Search dishes" value={q} onChange={(e) => setQ(e.target.value)} data-testid="order-menu-search" />
        <div className="grid max-h-56 gap-1 overflow-y-auto sm:grid-cols-2">{shown.map((m) => <div key={m.id} className="flex items-center justify-between rounded-md border px-2 py-1.5 text-sm">
          <span>{m.name} <span className="text-xs text-slate-500">{inr(m.price)}</span></span>
          <span className="flex items-center gap-1"><Button size="icon" variant="ghost" className="h-7 w-7" onClick={() => add(m.id, -1)} data-testid={`order-minus-${m.id}`}><Minus className="h-3.5 w-3.5" /></Button><span className="num w-5 text-center" data-testid={`order-qty-${m.id}`}>{cart[m.id] || 0}</span><Button size="icon" variant="ghost" className="h-7 w-7" onClick={() => add(m.id, 1)} data-testid={`order-plus-${m.id}`}><Plus className="h-3.5 w-3.5" /></Button></span></div>)}</div>
        <Button onClick={send} disabled={!Object.keys(cart).length} data-testid="order-send-kot-button"><Send className="h-4 w-4 mr-1" />Send to kitchen (KOT)</Button></>}
      <div className="space-y-2" data-testid="order-kots">{o.kots.map((k) => <div key={k.id} className="rounded-md border p-2 text-sm"><div className="flex justify-between"><b>{k.number}</b><span className={`rounded px-2 text-xs ${KOT_TONE[k.status]}`} data-testid={`order-kot-status-${k.number}`}>{k.status}</span></div>
        {k.items.map((i) => <div key={i.line_id} className="flex justify-between text-slate-600"><span>{i.name} × {i.qty}</span><span className="num">{inr(i.qty * i.rate)}</span></div>)}</div>)}</div>
      {open && canWrite && o.lines.length > 0 && (billing ? <BillBox order={o} onDone={() => { onChanged(true); }} /> : <Button variant="outline" onClick={() => setBilling(true)} data-testid="order-open-bill-button">Bill this table</Button>)}
    </Card>
  );
};
