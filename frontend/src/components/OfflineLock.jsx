import { useEffect, useState } from "react";
import { toast } from "sonner";
import { BookMarked, Copy, Loader2, Lock, LockOpen } from "lucide-react";
import { api, errMsg } from "@/lib/api";
import { useApp } from "@/context/AppContext";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

const Field = ({ id, label, ...p }) => (
  <div className="space-y-1.5"><Label htmlFor={id}>{label}</Label><Input id={id} className="h-11" data-testid={id} {...p} /></div>
);

const Err = ({ msg }) => msg ? <div className="rounded-md bg-red-50 border border-red-200 px-4 py-3 text-sm text-red-700" data-testid="lock-error">{msg}</div> : null;

export const RecoveryCode = ({ code, onDone }) => (
  <div className="rounded-xl border-2 border-amber-300 bg-amber-50 p-5 space-y-3" data-testid="recovery-code-box">
    <div className="font-semibold text-amber-900">Write down your recovery code now</div>
    <div className="font-mono text-2xl font-bold tracking-widest text-slate-900" data-testid="recovery-code-value">{code}</div>
    <p className="text-sm text-amber-900">If you forget the password, you need this code (and your licence key, if activated) to set a new one. It is shown only once and works without internet.</p>
    <div className="flex gap-2">
      <Button variant="outline" onClick={() => navigator.clipboard?.writeText(code).then(() => toast.success("Copied"))} data-testid="recovery-code-copy"><Copy className="h-4 w-4 mr-1" /> Copy</Button>
      <Button onClick={onDone} data-testid="recovery-code-done">I have saved it</Button>
    </div>
  </div>
);

const ForgotOffline = ({ back }) => {
  const [f, setF] = useState({ licence_key: "", recovery_code: "", new_password: "", confirm: "" });
  const [needKey, setNeedKey] = useState(true);
  const [code, setCode] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => { api.get("/offline/password").then((r) => setNeedKey(r.data.needs_licence_key)).catch(() => {}); }, []);
  const set = (k) => (e) => setF({ ...f, [k]: k === "licence_key" || k === "recovery_code" ? e.target.value.toUpperCase() : e.target.value });
  const submit = async (e) => {
    e.preventDefault(); setErr("");
    if (f.new_password !== f.confirm) return setErr("The two passwords do not match");
    setBusy(true);
    try { setCode((await api.post("/offline/password/reset", f)).data.recovery_code); } catch (x) { setErr(errMsg(x)); } finally { setBusy(false); }
  };
  if (code) return <div className="space-y-4"><p className="text-sm text-emerald-700 font-medium" data-testid="offline-reset-done">Password changed. Your old recovery code no longer works.</p><RecoveryCode code={code} onDone={back} /></div>;
  return (
    <form onSubmit={submit} className="space-y-4" data-testid="offline-forgot-form">
      <p className="text-sm text-slate-500">Set a new password with {needKey ? "your licence key and " : ""}the recovery code you saved when the password was switched on. No internet needed.</p>
      {needKey && <Field id="offline-forgot-key" label="Licence key" placeholder="EB-XXXX-XXXX-XXXX-XXXX" className="h-11 font-mono" value={f.licence_key} onChange={set("licence_key")} required />}
      <Field id="offline-forgot-code" label="Recovery code" placeholder="XXXX-XXXX-XXXX-XXXX" className="h-11 font-mono" value={f.recovery_code} onChange={set("recovery_code")} required />
      <Field id="offline-forgot-new" label="New password" type="password" value={f.new_password} onChange={set("new_password")} required />
      <Field id="offline-forgot-confirm" label="Confirm new password" type="password" value={f.confirm} onChange={set("confirm")} required />
      <Err msg={err} />
      <div className="flex gap-2"><Button type="submit" disabled={busy} data-testid="offline-forgot-submit">{busy && <Loader2 className="h-4 w-4 animate-spin mr-2" />}Set new password</Button>
        <Button type="button" variant="ghost" onClick={back} data-testid="offline-forgot-back">Back</Button></div>
    </form>
  );
};

export const OfflineUnlock = () => {
  const { unlock } = useApp();
  const [pw, setPw] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const [forgot, setForgot] = useState(false);
  const submit = async (e) => {
    e.preventDefault(); setBusy(true); setErr("");
    try { await unlock(pw); } catch (x) { setErr(errMsg(x)); setPw(""); } finally { setBusy(false); }
  };
  return (
    <div className="min-h-screen flex items-center justify-center bg-slate-50 p-6">
      <div className="w-full max-w-md rounded-2xl border bg-white p-8 shadow-sm" data-testid="offline-unlock-page">
        <div className="flex items-center gap-2 mb-6"><div className="h-9 w-9 rounded-lg bg-emerald-500 flex items-center justify-center"><BookMarked className="h-5 w-5 text-white" /></div>
          <span className="font-heading text-lg font-extrabold">EASYTALLY BOOKS</span></div>
        <h1 className="font-heading text-2xl font-bold flex items-center gap-2"><Lock className="h-5 w-5" /> {forgot ? "Forgot password" : "Enter password"}</h1>
        <div className="mt-6">{forgot ? <ForgotOffline back={() => setForgot(false)} /> :
          <form onSubmit={submit} className="space-y-4">
            <Field id="offline-unlock-password" label="Password" type="password" autoFocus value={pw} onChange={(e) => setPw(e.target.value)} required />
            <Err msg={err} />
            <Button type="submit" disabled={busy} className="w-full h-11" data-testid="offline-unlock-submit">{busy && <Loader2 className="h-4 w-4 animate-spin mr-2" />}Open books</Button>
            <button type="button" className="text-sm text-primary font-medium hover:underline" onClick={() => setForgot(true)} data-testid="offline-forgot-link">Forgot password?</button>
          </form>}</div>
      </div>
    </div>
  );
};

export const OfflinePasswordCard = () => {
  const [st, setSt] = useState(null);
  const [mode, setMode] = useState("");
  const [f, setF] = useState({ current_password: "", new_password: "", confirm: "" });
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const load = () => api.get("/offline/password").then((r) => setSt(r.data)).catch(() => {});
  useEffect(() => { load(); }, []);
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  const close = () => { setMode(""); setErr(""); setF({ current_password: "", new_password: "", confirm: "" }); };
  const submit = async (e) => {
    e.preventDefault(); setErr("");
    if (mode !== "off" && f.new_password !== f.confirm) return setErr("The two passwords do not match");
    setBusy(true);
    try {
      if (mode === "off") { await api.post("/offline/password/off", f); toast.success("Start-up password switched off"); }
      else setCode((await api.post("/offline/password", f)).data.recovery_code);
      close(); load();
    } catch (x) { setErr(errMsg(x)); } finally { setBusy(false); }
  };
  if (!st) return null;
  return (
    <div className="rounded-xl border bg-white p-6 space-y-4" data-testid="offline-password-card">
      <div className="flex flex-wrap items-center gap-3">
        {st.enabled ? <Lock className="h-5 w-5 text-emerald-700" /> : <LockOpen className="h-5 w-5 text-slate-400" />}
        <div className="flex-1"><div className="font-semibold">Start-up password</div>
          <div className="text-sm text-slate-500" data-testid="offline-password-status">{st.enabled ? "On: EASYTALLY BOOKS asks for this password each time it opens." : "Off: EASYTALLY BOOKS opens straight to your books."}</div></div>
        {!mode && !code && (st.enabled ? <div className="flex gap-2">
          <Button variant="outline" onClick={() => setMode("change")} data-testid="offline-password-change">Change</Button>
          <Button variant="outline" onClick={() => setMode("off")} data-testid="offline-password-off">Switch off</Button></div>
          : <Button onClick={() => setMode("on")} data-testid="offline-password-on">Switch on</Button>)}
      </div>
      {code && <RecoveryCode code={code} onDone={() => setCode("")} />}
      {mode && <form onSubmit={submit} className="grid gap-3 sm:grid-cols-2" data-testid="offline-password-form">
        {st.enabled && <Field id="offline-pw-current" label="Current password" type="password" value={f.current_password} onChange={set("current_password")} required />}
        {mode !== "off" && <><Field id="offline-pw-new" label="New password" type="password" value={f.new_password} onChange={set("new_password")} required />
          <Field id="offline-pw-confirm" label="Confirm new password" type="password" value={f.confirm} onChange={set("confirm")} required /></>}
        <div className="sm:col-span-2 space-y-3"><Err msg={err} />
          <div className="flex gap-2"><Button type="submit" disabled={busy} data-testid="offline-pw-save">{busy && <Loader2 className="h-4 w-4 animate-spin mr-2" />}{mode === "off" ? "Switch off" : "Save password"}</Button>
            <Button type="button" variant="ghost" onClick={close} data-testid="offline-pw-cancel">Cancel</Button></div></div>
      </form>}
    </div>
  );
};
