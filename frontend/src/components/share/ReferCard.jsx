import { useEffect, useState } from "react";
import QRCode from "qrcode";
import { toast } from "sonner";
import { Copy, Mail, MessageCircle, Share2, Download } from "lucide-react";
import { Button } from "@/components/ui/button";

const MSG = (link) => `I use EASYTALLY BOOKS for accounting, GST and final accounts. Start your 30-day free trial with my referral link: ${link}`;

export const ReferCard = ({ code, link }) => {
  const [qr, setQr] = useState(null);
  useEffect(() => { if (link) QRCode.toDataURL(link, { width: 240, margin: 1 }).then(setQr); }, [link]);
  const copy = (t, what) => navigator.clipboard.writeText(t).then(() => toast.success(`${what} copied`)).catch(() => toast.error("Copy failed"));
  const enc = encodeURIComponent;
  const share = [
    ["WhatsApp", MessageCircle, `https://wa.me/?text=${enc(MSG(link))}`, "whatsapp"],
    ["Email", Mail, `mailto:?subject=${enc("Try EASYTALLY BOOKS")}&body=${enc(MSG(link))}`, "email"],
    ["LinkedIn", Share2, `https://www.linkedin.com/sharing/share-offsite/?url=${enc(link)}`, "linkedin"],
    ["Facebook", Share2, `https://www.facebook.com/sharer/sharer.php?u=${enc(link)}`, "facebook"],
    ["X", Share2, `https://twitter.com/intent/tweet?text=${enc(MSG(link))}`, "x"],
  ];
  return (
    <div className="grid gap-6 rounded-2xl border bg-white p-6 md:grid-cols-[1fr_auto]" data-testid="se-refer-card">
      <div className="space-y-4 min-w-0">
        <div><div className="text-xs font-semibold uppercase tracking-wider text-slate-500">Your referral code</div>
          <div className="mt-1 flex items-center gap-2"><span className="font-mono text-3xl font-bold tracking-widest text-emerald-700" data-testid="se-code">{code}</span>
            <Button size="sm" variant="ghost" onClick={() => copy(code, "Code")} data-testid="se-copy-code"><Copy className="h-4 w-4" /></Button></div></div>
        <div><div className="text-xs font-semibold uppercase tracking-wider text-slate-500">Your referral link</div>
          <div className="mt-1 flex items-center gap-2"><code className="truncate rounded bg-slate-100 px-2 py-1.5 text-sm" data-testid="se-link">{link}</code>
            <Button size="sm" onClick={() => copy(link, "Link")} data-testid="se-copy-link"><Copy className="h-4 w-4 mr-1" />Copy link</Button></div></div>
        <div className="flex flex-wrap gap-2">{share.map(([l, I, href, k]) =>
          <a key={k} href={href} target="_blank" rel="noopener noreferrer" data-testid={`se-share-${k}`}
            className="inline-flex items-center gap-1.5 rounded-full border px-3 py-1.5 text-sm font-medium transition-colors hover:border-emerald-500 hover:text-emerald-700"><I className="h-4 w-4" />{l}</a>)}</div>
        <p className="text-xs text-slate-500">You earn 100 credits (₹1,000) when someone you refer buys and activates a paid plan, online or offline. Free trials and the CA 5-year free plan earn nothing.</p>
      </div>
      {qr && <div className="text-center"><img src={qr} alt="Referral QR code" className="h-48 w-48 rounded-lg border" data-testid="se-qr" />
        <a href={qr} download={`referral-${code}.png`} className="mt-2 inline-flex items-center gap-1 text-xs text-primary hover:underline" data-testid="se-qr-download"><Download className="h-3.5 w-3.5" />Download QR</a></div>}
    </div>
  );
};
