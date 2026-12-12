import { useState } from "react";
import { toast } from "sonner";
import { Download } from "lucide-react";
import { api, errMsg } from "@/lib/api";
import { useApp } from "@/context/AppContext";
import { Button } from "@/components/ui/button";

export const fyCode = (fy) => { const y = Number((fy?.start_date || "").slice(0, 4)) || new Date().getFullYear(); return `${y}-${String(y + 1).slice(2)}`; };
export const useFyCode = () => fyCode(useApp().fy);
export const inr = (v) => `₹${Number(v || 0).toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;

export const XlsxButton = ({ url, params, name, testid }) => {
  const [busy, setBusy] = useState(false);
  const go = async () => {
    setBusy(true);
    try { const r = await api.get(url, { params, responseType: "blob" }); const a = document.createElement("a"); a.href = URL.createObjectURL(r.data); a.download = name; a.click(); URL.revokeObjectURL(a.href); }
    catch (e) { toast.error(errMsg(e)); } finally { setBusy(false); }
  };
  return <Button variant="outline" size="sm" disabled={busy} onClick={go} data-testid={testid}><Download className="h-4 w-4 mr-1" />Excel</Button>;
};

export const ToolHead = ({ title, sub, children }) => (
  <div className="flex flex-wrap items-end gap-3">
    <div className="mr-auto"><div className="text-xs font-semibold uppercase tracking-wider text-emerald-700">CA tools</div>
      <h1 className="font-heading text-3xl font-extrabold tracking-tight">{title}</h1><p className="text-slate-500 mt-1 max-w-3xl text-sm">{sub}</p></div>
    {children}
  </div>
);
