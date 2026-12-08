export const PW_RULES = [
  ["8+ characters", (p) => p.length >= 8], ["Uppercase", (p) => /[A-Z]/.test(p)], ["Lowercase", (p) => /[a-z]/.test(p)],
  ["Number", (p) => /\d/.test(p)], ["Symbol", (p) => /[^A-Za-z0-9]/.test(p)],
];

export const pwProblem = (p) => (PW_RULES.every(([, t]) => t(p)) ? "" : "Password needs 8+ characters with an uppercase letter, a lowercase letter, a number and a symbol (e.g. Easy@2026)");

export const PwMeter = ({ value }) => (
  <div className="flex flex-wrap gap-1.5 pt-1" data-testid="password-rules">
    {PW_RULES.map(([l, t]) => <span key={l} className={`rounded-full px-2 py-0.5 text-[11px] font-medium transition-colors ${t(value) ? "bg-emerald-100 text-emerald-800" : "bg-slate-100 text-slate-500"}`}>{l}</span>)}
  </div>
);
