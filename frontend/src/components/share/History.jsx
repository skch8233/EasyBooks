import { dmy } from "@/lib/format";

export const CLAIM_LABEL = { submitted: "Submitted", verification_pending: "Verification Pending", under_review: "Under Review", approved: "Approved", payment_processing: "Payment Processing",
  paid: "Paid Successfully", rejected: "Rejected", payment_failed: "Payment Failed", overdue: "Overdue" };
export const claimTone = (s) => (s === "paid" ? "bg-emerald-50 text-emerald-700" : ["rejected", "payment_failed", "overdue"].includes(s) ? "bg-red-50 text-red-700" : "bg-amber-50 text-amber-700");
const REF = { pending: ["Signed up - waiting for paid plan", "bg-amber-50 text-amber-700"], converted: ["Paid - rewarded", "bg-emerald-50 text-emerald-700"], reversed: ["Refunded - reversed", "bg-red-50 text-red-700"] };
const TXN = { referral_reward: "Referral reward", reward_reversal: "Reward reversed", redeem_lock: "Payout requested", redeem_release: "Credits restored", redeem_paid: "Payout paid" };

const Box = ({ title, testid, children }) => (
  <div className="rounded-2xl border bg-white" data-testid={testid}><h2 className="border-b px-5 py-3 font-heading text-lg font-bold">{title}</h2><div className="overflow-x-auto">{children}</div></div>
);
const Empty = ({ n, text }) => <tr><td colSpan={n} className="py-6 text-center text-sm text-slate-500">{text}</td></tr>;

export const ReferralList = ({ rows }) => (
  <Box title="Referral tracking" testid="se-referrals">
    <table className="w-full eb-table"><thead><tr><th>Referred</th><th>Channel</th><th>Joined</th><th>Status</th></tr></thead>
      <tbody>{!rows.length && <Empty n={4} text="No referrals yet. Share your link to get started." />}
        {rows.map((r, i) => <tr key={i}><td><div className="font-medium">{r.referred_name || "-"}</div><div className="text-xs text-slate-500">{r.referred_email}</div></td>
          <td className="capitalize text-sm">{r.channel}</td><td className="text-sm">{dmy(r.created_at)}</td>
          <td><span className={`rounded-full px-2 py-0.5 text-xs font-semibold ${REF[r.status][1]}`}>{REF[r.status][0]}</span></td></tr>)}</tbody></table>
  </Box>
);

export const WalletHistory = ({ txns, claims }) => (
  <div className="grid gap-5 lg:grid-cols-2">
    <Box title="Credit wallet history" testid="se-wallet">
      <table className="w-full eb-table"><thead><tr><th>Date</th><th>Entry</th><th className="text-right">Credits</th></tr></thead>
        <tbody>{!txns.length && <Empty n={3} text="No credits yet." />}
          {txns.map((t) => <tr key={t.id}><td className="text-sm whitespace-nowrap">{dmy(t.at)}</td><td><div className="text-sm font-medium">{TXN[t.kind] || t.kind}</div><div className="text-xs text-slate-500">{t.note}</div></td>
            <td className={`text-right font-mono ${t.credits > 0 ? "text-emerald-700" : t.credits < 0 ? "text-red-600" : ""}`}>{t.credits > 0 ? "+" : ""}{t.credits}</td></tr>)}</tbody></table>
    </Box>
    <Box title="Redemption history" testid="se-claims">
      <table className="w-full eb-table"><thead><tr><th>Request</th><th className="text-right">Amount</th><th>Status</th></tr></thead>
        <tbody>{!claims.length && <Empty n={3} text="No redemptions yet." />}
          {claims.map((c) => <tr key={c.id} data-testid={`se-claim-${c.number}`}><td><div className="font-mono text-xs">{c.number}</div><div className="text-xs text-slate-500">{dmy(c.requested_at)} · {c.credits} credits</div></td>
            <td className="text-right font-mono">₹{c.amount.toLocaleString("en-IN")}</td>
            <td><span className={`rounded-full px-2 py-0.5 text-xs font-semibold ${claimTone(c.display_status)}`}>{CLAIM_LABEL[c.display_status]}</span>
              {c.utr && <div className="text-[11px] text-slate-500 mt-1">UTR {c.utr} · {dmy(c.paid_on)}</div>}{c.reject_reason && <div className="text-[11px] text-red-600 mt-1">{c.reject_reason}</div>}</td></tr>)}</tbody></table>
    </Box>
  </div>
);
