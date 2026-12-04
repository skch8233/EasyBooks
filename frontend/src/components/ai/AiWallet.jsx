import { useState } from "react";
import { toast } from "sonner";
import { Coins, Plus } from "lucide-react";
import { api, errMsg } from "@/lib/api";
import { useApp } from "@/context/AppContext";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { loadRazorpay, money } from "@/components/ai/common";

const TopUp = ({ w, open, onClose, onDone }) => {
  const { user } = useApp();
  const [busy, setBusy] = useState("");
  const buy = async (p) => {
    setBusy(p.key);
    try {
      if (!(await loadRazorpay())) throw new Error("Could not load Razorpay checkout. Check your internet connection.");
      const { data: o } = await api.post("/ai/topup/order", { pack: p.key });
      new window.Razorpay({ key: o.key_id, amount: o.amount, currency: "INR", order_id: o.order_id, name: "EASYTALLY BOOKS", description: `${p.credits} AI credits`,
        prefill: { name: user?.name, email: user?.email }, theme: { color: "#1E3A8A" }, modal: { ondismiss: () => setBusy("") },
        handler: async (res) => { try { await api.post("/ai/topup/verify", res); toast.success(`${p.credits} credits added`); onDone(); onClose(); } catch (e) { toast.error(errMsg(e)); } setBusy(""); },
      }).open();
    } catch (e) { toast.error(errMsg(e)); setBusy(""); }
  };
  return (
    <Dialog open={open} onOpenChange={(o) => !o && onClose()}>
      <DialogContent data-testid="ai-topup-dialog">
        <DialogHeader><DialogTitle>Top up AI credits</DialogTitle></DialogHeader>
        <p className="text-sm text-slate-600">1 credit reads 1 page ({w.settings.credits_per_page} per page). Each AI instruction uses {w.settings.instruction_credits} credits. A typical client is about 100 pages a year.</p>
        <div className="grid gap-3 sm:grid-cols-2">
          {w.settings.packs.map((p) => <div key={p.key} className="rounded-lg border p-4 space-y-2" data-testid={`ai-pack-${p.key}`}>
            <div className="font-heading text-2xl font-bold">{p.credits.toLocaleString("en-IN")} credits</div>
            <div className="text-sm">₹{money(p.price)} + GST = <b>₹{money(p.total)}</b></div>
            <Button className="w-full" disabled={!w.payments_enabled || !!busy} onClick={() => buy(p)} data-testid={`ai-pack-buy-${p.key}`}>{busy === p.key ? "Opening..." : "Pay online"}</Button>
          </div>)}
        </div>
        {!w.payments_enabled && <div className="rounded-md border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-800" data-testid="ai-topup-offline">Online top-up is not switched on yet. Pay by bank transfer or cash and support will add the credits to your firm.</div>}
      </DialogContent>
    </Dialog>
  );
};

export const AiWallet = ({ w, reload, used }) => {
  const [open, setOpen] = useState(false);
  const canTop = w?.can_topup;
  if (!w) return null;
  const low = w.balance < 20;
  return (
    <div className={`flex flex-wrap items-center gap-4 rounded-xl border px-5 py-3 ${low ? "border-amber-300 bg-amber-50" : "bg-white"}`} data-testid="ai-wallet">
      <Coins className="h-5 w-5 text-amber-600" />
      <div><div className="text-[11px] uppercase tracking-wide text-slate-500" data-testid="ai-firm-name">AI credits · {w.firm_name || "your firm"}</div><div className="num text-xl font-semibold" data-testid="ai-balance">{money(w.balance).replace(".00", "")}</div></div>
      <div className="text-sm text-slate-600" data-testid="ai-used-client">Used for this client: <b className="num">{money(used || 0).replace(".00", "")}</b></div>
      {low && <div className="text-sm text-amber-800">Balance is low - AI work stops when credits run out.</div>}
      <div className="text-xs text-slate-500 basis-full sm:basis-auto" data-testid="ai-topup-where">Credits are shared by all of {w.firm_name || "your firm"}'s clients. {canTop
        ? (w.payments_enabled ? "Top up here, or" : "Online top-up is coming soon -") + " pay by bank/cash and support adds them."
        : "Ask your firm's admin to top up."}</div>
      {canTop && <Button size="sm" className="ml-auto" onClick={() => setOpen(true)} data-testid="ai-topup-button"><Plus className="h-4 w-4 mr-1" />Top up</Button>}
      <TopUp w={w} open={open} onClose={() => setOpen(false)} onDone={reload} />
    </div>
  );
};
