import { useEffect, useState } from "react";
import { toast } from "sonner";
import { Lightbulb, Trash2 } from "lucide-react";
import { api, errMsg } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Checkbox } from "@/components/ui/checkbox";

const SIDE = { in: "receipts", out: "payments", both: "all" };

export const InstructionBox = ({ bid, value, onChange }) => {
  const [ex, setEx] = useState([]);
  const [pv, setPv] = useState(null);
  const [saved, setSaved] = useState(false);
  const clear = async () => {
    if (!window.confirm("Clear the saved instructions for this client?")) return;
    try { await api.delete(`/ca/clients/${bid}/bank/instructions`); setSaved(false); onChange({ ...value, text: "" }); toast.success("Saved instructions cleared"); } catch (e) { toast.error(errMsg(e)); }
  };
  useEffect(() => {
    api.get(`/ca/clients/${bid}/bank/instructions`).then((r) => { setEx(r.data.examples); if (r.data.text) { setSaved(true); onChange({ text: r.data.text, save: true }); } }).catch(() => {});
  }, [bid]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    if (!value.text.trim()) { setPv(null); return; }
    const t = setTimeout(() => api.post(`/ca/clients/${bid}/bank/instructions/preview`, { text: value.text }).then((r) => setPv(r.data)).catch(() => {}), 400);
    return () => clearTimeout(t);
  }, [bid, value.text]);
  return (
    <div className="rounded-xl border border-sky-200 bg-sky-50/50 p-4 space-y-2" data-testid="bank-instruction-box">
      <Label className="flex items-center gap-1.5"><Lightbulb className="h-4 w-4 text-sky-600" />4. Instructions for this statement (optional)</Label>
      <p className="text-xs text-slate-600">One instruction per line - how to identify, categorise and reconcile entries. They are applied while reading, before you review. Examples: {ex.map((e) => <code key={e} className="mx-1 rounded bg-white px-1">{e}</code>)}</p>
      <Textarea rows={4} value={value.text} onChange={(e) => onChange({ ...value, text: e.target.value })} placeholder={ex.join("\n")} data-testid="bank-instructions-input" />
      <label className="flex items-center gap-2 text-xs text-slate-600"><Checkbox checked={value.save} onCheckedChange={(v) => onChange({ ...value, save: !!v })} data-testid="bank-instructions-save" />Remember these instructions for this client's next upload</label>
      {saved && <Button type="button" size="sm" variant="ghost" className="h-7 px-2 text-xs text-red-600" onClick={clear} data-testid="bank-instructions-clear"><Trash2 className="h-3 w-3 mr-1" />Clear saved instructions</Button>}
      {pv && <div className="text-xs space-y-0.5" data-testid="bank-instructions-preview">
        {pv.rules.map((r, i) => <div key={i} className="text-emerald-800" data-testid={`instruction-rule-${i}`}>
          {r.action === "ignore" ? `Skip ${SIDE[r.side]} entries containing "${r.keyword}"` : `${SIDE[r.side] === "all" ? "Entries" : SIDE[r.side][0].toUpperCase() + SIDE[r.side].slice(1)} containing "${r.keyword}" → ${r.ledger}${r.group ? ` (${r.group.replace(/_/g, " ")})` : ""}`}</div>)}
        {pv.match_days != null && <div className="text-emerald-800" data-testid="instruction-match-days">Match book entries within {pv.match_days} day(s)</div>}
        {pv.not_understood.map((l, i) => <div key={i} className="text-amber-700" data-testid={`instruction-unclear-${i}`}>Not understood: "{l}" - use the forms shown in the examples</div>)}
      </div>}
    </div>
  );
};
