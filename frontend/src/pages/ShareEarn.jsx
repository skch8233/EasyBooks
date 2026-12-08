import { useCallback, useEffect, useState } from "react";
import QRCode from "qrcode";
import { ExternalLink, Gift } from "lucide-react";
import { api, errMsg } from "@/lib/api";
import { OFFLINE } from "@/lib/offline";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { ReferCard } from "@/components/share/ReferCard";
import { BankRedeem } from "@/components/share/BankRedeem";
import { ReferralList, WalletHistory } from "@/components/share/History";

const ONLINE = "https://hannusoft.com";
const Head = () => (
  <div><h1 className="font-heading text-3xl font-extrabold tracking-tight flex items-center gap-3"><Gift className="h-7 w-7 text-emerald-600" />Share & Earn</h1>
    <p className="text-slate-500 mt-1">Refer new paid subscribers and earn 100 credits worth ₹1,000 for every successful referral. 1 credit = ₹10.</p></div>
);

const Stats = ({ s, v }) => (
  <div className="grid grid-cols-2 gap-3 md:grid-cols-4" data-testid="se-stats">
    {[["Total referrals", s.total, "total"], ["Successful (paid)", s.successful, "successful"], ["Pending", s.pending, "pending"], ["Credits earned", s.earned_credits, "earned"],
      ["Amount earned", `₹${(s.earned_amount).toLocaleString("en-IN")}`, "amount"], ["Redeemed credits", s.redeemed_credits, "redeemed"], ["Locked in payouts", s.locked_credits, "locked"],
      ["Available credits", s.available_credits, "available"]].map(([l, val, k]) =>
      <div key={k} className={`rounded-xl border px-4 py-3 ${k === "available" ? "border-emerald-300 bg-emerald-50" : "bg-white"}`}><div className="text-xs uppercase text-slate-500">{l}</div>
        <div className="font-mono text-2xl font-bold" data-testid={`se-stat-${k}`}>{val}</div>{k === "available" && <div className="text-xs text-emerald-700">= ₹{(Math.max(val, 0) * v).toLocaleString("en-IN")}</div>}</div>)}
  </div>
);

const OfflineShare = () => {
  const [code, setCode] = useState(() => localStorage.getItem("eb_ref_code") || "");
  const [qr, setQr] = useState(null);
  const link = code ? `${ONLINE}/signup?ref=${code}` : "";
  useEffect(() => { if (link) QRCode.toDataURL(link, { width: 220, margin: 1 }).then(setQr); else setQr(null); }, [link]);
  return (
    <div className="space-y-6" data-testid="share-earn-offline">
      <Head />
      <div className="rounded-2xl border bg-white p-6 space-y-4 max-w-2xl">
        <p className="text-sm text-slate-600">The offline software works on its own, so your wallet lives online. Enter the referral code shown in your online account to show its QR here.</p>
        <div className="flex gap-2"><Input className="w-48 font-mono uppercase" maxLength={10} value={code} onChange={(e) => { const c = e.target.value.toUpperCase().replace(/[^A-Z0-9]/g, ""); setCode(c); localStorage.setItem("eb_ref_code", c); }} data-testid="se-offline-code-input" /></div>
        {qr && <img src={qr} alt="Referral QR" className="h-48 w-48 rounded-lg border" data-testid="se-offline-qr" />}
        {link && <code className="block text-sm" data-testid="se-offline-link">{link}</code>}
        <a href={`${ONLINE}/share-earn`} target="_blank" rel="noopener noreferrer"><Button data-testid="se-offline-open-wallet"><ExternalLink className="h-4 w-4 mr-1" />Open my online wallet</Button></a>
      </div>
    </div>
  );
};

export default function ShareEarn() {
  const [d, setD] = useState(null);
  const [err, setErr] = useState("");
  const load = useCallback(() => api.get("/share-earn").then((r) => setD(r.data)).catch((e) => setErr(errMsg(e))), []);
  useEffect(() => { if (!OFFLINE) load(); }, [load]);
  if (OFFLINE) return <OfflineShare />;
  return (
    <div className="space-y-6" data-testid="share-earn-page">
      <Head />
      {err && <div className="text-red-600">{err}</div>}
      {!d && !err && <div className="text-slate-500">Loading...</div>}
      {d && !d.eligible && <div className="rounded-2xl border border-amber-200 bg-amber-50 p-6 text-amber-900" data-testid="se-not-eligible">{d.reason}</div>}
      {d?.eligible && <>
        <div className="text-xs text-slate-500" data-testid="se-member-no">Membership ID {d.member_no}</div>
        <ReferCard code={d.code} link={d.link} />
        <Stats s={d.stats} v={d.credit_value} />
        <BankRedeem d={d} reload={load} />
        <ReferralList rows={d.referrals} />
        <WalletHistory txns={d.txns} claims={d.claims} />
        <p className="text-xs text-slate-500">Rewards follow strict rules: only a new membership's first paid subscription counts; trials, the 5-year free plan, extra companies, clients or installations earn nothing; refunded or disputed payments reverse the reward; self-referrals are blocked. Credits can't be edited by anyone except through these events.</p>
      </>}
    </div>
  );
}
