import { useState } from "react";
import { Link, useSearchParams, useNavigate } from "react-router-dom";
import { BookMarked, Loader2, MailCheck } from "lucide-react";
import { toast } from "sonner";
import { api, errMsg } from "@/lib/api";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Button } from "@/components/ui/button";
import { PwMeter, pwProblem } from "@/lib/password";

const Shell = ({ title, sub, children, testid }) => (
  <div className="min-h-screen flex items-center justify-center bg-slate-50 p-6">
    <div className="w-full max-w-md rounded-2xl border bg-white p-8 shadow-sm fade-up" data-testid={testid}>
      <Link to="/welcome" className="flex items-center gap-2 mb-6"><div className="h-9 w-9 rounded-lg bg-emerald-500 flex items-center justify-center"><BookMarked className="h-5 w-5 text-white" /></div>
        <span className="font-heading text-lg font-extrabold">EASYTALLY BOOKS</span></Link>
      <h1 className="font-heading text-2xl font-bold tracking-tight">{title}</h1>
      <p className="mt-2 text-sm text-slate-500">{sub}</p>
      <div className="mt-6">{children}</div>
      <p className="mt-6 text-sm"><Link to="/login" className="text-primary font-semibold hover:underline" data-testid="back-to-login-link">Back to sign in</Link></p>
    </div>
  </div>
);

export function ForgotPassword() {
  const [email, setEmail] = useState("");
  const [busy, setBusy] = useState(false);
  const [sent, setSent] = useState("");
  const [error, setError] = useState("");
  const submit = async (e) => {
    e.preventDefault(); setBusy(true); setError("");
    try { setSent((await api.post("/auth/forgot-password", { email })).data.message); } catch (err) { setError(errMsg(err)); } finally { setBusy(false); }
  };
  return (
    <Shell title="Forgot password?" sub="Enter the email you sign in with. We'll email you a link to set a new password." testid="forgot-page">
      {sent ? <div className="rounded-lg border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-800 flex gap-3" data-testid="forgot-sent"><MailCheck className="h-5 w-5 shrink-0" />{sent}</div> :
        <form onSubmit={submit} className="space-y-4">
          <div className="space-y-2"><Label htmlFor="fp-email">Email</Label><Input id="fp-email" type="email" required value={email} onChange={(e) => setEmail(e.target.value)} className="h-11" data-testid="forgot-email-input" /></div>
          {error && <div className="rounded-md bg-red-50 border border-red-200 px-4 py-3 text-sm text-red-700" data-testid="forgot-error">{error}</div>}
          <Button type="submit" disabled={busy} className="w-full h-11" data-testid="forgot-submit-button">{busy && <Loader2 className="h-4 w-4 animate-spin mr-2" />}Send reset link</Button>
        </form>}
    </Shell>
  );
}

export function ResetPassword() {
  const [params] = useSearchParams();
  const nav = useNavigate();
  const token = params.get("token") || "";
  const [pw, setPw] = useState("");
  const [pw2, setPw2] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const submit = async (e) => {
    e.preventDefault(); setError("");
    if (pwProblem(pw)) return setError(pwProblem(pw));
    if (pw !== pw2) return setError("The two passwords do not match");
    setBusy(true);
    try { await api.post("/auth/reset-password", { token, new_password: pw }); toast.success("Password changed. Sign in with your new password."); nav("/login"); }
    catch (err) { setError(errMsg(err)); } finally { setBusy(false); }
  };
  if (!token) return <Shell title="Link not valid" sub="This reset link is incomplete. Ask for a new one." testid="reset-page"><Link to="/forgot-password"><Button className="w-full" data-testid="reset-new-link-button">Get a new link</Button></Link></Shell>;
  return (
    <Shell title="Set a new password" sub="At least 8 characters with an uppercase letter, a lowercase letter, a number and a symbol." testid="reset-page">
      <form onSubmit={submit} className="space-y-4">
        <div className="space-y-2"><Label htmlFor="rp-1">New password</Label><Input id="rp-1" type="password" required value={pw} onChange={(e) => setPw(e.target.value)} className="h-11" data-testid="reset-password-input" /><PwMeter value={pw} /></div>
        <div className="space-y-2"><Label htmlFor="rp-2">Confirm new password</Label><Input id="rp-2" type="password" required value={pw2} onChange={(e) => setPw2(e.target.value)} className="h-11" data-testid="reset-confirm-input" /></div>
        {error && <div className="rounded-md bg-red-50 border border-red-200 px-4 py-3 text-sm text-red-700" data-testid="reset-error">{error}{/invalid|expired/i.test(error) && <> <Link to="/forgot-password" className="font-semibold underline">Get a new link</Link></>}</div>}
        <Button type="submit" disabled={busy} className="w-full h-11" data-testid="reset-submit-button">{busy && <Loader2 className="h-4 w-4 animate-spin mr-2" />}Save new password</Button>
      </form>
    </Shell>
  );
}
