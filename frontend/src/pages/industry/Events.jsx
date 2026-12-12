import { useCallback, useEffect, useState } from "react";
import { ArrowLeft, Pencil, Plus } from "lucide-react";
import { api } from "@/lib/api";
import { useApp } from "@/context/AppContext";
import { inr, dmy } from "@/lib/format";
import { Button } from "@/components/ui/button";
import { Card, PageHead, Td, Th, useList } from "@/components/industry/common";
import { Tabs } from "@/components/construction/common";
import { EventForm } from "@/components/events/EventForm";
import { BudgetTab, BookingsTab, BillingTab } from "@/components/events/EventTabs";

const Stat = ({ l, v, tone = "", id }) => <Card className={`p-4 ${tone}`} data-testid={`event-stat-${id}`}><div className="text-xs uppercase text-slate-500">{l}</div><div className="num text-xl font-semibold mt-1">{v}</div></Card>;

const EventDetail = ({ id, clients, vendors, cats, canWrite, back, onClientAdded }) => {
  const [ev, setEv] = useState(null);
  const [tab, setTab] = useState("budget");
  const [edit, setEdit] = useState(false);
  const load = useCallback(() => api.get(`/events/${id}`).then((r) => setEv(r.data)), [id]);
  useEffect(() => { load(); }, [load]);
  if (!ev) return <div className="text-slate-400">Loading...</div>;
  const p = ev.pnl;
  return (
    <div className="space-y-5" data-testid="event-detail">
      <div className="flex flex-wrap items-center gap-3"><Button variant="ghost" onClick={back} data-testid="event-back-button"><ArrowLeft className="h-4 w-4 mr-1" />All events</Button>
        <div className="mr-auto"><div className="font-heading text-2xl font-bold" data-testid="event-detail-title">{ev.code} · {ev.name}</div><div className="text-sm text-slate-500">{ev.client_name} · {dmy(ev.event_date)}{ev.venue && ` · ${ev.venue}`}{ev.guests ? ` · ${ev.guests} guests` : ""} · {ev.status}</div></div>
        {canWrite && <Button variant="outline" onClick={() => setEdit(!edit)} data-testid="event-edit-button"><Pencil className="h-4 w-4 mr-1" />Edit event</Button>}</div>
      {edit && <EventForm event={ev} clients={clients} cats={cats} onClientAdded={onClientAdded} onSaved={() => { setEdit(false); load(); }} onCancel={() => setEdit(false)} />}
      <div className="grid gap-3 grid-cols-2 lg:grid-cols-6">
        <Stat id="budget" l="Budget" v={inr(p.budget_total)} /><Stat id="income" l="Income (invoiced)" v={inr(p.income)} /><Stat id="cost" l="Cost (billed + booked)" v={inr(p.cost)} />
        <Stat id="profit" l={`Profit · ${p.margin}%`} v={inr(p.profit)} tone={p.profit < 0 ? "border-red-300" : "border-emerald-300"} /><Stat id="received" l="Received from client" v={inr(p.received)} /><Stat id="due" l="Client balance due" v={inr(p.client_due)} />
      </div>
      <Tabs tabs={[["budget", "Budget vs actual"], ["bookings", "Vendor bookings"], ["billing", "Client billing & advances"]]} tab={tab} setTab={setTab} />
      {tab === "budget" && <BudgetTab pnl={p} />}
      {tab === "bookings" && <BookingsTab ev={ev} vendors={vendors} cats={cats} canWrite={canWrite} reload={load} />}
      {tab === "billing" && <BillingTab ev={ev} canWrite={canWrite} reload={load} />}
    </div>
  );
};

export default function Events() {
  const { canWrite } = useApp();
  const [rows, load] = useList("/events");
  const [ledgers, loadLedgers] = useList("/ledgers");
  const [cats] = useList("/events/categories");
  const [open, setOpen] = useState(null);
  const [adding, setAdding] = useState(false);
  const clients = (ledgers || []).filter((l) => l.group === "sundry_debtors");
  const vendors = (ledgers || []).filter((l) => l.group === "sundry_creditors");
  if (open) return <div data-testid="events-page"><EventDetail id={open} clients={clients} vendors={vendors} cats={cats || []} canWrite={canWrite} back={() => { setOpen(null); load(); }} onClientAdded={loadLedgers} /></div>;
  return (
    <div className="space-y-6" data-testid="events-page">
      <PageHead title="Events" sub="Every event with its budget, vendor bookings, client billing and profit.">
        {canWrite && <Button onClick={() => setAdding(!adding)} data-testid="event-new-button"><Plus className="h-4 w-4 mr-1" />New event</Button>}
      </PageHead>
      {adding && <EventForm clients={clients} cats={cats || []} onClientAdded={loadLedgers} onSaved={(d) => { setAdding(false); load(); setOpen(d.id); }} onCancel={() => setAdding(false)} />}
      <Card className="overflow-x-auto" data-testid="events-table"><table className="w-full text-sm"><thead><tr className="text-left"><Th>Event</Th><Th>Date</Th><Th>Status</Th><Th r>Budget</Th><Th r>Income</Th><Th r>Cost</Th><Th r>Profit</Th></tr></thead>
        <tbody>{(rows || []).map((e) => <tr key={e.id} className="border-t cursor-pointer hover:bg-slate-50" onClick={() => setOpen(e.id)} data-testid={`event-row-${e.code}`}>
          <Td><div className="font-medium">{e.name}</div><div className="text-xs text-slate-500">{e.code} · {e.client_name}</div></Td><Td>{dmy(e.event_date)}</Td><Td>{e.status}</Td>
          <Td r>{inr(e.pnl.budget_total)}</Td><Td r>{inr(e.pnl.income)}</Td><Td r>{inr(e.pnl.cost)}</Td><Td r className={e.pnl.profit < 0 ? "text-red-600" : "text-emerald-700"}>{inr(e.pnl.profit)}</Td></tr>)}
          {rows && !rows.length && <tr><td colSpan={7} className="py-8 text-center text-slate-400">No events yet. Create your first event.</td></tr>}</tbody></table></Card>
    </div>
  );
}
