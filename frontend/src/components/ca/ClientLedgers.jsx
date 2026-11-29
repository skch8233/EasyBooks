import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { Trash2 } from "lucide-react";
import { api, errMsg } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { useLedgers } from "@/components/ca/BankReview";

export const ClientLedgers = ({ bid, ro }) => {
  const [ledgers] = useLedgers(bid);
  const [maps, setMaps] = useState(null);
  const load = useCallback(() => api.get(`/ca/clients/${bid}/bank/mappings`).then((r) => setMaps(r.data)), [bid]);
  useEffect(() => { load(); }, [load]);
  const del = async (m) => { try { await api.delete(`/ca/clients/${bid}/bank/mappings`, { params: { pattern: m.pattern } }); load(); } catch (e) { toast.error(errMsg(e)); } };
  const auto = ledgers.filter((l) => l.auto);
  if (!maps) return <div className="text-slate-500 text-sm" data-testid="ledgers-loading">Loading ledgers...</div>;
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <section className="rounded-xl border bg-white" data-testid="auto-ledgers">
        <h3 className="border-b px-4 py-3 font-semibold">Ledgers created from bank statements ({auto.length})</h3>
        <ul className="divide-y text-sm">{auto.map((l) => <li key={l.id} className="px-4 py-2 flex" data-testid={`auto-ledger-${l.id}`}><span className="font-medium">{l.name}</span><span className="ml-auto text-slate-500">{l.group_name}</span></li>)}
          {!auto.length && <li className="px-4 py-4 text-slate-500">None yet. New parties are created only when you approve an entry.</li>}</ul>
        <p className="px-4 py-2 text-xs text-slate-500 border-t">All {ledgers.length} client ledgers can be renamed or regrouped from the client's Ledgers page.</p>
      </section>
      <section className="rounded-xl border bg-white" data-testid="bank-rules">
        <h3 className="border-b px-4 py-3 font-semibold">Remembered choices ({maps.length})</h3>
        <ul className="divide-y text-sm">{maps.map((m) => <li key={m.pattern} className="px-4 py-2 flex items-center gap-2" data-testid={`bank-rule-${m.pattern}`}>
          <span className="font-mono text-xs">{m.pattern}</span><span className="text-slate-400">→</span><span className="font-medium">{m.ledger_name}</span><span className="text-xs text-slate-400">used {m.count}x</span>
          {!ro && <Button size="icon" variant="ghost" className="ml-auto h-7 w-7 text-red-600" onClick={() => del(m)} data-testid={`bank-rule-delete-${m.pattern}`}><Trash2 className="h-4 w-4" /></Button>}</li>)}
          {!maps.length && <li className="px-4 py-4 text-slate-500">After you approve entries, the ledger you chose is remembered for similar descriptions.</li>}</ul>
      </section>
    </div>
  );
};
