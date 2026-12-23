import { useEffect, useState } from "react";
import { WifiOff } from "lucide-react";

// Shown on top of every screen while the phone or PC has no internet
export const NetStatus = () => {
  const [off, setOff] = useState(typeof navigator !== "undefined" && navigator.onLine === false);
  useEffect(() => {
    const on = () => setOff(false), down = () => setOff(true);
    window.addEventListener("online", on); window.addEventListener("offline", down);
    return () => { window.removeEventListener("online", on); window.removeEventListener("offline", down); };
  }, []);
  if (!off) return null;
  return (
    <div className="fixed inset-x-0 top-0 z-[100] flex items-center justify-center gap-2 bg-slate-900 px-4 py-2.5 text-sm text-white shadow-lg" role="status" data-testid="no-internet-banner">
      <WifiOff className="h-4 w-4 shrink-0" />No internet connection. Your books will open again as soon as you are back online. Nothing saved is lost.
    </div>
  );
};

// An app installed from a test (preview) link stops opening when that link sleeps; point people to the real site
export const TestLinkNotice = () => {
  const standalone = typeof window !== "undefined" && (window.matchMedia?.("(display-mode: standalone)").matches || window.navigator.standalone);
  if (!standalone || !/\.preview\.emergentagent\.com$/.test(window.location.hostname)) return null;
  return (
    <div className="fixed inset-x-0 bottom-0 z-[100] bg-amber-100 px-4 py-3 text-sm text-amber-900 shadow-lg" data-testid="test-link-notice">
      This app was installed from a test link and may stop opening. Remove it, then open <b>hannusoft.com</b> in Chrome and choose <b>Install app</b>.
    </div>
  );
};
