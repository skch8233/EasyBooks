import { useEffect, useState } from "react";
import { AlertTriangle } from "lucide-react";
import { amt } from "@/lib/format";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";

export const stripTds = (payload, ledgers) => {
  const tl = ledgers.find((l) => l.system_key === "tds_payable")?.id;
  const back = payload.entries.filter((e) => e.ledger_id === tl).reduce((a, e) => a + (Number(e.credit) || 0), 0);
  if (!tl || !back) return payload;
  const cb = new Set(ledgers.filter((l) => ["cash", "bank"].includes(l.group)).map((l) => l.id));
  let done = false;
  const entries = payload.entries.filter((e) => e.ledger_id !== tl).map((e) => {
    if (!done && cb.has(e.ledger_id) && e.credit > 0) { done = true; return { ...e, credit: Math.round((Number(e.credit) + back) * 100) / 100 }; }
    return e;
  });
  return { ...payload, entries };
};

export const withTds = ({ payload, chk }, d, ledgers) => {
  const meta = { action: d.action, section: chk.section, rate: chk.rate, tds: chk.tds, reason: d.reason || "" };
  if (d.action === "skip") return { ...payload, tds: meta };
  const cb = new Set(ledgers.filter((l) => ["cash", "bank"].includes(l.group)).map((l) => l.id));
  let left = chk.tds;
  const entries = payload.entries.map((e) => {
    if (left > 0 && cb.has(e.ledger_id) && e.credit > 0) { const cut = Math.min(left, e.credit); left -= cut; return { ...e, credit: Math.round((e.credit - cut) * 100) / 100 }; }
    return e;
  }).filter((e) => e.debit > 0 || e.credit > 0);
  return { ...payload, entries: [...entries, { ledger_id: chk.tds_ledger_id, debit: 0, credit: chk.tds }], tds: meta };
};

export const TdsDialog = ({ ask, onCancel, onPick }) => {
  const [skip, setSkip] = useState(false);
  const [reason, setReason] = useState("");
  useEffect(() => { setSkip(false); setReason(""); }, [ask]);
  if (!ask) return null;
  const c = ask.chk;
  return (
    <Dialog open onOpenChange={(o) => !o && onCancel()}>
      <DialogContent data-testid="tds-dialog">
        <DialogHeader><DialogTitle className="flex items-center gap-2"><AlertTriangle className="h-5 w-5 text-amber-600" />TDS applies to this payment</DialogTitle></DialogHeader>
        <p className="text-sm text-slate-700" data-testid="tds-message">{c.message}</p>
        <div className="grid grid-cols-2 gap-x-6 gap-y-1 rounded-lg border bg-slate-50 p-3 text-sm" data-testid="tds-summary">
          <span>Party</span><b>{c.ledger_name}</b>
          <span>Section</span><b>{c.section} · {c.section_name}</b>
          <span>PAN</span><b className={c.pan_missing ? "text-red-600" : ""}>{c.pan || "Not available"}</b>
          <span>Paid this year (before)</span><b className="num">₹{amt(c.fy_paid)}</b>
          <span>TDS rate</span><b>{c.rate}%{c.base !== c.amount ? ` on ₹${amt(c.base)}` : ""}</b>
          <span>TDS to deduct</span><b className="num" data-testid="tds-amount">₹{amt(c.tds)}</b>
          <span>Net paid to party</span><b className="num" data-testid="tds-net">₹{amt(c.net)}</b>
        </div>
        {skip && <Input placeholder="Reason for not deducting TDS (e.g. lower-deduction certificate, Form 15G/H)" value={reason} onChange={(e) => setReason(e.target.value)} data-testid="tds-skip-reason" />}
        <DialogFooter className="gap-2">
          <Button variant="ghost" onClick={onCancel} data-testid="tds-cancel">Cancel</Button>
          {skip ? <Button variant="outline" disabled={reason.trim().length < 5} onClick={() => onPick({ action: "skip", reason })} data-testid="tds-skip-confirm">Proceed without TDS</Button>
            : <Button variant="outline" onClick={() => setSkip(true)} data-testid="tds-skip">Proceed without TDS</Button>}
          <Button onClick={() => onPick({ action: "deduct" })} data-testid="tds-deduct">Deduct TDS ₹{amt(c.tds)}</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
};

export const TdsRemoveDialog = ({ drop, onCancel, onPick }) => {
  if (!drop) return null;
  const line = drop.payload.entries.filter((e) => !drop.gross.entries.some((g) => g.ledger_id === e.ledger_id)).reduce((a, e) => a + (Number(e.credit) || 0), 0);
  return (
    <Dialog open onOpenChange={(o) => !o && onCancel()}>
      <DialogContent data-testid="tds-remove-dialog">
        <DialogHeader><DialogTitle className="flex items-center gap-2"><AlertTriangle className="h-5 w-5 text-amber-600" />TDS no longer applies</DialogTitle></DialogHeader>
        <p className="text-sm text-slate-700" data-testid="tds-remove-message">After your change, TDS is not required on this payment ({drop.chk.message}). This payment still has a TDS Payable line of <b data-testid="tds-remove-amount">₹{amt(line)}</b>. Remove it and pay the full amount to the party?</p>
        <DialogFooter className="gap-2">
          <Button variant="ghost" onClick={onCancel} data-testid="tds-remove-cancel">Cancel</Button>
          <Button variant="outline" onClick={() => onPick(drop.payload)} data-testid="tds-remove-keep">Keep TDS line</Button>
          <Button onClick={() => onPick(drop.gross)} data-testid="tds-remove-confirm">Remove TDS line</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
};
