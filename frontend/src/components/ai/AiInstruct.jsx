import { useState } from "react";
import { toast } from "sonner";
import { Sparkles, Trash2 } from "lucide-react";
import { api, errMsg } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/industry/common";

const EXAMPLES = ["Treat all transactions of ABC Ltd. as purchases.", "Classify bank charges under bank expenses.", "Create a separate ledger for each customer.",
  "Correct all entries wrongly classified as expenses.", "Suggest year-end adjustments: outstanding and prepaid expenses."];

export const AiInstruct = ({ bid, ro, history, rules, cost, onChange }) => {
  const [text, setText] = useState("");
  const [remember, setRemember] = useState(false);
  const [busy, setBusy] = useState(false);
  const send = async () => {
    setBusy(true);
    try {
      const { data } = await api.post(`/ca/clients/${bid}/ai/instruct`, { text, remember });
      toast.success(`Done: ${data.changes.length} change(s)`);
      setText(""); setRemember(false); onChange();
    } catch (e) { toast.error(errMsg(e)); } finally { setBusy(false); }
  };
  const delRule = async (r) => { try { await api.delete(`/ca/clients/${bid}/ai/rules/${r.id}`); onChange(); } catch (e) { toast.error(errMsg(e)); } };
  return (
    <div className="grid gap-4 lg:grid-cols-5">
      <Card className="lg:col-span-2 space-y-3" data-testid="ai-instruct-card">
        <div className="font-semibold flex items-center gap-2"><Sparkles className="h-4 w-4 text-primary" />Tell the AI what to change</div>
        <textarea className="w-full min-h-[110px] rounded-md border p-3 text-sm" placeholder="e.g. Treat all transactions of ABC Ltd. as purchases." value={text} onChange={(e) => setText(e.target.value)} disabled={ro} data-testid="ai-instruct-input" />
        <div className="flex flex-wrap gap-1.5">{EXAMPLES.map((x, i) => <button key={x} onClick={() => setText(x)} disabled={ro} className="rounded-full bg-slate-100 px-2.5 py-1 text-xs text-slate-700 hover:bg-slate-200" data-testid={`ai-example-${i}`}>{x}</button>)}</div>
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={remember} onChange={(e) => setRemember(e.target.checked)} data-testid="ai-instruct-remember" />Remember for this client's future documents</label>
        <Button onClick={send} disabled={ro || busy || text.trim().length < 3} data-testid="ai-instruct-send">{busy ? "AI is working..." : `Apply (${cost} credits)`}</Button>
        <p className="text-xs text-slate-500">The AI only changes entries that are not yet posted, and ledger names or groups. Posted entries must be reversed first.</p>
        {rules?.length > 0 && <div data-testid="ai-rules"><div className="text-xs uppercase text-slate-500 mb-1">Standing rules</div>
          <ul className="space-y-1 text-sm">{rules.map((r) => <li key={r.id} className="flex items-start gap-2"><span className="flex-1">{r.text}</span>{!ro && <button onClick={() => delRule(r)} className="text-red-600" data-testid={`ai-rule-delete-${r.id}`}><Trash2 className="h-4 w-4" /></button>}</li>)}</ul></div>}
      </Card>
      <Card className="lg:col-span-3 space-y-3" data-testid="ai-instruct-history">
        <div className="font-semibold">What the AI did</div>
        {!history?.length ? <div className="text-sm text-slate-500">No instructions yet.</div> : history.map((h) =>
          <div key={h.id} className="rounded-lg border p-3 text-sm space-y-1" data-testid={`ai-instruction-${h.id}`}>
            <div className="font-medium">“{h.text}”</div><div className="text-slate-700 whitespace-pre-line">{h.explanation}</div>
            {h.changes?.length > 0 && <ul className="list-disc pl-5 text-xs text-slate-600">{h.changes.map((c, i) => <li key={i}>{c}</li>)}</ul>}
            {h.questions?.length > 0 && <ul className="list-disc pl-5 text-xs text-amber-800">{h.questions.map((q, i) => <li key={i}>{q}</li>)}</ul>}
            <div className="text-[11px] text-slate-400">{h.by} · {new Date(h.at).toLocaleString("en-IN")} · {h.credits} credits</div>
          </div>)}
      </Card>
    </div>
  );
};
