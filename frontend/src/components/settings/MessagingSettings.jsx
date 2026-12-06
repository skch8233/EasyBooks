import { useEffect, useState } from "react";
import { toast } from "sonner";
import { Mail, MessageCircle, CheckCircle2, Send, Trash2 } from "lucide-react";
import { api, errMsg } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

const PRESETS = {
  gmail: { host: "smtp.gmail.com", port: 587, security: "starttls", help: "Gmail: turn on 2-Step Verification, then create an App password at myaccount.google.com/apppasswords." },
  outlook: { host: "smtp-mail.outlook.com", port: 587, security: "starttls", help: "Outlook.com: smtp-mail.outlook.com. Microsoft 365 work mailboxes: smtp.office365.com (SMTP AUTH must be allowed by your admin)." },
  zoho: { host: "smtp.zoho.in", port: 465, security: "ssl", help: "Zoho: enable two-factor login and create an application-specific password. Use smtp.zoho.com outside India." },
  other: { host: "", port: 587, security: "starttls", help: "Any email provider: use the SMTP server, port and security shown by your provider." },
};
const sel = "h-10 w-full rounded-md border bg-white px-3 text-sm";
const F = ({ l, children }) => <div className="space-y-1.5"><Label>{l}</Label>{children}</div>;

const Status = ({ a, kind }) => a?.needs_reconnect ? <div className="text-sm text-red-600" data-testid={`${kind}-status`}>Saved details can no longer be read on this server (the encryption key changed). Please enter them again and save.</div> : a ? <div className="flex flex-wrap items-center gap-2 text-sm" data-testid={`${kind}-status`}>
  <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 px-2.5 py-0.5 font-semibold text-emerald-700"><CheckCircle2 className="h-4 w-4" />Connected</span>
  <span className="text-slate-500">by {a.updated_by} · {new Date(a.updated_at).toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short", timeZone: "Asia/Kolkata" })} IST</span>
  {a.last_test && <span className={a.last_test.ok ? "text-emerald-700" : "text-red-600"} data-testid={`${kind}-last-test`}>Last test: {a.last_test.ok ? "sent" : a.last_test.error}</span>}
</div> : <div className="text-sm text-slate-500" data-testid={`${kind}-status`}>Not connected · sharing uses one-tap {kind === "email" ? "mail app" : "WhatsApp"} links and schedules cannot send {kind === "email" ? "email" : "WhatsApp"} automatically.</div>;

const TestBox = ({ kind, enabled, placeholder, onDone }) => {
  const [to, setTo] = useState("");
  const [busy, setBusy] = useState(false);
  const go = async () => {
    setBusy(true);
    try { const { data } = await api.post(`/messaging/${kind}/test`, { to }); toast.success(data.message); } catch (e) { toast.error(errMsg(e)); } finally { setBusy(false); onDone(); }
  };
  return <div className="flex flex-wrap items-end gap-2 border-t pt-4">
    <F l={kind === "email" ? "Send a test email to" : "Send a test WhatsApp to"}><Input className="w-72" value={to} onChange={(e) => setTo(e.target.value)} placeholder={placeholder} data-testid={`${kind}-test-to`} /></F>
    <Button variant="outline" disabled={!enabled || busy || to.trim().length < 5} onClick={go} data-testid={`${kind}-test-button`}><Send className="h-4 w-4 mr-1" />{busy ? "Sending..." : kind === "email" ? "Send test email" : "Send test message"}</Button>
  </div>;
};

const EmailCard = ({ a, edit, reload }) => {
  const v = a?.view;
  const [f, setF] = useState(null);
  useEffect(() => { setF(v ? { ...v, password: "" } : { provider: "gmail", ...PRESETS.gmail, username: "", password: "", from_email: "", from_name: "" }); }, [a]); // eslint-disable-line react-hooks/exhaustive-deps
  if (!f) return null;
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  const prov = (p) => setF({ ...f, provider: p, host: PRESETS[p].host, port: PRESETS[p].port, security: PRESETS[p].security });
  const save = async () => {
    try { await api.put("/messaging/email", { ...f, port: Number(f.port), username: f.username || f.from_email }); toast.success("Email account saved"); reload(); } catch (e) { toast.error(errMsg(e)); }
  };
  const remove = async () => { if (!window.confirm("Disconnect this email account?")) return; try { await api.delete("/messaging/email"); toast.success("Email disconnected"); reload(); } catch (e) { toast.error(errMsg(e)); } };
  return <div className="rounded-xl border bg-white p-6 space-y-4" data-testid="email-account-card">
    <div className="flex items-start gap-3"><Mail className="h-6 w-6 text-sky-600 mt-0.5" /><div className="mr-auto"><h2 className="font-heading text-lg font-bold">Your email account</h2>
      <p className="text-sm text-slate-500">Reports and messages to your clients go from your own mailbox. System emails (password reset, licence keys) still come from EASYTALLY BOOKS.</p></div>
      {a && edit && <Button size="sm" variant="ghost" className="text-red-600" onClick={remove} data-testid="email-disconnect"><Trash2 className="h-4 w-4 mr-1" />Disconnect</Button>}</div>
    <Status a={a} kind="email" />
    {edit ? <>
      <div className="grid gap-4 md:grid-cols-3">
        <F l="Provider"><select className={sel} value={f.provider} onChange={(e) => prov(e.target.value)} data-testid="email-provider"><option value="gmail">Gmail</option><option value="outlook">Outlook / Microsoft 365</option><option value="zoho">Zoho Mail</option><option value="other">Other (SMTP)</option></select></F>
        <F l="SMTP server"><Input value={f.host} onChange={set("host")} placeholder="smtp.example.com" data-testid="email-host" /></F>
        <div className="grid grid-cols-2 gap-2"><F l="Port"><Input type="number" value={f.port} onChange={set("port")} data-testid="email-port" /></F>
          <F l="Security"><select className={sel} value={f.security} onChange={set("security")} data-testid="email-security"><option value="starttls">STARTTLS</option><option value="ssl">SSL</option></select></F></div>
        <F l="From email"><Input value={f.from_email} onChange={set("from_email")} placeholder="accounts@yourfirm.in" data-testid="email-from" /></F>
        <F l="From name"><Input value={f.from_name} onChange={set("from_name")} placeholder="Your firm name" data-testid="email-from-name" /></F>
        <F l="Login username"><Input value={f.username} onChange={set("username")} placeholder="Usually the same as the from email" data-testid="email-username" /></F>
        <F l={v ? `App password (saved ${v.password}, leave blank to keep)` : "App password"}><Input type="password" autoComplete="new-password" value={f.password} onChange={set("password")} data-testid="email-password" /></F>
      </div>
      <p className="text-xs text-slate-500" data-testid="email-help">{PRESETS[f.provider].help}</p>
      <Button onClick={save} data-testid="email-save">Save email account</Button>
      <TestBox kind="email" enabled={!!a} placeholder="you@example.com" onDone={reload} />
    </> : v && <p className="text-sm text-slate-600" data-testid="email-summary">{v.from_email} via {v.host}:{v.port}. Only your business admin can change it.</p>}
  </div>;
};

const WaCard = ({ a, edit, reload }) => {
  const v = a?.view;
  const [f, setF] = useState(null);
  useEffect(() => { setF({ provider: v?.provider || "twilio", account_sid: "", auth_token: "", from_number: v?.from_number || "", phone_number_id: v?.phone_number_id || "", access_token: "", graph_version: v?.graph_version || "v21.0" }); }, [a]); // eslint-disable-line react-hooks/exhaustive-deps
  if (!f) return null;
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  const keep = (k) => v && v.provider === f.provider && v[k] ? ` (saved ${v[k]}, leave blank to keep)` : "";
  const save = async () => { try { await api.put("/messaging/whatsapp", f); toast.success("WhatsApp account saved"); reload(); } catch (e) { toast.error(errMsg(e)); } };
  const remove = async () => { if (!window.confirm("Disconnect this WhatsApp account?")) return; try { await api.delete("/messaging/whatsapp"); toast.success("WhatsApp disconnected"); reload(); } catch (e) { toast.error(errMsg(e)); } };
  return <div className="rounded-xl border bg-white p-6 space-y-4" data-testid="whatsapp-account-card">
    <div className="flex items-start gap-3"><MessageCircle className="h-6 w-6 text-emerald-600 mt-0.5" /><div className="mr-auto"><h2 className="font-heading text-lg font-bold">Your WhatsApp Business account</h2>
      <p className="text-sm text-slate-500">Connect your own Twilio or Meta WhatsApp Cloud API account to send reports automatically. Business-initiated messages outside the 24-hour window may need an approved template on your account.</p></div>
      {a && edit && <Button size="sm" variant="ghost" className="text-red-600" onClick={remove} data-testid="whatsapp-disconnect"><Trash2 className="h-4 w-4 mr-1" />Disconnect</Button>}</div>
    <Status a={a} kind="whatsapp" />
    {edit ? <>
      <div className="grid gap-4 md:grid-cols-3">
        <F l="Provider"><select className={sel} value={f.provider} onChange={set("provider")} data-testid="whatsapp-provider"><option value="twilio">Twilio</option><option value="meta">Meta WhatsApp Cloud API</option></select></F>
        {f.provider === "twilio" ? <>
          <F l={`Account SID${keep("account_sid")}`}><Input value={f.account_sid} onChange={set("account_sid")} placeholder="AC..." data-testid="whatsapp-account-sid" /></F>
          <F l={`Auth Token${keep("auth_token")}`}><Input type="password" autoComplete="new-password" value={f.auth_token} onChange={set("auth_token")} data-testid="whatsapp-auth-token" /></F>
          <F l="WhatsApp sender number"><Input value={f.from_number} onChange={set("from_number")} placeholder="+14155238886" data-testid="whatsapp-from" /></F>
        </> : <>
          <F l="Phone Number ID"><Input value={f.phone_number_id} onChange={set("phone_number_id")} placeholder="From WhatsApp Manager > API setup" data-testid="whatsapp-phone-id" /></F>
          <F l={`Access token${keep("access_token")}`}><Input type="password" autoComplete="new-password" value={f.access_token} onChange={set("access_token")} data-testid="whatsapp-access-token" /></F>
          <F l="Graph API version"><Input value={f.graph_version} onChange={set("graph_version")} data-testid="whatsapp-graph-version" /></F>
        </>}
      </div>
      <Button onClick={save} data-testid="whatsapp-save">Save WhatsApp account</Button>
      <TestBox kind="whatsapp" enabled={!!a} placeholder="98xxxxxxxx or +91..." onDone={reload} />
    </> : v && <p className="text-sm text-slate-600" data-testid="whatsapp-summary">{v.provider === "twilio" ? `Twilio · ${v.from_number}` : `Meta Cloud API · ${v.phone_number_id}`}. Only your business admin can change it.</p>}
  </div>;
};

export const MessagingSettings = () => {
  const [d, setD] = useState(null);
  const load = () => api.get("/messaging/accounts").then((r) => setD(r.data)).catch((e) => toast.error(errMsg(e)));
  useEffect(() => { load(); }, []);
  if (!d) return <div className="text-slate-500">Loading...</div>;
  return <div className="space-y-5 max-w-5xl" data-testid="messaging-settings">
    {!d.available && <div className="rounded-lg border border-amber-300 bg-amber-50 p-3 text-sm text-amber-800" data-testid="messaging-unavailable">{d.notice}</div>}
    <p className="text-sm text-slate-600">Passwords and tokens are stored encrypted for this business and are never shown again in full. Invoices, payment reminders and client reports are sent from these accounts; if one is not connected, sharing opens WhatsApp or your mail app for one-tap sending.</p>
    <EmailCard a={d.email} edit={d.can_edit && d.available} reload={load} />
    <WaCard a={d.whatsapp} edit={d.can_edit && d.available} reload={load} />
  </div>;
};
