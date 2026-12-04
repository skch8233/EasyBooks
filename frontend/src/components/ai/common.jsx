import { useCallback, useEffect, useState } from "react";
import { api } from "@/lib/api";

export const STATUS = {
  review: ["Needs review", "bg-amber-100 text-amber-800"], ready: ["Ready to post", "bg-sky-100 text-sky-800"],
  approved: ["Posted", "bg-emerald-100 text-emerald-800"], rejected: ["Rejected", "bg-slate-200 text-slate-600"], posting: ["Posting", "bg-slate-100"],
};
export const VTYPES = [["sales", "Sales"], ["purchase", "Purchase / expense bill"], ["payment", "Payment"], ["receipt", "Receipt"], ["journal", "Journal"], ["contra", "Contra"]];
export const money = (n) => Number(n || 0).toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
export const Pill = ({ s, testid }) => { const [l, c] = STATUS[s] || [s, "bg-slate-100"]; return <span className={`rounded px-2 py-0.5 text-[11px] font-semibold ${c}`} data-testid={testid}>{l}</span>; };
export const refName = (r) => (!r ? "-" : r.new ? `${r.name || "?"} (new)` : r.name);

export const useGet = (url, deps = []) => {
  const [d, setD] = useState(null);
  const load = useCallback(() => api.get(url).then((r) => setD(r.data)).catch(() => setD((x) => x || [])), [url]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { load(); }, [load, ...deps]); // eslint-disable-line react-hooks/exhaustive-deps
  return [d, load];
};

export const loadRazorpay = () => new Promise((res) => {
  if (window.Razorpay) return res(true);
  const s = document.createElement("script");
  s.src = "https://checkout.razorpay.com/v1/checkout.js";
  s.onload = () => res(true);
  s.onerror = () => res(false);
  document.body.appendChild(s);
});
