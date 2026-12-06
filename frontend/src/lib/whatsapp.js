import { api } from "@/lib/api";

const digits = (p) => {
  const d = (p || "").replace(/\D/g, "").replace(/^0+/, "");
  if (d.length === 10) return `91${d}`;
  return d.length >= 11 ? d : "";
};

// Sends from the business's own connected account; otherwise opens WhatsApp / mail app for one-tap sending.
async function deliver(path, channel) {
  const w = channel === "whatsapp" ? window.open("about:blank", "_blank") : null;
  try {
    const { data } = await api.post(path, { channel }, { timeout: 60000 });
    if (data.mode === "sent") { if (w) w.close(); return data; }
    const url = channel === "whatsapp" ? `https://wa.me/${digits(data.phone || data.to)}?text=${encodeURIComponent(data.text)}`
      : `mailto:${data.to || ""}?subject=${encodeURIComponent(data.subject)}&body=${encodeURIComponent(data.text.replace(/\*/g, ""))}`;
    if (w) w.location.href = url;
    else window.location.href = url;
    return data;
  } catch (e) {
    if (w) w.close();
    throw e;
  }
}

export const sendReminder = (ledgerId, channel = "whatsapp") => deliver(`/reminders/${ledgerId}/send`, channel);
export const shareInvoice = (v, channel = "whatsapp") => deliver(`/vouchers/${v.id}/share`, channel);
export const doneMessage = (d, who) => d.mode === "sent" ? `Sent to ${who} by ${d.channel === "email" ? "email" : "WhatsApp"} from your own account (${d.to})`
  : `Opened ${d.channel === "email" ? "your mail app" : "WhatsApp"} for ${who} - tap send`;
