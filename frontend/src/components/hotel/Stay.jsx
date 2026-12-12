import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { api, errMsg } from "@/lib/api";
import { inr, dmy } from "@/lib/format";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { DateInput } from "@/components/DateInput";
import { Card, Pick, Td, Th, todayIso, useMoneyLedgers } from "@/components/industry/common";

const post = async (url, body, msg, after) => { try { const { data } = await api.post(url, body); toast.success(typeof msg === "function" ? msg(data) : msg); after(data); return true; } catch (e) { toast.error(errMsg(e)); return false; } };
const F = ({ l, children }) => <div className="space-y-1"><Label className="text-xs">{l}</Label>{children}</div>;

export const CheckInForm = ({ room, onDone }) => {
  const [f, setF] = useState({ guest_name: "", phone: "", guest_gstin: "", id_proof: "", adults: 1, check_in: todayIso(), tariff: room.tariff });
  const set = (k) => (e) => setF({ ...f, [k]: e?.target ? e.target.value : e });
  const go = () => post("/hotel/stays", { ...f, room_id: room.id, adults: Number(f.adults), tariff: Number(f.tariff) }, `Checked in to room ${room.number}`, onDone);
  return (
    <Card className="grid gap-3 md:grid-cols-4 items-end" data-testid="checkin-form"><div className="md:col-span-4 font-semibold">Check in · Room {room.number} ({room.room_type})</div>
      <F l="Guest name"><Input value={f.guest_name} onChange={set("guest_name")} data-testid="checkin-guest-input" /></F>
      <F l="Mobile"><Input value={f.phone} onChange={set("phone")} data-testid="checkin-phone-input" /></F>
      <F l="ID proof (Aadhaar / passport no.)"><Input value={f.id_proof} onChange={set("id_proof")} data-testid="checkin-id-input" /></F>
      <F l="Guest GSTIN (optional)"><Input value={f.guest_gstin} onChange={set("guest_gstin")} data-testid="checkin-gstin-input" /></F>
      <F l="Adults"><Input type="number" min="1" value={f.adults} onChange={set("adults")} data-testid="checkin-adults-input" /></F>
      <F l="Check-in date"><DateInput value={f.check_in} onChange={set("check_in")} testid="checkin-date-input" /></F>
      <F l={`Tariff per night (GST ${Number(f.tariff) > 7500 ? 18 : 5}%)`}><Input type="number" value={f.tariff} onChange={set("tariff")} data-testid="checkin-tariff-input" /></F>
      <Button onClick={go} disabled={!f.guest_name} data-testid="checkin-save-button">Check in</Button>
    </Card>
  );
};

const Extras = ({ s, reload }) => {
  const money = useMoneyLedgers();
  const [c, setC] = useState({ date: todayIso(), description: "", amount: "", gst_rate: 18 });
  const [a, setA] = useState({ amount: "", money_ledger_id: "" });
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <Card className="grid gap-2 grid-cols-2 items-end" data-testid="stay-charge-form"><div className="col-span-2 font-semibold">Add a charge (laundry, minibar...)</div>
        <div className="col-span-2"><Input placeholder="Laundry" value={c.description} onChange={(e) => setC({ ...c, description: e.target.value })} data-testid="stay-charge-description-input" /></div>
        <Input type="number" placeholder="Amount before GST" value={c.amount} onChange={(e) => setC({ ...c, amount: e.target.value })} data-testid="stay-charge-amount-input" />
        <Input type="number" value={c.gst_rate} onChange={(e) => setC({ ...c, gst_rate: e.target.value })} data-testid="stay-charge-gst-input" />
        <Button className="col-span-2" disabled={!c.description || !c.amount} onClick={() => post(`/hotel/stays/${s.id}/charges`, { ...c, amount: Number(c.amount), gst_rate: Number(c.gst_rate) }, "Charge added", () => { setC({ ...c, description: "", amount: "" }); reload(); })} data-testid="stay-charge-save-button">Add charge</Button></Card>
      <Card className="grid gap-2 grid-cols-2 items-end" data-testid="stay-advance-form"><div className="col-span-2 font-semibold">Advance from guest</div>
        <Input type="number" placeholder="Amount" value={a.amount} onChange={(e) => setA({ ...a, amount: e.target.value })} data-testid="stay-advance-amount-input" />
        <Pick value={a.money_ledger_id || money[0]?.id || ""} onChange={(v) => setA({ ...a, money_ledger_id: v })} data-testid="stay-advance-money-select">{money.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}</Pick>
        <Button className="col-span-2" disabled={!a.amount} onClick={() => post(`/hotel/stays/${s.id}/advance`, { date: todayIso(), amount: Number(a.amount), money_ledger_id: a.money_ledger_id || money[0]?.id }, (d) => `Advance ${d.voucher_no} saved`, () => { setA({ ...a, amount: "" }); reload(); })} data-testid="stay-advance-save-button">Save advance</Button></Card>
    </div>
  );
};

export const StayFolio = ({ sid, canWrite, onClosed }) => {
  const money = useMoneyLedgers();
  const [out, setOut] = useState(todayIso());
  const [s, setS] = useState(null);
  const [pay, setPay] = useState({ paid: "", money_ledger_id: "" });
  const load = useCallback(() => api.get(`/hotel/stays/${sid}`, { params: { upto: out } }).then((r) => setS(r.data)), [sid, out]);
  useEffect(() => { load(); }, [load]);
  if (!s) return <Card>Loading...</Card>;
  const f = s.folio;
  const done = s.status === "checked_out";
  const checkout = () => post(`/hotel/stays/${sid}/checkout`, { check_out: out, paid: Number(pay.paid) || 0, money_ledger_id: pay.money_ledger_id || money[0]?.id || "" }, (d) => `Checked out · bill ${d.voucher_no}`, onClosed);
  return (
    <div className="space-y-4" data-testid="stay-folio">
      <Card><div className="flex flex-wrap justify-between gap-2"><div><div className="font-heading text-xl font-bold" data-testid="stay-title">Room {s.room_no} · {s.guest_name}</div><div className="text-sm text-slate-500">{s.number} · in {dmy(s.check_in)}{s.check_out && ` · out ${dmy(s.check_out)}`} · {s.adults} adult(s) · ₹{s.tariff}/night</div></div>
        <div className="text-right"><div className="text-xs text-slate-500">{done ? "Due after checkout" : "Balance"}</div><div className="num text-2xl font-semibold" data-testid="stay-balance">{inr(done ? f.due : f.balance)}</div></div></div>
        <table className="mt-3 w-full text-sm"><thead><tr className="text-left"><Th>Item</Th><Th r>Amount</Th><Th r>GST</Th></tr></thead>
          <tbody>{f.lines.map((l, i) => <tr key={i} className="border-t"><Td>{l.description}</Td><Td r>{inr(l.amount)}</Td><Td r>{l.gst_rate}%</Td></tr>)}
            <tr className="border-t font-semibold"><Td>Total incl. GST {inr(f.gst)}</Td><Td r>{inr(f.total)}</Td><Td /></tr>
            <tr><Td>Advance received</Td><Td r>-{inr(f.advance)}</Td><Td /></tr></tbody></table></Card>
      {!done && canWrite && <><Extras s={s} reload={load} />
        <Card className="grid gap-2 md:grid-cols-4 items-end" data-testid="checkout-form"><div className="md:col-span-4 font-semibold">Check out and make the room bill</div>
          <F l="Check-out date"><DateInput value={out} onChange={setOut} testid="checkout-date-input" /></F>
          <F l={`Paid now (balance ${inr(f.balance)}, blank = 0)`}><Input type="number" value={pay.paid} placeholder="0" onChange={(e) => setPay({ ...pay, paid: e.target.value })} data-testid="checkout-paid-input" /></F>
          <F l="Received in"><Pick value={pay.money_ledger_id || money[0]?.id || ""} onChange={(v) => setPay({ ...pay, money_ledger_id: v })} data-testid="checkout-money-select">{money.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}</Pick></F>
          <Button onClick={checkout} data-testid="checkout-button">Check out · {f.nights} night(s)</Button></Card></>}
    </div>
  );
};
