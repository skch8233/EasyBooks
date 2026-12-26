import { toast } from "sonner";
import { Mail, MessageCircle } from "lucide-react";
import { Button } from "@/components/ui/button";
import { errMsg } from "@/lib/api";
import { doneMessage, shareInvoice } from "@/lib/whatsapp";

export const WhatsAppButton = ({ voucher, testid = "whatsapp-share-button", compact = false }) => {
  if (!["sales", "credit_note", "debit_note"].includes(voucher?.voucher_type) || voucher.status === "cancelled") return null;
  const share = (channel) => async (e) => {
    e.stopPropagation();
    try { const d = await shareInvoice(voucher, channel); toast.success(doneMessage(d, voucher.party_name || "the customer")); } catch (err) { toast.error(errMsg(err)); }
  };
  const mailId = testid.replace("whatsapp", "email");
  if (compact) {
    return (
      <span className="inline-flex">
        <button onClick={share("whatsapp")} title="Send on WhatsApp" data-testid={testid} className="inline-flex items-center justify-center h-8 w-8 rounded-md text-[#25D366] hover:bg-green-50"><MessageCircle className="h-4 w-4" /></button>
        <button onClick={share("email")} title="Send by email" data-testid={mailId === testid ? `${testid}-email` : mailId} className="inline-flex items-center justify-center h-8 w-8 rounded-md text-sky-600 hover:bg-sky-50"><Mail className="h-4 w-4" /></button>
      </span>
    );
  }
  return (
    <span className="inline-flex gap-2">
      <Button variant="outline" onClick={share("whatsapp")} data-testid={testid} className="text-[#128C7E] border-[#25D366]/50 hover:bg-green-50"><MessageCircle className="h-4 w-4 mr-1" /> WhatsApp</Button>
      <Button variant="outline" onClick={share("email")} data-testid={mailId === testid ? `${testid}-email` : mailId}><Mail className="h-4 w-4 mr-1" /> Email</Button>
    </span>
  );
};
