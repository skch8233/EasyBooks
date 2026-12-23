import { useEffect, useState } from "react";
import { PaymentDetails, usePayInfo } from "@/components/payments/ManualPay";
import { Link } from "react-router-dom";
import { api } from "@/lib/api";
import { Check } from "lucide-react";
import { Button } from "@/components/ui/button";
import { PublicShell } from "@/components/PublicShell";
import { INDUSTRIES } from "@/lib/industry";

const ROWS = [
  ["retail", "complete", "Complete Set", 6000], ["college", "complete", "Complete Set", 15000], ["hospital", "complete", "Complete Set", 15000],
  ["wholesale", "billing", "Option 1 · Billing Only", 2500], ["wholesale", "complete", "Option 2 · Complete Set", 10000],
  ["services", "billing", "Option 1 · Billing Only", 2500], ["services", "complete", "Option 2 · Complete Set", 6000],
  ["construction", "complete", "Complete Set", 10000],
  ["manufacturing", "complete", "Complete Set", 10000],
  ["events", "complete", "Complete Set", 15000],
  ["hotel", "complete", "Complete Set", 15000],
];
const DESC = {
  "wholesale-billing": "Party master, invoices & challans in your existing bill format, e-way bill, sales register.",
  "wholesale-complete": "Existing bill format + full ERP, godown stock, credit limits, GSTR-1, ledgers, final accounts.",
  "services-billing": "Client list, project / retainer invoicing, recurring bills, payment receipts, TDS tracking.",
  "services-complete": "Existing bill format + project expenses, cash/bank book, ledgers, P&L, balance sheet.",
  "manufacturing-complete": "BOM, production planning & MRP, production orders, WIP, job work, quality control, scrap, automatic costing, full ERP and accounting. Also available as a ₹10,000 + GST add-on for any full-accounting plan.",
  "hotel-complete": "Table billing, kitchen order tickets, room check-in, advances and GST room bills, full accounting.",
  "events-complete": "Event-wise budgets, vendor bookings and bills, client invoices and advances, budget vs actual and profit per event, full accounting.",
  "construction-complete": "BOQ, measurement book, RA bills with TDS 194C, labour cess and retention, site labour wages, sub-contractor bills, full ERP and final accounts.",
};
const inr = (n) => `₹${n.toLocaleString("en-IN")}`;

const usePlanPrices = () => {
  const [p, setP] = useState({});
  useEffect(() => { api.get("/public/plans").then((r) => setP(Object.fromEntries(r.data.plans.map((x) => [x.key, x.price])))).catch(() => {}); }, []);
  return p;
};

export const PricingMatrix = () => {
  const live = usePlanPrices();
  return (
  <div className="overflow-x-auto rounded-2xl border" data-testid="pricing-matrix">
    <table className="w-full text-left text-sm">
      <thead className="bg-[#0F172A] text-white"><tr><th className="px-5 py-4">Industry</th><th className="px-5 py-4">Plan</th><th className="px-5 py-4">Bill / receipt format & modules</th><th className="px-5 py-4 text-right">Per year</th><th className="px-5 py-4" /></tr></thead>
      <tbody>{ROWS.map(([k, mode, plan, base]) => { const price = live[`${k}_${mode}`] ?? base; const multi = live[`${k}_${mode}_multi`]; return (
        <tr key={k + mode} className="border-t hover:bg-slate-50" data-testid={`pricing-row-${k}-${mode}`}>
          <td className="px-5 py-4 font-semibold">{INDUSTRIES[k].label}</td><td className="px-5 py-4">{plan}</td>
          <td className="px-5 py-4 text-slate-600">{DESC[`${k}-${mode}`] || `${INDUSTRIES[k].format}. ${INDUSTRIES[k].points.slice(0, 3).join(", ")}.`}</td>
          <td className="px-5 py-4 text-right num whitespace-nowrap"><span className="font-semibold">{inr(price)}</span><div className="text-xs text-slate-500">+ ₹{(price * 0.18).toLocaleString("en-IN")} GST</div>{multi != null && <div className="text-xs text-slate-500" data-testid={`pricing-multi-${k}-${mode}`}>3–8 users: {inr(multi)}</div>}</td>
          <td className="px-5 py-4"><Link to={`/signup?industry=${k}&mode=${mode}`}><Button size="sm" variant="outline" data-testid={`pricing-cta-${k}-${mode}`}>Start trial</Button></Link></td>
        </tr>); })}</tbody>
    </table>
    <div className="bg-slate-50 px-5 py-3 text-xs text-slate-600 flex flex-wrap gap-x-6 gap-y-1">
      {["Prices are for 1 user + 1 free user; a 3 to 8 user tier is available", "Renews automatically for 365 days on payment", "GST invoice issued for every purchase"].map((t) => <span key={t} className="flex items-center gap-1"><Check className="h-3.5 w-3.5 text-emerald-600" />{t}</span>)}
    </div>
  </div>
  );
};

const LaunchOffer = () => {
  const d = usePayInfo();
  const o = d?.offer;
  if (!o?.active) return null;
  return (
    <div className="mt-8 rounded-2xl border-2 border-amber-300 bg-amber-50 p-6" data-testid="launch-offer">
      <div className="text-xs font-bold uppercase tracking-[0.2em] text-amber-700">Launch offer</div>
      <div className="mt-1 font-heading text-2xl font-extrabold">Any industry plan: Rs {o.year.toLocaleString("en-IN")} + GST for 1 year, or Rs {o.two_year.toLocaleString("en-IN")} + GST for 2 years</div>
      <p className="mt-1 text-sm text-slate-700">3 to 8 users: Rs {o.multi_year.toLocaleString("en-IN")} / year or Rs {o.multi_two_year.toLocaleString("en-IN")} for 2 years. Billing Only stays at Rs 2,500. For the first {o.limit.toLocaleString("en-IN")} paid users.</p>
      <div className="mt-3 inline-block rounded-full bg-amber-600 px-4 py-1.5 text-sm font-bold text-white" data-testid="launch-seats-left">{o.left.toLocaleString("en-IN")} of {o.limit.toLocaleString("en-IN")} launch seats left</div>
    </div>
  );
};

const OfflineLifetime = () => (
  <div className="mt-10 rounded-2xl border bg-white p-6" data-testid="pricing-offline-lifetime">
    <h2 className="font-heading text-2xl font-bold">Offline software - lifetime licence</h2>
    <p className="mt-1 text-slate-600">Pay once, use for life. No yearly renewal needed.</p>
    <div className="mt-4 grid gap-4 sm:grid-cols-3">
      {[["Single user", "Rs 8,000 + GST", "One computer, lifetime"], ["Unlimited users", "Rs 10,000 + GST", "Every computer on your office network, lifetime"], ["Yearly update plan (optional)", "Rs 2,000 + GST / year", "New versions after the first year"]].map(([t, p, n]) =>
        <div key={t} className="rounded-xl border p-4"><div className="font-semibold">{t}</div><div className="mt-1 font-heading text-xl font-extrabold text-emerald-700">{p}</div><div className="text-sm text-slate-500">{n}</div></div>)}
    </div>
    <p className="mt-3 text-sm"><Link to="/buy" className="text-primary underline" data-testid="pricing-buy-lifetime">Buy a lifetime key</Link> · Annual offline keys are still available.</p>
  </div>
);

export default function Pricing() {
  return (
    <PublicShell>
      <section className="max-w-6xl mx-auto px-5 py-16" data-testid="pricing-page">
        <h1 className="font-heading text-4xl sm:text-5xl font-extrabold tracking-tight">Honest, low-cost annual pricing</h1>
        <p className="mt-4 text-slate-600 max-w-2xl">Pick your industry. Every plan starts with a 30-day free trial with all features, then activates for 365 days the moment your payment is confirmed.</p>
        <LaunchOffer />
        <div className="mt-10"><PricingMatrix /></div>
        <OfflineLifetime />
        <div className="mt-10 space-y-3" data-testid="pricing-pay"><h2 className="font-heading text-2xl font-bold">Pay by UPI or bank transfer</h2><p className="text-sm text-slate-600">After paying, sign in and send the UTR from Subscription, or from the Buy page for offline keys. We verify and activate within one working day.</p><PaymentDetails /></div>
        <p className="mt-6 text-sm text-slate-500">Need the standalone Windows software? <Link to="/download" className="text-primary underline">See the offline version</Link>.</p>
      </section>
    </PublicShell>
  );
}
