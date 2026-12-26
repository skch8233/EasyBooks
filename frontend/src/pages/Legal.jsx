import { useState } from "react";
import axios from "axios";
import { toast } from "sonner";
import { CheckCircle2 } from "lucide-react";
import { PublicShell } from "@/components/PublicNav";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { errMsg } from "@/lib/api";

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;
const UPDATED = "23 December 2026";

const Doc = ({ title, testid, children }) => (
  <PublicShell>
    <article className="mx-auto max-w-3xl space-y-6 px-5 py-14 text-slate-700 [&_h2]:pt-4 [&_h2]:font-heading [&_h2]:text-lg [&_h2]:font-bold [&_h2]:text-slate-900 [&_li]:ml-5 [&_li]:list-disc [&_p]:leading-relaxed" data-testid={testid}>
      <header className="space-y-2"><h1 className="font-heading text-4xl font-extrabold tracking-tight text-slate-900 sm:text-5xl">{title}</h1><p className="text-sm text-slate-500">EASYTALLY BOOKS by Hannusoft Private Limited · Last updated {UPDATED}</p></header>
      {children}
    </article>
  </PublicShell>
);

export function Privacy() {
  return (
    <Doc title="Privacy Policy" testid="privacy-page">
      <p>This policy explains what information EASYTALLY BOOKS (the website hannusoft.com, the installable app and the Android app) collects, why, and the choices you have. It is issued by Hannusoft Private Limited, Indirapuram, Ghaziabad, Uttar Pradesh 201012, India, under the Digital Personal Data Protection Act, 2023 and the Information Technology Act, 2000.</p>
      <h2>Information we collect</h2>
      <ul><li>Account details: your name, email, mobile number and password (stored only as a secure hash).</li>
        <li>Business details you enter: business name, address, GSTIN, PAN and bank details.</li>
        <li>Accounting records you create: vouchers, invoices, ledgers, stock, payroll, students, patients and other entries, and files you upload such as bank statements or documents.</li>
        <li>Payment details: plan, amount and payment reference. Card and UPI details are handled by the payment provider; we never see or store your card number.</li>
        <li>Technical data: device and browser type, IP address and sign-in times, used for security and to prevent misuse.</li></ul>
      <h2>How we use it</h2>
      <ul><li>To run the app: keep your books, prepare GST and tax reports, send invoices and reminders you ask for.</li>
        <li>To manage your account, subscription, licences and invoices, and to give support.</li>
        <li>To keep the service secure, prevent fraud and meet legal duties.</li></ul>
      <p>We do not sell your data and we do not show advertising. We do not use your accounting records for marketing.</p>
      <h2>Who we share it with</h2>
      <p>Only with service providers that help us run EASYTALLY BOOKS, under contract and only for that purpose: cloud hosting and secure file storage, email delivery, the payment gateway, and AI providers when you use an AI feature (only the content you send to that feature). We share data with government authorities only when the law requires it.</p>
      <h2>How long we keep it</h2>
      <p>Your account data is kept while your account is active. Accounting records must be kept for 8 years under Indian law (Companies Act, 2013 s.128; CGST Act, 2017 s.36; Income Tax Act). When you delete your account, we remove your access and personal profile, and keep a locked copy of accounting records only for that legal period, after which it is erased.</p>
      <h2>Security</h2>
      <p>Data is encrypted in transit (HTTPS). Access is limited by user roles, every change is recorded in an audit log, and data is backed up.</p>
      <h2>Your rights</h2>
      <p>You can view and correct your data in the app, export your reports, withdraw consent and ask us to delete your account at <a href="/delete-account" className="font-semibold text-emerald-700 underline">hannusoft.com/delete-account</a>. You can also raise a grievance with us; if we do not resolve it, you may approach the Data Protection Board of India.</p>
      <h2>Children</h2>
      <p>EASYTALLY BOOKS is a business app for adults. It is not meant for children under 18.</p>
      <h2>Contact and grievance officer</h2>
      <p>Grievance Officer, Hannusoft Private Limited, Indirapuram, Ghaziabad, Uttar Pradesh 201012. Email <a href="mailto:support@hannusoft.com" className="font-semibold text-emerald-700 underline">support@hannusoft.com</a>. We reply within 7 working days. We may update this policy; the date above shows the latest version.</p>
    </Doc>
  );
}

export function Terms() {
  return (
    <Doc title="Terms of Use" testid="terms-page">
      <p>These terms apply when you use EASYTALLY BOOKS on hannusoft.com, the installable app, the Android app or the offline Windows software, provided by Hannusoft Private Limited ("we"). By creating an account or using the software you accept them.</p>
      <h2>Your account</h2>
      <p>Give correct details and keep your password safe. You are responsible for the users you add and for what is done in your account. You must be 18 or older and use the software only for lawful business purposes.</p>
      <h2>Trial, plans and payment</h2>
      <p>New accounts get a free trial. After that a paid plan is needed; prices and inclusions are shown on the Pricing page and include GST as stated. Plans activate when payment is confirmed. Fees already paid are not refundable unless the law requires it or we say otherwise in writing. Offline licence keys are for the number of computers bought.</p>
      <h2>Your data</h2>
      <p>The records you enter belong to you. You allow us to store and process them only to provide the service, as described in our <a href="/privacy" className="font-semibold text-emerald-700 underline">Privacy Policy</a>. You can export reports at any time. When an account ends, accounting records are kept for the legal retention period and then erased.</p>
      <h2>Tax and accounting outputs</h2>
      <p>Reports, GST returns, tax figures and AI suggestions are tools to help you. Please check them, ideally with your accountant, before filing. You remain responsible for your filings and payments to authorities.</p>
      <h2>Fair use</h2>
      <p>Do not misuse the service: no attempts to break security, overload the system, copy or resell the software, or upload unlawful content. We may suspend accounts that do.</p>
      <h2>Availability and liability</h2>
      <p>We work to keep the service available and your data safe, but cannot promise it will never be interrupted. To the extent the law allows, our total liability is limited to the fees you paid in the 12 months before the claim, and we are not liable for indirect losses.</p>
      <h2>Changes and law</h2>
      <p>We may update these terms and will show the new date above. These terms are governed by the laws of India, and courts at Ghaziabad, Uttar Pradesh have jurisdiction. Questions: <a href="mailto:support@hannusoft.com" className="font-semibold text-emerald-700 underline">support@hannusoft.com</a>.</p>
    </Doc>
  );
}

export function DeleteAccount() {
  const [f, setF] = useState({ name: "", email: "", phone: "", business_name: "", scope: "account_and_data", reason: "" });
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(false);
  const send = async () => {
    setBusy(true);
    try { await axios.post(`${API}/public/delete-account-request`, f); setDone(true); }
    catch (e) { toast.error(errMsg(e)); } finally { setBusy(false); }
  };
  const field = (k, l, type = "text") => <div className="space-y-1"><Label className="text-xs">{l}</Label><Input type={type} value={f[k]} onChange={(e) => setF({ ...f, [k]: e.target.value })} data-testid={`delete-${k}`} /></div>;
  return (
    <Doc title="Delete my account" testid="delete-account-page">
      <p>You can ask us to delete your EASYTALLY BOOKS account and data at any time, from the website or the Android app.</p>
      <h2>How it works</h2>
      <ul><li>Fill in the form below with the email you sign in with. You can also email <a href="mailto:support@hannusoft.com" className="font-semibold text-emerald-700 underline">support@hannusoft.com</a> from that email.</li>
        <li>We confirm the request with you by email or phone, so nobody else can delete your account.</li>
        <li>We complete it within 30 days and email you when it is done.</li></ul>
      <h2>What is deleted and what is kept</h2>
      <ul><li><b>Deleted:</b> your sign-in, profile, users you added, saved settings and uploaded files that are not accounting records.</li>
        <li><b>Kept for 8 years, then erased:</b> accounting records (vouchers, invoices, ledgers and returns) that Indian law requires to be kept (Companies Act s.128, CGST Act s.36, Income Tax Act). They are locked, not used for anything else, and erased after the period.</li>
        <li>Want a copy first? Export your reports (Excel or PDF) from the Reports page before you send the request.</li></ul>
      {done ? (
        <div className="flex items-start gap-3 rounded-xl border border-emerald-200 bg-emerald-50 p-5" data-testid="delete-request-done"><CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0 text-emerald-700" /><p className="text-sm text-emerald-900">Request received. We have sent a confirmation to <b>{f.email}</b> and will contact you to verify it.</p></div>
      ) : (
        <div className="space-y-3 rounded-xl border bg-white p-5" data-testid="delete-request-form">
          <div className="grid gap-3 sm:grid-cols-2">{field("name", "Your name")}{field("email", "Sign-in email", "email")}{field("phone", "Mobile (optional)")}{field("business_name", "Business name (optional)")}</div>
          <div className="space-y-1"><Label className="text-xs">What should we delete?</Label>
            <select className="h-10 w-full rounded-md border bg-white px-2 text-sm" value={f.scope} onChange={(e) => setF({ ...f, scope: e.target.value })} data-testid="delete-scope">
              <option value="account_and_data">My account and all my data (records kept only as the law requires)</option><option value="account">Only my user account (my business data stays with the business owner)</option></select></div>
          <div className="space-y-1"><Label className="text-xs">Reason (optional)</Label><Textarea value={f.reason} onChange={(e) => setF({ ...f, reason: e.target.value })} data-testid="delete-reason" /></div>
          <Button onClick={send} disabled={busy || f.name.trim().length < 2 || !f.email.includes("@")} className="bg-rose-600 hover:bg-rose-700" data-testid="delete-request-submit">Send deletion request</Button>
        </div>
      )}
    </Doc>
  );
}
