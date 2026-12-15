import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { api, errMsg } from "@/lib/api";
import { dmy } from "@/lib/format";
import { Button } from "@/components/ui/button";
import { Switch } from "@/components/ui/switch";

export const HelpAdmin = () => {
  const [d, setD] = useState(null);
  const [open, setOpen] = useState(null);
  const [rep, setRep] = useState("");
  const [busy, setBusy] = useState(false);
  const send = async (t, close) => {
    setBusy(true);
    try { const { data } = await api.post(`/help/admin/tickets/${t.id}/reply`, { text: rep, close }); data.emailed ? toast.success("Reply emailed and saved") : toast.warning(`Reply saved. ${data.reason}`); setRep(""); load(); }
    catch (e) { toast.error(errMsg(e)); } finally { setBusy(false); }
  };
  const load = useCallback(() => api.get("/help/admin").then((r) => setD(r.data)).catch((e) => toast.error(errMsg(e))), []);
  useEffect(() => { load(); }, [load]);
  if (!d) return <div className="text-slate-400">Loading...</div>;
  const toggle = async (v) => { try { await api.put("/help/admin/settings", { ai_enabled: v }); toast.success(v ? "AI fallback on" : "AI fallback off"); load(); } catch (e) { toast.error(errMsg(e)); } };
  const close = async (t, status) => { try { await api.post(`/help/admin/tickets/${t.id}`, { status }); load(); } catch (e) { toast.error(errMsg(e)); } };
  const u = d.usage_30d;
  return (
    <div className="space-y-5" data-testid="help-admin">
      <div className="flex flex-wrap items-center gap-6 rounded-xl border bg-white p-5">
        <label className="flex items-center gap-3 font-medium"><Switch checked={d.ai_enabled} onCheckedChange={toggle} data-testid="help-ai-switch" />AI fallback (Claude Haiku 5.5)</label>
        <div className="text-sm text-slate-600" data-testid="help-usage">Last 30 days: <b>{u.help || 0}</b> answered free · <b>{u.ai || 0}</b> AI answers · {u.none || 0} unanswered · {u.ai_error || 0} AI errors</div>
      </div>
      <div className="rounded-xl border bg-white" data-testid="help-tickets">
        <div className="border-b px-5 py-3 font-semibold">Support tickets ({d.tickets.filter((t) => t.status === "open").length} open)</div>
        {d.tickets.map((t) => <div key={t.id} className="border-b px-5 py-3 text-sm" data-testid={`help-ticket-${t.number}`}>
          <div className="flex flex-wrap items-center gap-2"><b>{t.number}</b><span className={`rounded px-2 text-xs ${t.status === "open" ? "bg-amber-50 text-amber-700" : "bg-slate-100 text-slate-500"}`}>{t.status}</span>
            <span className="text-slate-500">{t.status === "closed" && t.closed_by && <span data-testid={`help-closed-by-${t.number}`}>closed by {t.closed_by} · </span>}{dmy(t.created_at)} · {t.name} {t.email} {t.phone} {t.business_name && `· ${t.business_name}`} · {t.where}</span>
            <span className="ml-auto flex gap-1"><Button size="sm" variant="ghost" onClick={() => { setOpen(open === t.id ? null : t.id); setRep(""); }} data-testid={`help-ticket-view-${t.number}`}>Chat</Button>
              <Button size="sm" variant="outline" onClick={() => close(t, t.status === "open" ? "closed" : "open")} data-testid={`help-ticket-status-${t.number}`}>{t.status === "open" ? "Close" : "Reopen"}</Button></span></div>
          <div className="mt-1">{t.message}</div>
          {open === t.id && <div className="mt-2 space-y-1 rounded bg-slate-50 p-2 text-xs">{t.transcript.map((m, i) => <div key={i}><b>{m.role === "user" ? "User" : "Help"}:</b> {m.text}</div>)}{!t.transcript.length && !(t.replies || []).length && "No chat"}
            {(t.replies || []).map((r, i) => <div key={`r${i}`} className="rounded bg-emerald-50 p-1" data-testid={`help-reply-${t.number}-${i}`}><b>Support ({r.by}):</b> {r.text} <span className="text-slate-500">{r.emailed ? "· emailed" : "· not emailed"}</span></div>)}
            <textarea className="mt-2 h-20 w-full rounded border p-2 text-sm" placeholder={t.email ? `Reply to ${t.email}` : "Reply (no email on this ticket - saved only)"} value={rep} onChange={(e) => setRep(e.target.value)} data-testid="help-reply-input" />
            <div className="flex justify-end gap-2"><Button size="sm" variant="outline" disabled={busy || rep.trim().length < 2} onClick={() => send(t, false)} data-testid="help-reply-send">Send reply</Button>
              <Button size="sm" disabled={busy || rep.trim().length < 2} onClick={() => send(t, true)} data-testid="help-reply-send-close">Reply & close</Button></div></div>}
        </div>)}
        {!d.tickets.length && <div className="p-6 text-center text-slate-400">No tickets yet</div>}
      </div>
    </div>
  );
};
