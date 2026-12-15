import { useEffect } from "react";
import { toast } from "sonner";
import { api, errMsg } from "@/lib/api";
import { useApp } from "@/context/AppContext";
import { Button } from "@/components/ui/button";
import { Card, PageHead, useList } from "@/components/industry/common";
import { getHw } from "@/lib/hardware";
import { printKot } from "@/lib/receipts";

const COLS = [["new", "New", "border-amber-300"], ["preparing", "Preparing", "border-sky-300"], ["ready", "Ready to serve", "border-emerald-300"]];
const ACTIONS = { new: [["preparing", "Start cooking"], ["cancelled", "Cancel"]], preparing: [["ready", "Mark ready"]], ready: [["served", "Served"]] };
const mins = (iso) => Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 60000));

export default function HotelKitchen() {
  const { user, modules } = useApp();
  const [kots, load] = useList("/hotel/kots");
  const auto = modules?.hardware?.on && getHw().kot === "kitchen";
  useEffect(() => {
    if (!auto || !Array.isArray(kots)) return;
    const done = new Set(JSON.parse(localStorage.getItem("eb_kot_printed") || "[]"));
    const hw = getHw();
    kots.filter((k) => k.status === "new" && !done.has(k.id)).forEach((k) => { printKot(k, hw.width, hw.kotCats); done.add(k.id); });
    localStorage.setItem("eb_kot_printed", JSON.stringify([...done].slice(-500)));
  }, [kots, auto]);
  useEffect(() => { const t = setInterval(load, 10000); return () => clearInterval(t); }, [load]);
  const move = async (k, status) => { try { await api.post(`/hotel/kots/${k.id}/status`, { status }); load(); } catch (e) { toast.error(errMsg(e)); } };
  return (
    <div className="space-y-6" data-testid="hotel-kitchen-page">
      <PageHead title="Kitchen Orders" sub={`Every KOT from the tables, oldest first. The screen refreshes every 10 seconds.${auto ? " This computer prints new KOTs automatically." : ""}`} />
      <div className="grid gap-4 lg:grid-cols-3">
        {COLS.map(([s, label, tone]) => { const rows = (kots || []).filter((k) => k.status === s); return (
          <div key={s} className="space-y-3" data-testid={`kitchen-col-${s}`}><div className="flex items-center justify-between font-semibold">{label}<span className="rounded-full bg-slate-100 px-2 text-xs">{rows.length}</span></div>
            {rows.map((k) => <Card key={k.id} className={`space-y-2 border-l-4 p-4 ${tone}`} data-testid={`kot-card-${k.number}`}>
              <div className="flex justify-between"><b>{k.number} · {k.table_name}</b><span className="text-xs text-slate-500">{mins(k.created_at)} min</span></div>
              {k.items.map((i) => <div key={i.line_id} className="text-sm"><span className="num font-semibold">{i.qty}×</span> {i.name}{i.note && <span className="text-xs text-amber-700"> · {i.note}</span>}</div>)}
              {user?.role !== "viewer" && <div className="flex gap-2 pt-1">{ACTIONS[s].map(([to, l]) => <Button key={to} size="sm" variant={to === "cancelled" ? "ghost" : "default"} onClick={() => move(k, to)} data-testid={`kot-${to}-${k.number}`}>{l}</Button>)}</div>}
            </Card>)}
            {!rows.length && <div className="rounded-xl border border-dashed p-6 text-center text-sm text-slate-400">Nothing here</div>}
          </div>); })}
      </div>
    </div>
  );
}
