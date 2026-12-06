import { useState } from "react";
import { toast } from "sonner";
import { Send } from "lucide-react";
import { api, errMsg } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";

const waDigits = (p) => { const d = (p || "").replace(/\D/g, "").replace(/^0+/, ""); return d.length === 10 ? `91${d}` : d; };

export const SendReportDialog = ({ bid, q, meta, title, onClose, onSent }) => {
  const [channel, setChannel] = useState("email");
  const [to, setTo] = useState(meta.client.email || "");
  const [fmt, setFmt] = useState("pdf");
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const own = meta.sender[channel];
  const pick = (c) => { setChannel(c); setTo(c === "email" ? meta.client.email || "" : meta.client.phone || ""); };
  const send = async () => {
    const w = !own && channel === "whatsapp" ? window.open("about:blank", "_blank") : null;
    setBusy(true);
    try {
      const { data } = await api.post(`/ca/clients/${bid}/reports/send`, { ...q, fmt, channel, to, note }, { timeout: 120000 });
      if (data.mode === "one_tap") {
        if (channel === "email") window.location.href = `mailto:${to}?subject=${encodeURIComponent(data.subject)}&body=${encodeURIComponent(data.text)}`;
        else { const u = `https://wa.me/${waDigits(to)}?text=${encodeURIComponent(data.text)}`; if (w) w.location.href = u; else window.open(u, "_blank"); }
        toast.success("Opened for one-tap sharing - the message includes a download link");
      } else toast.success(data.message);
      onSent(); onClose();
    } catch (e) { if (w) w.close(); toast.error(errMsg(e)); } finally { setBusy(false); }
  };
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent data-testid="send-report-dialog">
        <DialogHeader><DialogTitle>Send {title}</DialogTitle></DialogHeader>
        <div className="flex gap-2">{["email", "whatsapp"].map((c) => <Button key={c} size="sm" variant={channel === c ? "default" : "outline"} onClick={() => pick(c)} data-testid={`send-channel-${c}`}>{c === "email" ? "Email" : "WhatsApp"}</Button>)}</div>
        <p className={`text-xs ${own ? "text-emerald-700" : "text-amber-700"}`} data-testid="send-mode-note">
          {own ? `Sends automatically from ${meta.sender.name || "your firm"}'s own ${channel === "email" ? "email" : "WhatsApp"} account.`
            : `Your ${channel === "email" ? "email" : "WhatsApp"} is not connected (Settings > Email & WhatsApp). This opens ${channel === "email" ? "your mail app" : "WhatsApp"} with the message and a download link - one tap to send.`}</p>
        <div className="space-y-1.5"><Label>{channel === "email" ? "Email address" : "WhatsApp number"}</Label><Input value={to} onChange={(e) => setTo(e.target.value)} placeholder={channel === "email" ? "client@example.com" : "98xxxxxxxx"} data-testid="send-to" /></div>
        <div className="space-y-1.5"><Label>Format</Label><select className="h-10 w-full rounded-md border bg-white px-3 text-sm" value={fmt} onChange={(e) => setFmt(e.target.value)} data-testid="send-format"><option value="pdf">PDF</option><option value="xlsx">Excel</option></select></div>
        <div className="space-y-1.5"><Label>Note (optional)</Label><Textarea rows={2} value={note} onChange={(e) => setNote(e.target.value)} data-testid="send-note" /></div>
        <DialogFooter><Button variant="ghost" onClick={onClose} data-testid="send-cancel">Cancel</Button>
          <Button disabled={busy || to.trim().length < 5} onClick={send} data-testid="send-confirm"><Send className="h-4 w-4 mr-1" />{busy ? "Sending..." : own ? "Send now" : "Open to send"}</Button></DialogFooter>
      </DialogContent>
    </Dialog>
  );
};
