import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { toast } from "sonner";
import { CalendarClock } from "lucide-react";
import { api, errMsg } from "@/lib/api";
import { dmy } from "@/lib/format";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { DateInput } from "@/components/DateInput";

export const ExpiryBadge = ({ s, testid }) => {
  if (s.needs_expiry) return <span className="rounded bg-slate-200 px-1.5 py-0.5 text-[10px] font-semibold text-slate-700" data-testid={testid}>NO EXPIRY DATE</span>;
  if (!s.expiry_date) return null;
  const cls = s.expired ? "bg-red-100 text-red-800" : s.expiring ? "bg-amber-100 text-amber-800" : "text-slate-500";
  const tag = s.expired ? "EXPIRED" : s.expiring ? `${s.days_to_expiry} day${s.days_to_expiry === 1 ? "" : "s"} left` : "";
  return <span className={`rounded px-1.5 py-0.5 text-[11px] font-mono ${cls}`} data-testid={testid}>{dmy(s.expiry_date)}{tag && <b className="ml-1 font-sans">{tag}</b>}</span>;
};

export const ExpiryPrompt = ({ item, onClose, onSaved }) => {
  const [d, setD] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => setD(""), [item]);
  if (!item) return null;
  const save = async () => {
    setBusy(true);
    try {
      const { data } = await api.put(`/stock-items/${item.id}/expiry`, { expiry_date: d });
      if (data.expired) toast.error(`Date saved, but ${item.name} expired on ${dmy(d)} - it cannot be sold`);
      else toast.success(`Expiry date saved for ${item.name}`);
      onSaved({ ...item, ...data });
    }
    catch (e) { toast.error(errMsg(e)); } finally { setBusy(false); }
  };
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent data-testid="expiry-prompt-dialog">
        <DialogHeader><DialogTitle>Expiry date needed</DialogTitle></DialogHeader>
        <p className="text-sm text-slate-600"><b>{item.name}</b> has no expiry date yet. Every Retail item needs one - enter the date printed on the pack.</p>
        <DateInput value={d} onChange={setD} testid="expiry-prompt-input" />
        <DialogFooter><Button variant="outline" onClick={onClose} data-testid="expiry-prompt-cancel">Cancel</Button><Button onClick={save} disabled={!d || busy} data-testid="expiry-prompt-save">Save date</Button></DialogFooter>
      </DialogContent>
    </Dialog>
  );
};

const List = ({ title, rows, tone, testid, empty }) => (
  <div data-testid={testid}><div className={`text-xs font-semibold uppercase ${tone}`}>{title} ({rows.length})</div>
    {rows.length ? <ul className="mt-1 space-y-0.5 text-sm">{rows.slice(0, 6).map((r) => <li key={r.id} className="flex justify-between gap-3"><span className="truncate">{r.name}</span>
      <span className="num text-xs text-slate-600 whitespace-nowrap">{r.expiry_date ? dmy(r.expiry_date) : ""} · {r.on_hand} {r.unit}</span></li>)}
      {rows.length > 6 && <li className="text-xs text-slate-500">+{rows.length - 6} more</li>}</ul> : <div className="text-sm text-slate-500 mt-1">{empty}</div>}
  </div>
);

export const ExpiryAlerts = () => {
  const [d, setD] = useState(null);
  useEffect(() => { api.get("/stock-items/expiry-alerts").then((r) => setD(r.data)).catch(() => {}); }, []);
  if (!d?.enabled) return null;
  const any = d.expired.length || d.expiring.length || d.needs_expiry.length;
  return (
    <div className={`rounded-xl border p-5 ${d.expired.length ? "border-red-200 bg-red-50/60" : any ? "border-amber-200 bg-amber-50/60" : "bg-white"}`} data-testid="expiry-alerts">
      <div className="flex items-center gap-2 mb-3"><CalendarClock className="h-5 w-5 text-amber-600" /><div className="font-semibold">Stock expiry</div>
        <Link to="/stock" className="ml-auto text-sm text-primary font-semibold" data-testid="expiry-alerts-open-stock">Open stock</Link></div>
      <div className="grid gap-4 sm:grid-cols-3">
        <List title="Expired - cannot be sold" rows={d.expired} tone="text-red-700" testid="expiry-expired" empty="None" />
        <List title={`Expiring in ${d.days} days`} rows={d.expiring} tone="text-amber-700" testid="expiry-expiring" empty="None" />
        <List title="Needs expiry date" rows={d.needs_expiry} tone="text-slate-600" testid="expiry-missing" empty="All items have a date" />
      </div>
    </div>
  );
};
