import { useCallback, useEffect, useState } from "react";
import { CheckCircle2, Loader2, RefreshCw } from "lucide-react";
import { api, errMsg } from "@/lib/api";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Button } from "@/components/ui/button";

export const EmailVerify = ({ email, mobile, icai, token, onToken }) => {
  const [cap, setCap] = useState(null);
  const [ans, setAns] = useState("");
  const [sent, setSent] = useState("");
  const [otp, setOtp] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const [wait, setWait] = useState(0);
  const loadCap = useCallback(() => { setAns(""); api.get("/auth/captcha").then((r) => setCap(r.data)).catch((e) => setErr(errMsg(e))); }, []);
  useEffect(() => { loadCap(); }, [loadCap]);
  useEffect(() => { if (wait > 0) { const t = setTimeout(() => setWait(wait - 1), 1000); return () => clearTimeout(t); } }, [wait]);
  useEffect(() => { if (token && sent !== email) onToken(""); setSent((s) => (s && s !== email ? "" : s)); }, [email]); // eslint-disable-line react-hooks/exhaustive-deps
  const send = async () => {
    setBusy(true); setErr("");
    try { await api.post("/auth/signup/send-otp", { email, mobile, icai_no: icai, captcha_id: cap.id, captcha_answer: ans }); setSent(email); setWait(60); }
    catch (e) { setErr(errMsg(e)); } finally { setBusy(false); loadCap(); }
  };
  const verify = async () => {
    setBusy(true); setErr("");
    try { const { data } = await api.post("/auth/signup/verify-otp", { email, otp }); onToken(data.email_token); }
    catch (e) { setErr(errMsg(e)); } finally { setBusy(false); }
  };
  if (token) return <div className="flex items-center gap-2 rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800" data-testid="signup-email-verified"><CheckCircle2 className="h-4 w-4" />{email} verified</div>;
  return (
    <div className="rounded-lg border bg-slate-50 p-4 space-y-3" data-testid="signup-verify-box">
      {!sent ? <>
        <Label>Type the characters in the picture</Label>
        <div className="flex flex-wrap items-center gap-2">
          {cap ? <img src={cap.image} alt="CAPTCHA" className="h-14 rounded border bg-white" data-testid="signup-captcha-image" /> : <div className="h-14 w-[200px] rounded border bg-white" />}
          <button type="button" onClick={loadCap} className="rounded-md p-2 text-slate-500 hover:bg-white hover:text-slate-800 transition-colors" title="New picture" data-testid="signup-captcha-refresh"><RefreshCw className="h-4 w-4" /></button>
          <Input className="h-11 w-36 font-mono uppercase tracking-widest" maxLength={6} value={ans} onChange={(e) => setAns(e.target.value)} data-testid="signup-captcha-input" />
          <Button type="button" disabled={busy || !email || ans.length < 5 || !cap} onClick={send} data-testid="signup-send-otp-button">{busy && <Loader2 className="h-4 w-4 animate-spin mr-1" />}Send code to email</Button>
        </div>
      </> : <>
        <Label>Enter the 6-digit code sent to {sent}</Label>
        <div className="flex flex-wrap items-center gap-2">
          <Input className="h-11 w-40 font-mono text-lg tracking-[0.4em]" inputMode="numeric" maxLength={6} value={otp} onChange={(e) => setOtp(e.target.value.replace(/\D/g, ""))} data-testid="signup-otp-input" />
          <Button type="button" disabled={busy || otp.length !== 6} onClick={verify} data-testid="signup-verify-otp-button">{busy && <Loader2 className="h-4 w-4 animate-spin mr-1" />}Verify</Button>
          <button type="button" disabled={wait > 0} onClick={() => { setSent(""); setOtp(""); }} className="text-sm text-primary disabled:text-slate-400 hover:underline" data-testid="signup-resend-otp">{wait > 0 ? `Resend in ${wait}s` : "Resend / change email"}</button>
        </div>
        <p className="text-xs text-slate-500">The code expires in 10 minutes. Check your spam folder too.</p>
      </>}
      {err && <div className="text-sm text-red-600" data-testid="signup-verify-error">{err}</div>}
    </div>
  );
};
