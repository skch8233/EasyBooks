import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { api, errMsg } from "@/lib/api";
import { dmy } from "@/lib/format";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { STATE } from "@/components/ca/MembershipCard";

export const MembershipDialog = ({ mid, onClose, onChange }) => {
  const [m, setM] = useState(null);
  const [note, setNote] = useState("");
  const [icai, setIcai] = useState("");
  const [days, setDays] = useState("14");
  const load = useCallback(() => api.get(`/super/memberships/${mid}`).then((r) => setM(r.data)), [mid]);
  useEffect(() => { load(); }, [load]);
  const act = async (path, body, msg) => {
    try { const { data } = await api.post(`/super/memberships/${mid}/${path}`, body); toast.success(data.key ? `${msg}: ${data.key}` : msg); setNote(""); load(); onChange(); } catch (e) { toast.error(errMsg(e)); }
  };
  if (!m) return null;
  const fy = m.five_year || {};
  const [l, c] = STATE[m.state];
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-w-3xl max-h-[90vh] overflow-y-auto" data-testid="super-membership-dialog">
        <DialogHeader><DialogTitle className="font-heading text-xl">{m.number} · {m.firm_name}</DialogTitle></DialogHeader>
        <div className="flex flex-wrap gap-2 text-sm"><span className={`rounded-full px-2.5 py-0.5 font-semibold ${c}`} data-testid="super-membership-state">{l}</span>
          <span>Registered email: <b>{m.registered_email}</b></span><span>ICAI: <b>{m.icai_no || "-"}</b></span>
          {m.trial_start && <span>Trial: {dmy(m.trial_start)} → {dmy(m.trial_ends)}</span>}{m.subscription_ends && <span>Plan until {dmy(m.subscription_ends)}</span>}</div>
        <section className="rounded-lg border p-4 space-y-3" data-testid="super-five-year">
          <div className="font-semibold">5-year free plan · <span className="capitalize">{fy.status || "none"}</span>{fy.icai_no && ` · ICAI ${fy.icai_no}`}{fy.ends && fy.status === "granted" && ` · until ${dmy(fy.ends)}`}</div>
          {fy.note && <div className="text-sm text-slate-600">Note: {fy.note}</div>}
          {fy.status === "revoked" && <div className="text-sm text-red-700" data-testid="super-five-year-revoked">Revoked. ICAI {fy.icai_no} has used its one-time benefit and can't be granted again.{m.offline_key ? " The offline key was expired today." : ""}</div>}
          <div className="flex flex-wrap items-end gap-2">
            {!["granted", "revoked"].includes(fy.status) && <div className="space-y-1"><Label>Verified ICAI no.</Label><Input className="w-36" maxLength={6} placeholder={fy.icai_no || m.icai_no || "6 digits"} value={icai} onChange={(e) => setIcai(e.target.value.replace(/\D/g, ""))} data-testid="super-five-year-icai" /></div>}
            <div className="space-y-1 flex-1 min-w-[200px]"><Label>Note / reason</Label><Input value={note} onChange={(e) => setNote(e.target.value)} data-testid="super-five-year-note" /></div>
            {!["granted", "revoked"].includes(fy.status) && <Button onClick={() => act("five-year/grant", { note, ...(icai ? { icai_no: icai } : {}) }, "5-year free plan granted")} disabled={!icai && !fy.icai_no && !m.icai_no} data-testid="super-five-year-grant">Verify & grant</Button>}
            {fy.status === "applied" && <Button variant="outline" className="text-red-600" disabled={note.trim().length < 3} onClick={() => act("five-year/reject", { note }, "Application rejected")} data-testid="super-five-year-reject">Reject</Button>}
            {fy.status === "granted" && <Button variant="outline" className="text-red-600" disabled={note.trim().length < 3} onClick={() => window.confirm("Revoke the 5-year free plan?") && act("five-year/revoke", { note }, "5-year free plan revoked")} data-testid="super-five-year-revoke">Revoke</Button>}
          </div>
          {fy.status === "granted" && (m.offline_key ? <div className="text-sm" data-testid="super-offline-key">Offline key: <span className="font-mono font-semibold">{m.offline_key}</span> ({m.offline_key_tier}-PC, valid till {dmy(fy.ends)})</div>
            : <div className="flex gap-2"><Button variant="outline" size="sm" onClick={() => act("offline-key", { tier: "single" }, "Offline key issued")} data-testid="super-offline-key-single">Issue 5-year offline key (1 PC)</Button>
              <Button variant="outline" size="sm" onClick={() => act("offline-key", { tier: "multi" }, "Offline key issued")} data-testid="super-offline-key-multi">Multi-PC key</Button></div>)}
        </section>
        {!m.offline_only && !m.subscription_ends && <div className="flex items-end gap-2"><div className="space-y-1"><Label>Extend the trial (days)</Label><Input className="w-28" type="number" min="1" max="60" value={days} onChange={(e) => setDays(e.target.value)} data-testid="super-trial-days" /></div>
          <Button variant="outline" onClick={() => act("extend-trial", { days: Number(days) }, "Trial extended for all businesses")} data-testid="super-trial-extend">Extend trial</Button></div>}
        {!!m.businesses.length && <section><div className="font-semibold mb-2">Businesses on this membership ({m.businesses.length})</div>
          <div className="max-h-48 overflow-y-auto divide-y rounded-lg border text-sm">{m.businesses.map((b) => <div key={b.id} className="flex gap-2 px-3 py-1.5"><span className="mr-auto">{b.name}{b.home && " (CA firm)"}</span><span className="capitalize text-slate-500">{b.status}</span><span className="text-slate-500">{b.ends_at ? dmy(b.ends_at) : ""}</span></div>)}</div></section>}
        <section><div className="font-semibold mb-2">Trial history & audit</div>
          <div className="max-h-48 overflow-y-auto divide-y rounded-lg border text-xs" data-testid="super-membership-history">
            {[...m.history.map((h) => ({ at: h.at, t: `${h.event.replace(/_/g, " ")} · ${h.registered_email}${h.trial_ends ? ` · trial ends ${dmy(h.trial_ends)}` : ""} ${h.note || ""}` })),
              ...m.audit.map((a) => ({ at: a.timestamp, t: `${a.action.replace(/_/g, " ")} by ${a.user_email || a.user_name || ""} ${a.note || ""}` }))].sort((a, b) => (b.at || "").localeCompare(a.at || "")).map((h, i) =>
              <div key={i} className="px-3 py-1.5"><span className="text-slate-500">{dmy(h.at)}</span> · {h.t}</div>)}</div></section>
        <DialogFooter><Button variant="outline" onClick={onClose}>Close</Button></DialogFooter>
      </DialogContent>
    </Dialog>
  );
};

export const NewOfflineMembership = ({ onClose, onDone }) => {
  const [f, setF] = useState({ firm_name: "", email: "", phone: "", icai_no: "" });
  const save = async () => { try { const { data } = await api.post("/super/memberships", f); toast.success(`${data.number} created`); onDone(); } catch (e) { toast.error(errMsg(e)); } };
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-w-md" data-testid="super-membership-new-dialog">
        <DialogHeader><DialogTitle className="font-heading text-xl">New offline CA membership</DialogTitle></DialogHeader>
        <p className="text-sm text-slate-500">For CAs using only the offline software. Verify the ICAI number, then grant the 5-year free plan and issue an offline key from the record.</p>
        {[["firm_name", "CA firm name"], ["email", "Registered email"], ["phone", "Mobile"], ["icai_no", "ICAI membership no. (6 digits)"]].map(([k, l]) =>
          <div key={k} className="space-y-1"><Label>{l}</Label><Input value={f[k]} onChange={(e) => setF({ ...f, [k]: k === "icai_no" ? e.target.value.replace(/\D/g, "").slice(0, 6) : e.target.value })} data-testid={`super-membership-new-${k}`} /></div>)}
        <DialogFooter><Button variant="outline" onClick={onClose}>Cancel</Button><Button onClick={save} disabled={!f.firm_name.trim() || !f.email.trim() || f.icai_no.length !== 6} data-testid="super-membership-new-save">Create</Button></DialogFooter>
      </DialogContent>
    </Dialog>
  );
};
