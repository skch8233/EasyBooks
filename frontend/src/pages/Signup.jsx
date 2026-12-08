import { useState } from "react";
import { Link, Navigate, useSearchParams } from "react-router-dom";
import { IndustryPicker } from "@/components/settings/IndustrySettings";
import { IND_KEYS } from "@/lib/industry";
import { BookMarked, Loader2, CheckCircle2 } from "lucide-react";
import { useApp } from "@/context/AppContext";
import { errMsg } from "@/lib/api";
import { STATES } from "@/lib/format";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Button } from "@/components/ui/button";
import { HannusoftLogo, Copyright } from "@/components/Hannusoft";
import { EmailVerify } from "@/components/auth/EmailVerify";
import { PwMeter, pwProblem } from "@/lib/password";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";

const FIELDS = [
  ["business_name", "Business / Shop name", "text"], ["name", "Your name", "text"], ["email", "Email", "email"],
  ["phone", "Mobile number (10 digits)", "tel"], ["password", "Password", "password"], ["gstin", "GSTIN (optional)", "text"],
  ["icai_no", "ICAI membership no. (CAs only, optional)", "text"],
];

export default function Signup() {
  const { user, signup } = useApp();
  const [sp] = useSearchParams();
  const pre = IND_KEYS.includes(sp.get("industry")) ? sp.get("industry") : "";
  const [f, setF] = useState({ business_name: "", name: "", email: "", phone: "", password: "", gstin: "", icai_no: "", email_token: "", referral_code: (sp.get("ref") || localStorage.getItem("eb_ref") || "").toUpperCase(), state: "", industry_type: pre, industry_mode: sp.get("mode") === "billing" ? "billing" : "complete" });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  if (user) return <Navigate to="/" replace />;

  const submit = async (e) => {
    e.preventDefault();
    if (!f.industry_type) return setError("Select your industry to continue");
    if (!/^[6-9]\d{9}$/.test(f.phone.replace(/\D/g, "").slice(-10))) return setError("Enter a valid 10-digit mobile number");
    if (pwProblem(f.password)) return setError(pwProblem(f.password));
    if (f.icai_no && !/^\d{6}$/.test(f.icai_no.trim())) return setError("ICAI membership number must be 6 digits");
    if (!f.email_token) return setError("Verify your email with the code first (step 3)");
    setBusy(true);
    setError("");
    try { await signup(f); } catch (err) { setError(errMsg(err)); } finally { setBusy(false); }
  };

  return (
    <div className="min-h-screen grid lg:grid-cols-[1fr_1.1fr]">
      <div className="hidden lg:flex flex-col justify-center gap-8 bg-[#0F172A] p-14 text-white">
        <div className="flex items-center gap-3">
          <div className="h-11 w-11 rounded-lg bg-emerald-500 flex items-center justify-center"><BookMarked className="h-6 w-6" /></div>
          <span className="font-heading text-2xl font-extrabold">EASYTALLY BOOKS</span>
        </div>
        <h1 className="font-heading text-5xl font-extrabold leading-[1.1] tracking-tight">Start your <span className="text-emerald-400">30-day free trial</span></h1>
        <ul className="space-y-3 text-slate-300">
          {["Your own separate, private books", "GST invoices with your logo and UPI QR", "GSTR-1 and GSTR-3B summaries every month", "No card needed for the trial"].map((t) => (
            <li key={t} className="flex items-center gap-3"><CheckCircle2 className="h-5 w-5 text-emerald-400" /> {t}</li>
          ))}
        </ul>
        <p className="text-sm text-slate-400">After the trial: from ₹2,500 + GST / year depending on your industry. <Link to="/pricing" className="underline">See pricing</Link></p>
      </div>
      <div className="flex items-center justify-center p-6">
        <form onSubmit={submit} className="w-full max-w-xl fade-up" data-testid="signup-form">
          <h2 className="font-heading text-3xl font-bold tracking-tight">Create your business account</h2>
          <p className="mt-2 text-slate-500">Already have an account? <Link to="/login" className="text-primary font-medium hover:underline" data-testid="goto-login-link">Sign in</Link></p>
          <div className="mt-8 space-y-2" data-testid="signup-industry-step"><Label>1. Select your industry</Label>
            <IndustryPicker value={f} onChange={(v) => setF({ ...f, ...v })} testid="signup-industry" /></div>
          <div className="mt-6 text-sm font-medium">2. Business details</div>
          <div className="mt-3 grid gap-4 sm:grid-cols-2">
            {FIELDS.map(([k, label, type]) => (
              <div key={k} className="space-y-1.5">
                <Label htmlFor={k}>{label}</Label>
                <Input id={k} type={type} required={!["gstin", "icai_no"].includes(k)} value={f[k]} onChange={(e) => setF({ ...f, [k]: e.target.value })}
                  className={`h-12 ${k === "gstin" ? "font-mono uppercase" : ""}`} maxLength={k === "gstin" ? 15 : k === "icai_no" ? 6 : undefined} data-testid={`signup-${k}-input`} />
                {k === "password" && <PwMeter value={f.password} />}
              </div>
            ))}
            <div className="space-y-1.5 sm:col-span-2">
              <Label>State</Label>
              <Select value={f.state || "none"} onValueChange={(v) => setF({ ...f, state: v === "none" ? "" : v })}>
                <SelectTrigger className="h-12" data-testid="signup-state-select"><SelectValue /></SelectTrigger>
                <SelectContent><SelectItem value="none">Select state</SelectItem>{STATES.map((s) => <SelectItem key={s} value={s}>{s}</SelectItem>)}</SelectContent>
              </Select>
            </div>
          </div>
          {f.referral_code && <div className="mt-4 rounded-md bg-emerald-50 px-3 py-2 text-sm text-emerald-800" data-testid="signup-referral-chip">Referred with code <b className="font-mono">{f.referral_code}</b>
            <button type="button" className="ml-2 text-xs underline" onClick={() => { localStorage.removeItem("eb_ref"); setF({ ...f, referral_code: "" }); }} data-testid="signup-referral-remove">remove</button></div>}
          <div className="mt-6 text-sm font-medium">3. Verify your email</div>
          <div className="mt-3"><EmailVerify email={f.email.trim().toLowerCase()} mobile={f.phone} icai={f.icai_no.trim()} token={f.email_token} onToken={(t) => setF((x) => ({ ...x, email_token: t }))} /></div>
          {error && <div className="mt-4 rounded-md bg-red-50 border border-red-200 px-4 py-3 text-sm text-red-700" data-testid="signup-error">{error}</div>}
          <Button type="submit" disabled={busy || !f.email_token} className="mt-6 w-full h-12 text-base" data-testid="signup-submit-button">
            {busy && <Loader2 className="h-4 w-4 animate-spin mr-2" />} Start Free Trial
          </Button>
          <div className="mt-10 flex flex-wrap items-center justify-between gap-3"><HannusoftLogo size={28} /><Copyright /></div>
        </form>
      </div>
    </div>
  );
}
