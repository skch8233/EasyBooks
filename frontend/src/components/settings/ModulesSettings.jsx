import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { toast } from "sonner";
import { api, errMsg } from "@/lib/api";
import { useApp } from "@/context/AppContext";
import { Switch } from "@/components/ui/switch";

const START_OFF = ["ca-audit", "ca-26as", "ca-udin", "ca-gstr9", "payables-alerts", "itr", "advance-tax", "roc", "banking"];
export const offNav = (modules) => {
  const on = new Set(Object.values(modules || {}).filter((m) => m.on).flatMap((m) => m.nav));
  return new Set([...Object.values(modules || {}).filter((m) => !m.on).flatMap((m) => m.nav), ...START_OFF.filter((id) => !on.has(id))]);
};

export const ModuleOff = () => (
  <div className="mx-auto mt-16 max-w-lg rounded-2xl border bg-white p-8 text-center space-y-3" data-testid="module-off-screen">
    <h2 className="font-heading text-xl font-bold">This module is switched off</h2>
    <p className="text-sm text-slate-600">Your data is kept. The business Admin can switch it back on in Settings → Modules.</p>
    <Link to="/settings?tab=modules" className="inline-block text-sm font-semibold text-primary hover:underline" data-testid="module-off-settings-link">Open Settings → Modules</Link>
  </div>
);

export const ModulesSettings = () => {
  const { modules, setModules, isAdmin } = useApp();
  const [busy, setBusy] = useState("");
  const groups = useMemo(() => Object.entries(modules || {}).filter(([, m]) => !m.fixed).reduce((g, [k, m]) => ({ ...g, [m.group]: [...(g[m.group] || []), [k, m]] }), {}), [modules]);
  const flip = async (k, on) => {
    setBusy(k);
    try { const { data } = await api.put("/modules", { modules: { [k]: on } }); setModules(data.modules); toast.success(`${data.modules[k].label} switched ${on ? "on" : "off"}`); }
    catch (e) { toast.error(errMsg(e)); } finally { setBusy(""); }
  };
  if (!modules) return <div className="text-slate-500">Loading...</div>;
  return (
    <div className="space-y-5" data-testid="modules-settings">
      <p className="text-sm text-slate-600 max-w-3xl">Switch optional modules on or off to keep the software simple. A module that is off is hidden from the menu and its screens; all its data is kept and comes back when you switch it on. Industry modules appear only for the industry they belong to.{!isAdmin && " Only the business Admin can change these."}</p>
      <div className="grid gap-5 lg:grid-cols-2">
        {Object.entries(groups).map(([g, list]) => (
          <div key={g} className="rounded-xl border bg-white" data-testid={`modules-group-${g.toLowerCase().replace(/[^a-z]+/g, "-")}`}>
            <h3 className="border-b px-5 py-3 font-heading font-bold">{g}</h3>
            <ul className="divide-y">{list.map(([k, m]) => (
              <li key={k} className="flex items-start gap-4 px-5 py-3">
                <div className="flex-1 min-w-0"><div className="font-medium">{m.label}</div><div className="text-xs text-slate-500">{m.description}</div></div>
                <Switch checked={m.on} disabled={!isAdmin || busy === k} onCheckedChange={(v) => flip(k, v)} data-testid={`module-switch-${k}`} />
              </li>))}</ul>
          </div>))}
      </div>
    </div>
  );
};
