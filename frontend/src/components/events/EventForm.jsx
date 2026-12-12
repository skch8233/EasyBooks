import { useState } from "react";
import { toast } from "sonner";
import { Plus, Trash2, UserPlus } from "lucide-react";
import { LedgerDialog } from "@/components/LedgerDialog";
import { useList } from "@/components/industry/common";
import { api, errMsg } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { DateInput } from "@/components/DateInput";
import { Card, Pick, todayIso } from "@/components/industry/common";

const BLANK = { name: "", client_ledger_id: "", event_date: todayIso(), end_date: "", venue: "", guests: "", quoted_amount: "", status: "Confirmed", notes: "", budget: [] };
const STATUSES = ["Enquiry", "Confirmed", "Completed", "Cancelled"];

const BudgetRows = ({ f, setF, cats }) => {
  const upd = (i, k, v) => setF({ ...f, budget: f.budget.map((b, j) => (j === i ? { ...b, [k]: v } : b)) });
  const unused = cats.filter((c) => !f.budget.some((b) => b.category === c));
  return (
    <div className="md:col-span-4 space-y-2" data-testid="event-budget-rows">
      <div className="flex items-center justify-between"><Label className="text-xs">Budget by category</Label>
        <Button type="button" size="sm" variant="outline" disabled={!unused.length} onClick={() => setF({ ...f, budget: [...f.budget, { category: unused[0], amount: "" }] })} data-testid="event-budget-add-button"><Plus className="h-3.5 w-3.5 mr-1" />Add line</Button></div>
      {f.budget.map((b, i) => (
        <div key={i} className="grid grid-cols-[1fr_160px_40px] gap-2">
          <Pick value={b.category} onChange={(v) => upd(i, "category", v)} data-testid={`event-budget-category-${i}`}>{[b.category, ...unused].map((c) => <option key={c} value={c}>{c}</option>)}</Pick>
          <Input type="number" min="0" placeholder="Amount" value={b.amount} onChange={(e) => upd(i, "amount", e.target.value)} data-testid={`event-budget-amount-${i}`} />
          <Button type="button" size="icon" variant="ghost" onClick={() => setF({ ...f, budget: f.budget.filter((_, j) => j !== i) })} data-testid={`event-budget-remove-${i}`}><Trash2 className="h-4 w-4" /></Button>
        </div>))}
    </div>
  );
};

export const EventForm = ({ event, clients, cats, onSaved, onCancel, onClientAdded }) => {
  const [f, setF] = useState(event ? { ...BLANK, ...event } : BLANK);
  const [addClient, setAddClient] = useState(false);
  const [groups] = useList("/groups");
  const [busy, setBusy] = useState(false);
  const set = (k) => (e) => setF({ ...f, [k]: e?.target ? e.target.value : e });
  const save = async () => {
    setBusy(true);
    const body = { name: f.name, client_ledger_id: f.client_ledger_id, event_date: f.event_date, end_date: f.end_date || "", venue: f.venue, guests: Number(f.guests) || 0,
      quoted_amount: Number(f.quoted_amount) || 0, status: f.status, notes: f.notes, budget: f.budget.map((b) => ({ category: b.category, amount: Number(b.amount) || 0 })) };
    try { const { data } = event ? await api.put(`/events/${event.id}`, body) : await api.post("/events", body); toast.success(event ? "Event updated" : `Event ${data.code} created`); onSaved(data); }
    catch (e) { toast.error(errMsg(e)); } finally { setBusy(false); }
  };
  return (
    <Card className="grid gap-3 md:grid-cols-4 items-end" data-testid="event-form">
      <div className="space-y-1 md:col-span-2"><Label className="text-xs">Event name</Label><Input value={f.name} onChange={set("name")} placeholder="Mehta wedding reception" data-testid="event-name-input" /></div>
      <div className="space-y-1 md:col-span-2"><div className="flex items-center justify-between"><Label className="text-xs">Client</Label>
        <button type="button" onClick={() => setAddClient(true)} className="flex items-center gap-1 text-xs font-medium text-primary hover:underline" data-testid="event-add-client-button"><UserPlus className="h-3.5 w-3.5" />Add client</button></div>
        <Pick value={f.client_ledger_id} onChange={set("client_ledger_id")} data-testid="event-client-select"><option value="">Select client</option>{clients.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</Pick>
        <LedgerDialog open={addClient} ledger={null} groups={groups || []} onClose={() => setAddClient(false)} onSaved={(d) => { setAddClient(false); onClientAdded?.(); if (d?.id) setF((x) => ({ ...x, client_ledger_id: d.id })); }} /></div>
      <div className="space-y-1"><Label className="text-xs">Event date</Label><DateInput value={f.event_date} onChange={set("event_date")} testid="event-date-input" /></div>
      <div className="space-y-1"><Label className="text-xs">End date (optional)</Label><DateInput value={f.end_date} onChange={set("end_date")} testid="event-end-date-input" /></div>
      <div className="space-y-1"><Label className="text-xs">Guests</Label><Input type="number" min="0" value={f.guests} onChange={set("guests")} data-testid="event-guests-input" /></div>
      <div className="space-y-1"><Label className="text-xs">Status</Label><Pick value={f.status} onChange={set("status")} data-testid="event-status-select">{STATUSES.map((s) => <option key={s} value={s}>{s}</option>)}</Pick></div>
      <div className="space-y-1 md:col-span-2"><Label className="text-xs">Venue</Label><Input value={f.venue} onChange={set("venue")} data-testid="event-venue-input" /></div>
      <div className="space-y-1 md:col-span-2"><Label className="text-xs">Quoted to client (before GST)</Label><Input type="number" min="0" value={f.quoted_amount} onChange={set("quoted_amount")} data-testid="event-quoted-input" /></div>
      <BudgetRows f={f} setF={setF} cats={cats} />
      <div className="md:col-span-4 flex gap-2 justify-end">{onCancel && <Button variant="outline" onClick={onCancel} data-testid="event-form-cancel-button">Cancel</Button>}
        <Button onClick={save} disabled={busy || !f.name || !f.client_ledger_id} data-testid="event-form-save-button">{event ? "Save changes" : "Create event"}</Button></div>
    </Card>
  );
};
