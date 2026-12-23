import { useEffect, useState } from "react";
import QRCode from "qrcode";
import { Apple, Smartphone } from "lucide-react";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";

// The install prompt fires once per page load, so keep it at module level for every button instance
let deferred = null;
const subs = new Set();
const notify = () => subs.forEach((f) => f());
if (typeof window !== "undefined") {
  window.addEventListener("beforeinstallprompt", (e) => { e.preventDefault(); deferred = e; notify(); });
  window.addEventListener("appinstalled", () => { deferred = null; try { localStorage.setItem("eb_app_installed", "1"); } catch { /* ignore */ } notify(); });
}

const UA = typeof navigator !== "undefined" ? navigator.userAgent : "";
const IS_IOS = /iPhone|iPad|iPod/i.test(UA);
const IS_ANDROID = /Android/i.test(UA);
const installed = () => window.matchMedia?.("(display-mode: standalone)").matches || window.navigator.standalone || ((IS_IOS || IS_ANDROID) && localStorage.getItem("eb_app_installed") === "1");

const ANDROID_STEPS = <>Open <b>hannusoft.com</b> in <b>Chrome</b>, tap the <b>⋮</b> menu (top right), then <b>Install app</b> (or <b>Add to Home screen</b>).</>;
const IOS_STEPS = <>Open <b>hannusoft.com</b> in <b>Safari</b>, tap the <b>Share</b> button, then <b>Add to Home Screen</b>, then <b>Add</b>.</>;

const QrHelp = () => {
  const [qr, setQr] = useState("");
  useEffect(() => { QRCode.toDataURL(window.location.origin, { width: 200, margin: 1 }).then(setQr); }, []);
  return (
    <div className="space-y-4" data-testid="download-app-qr-help">
      <div className="flex justify-center">{qr && <img src={qr} alt="QR code for the EASYTALLY BOOKS website" className="h-44 w-44 rounded-lg border bg-white p-1" data-testid="download-app-qr" />}</div>
      <p className="text-center text-sm text-slate-600">Scan with your phone camera to open the website, then:</p>
      <div className="space-y-2 text-sm text-slate-700">
        <p className="rounded-lg bg-slate-50 p-3" data-testid="download-app-android-steps"><b className="text-slate-900">Android:</b> {ANDROID_STEPS}</p>
        <p className="rounded-lg bg-slate-50 p-3" data-testid="download-app-ios-steps"><b className="text-slate-900">iPhone:</b> {IOS_STEPS}</p>
      </div>
    </div>
  );
};

export const DownloadAppButtons = ({ testid = "download-app", className = "", label = "" }) => {
  const [, force] = useState(0);
  const [open, setOpen] = useState(null);
  useEffect(() => { const f = () => force((n) => n + 1); subs.add(f); return () => subs.delete(f); }, []);
  if (installed()) return null;
  const android = async () => {
    if (deferred) {
      const p = deferred; deferred = null;
      try {
        await p.prompt();
        const r = await p.userChoice;
        if (r.outcome === "accepted") { try { localStorage.setItem("eb_app_installed", "1"); } catch { /* ignore */ } notify(); return; }
      } catch { /* prompt already used */ }
      notify();
      return setOpen("android");
    }
    setOpen(IS_ANDROID ? "android" : "qr");
  };
  const iphone = () => setOpen(IS_IOS ? "ios" : "qr");
  const btn = "inline-flex h-12 items-center gap-2 rounded-full border border-slate-200 bg-white px-5 text-sm font-semibold text-slate-900 shadow-sm transition-colors hover:bg-slate-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-emerald-500";
  return (
    <div className={className}>
    {label && <div className="mb-2 text-sm font-semibold text-white" data-testid={`${testid}-label`}>{label}</div>}
    <div className="flex flex-wrap gap-2" data-testid={testid}>
      <button type="button" onClick={android} className={btn} data-testid={`${testid}-android`}><Smartphone className="h-5 w-5 text-emerald-600" />Download for Android</button>
      <button type="button" onClick={iphone} className={btn} data-testid={`${testid}-iphone`}><Apple className="h-5 w-5" />Download for iPhone</button>
      <Dialog open={!!open} onOpenChange={(v) => !v && setOpen(null)}>
        <DialogContent className="max-w-[calc(100vw-2rem)] bg-white sm:max-w-md" data-testid={`${testid}-dialog`}>
          <DialogHeader>
            <DialogTitle>Install EASYTALLY BOOKS on your phone</DialogTitle>
            <DialogDescription>Free to install from our website. It opens like an app from your home screen.</DialogDescription>
          </DialogHeader>
          {open === "qr" && <QrHelp />}
          {open === "android" && <p className="rounded-lg bg-slate-50 p-3 text-sm text-slate-700" data-testid={`${testid}-android-steps`}>{ANDROID_STEPS}</p>}
          {open === "ios" && <p className="rounded-lg bg-slate-50 p-3 text-sm text-slate-700" data-testid={`${testid}-ios-steps`}>{IOS_STEPS}</p>}
        </DialogContent>
      </Dialog>
    </div>
    </div>
  );
};
