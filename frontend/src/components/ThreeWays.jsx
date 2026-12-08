import { Link } from "react-router-dom";
import { useApp } from "@/context/AppContext";
import { ArrowRight, DatabaseZap, Gift, Rocket } from "lucide-react";

const CARDS = [
  [Rocket, "Start Your Free Trial", "New here? Register in two minutes and get the full software free for 30 days. No card needed.", "Start Free Trial", "/signup", "landing-trial-section", "bg-emerald-600 text-white", "text-emerald-100"],
  [DatabaseZap, "Switch to Our Software", "Already using Tally, BUSY or other accounting software? Import your complete accounting data and switch easily.", "Start Migration", "/signup", "landing-switch-banner", "bg-white border-2 border-primary/30", "text-slate-600"],
  [Gift, "Share & Earn", "Refer new paid subscribers and earn 100 credits worth ₹1,000 for every successful referral.", "Join Share & Earn", "SE", "landing-share-earn-section", "bg-[#0F172A] text-white", "text-slate-300"],
];

export const ThreeWays = () => {
  const { user } = useApp();
  return (
  <section className="max-w-6xl mx-auto px-5 pt-14 grid gap-5 md:grid-cols-3" data-testid="landing-three-ways">
    {CARDS.map(([I, t, d, cta, to, id, cls, sub], i) => (
      <Link key={id} to={to === "SE" ? (user ? "/share-earn" : "/login?next=/share-earn") : to} className={`group fade-up flex flex-col rounded-2xl p-7 transition-transform hover:-translate-y-1 ${cls}`} style={{ animationDelay: `${i * 90}ms` }} data-testid={id}>
        <I className="h-8 w-8" />
        <h3 className="mt-5 font-heading text-2xl font-extrabold tracking-tight">{t}</h3>
        <p className={`mt-2 text-sm leading-relaxed ${sub}`}>{d}</p>
        <span className="mt-auto pt-6 inline-flex items-center gap-1 font-semibold" data-testid={`${id}-cta`}>{cta}<ArrowRight className="h-4 w-4 transition-transform group-hover:translate-x-1" /></span>
      </Link>))}
  </section>
  );
};
