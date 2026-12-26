import { useState } from "react";
import { Link, Navigate } from "react-router-dom";
import { Loader2, ShieldCheck, IndianRupee, Scale } from "lucide-react";
import { useApp } from "@/context/AppContext";
import { errMsg } from "@/lib/api";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Button } from "@/components/ui/button";
import { HannusoftLogo, Copyright, MadeBy, EasyTallyLogo, EasyTallyWordmark } from "@/components/Hannusoft";
import { OFFLINE } from "@/lib/offline";
import { api } from "@/lib/api";
import { useEffect } from "react";

const OfflineSetupLink = () => {
  const [needed, setNeeded] = useState(false);
  useEffect(() => { api.get("/offline/status").then((r) => setNeeded(!r.data.has_users)).catch(() => {}); }, []);
  return needed ? <p className="mt-6 text-sm text-slate-600">First time on this computer? <Link to="/signup" className="text-primary font-semibold hover:underline" data-testid="offline-setup-link">Set up your business</Link></p>
    : <p className="mt-6 text-xs text-slate-500">EASYTALLY BOOKS Offline for Windows</p>;
};

export default function Login() {
  const { user, login } = useApp();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const next = new URLSearchParams(window.location.search).get("next");
  if (user) return <Navigate to={next && next.startsWith("/") && !next.startsWith("//") ? next : "/"} replace />;

  const submit = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError("");
    try { await login(email, password); } catch (err) { setError(errMsg(err)); } finally { setBusy(false); }
  };

  return (
    <div className="min-h-screen grid lg:grid-cols-[1.1fr_1fr]">
      <div className="hidden lg:flex flex-col justify-between bg-[#0F172A] p-14 text-white">
        <div className="flex items-center gap-3">
          <EasyTallyLogo className="h-14 w-14" testid="login-brand-logo" />
          <span className="font-heading text-2xl font-extrabold">EASYTALLY BOOKS</span>
        </div>
        <div className="fade-up">
          <h1 className="font-heading text-5xl font-extrabold leading-[1.1] tracking-tight">Bookkeeping for Indian businesses, <span className="text-emerald-400">without the jargon.</span></h1>
          <p className="mt-6 text-slate-300 text-lg max-w-lg">Vouchers, ledgers, GST and every report your CA asks for. Double-entry checked on every save.</p>
          <div className="mt-10 grid grid-cols-3 gap-4 max-w-xl">
            {[[Scale, "Always balanced"], [IndianRupee, "GST ready"], [ShieldCheck, "Full audit trail"]].map(([I, t]) => (
              <div key={t} className="rounded-lg border border-white/10 bg-white/5 p-4"><I className="h-5 w-5 text-emerald-400" /><div className="mt-2 text-sm font-medium">{t}</div></div>
            ))}
          </div>
        </div>
        <div className="text-xs text-slate-500">₹ INR · DD-MM-YYYY · CGST / SGST / IGST</div>
        <div className="flex items-center gap-4 rounded-xl bg-white px-4 py-3 w-fit"><HannusoftLogo size={30} /></div>
        <Copyright className="!text-slate-400" />
      </div>
      <div className="flex items-center justify-center p-6">
        <form onSubmit={submit} className="w-full max-w-md fade-up" data-testid="login-form">
          <EasyTallyWordmark className="h-24 mb-5 lg:hidden" testid="login-mobile-logo" />
          <h2 className="font-heading text-3xl font-bold tracking-tight">Sign in</h2>
          <p className="mt-2 text-slate-500">Enter your email and password to open your books.</p>
          <div className="mt-8 space-y-5">
            <div className="space-y-2"><Label htmlFor="email">Email</Label><Input id="email" type="email" required value={email} onChange={(e) => setEmail(e.target.value)} className="h-12 text-base" data-testid="login-email-input" /></div>
            <div className="space-y-2"><div className="flex items-center justify-between"><Label htmlFor="password">Password</Label>{!OFFLINE && <Link to="/forgot-password" className="text-sm text-primary font-medium hover:underline" data-testid="forgot-password-link">Forgot password?</Link>}</div><Input id="password" type="password" required value={password} onChange={(e) => setPassword(e.target.value)} className="h-12 text-base" data-testid="login-password-input" /></div>
            {error && <div className="rounded-md bg-red-50 border border-red-200 px-4 py-3 text-sm text-red-700" data-testid="login-error">{error}</div>}
            <Button type="submit" disabled={busy} className="w-full h-12 text-base" data-testid="login-submit-button">
              {busy && <Loader2 className="h-4 w-4 animate-spin mr-2" />} Sign in
            </Button>
          </div>
          {OFFLINE ? <OfflineSetupLink /> : <>
          <p className="mt-6 text-sm text-slate-600">New trader or shop owner? <Link to="/signup" className="text-primary font-semibold hover:underline" data-testid="goto-signup-link">Start your 30-day free trial</Link></p>
          <p className="mt-2 text-sm"><Link to="/welcome" className="text-slate-500 hover:underline" data-testid="goto-landing-link">See features & pricing</Link></p></>}
          {!OFFLINE && <div className="mt-6 flex flex-wrap gap-x-4 gap-y-1 text-xs text-slate-500" data-testid="login-legal-links"><Link to="/privacy" className="hover:underline">Privacy Policy</Link><Link to="/terms" className="hover:underline">Terms of Use</Link><Link to="/delete-account" className="hover:underline" data-testid="login-delete-account-link">Delete my account</Link></div>}
          <div className="mt-10 lg:hidden"><MadeBy /></div>
        </form>
      </div>
    </div>
  );
}
