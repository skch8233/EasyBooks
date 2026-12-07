import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { amt, dmy } from "@/lib/format";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";

const Sel = ({ value, onChange, list, testid, blank }) => (
  <select value={value} onChange={(e) => onChange(e.target.value)} className="w-full rounded-md border bg-white px-3 py-2 text-sm" data-testid={testid}>
    <option value="">{blank}</option>{list.map((l) => <option key={l.id} value={l.id}>{l.name}{l.gstin ? ` (${l.gstin})` : ""}</option>)}</select>
);

export const BookDialog = ({ base, r, onClose, call }) => {
  const p = r.portal;
  const [ls, setLs] = useState([]);
  const [party, setParty] = useState("");
  const [acc, setAcc] = useState("");
  useEffect(() => { api.get(`${base}/ledgers`).then((x) => { setLs(x.data); setParty(x.data.find((l) => l.gstin === p.gstin && l.group === "sundry_creditors")?.id || ""); }); }, [base, p.gstin]);
  const send = async () => { await call("propose", { key: r.key, action: "book", party_ledger_id: party || null, account_ledger_id: acc }, "Sent for approval"); onClose(); };
  return (
    <Dialog open onOpenChange={onClose}>
      <DialogContent data-testid="recon-book-dialog">
        <DialogHeader><DialogTitle>Book {p.type === "inv" ? "purchase bill" : "debit note"} {p.num}</DialogTitle></DialogHeader>
        <p className="text-sm text-slate-500">{p.name} · {dmy(p.date)} · taxable ₹ {amt(p.taxable)} · tax ₹ {amt(p.tax)}. It goes to Approvals and posts only after an admin approves.</p>
        <div className="space-y-1.5"><Label>Supplier ledger</Label><Sel value={party} onChange={setParty} list={ls.filter((l) => l.group === "sundry_creditors")} testid="recon-book-party" blank={`Create new: ${p.name || p.gstin}`} /></div>
        <div className="space-y-1.5"><Label>Purchase / expense ledger</Label><Sel value={acc} onChange={setAcc} list={ls.filter((l) => l.group !== "sundry_creditors")} testid="recon-book-account" blank="Choose..." /></div>
        <div className="flex justify-end gap-2"><Button variant="outline" onClick={onClose}>Cancel</Button><Button disabled={!acc} onClick={send} data-testid="recon-book-send">Send for approval</Button></div>
      </DialogContent>
    </Dialog>
  );
};
