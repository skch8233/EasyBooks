import { useState } from "react";
import { toast } from "sonner";
import { api, errMsg } from "@/lib/api";
import { inr, dmy } from "@/lib/format";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { DateInput } from "@/components/DateInput";
import { Card, Pick, Td, Th, todayIso, useMoneyLedgers } from "@/components/industry/common";

const GST = ["intra", "inter", "none"];
const GST_L = { intra: "CGST + SGST", inter: "IGST", none: "No GST" };
const post = async (url, body, msg, reload) => { try { const { data } = await api.post(url, body); toast.success(typeof msg === "function" ? msg(data) : msg); reload(); return true; } catch (e) { toast.error(errMsg(e)); return false; } };

export const BudgetTab = ({ pnl }) => (
  <Card className="overflow-x-auto" data-testid="event-budget-table"><table className="w-full text-sm"><thead><tr className="text-left"><Th>Category</Th><Th r>Budget</Th><Th r>Booked</Th><Th r>Billed</Th><Th r>Left</Th></tr></thead>
    <tbody>{pnl.budget_rows.map((r) => <tr key={r.category} className="border-t" data-testid={`event-budget-row-${r.category}`}><Td>{r.category}</Td><Td r>{inr(r.budget)}</Td><Td r>{inr(r.booked)}</Td><Td r>{inr(r.billed)}</Td>
      <Td r className={r.over ? "text-red-600 font-semibold" : ""}>{r.over ? `Over by ${inr(-r.variance)}` : inr(r.variance)}</Td></tr>)}
      {!pnl.budget_rows.length && <tr><td colSpan={5} className="py-6 text-center text-slate-400">No budget lines yet. Edit the event to add them.</td></tr>}</tbody></table></Card>
);

const BillForm = ({ b, money, reload, close }) => {
  const [f, setF] = useState({ bill_no: "", date: todayIso(), amount: b.amount, advance_paid: "", money_ledger_id: money[0]?.id || "" });
  const go = async () => { if (await post(`/events/bookings/${b.id}/bill`, { ...f, amount: Number(f.amount), advance_paid: Number(f.advance_paid) || 0 }, "Vendor bill posted", reload)) close(); };
  return (
    <tr className="bg-slate-50"><td colSpan={7} className="p-3"><div className="grid gap-2 md:grid-cols-6 items-end" data-testid={`booking-bill-form-${b.id}`}>
      <div><Label className="text-xs">Vendor bill no.</Label><Input value={f.bill_no} onChange={(e) => setF({ ...f, bill_no: e.target.value })} data-testid="booking-bill-no-input" /></div>
      <div><Label className="text-xs">Bill date</Label><DateInput value={f.date} onChange={(v) => setF({ ...f, date: v })} testid="booking-bill-date-input" /></div>
      <div><Label className="text-xs">Amount (before GST)</Label><Input type="number" value={f.amount} onChange={(e) => setF({ ...f, amount: e.target.value })} data-testid="booking-bill-amount-input" /></div>
      <div><Label className="text-xs">Paid now (optional)</Label><Input type="number" value={f.advance_paid} onChange={(e) => setF({ ...f, advance_paid: e.target.value })} data-testid="booking-bill-paid-input" /></div>
      <div><Label className="text-xs">Paid from</Label><Pick value={f.money_ledger_id} onChange={(v) => setF({ ...f, money_ledger_id: v })} data-testid="booking-bill-money-select">{money.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}</Pick></div>
      <div className="flex gap-2"><Button onClick={go} disabled={!f.bill_no} data-testid="booking-bill-save-button">Post bill</Button><Button variant="ghost" onClick={close}>Close</Button></div>
    </div></td></tr>
  );
};

const BookingForm = ({ eid, vendors, cats, reload }) => {
  const blank = { vendor_ledger_id: "", category: cats[0] || "Other", description: "", amount: "", gst_rate: 18, gst_type: "intra", booking_date: todayIso() };
  const [f, setF] = useState(blank);
  const go = async () => { if (await post(`/events/${eid}/bookings`, { ...f, amount: Number(f.amount), gst_rate: Number(f.gst_rate) }, "Vendor booked", reload)) setF(blank); };
  return (
    <Card className="grid gap-3 md:grid-cols-7 items-end" data-testid="booking-form">
      <div className="space-y-1 md:col-span-2"><Label className="text-xs">Vendor</Label><Pick value={f.vendor_ledger_id} onChange={(v) => setF({ ...f, vendor_ledger_id: v })} data-testid="booking-vendor-select"><option value="">Select vendor</option>{vendors.map((v) => <option key={v.id} value={v.id}>{v.name}</option>)}</Pick></div>
      <div className="space-y-1"><Label className="text-xs">Category</Label><Pick value={f.category} onChange={(v) => setF({ ...f, category: v })} data-testid="booking-category-select">{cats.map((c) => <option key={c} value={c}>{c}</option>)}</Pick></div>
      <div className="space-y-1 md:col-span-2"><Label className="text-xs">What is booked</Label><Input value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} placeholder="Dinner buffet for 400" data-testid="booking-description-input" /></div>
      <div className="space-y-1"><Label className="text-xs">Amount (before GST)</Label><Input type="number" value={f.amount} onChange={(e) => setF({ ...f, amount: e.target.value })} data-testid="booking-amount-input" /></div>
      <div className="space-y-1"><Label className="text-xs">GST</Label><Pick value={f.gst_type} onChange={(v) => setF({ ...f, gst_type: v })} data-testid="booking-gst-type-select">{GST.map((g) => <option key={g} value={g}>{GST_L[g]}</option>)}</Pick></div>
      <div className="space-y-1"><Label className="text-xs">GST rate %</Label><Input type="number" value={f.gst_rate} onChange={(e) => setF({ ...f, gst_rate: e.target.value })} data-testid="booking-gst-rate-input" /></div>
      <div className="space-y-1"><Label className="text-xs">Booking date</Label><DateInput value={f.booking_date} onChange={(v) => setF({ ...f, booking_date: v })} testid="booking-date-input" /></div>
      <div className="md:col-span-5 flex justify-end"><Button onClick={go} disabled={!f.vendor_ledger_id || !f.description || !f.amount} data-testid="booking-save-button">Book vendor</Button></div>
    </Card>
  );
};

export const BookingsTab = ({ ev, vendors, cats, canWrite, reload }) => {
  const money = useMoneyLedgers();
  const [billing, setBilling] = useState(null);
  const cancel = (b) => post(`/events/bookings/${b.id}/cancel`, {}, "Booking cancelled", reload);
  return (
    <div className="space-y-4">
      {canWrite && ev.status !== "Cancelled" && <BookingForm eid={ev.id} vendors={vendors} cats={cats} reload={reload} />}
      <Card className="overflow-x-auto" data-testid="bookings-table"><table className="w-full text-sm"><thead><tr className="text-left"><Th>Vendor</Th><Th>Category</Th><Th>Booked</Th><Th r>Amount</Th><Th>Status</Th><Th>Bill</Th><Th></Th></tr></thead>
        <tbody>{ev.bookings.map((b) => [
          <tr key={b.id} className="border-t" data-testid={`booking-row-${b.id}`}><Td>{b.vendor_name}<div className="text-xs text-slate-500">{b.description}</div></Td><Td>{b.category}</Td><Td>{dmy(b.booking_date)}</Td><Td r>{inr(b.amount)}</Td>
            <Td><span className={`rounded px-2 py-0.5 text-xs ${b.status === "billed" ? "bg-emerald-50 text-emerald-700" : b.status === "cancelled" ? "bg-slate-100 text-slate-500" : "bg-amber-50 text-amber-700"}`} data-testid={`booking-status-${b.id}`}>{b.status}</span></Td>
            <Td>{b.bill_no ? `${b.bill_no} · ${inr(b.bill_total)}` : "-"}</Td>
            <Td>{canWrite && b.status === "booked" && ev.status !== "Cancelled" && <div className="flex gap-1"><Button size="sm" variant="outline" onClick={() => setBilling(b.id)} data-testid={`booking-bill-button-${b.id}`}>Enter bill</Button><Button size="sm" variant="ghost" onClick={() => cancel(b)} data-testid={`booking-cancel-button-${b.id}`}>Cancel</Button></div>}</Td></tr>,
          billing === b.id && <BillForm key={`${b.id}-f`} b={b} money={money} reload={reload} close={() => setBilling(null)} />])}
          {!ev.bookings.length && <tr><td colSpan={7} className="py-6 text-center text-slate-400">No vendor bookings yet</td></tr>}</tbody></table></Card>
    </div>
  );
};

export const BillingTab = ({ ev, canWrite, reload }) => {
  const money = useMoneyLedgers();
  const [inv, setInv] = useState({ date: todayIso(), gst_type: "intra", description: `Event management - ${ev.name}`, amount: ev.quoted_amount || "", gst_rate: 18 });
  const [rc, setRc] = useState({ date: todayIso(), amount: "", money_ledger_id: "", reference: "" });
  const mid = rc.money_ledger_id || money[0]?.id || "";
  const [busy, setBusy] = useState(false);
  const invoice = async () => {
    setBusy(true);
    if (await post(`/events/${ev.id}/invoice`, { date: inv.date, gst_type: inv.gst_type, lines: [{ description: inv.description, amount: Number(inv.amount), gst_rate: Number(inv.gst_rate) }] }, (d) => `Invoice ${d.voucher_no} created`, reload)) setInv({ ...inv, amount: "" });
    setBusy(false);
  };
  const receive = async () => { if (await post(`/events/${ev.id}/receipt`, { ...rc, money_ledger_id: mid, amount: Number(rc.amount) }, (d) => `Receipt ${d.voucher_no} saved`, reload)) setRc({ ...rc, amount: "", reference: "" }); };
  return (
    <div className="space-y-4">
      {canWrite && <div className="grid gap-4 lg:grid-cols-2">
        <Card className="grid gap-2 md:grid-cols-2 items-end" data-testid="event-invoice-form"><div className="md:col-span-2 font-semibold">Invoice the client</div>
          <div className="md:col-span-2"><Label className="text-xs">Description</Label><Input value={inv.description} onChange={(e) => setInv({ ...inv, description: e.target.value })} data-testid="event-invoice-description-input" /></div>
          <div><Label className="text-xs">Amount (before GST)</Label><Input type="number" value={inv.amount} onChange={(e) => setInv({ ...inv, amount: e.target.value })} data-testid="event-invoice-amount-input" /></div>
          <div><Label className="text-xs">GST rate %</Label><Input type="number" value={inv.gst_rate} onChange={(e) => setInv({ ...inv, gst_rate: e.target.value })} data-testid="event-invoice-gst-rate-input" /></div>
          <div><Label className="text-xs">GST</Label><Pick value={inv.gst_type} onChange={(v) => setInv({ ...inv, gst_type: v })} data-testid="event-invoice-gst-type-select">{GST.map((g) => <option key={g} value={g}>{GST_L[g]}</option>)}</Pick></div>
          <div><Label className="text-xs">Date</Label><DateInput value={inv.date} onChange={(v) => setInv({ ...inv, date: v })} testid="event-invoice-date-input" /></div>
          <div className="md:col-span-2 flex justify-end"><Button onClick={invoice} disabled={busy || !inv.amount || ev.status === "Cancelled"} data-testid="event-invoice-save-button">Create invoice</Button></div></Card>
        <Card className="grid gap-2 md:grid-cols-2 items-end" data-testid="event-receipt-form"><div className="md:col-span-2 font-semibold">Advance / payment from client</div>
          <div><Label className="text-xs">Amount</Label><Input type="number" value={rc.amount} onChange={(e) => setRc({ ...rc, amount: e.target.value })} data-testid="event-receipt-amount-input" /></div>
          <div><Label className="text-xs">Received in</Label><Pick value={mid} onChange={(v) => setRc({ ...rc, money_ledger_id: v })} data-testid="event-receipt-money-select">{money.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}</Pick></div>
          <div><Label className="text-xs">Date</Label><DateInput value={rc.date} onChange={(v) => setRc({ ...rc, date: v })} testid="event-receipt-date-input" /></div>
          <div><Label className="text-xs">Reference (UPI / cheque)</Label><Input value={rc.reference} onChange={(e) => setRc({ ...rc, reference: e.target.value })} data-testid="event-receipt-reference-input" /></div>
          <div className="md:col-span-2 flex justify-end"><Button onClick={receive} disabled={!rc.amount || !mid} data-testid="event-receipt-save-button">Save receipt</Button></div></Card>
      </div>}
      <Card className="overflow-x-auto" data-testid="event-documents-table"><table className="w-full text-sm"><thead><tr className="text-left"><Th>Date</Th><Th>Voucher</Th><Th>Type</Th><Th>Details</Th><Th r>Amount</Th></tr></thead>
        <tbody>{ev.documents.map((d) => <tr key={d.id} className="border-t"><Td>{dmy(d.date)}</Td><Td className="font-mono text-xs">{d.voucher_no}</Td><Td className="capitalize">{d.voucher_type}</Td><Td>{d.narration}</Td><Td r>{inr(d.amount)}</Td></tr>)}
          {!ev.documents.length && <tr><td colSpan={5} className="py-6 text-center text-slate-400">No entries for this event yet</td></tr>}</tbody></table></Card>
    </div>
  );
};
