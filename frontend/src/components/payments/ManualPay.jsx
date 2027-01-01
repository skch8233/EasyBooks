import { useEffect, useState } from "react";
import axios from "axios";
import QRCode from "qrcode";
import { toast } from "sonner";
import { Copy } from "lucide-react";
import { api, errMsg } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;
let cache = null;
export const usePayInfo = () => {
  const [d, setD] = useState(cache);
  useEffect(() => { if (!cache) axios.get(`${API}/public/payment-details`).then((r) => { cache = r.data; setD(r.data); }).catch(() => {}); }, []);
  return d;
};

const Row = ({ l, v, testid }) => (
  <div className="flex items-start justify-between gap-3 border-b py-1.5 text-sm"><span className="shrink-0 text-slate-500">{l}</span>
    <span className="flex min-w-0 items-center gap-1 text-right font-medium" data-testid={testid}><span className="break-all">{v}</span><button type="button" className="shrink-0" onClick={() => { navigator.clipboard?.writeText(v); toast.success("Copied"); }} aria-label={`Copy ${l}`}><Copy className="h-3.5 w-3.5 text-slate-400" /></button></span></div>
);

// Company bank + UPI details with a fresh UPI QR (amount filled in when known)
export const PaymentDetails = ({ amount, note = "EASYTALLY BOOKS" }) => {
  const d = usePayInfo();
  const [qr, setQr] = useState("");
  useEffect(() => {
    if (!d) return;
    const link = `upi://pay?pa=${encodeURIComponent(d.upi_id)}&pn=${encodeURIComponent(d.holder)}${amount ? `&am=${Number(amount).toFixed(2)}` : ""}&cu=INR&tn=${encodeURIComponent(note.slice(0, 50))}`;
    QRCode.toDataURL(link, { width: 220, margin: 1 }).then(setQr);
  }, [d, amount, note]);
  if (!d) return null;
  return (
    <div className="grid gap-5 rounded-xl border bg-white p-5 lg:grid-cols-[auto_1fr]" data-testid="payment-details">
      <div className="flex flex-wrap justify-center gap-4">
        <div className="text-center"><img src="/pay/yesbank-upi-qr.jpg" alt="Official YES BANK UPI QR of Hannusoft Private Limited" className="mx-auto h-[260px] w-auto rounded-md border" data-testid="payment-official-qr" /><div className="mt-1 text-xs text-slate-500">Official YES BANK QR</div></div>
        {qr && amount && <div className="text-center"><img src={qr} alt="UPI QR code with amount" className="mx-auto h-[180px] w-[180px]" data-testid="payment-upi-qr" /><div className="mt-1 max-w-[180px] text-xs text-slate-500">Or scan to pay Rs {Number(amount).toLocaleString("en-IN")} (amount filled in)</div></div>}
      </div>
      <div>
        <div className="mb-2 font-heading font-bold">Pay to {d.holder}</div>
        <Row l="UPI ID" v={d.upi_id} testid="payment-upi-id" /><Row l="Bank" v={d.bank} testid="payment-bank" /><Row l="Account no." v={d.account_no} testid="payment-account" />
        <Row l="IFSC" v={d.ifsc} testid="payment-ifsc" /><Row l="Account type" v={d.account_type} testid="payment-type" />
        <div className="pt-1.5 text-xs text-slate-500" data-testid="payment-branch">Branch: {d.branch}</div>
      </div>
    </div>
  );
};

// After paying, the customer sends the UTR; Super Admin verifies it and activates the plan or key
const shrink = (file) => new Promise((res) => {
  if (!file.type.startsWith("image/") || file.size < 400 * 1024) return res(file);
  const img = new Image();
  img.onload = () => {
    const k = Math.min(1, 1600 / Math.max(img.width, img.height));
    const c = document.createElement("canvas"); c.width = img.width * k; c.height = img.height * k;
    c.getContext("2d").drawImage(img, 0, 0, c.width, c.height);
    c.toBlob((b) => res(b ? new File([b], "proof.jpg", { type: "image/jpeg" }) : file), "image/jpeg", 0.8);
  };
  img.onerror = () => res(file);
  img.src = URL.createObjectURL(file);
});

export const ManualPayForm = ({ kind, plan, years = 1, buyer, amount, onDone }) => {
  const [f, setF] = useState({ method: "UPI", utr: "", paid_on: "" });
  const [busy, setBusy] = useState(false);
  const [proof, setProof] = useState(null);
  const [fileKey, setFileKey] = useState(0);
  const send = async () => {
    setBusy(true);
    try {
      const body = { kind, plan, years, ...f, ...(buyer || {}) };
      const { data } = kind !== "offline" ? await api.post("/payments/manual", body) : await axios.post(`${API}/public/payments/manual`, body);
      let note = "";
      if (proof) {
        const fd = new FormData(); fd.append("token", data.proof_token); fd.append("file", await shrink(proof));
        try { await axios.post(`${API}/public/payments/manual/${data.id}/proof`, fd); } catch (e) { note = ` Screenshot not saved: ${errMsg(e)}`; }
      }
      toast.success(`Payment details sent. We will verify and activate within one working day.${note}`); setF({ method: "UPI", utr: "", paid_on: "" }); setProof(null); setFileKey((k) => k + 1); onDone?.();
    } catch (e) { toast.error(errMsg(e)); } finally { setBusy(false); }
  };
  return (
    <div className="space-y-3 rounded-xl border bg-slate-50 p-4" data-testid="manual-pay-form">
      <div className="text-sm font-semibold">Paid already? Send us the reference{amount ? ` (amount Rs ${Number(amount).toLocaleString("en-IN")})` : ""}</div>
      <div className="grid gap-3 sm:grid-cols-[140px_1fr_auto]">
        <div className="space-y-1"><Label className="text-xs">Paid by</Label><select className="h-10 w-full rounded-md border bg-white px-2 text-sm" value={f.method} onChange={(e) => setF({ ...f, method: e.target.value })} data-testid="manual-pay-method">{["UPI", "NEFT", "RTGS", "IMPS"].map((m) => <option key={m}>{m}</option>)}</select></div>
        <div className="space-y-1"><Label className="text-xs">UTR / UPI reference number</Label><Input value={f.utr} onChange={(e) => setF({ ...f, utr: e.target.value })} placeholder="e.g. 412345678901" data-testid="manual-pay-utr" /></div>
        <div className="space-y-1 sm:col-span-3"><Label className="text-xs">Payment screenshot (optional, JPG/PNG/PDF up to 5 MB)</Label><input key={fileKey} type="file" accept="image/*,application/pdf" className="block w-full max-w-full text-sm" onChange={(e) => setProof(e.target.files?.[0] || null)} data-testid="manual-pay-proof" /></div>
        <div className="flex items-end"><Button onClick={send} disabled={busy || !plan || f.utr.trim().length < 6} data-testid="manual-pay-submit">Send for verification</Button></div>
      </div>
    </div>
  );
};
