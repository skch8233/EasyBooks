import { Link } from "react-router-dom";
import { ArrowRight, DatabaseZap } from "lucide-react";

export const SwitchBanner = ({ to = "/migration", testid = "switch-banner" }) => (
  <Link to={to} className="group flex flex-wrap items-center gap-4 rounded-xl border border-primary/20 bg-primary/5 px-5 py-4 transition-colors hover:bg-primary/10" data-testid={testid}>
    <DatabaseZap className="h-6 w-6 text-primary" />
    <div className="mr-auto"><div className="font-heading font-extrabold tracking-tight text-primary">SWITCH TO OUR SOFTWARE – IMPORT YOUR COMPLETE ACCOUNTING DATA IN ONE CLICK.</div>
      <div className="text-sm text-slate-600">From Tally, BUSY, Marg or any Excel / CSV / XML / JSON export. Backup first, undo any time.</div></div>
    <span className="inline-flex items-center gap-1 text-sm font-semibold text-primary">Start import <ArrowRight className="h-4 w-4 transition-transform group-hover:translate-x-1" /></span>
  </Link>
);
