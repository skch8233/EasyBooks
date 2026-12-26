import { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { toast } from "sonner";
import { AlertTriangle, Check, Loader2, Mic, Plus, RotateCcw, Square, Trash2, Volume2, Wallet, X } from "lucide-react";
import { api, errMsg } from "@/lib/api";
import { amt, dmyTime } from "@/lib/format";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { ManualPayForm, PaymentDetails } from "@/components/payments/ManualPay";

const VTYPES = ["sales", "purchase", "payment", "receipt", "journal", "contra"];
const STATUS = { draft: "Waiting for your approval", awaiting_review: "Waiting for Accountant / Admin", pending_approval: "In approval queue", posted: "Posted", cancelled: "Cancelled", answered: "Answered", refused: "Not allowed", posting: "Posting" };

const useRecorder = (onAudio) => {
  const [rec, setRec] = useState(null);
  const start = async () => {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const mr = new MediaRecorder(stream);
      const chunks = [];
      mr.ondataavailable = (e) => e.data.size && chunks.push(e.data);
      mr.onstop = () => { stream.getTracks().forEach((t) => t.stop()); onAudio(new Blob(chunks, { type: mr.mimeType || "audio/webm" })); };
      mr.start();
      setRec(mr);
      setTimeout(() => mr.state === "recording" && mr.stop(), 60000);
    } catch { toast.error("Allow microphone access to speak, or type your request below."); }
  };
  const stop = () => { rec?.state === "recording" && rec.stop(); setRec(null); };
  return { recording: !!rec, start, stop };
};

const BuyCredits = ({ open, onClose, packs }) => {
  const [pick, setPick] = useState(packs[0]?.key);
  const [q, setQ] = useState(null);
  useEffect(() => { if (pick) api.get("/public/quote", { params: { kind: "ai_credits", plan: pick } }).then((r) => setQ(r.data)).catch(() => setQ(null)); }, [pick]);
  return (
    <Dialog open={open} onOpenChange={(v) => !v && onClose()}>
      <DialogContent className="max-h-[90vh] max-w-[calc(100vw-2rem)] overflow-y-auto sm:max-w-2xl" data-testid="voice-buy-dialog">
        <DialogHeader><DialogTitle>Buy AI credits</DialogTitle><DialogDescription>AI credits are only for Voice Accounting (1 credit per voice command or question). They are separate from Share &amp; Earn referral credits.</DialogDescription></DialogHeader>
        <div className="flex flex-wrap gap-2">{packs.map((p) => <button key={p.key} type="button" onClick={() => setPick(p.key)} data-testid={`voice-pack-${p.key}`}
          className={`rounded-xl border px-4 py-3 text-left ${pick === p.key ? "border-emerald-600 bg-emerald-50" : "bg-white"}`}><div className="font-heading text-lg font-bold">{p.credits.toLocaleString("en-IN")} AI credits</div><div className="text-sm text-slate-600">₹{p.price.toLocaleString("en-IN")} + GST</div></button>)}</div>
        {q && <div className="text-sm" data-testid="voice-pack-quote">Pay <b>₹{q.total.toLocaleString("en-IN")}</b> (₹{q.base.toLocaleString("en-IN")} + GST ₹{q.gst.toLocaleString("en-IN")}). Credits are added after we verify the payment.</div>}
        <PaymentDetails amount={q?.total} note={q ? `EASYTALLY AI ${q.credits}` : undefined} />
        <ManualPayForm kind="ai_credits" plan={pick} amount={q?.total} onDone={onClose} />
      </DialogContent>
    </Dialog>
  );
};

const Line = ({ l, i, set, del, groups }) => (
  <tr data-testid={`voice-line-${i}`} className={l.new ? "bg-amber-50" : ""}>
    <td><Input list="voice-ledgers" className="h-9 min-w-[100px] sm:min-w-[150px]" value={l.ledger} disabled={l.auto} onChange={(e) => set({ ...l, ledger: e.target.value, ledger_id: null })} data-testid={`voice-line-ledger-${i}`} />
      {l.new && <select className="mt-1 h-8 w-full rounded border bg-white px-1 text-xs" value={l.group} onChange={(e) => set({ ...l, group: e.target.value })} data-testid={`voice-line-group-${i}`}><option value="">New ledger - choose group</option>{groups.map((g) => <option key={g.key} value={g.key}>{g.name}</option>)}</select>}</td>
    <td><Input type="number" className="h-9 w-[76px] px-1.5 text-right font-mono sm:w-28 sm:px-3" value={l.debit || ""} disabled={l.auto} onChange={(e) => set({ ...l, debit: Number(e.target.value), credit: 0 })} data-testid={`voice-line-debit-${i}`} /></td>
    <td><Input type="number" className="h-9 w-[76px] px-1.5 text-right font-mono sm:w-28 sm:px-3" value={l.credit || ""} disabled={l.auto} onChange={(e) => set({ ...l, credit: Number(e.target.value), debit: 0 })} data-testid={`voice-line-credit-${i}`} /></td>
    <td>{!l.auto && <button type="button" onClick={del} aria-label="Remove line" data-testid={`voice-line-del-${i}`}><Trash2 className="h-4 w-4 text-slate-400" /></button>}</td>
  </tr>
);

const Items = ({ p, setP }) => (
  <div className="space-y-2">
    <div className="grid gap-2 sm:grid-cols-2">{[["party", "Party"], ["account", p.voucher_type === "sales" ? "Sales ledger" : "Purchase ledger"]].map(([k, l]) =>
      <label key={k} className="space-y-1 text-xs text-slate-500">{l}{p[k]?.new && <span className="ml-1 font-semibold text-amber-700">(new ledger)</span>}<Input list="voice-ledgers" className="h-9" value={p[k]?.ledger || ""} onChange={(e) => setP({ ...p, [k]: { ...p[k], ledger: e.target.value, ledger_id: null } })} data-testid={`voice-${k}`} /></label>)}</div>
    <div className="overflow-x-auto"><table className="eb-table w-full min-w-[560px] text-sm"><thead><tr><th>Item</th><th>Qty</th><th>Rate</th><th>GST %</th><th className="text-right">Amount</th></tr></thead>
      <tbody>{(p.items || []).map((it, i) => <tr key={i} data-testid={`voice-item-${i}`}>{["description", "qty", "rate", "gst_rate"].map((k) =>
        <td key={k}><Input className={`h-9 ${k === "description" ? "min-w-[140px]" : "w-20 text-right font-mono"}`} type={k === "description" ? "text" : "number"} value={it[k] ?? ""}
          onChange={(e) => setP({ ...p, items: p.items.map((x, j) => (j === i ? { ...x, [k]: k === "description" ? e.target.value : Number(e.target.value) } : x)) })} data-testid={`voice-item-${k}-${i}`} /></td>)}
        <td className="text-right font-mono">{amt(it.amount ?? (it.qty || 0) * (it.rate || 0))}</td></tr>)}</tbody></table></div>
  </div>
);

const EntryPreview = ({ s, ledgers, groups, status, onDone }) => {
  const [p, setP] = useState(s.edited || s.proposal);
  const [busy, setBusy] = useState(false);
  const recheck = async (next = p) => { try { setP((await api.post(`/voice/sessions/${s.id}/preview`, { entry: next })).data); } catch (e) { toast.error(errMsg(e)); } };
  const approve = async () => { setBusy(true); try { const { data } = await api.post(`/voice/sessions/${s.id}/approve`, { entry: p }); toast.success(data.message); onDone(); } catch (e) { toast.error(errMsg(e)); recheck(); } finally { setBusy(false); } };
  const cancel = async () => { try { await api.post(`/voice/sessions/${s.id}/cancel`); toast.success("Cancelled, nothing was posted"); onDone(); } catch (e) { toast.error(errMsg(e)); } };
  const itemType = ["sales", "purchase"].includes(p.voucher_type);
  const open = ["draft", "awaiting_review"].includes(s.status);
  const canApprove = s.status === "draft" ? status.can_prepare : status.can_post;
  return (
    <div className="space-y-3" data-testid="voice-entry-preview">
      <div className="grid gap-2 sm:grid-cols-3">
        <label className="space-y-1 text-xs text-slate-500">Voucher type<select className="h-9 w-full rounded-md border bg-white px-2 text-sm capitalize" value={p.voucher_type} onChange={(e) => recheck({ ...p, voucher_type: e.target.value })} data-testid="voice-vtype">{VTYPES.map((v) => <option key={v} value={v}>{v}</option>)}</select></label>
        <label className="space-y-1 text-xs text-slate-500">Date<Input type="date" className="h-9" value={p.date} onChange={(e) => setP({ ...p, date: e.target.value })} data-testid="voice-date" /></label>
        <label className="space-y-1 text-xs text-slate-500">Reference<Input className="h-9" value={p.reference_no || ""} onChange={(e) => setP({ ...p, reference_no: e.target.value })} data-testid="voice-ref" /></label>
      </div>
      {itemType && <Items p={p} setP={setP} />}
      <div className="overflow-x-auto"><table className="eb-table w-full text-sm sm:min-w-[480px] [&_td]:px-1 sm:[&_td]:px-3 [&_th]:px-1 sm:[&_th]:px-3" data-testid="voice-lines"><thead><tr><th>Ledger</th><th className="text-right">Debit</th><th className="text-right">Credit</th><th /></tr></thead>
        <tbody>{p.lines.map((l, i) => <Line key={i} i={i} l={l} groups={groups} set={(x) => setP({ ...p, lines: p.lines.map((y, j) => (j === i ? x : y)) })} del={() => setP({ ...p, lines: p.lines.filter((_, j) => j !== i) })} />)}</tbody>
        <tfoot><tr className="font-semibold"><td>Total {p.balanced ? <span className="ml-2 text-xs text-emerald-700" data-testid="voice-balanced">Balanced</span> : <span className="ml-2 text-xs text-rose-600" data-testid="voice-unbalanced">Not balanced</span>}</td>
          <td className="text-right font-mono" data-testid="voice-total-debit">{amt(p.total_debit)}</td><td className="text-right font-mono" data-testid="voice-total-credit">{amt(p.total_credit)}</td><td /></tr></tfoot></table></div>
      {!itemType && open && <Button size="sm" variant="outline" onClick={() => setP({ ...p, lines: [...p.lines, { ledger: "", debit: 0, credit: 0 }] })} data-testid="voice-add-line"><Plus className="mr-1 h-4 w-4" />Add line</Button>}
      <label className="block space-y-1 text-xs text-slate-500">Narration<Input className="h-9" value={p.narration || ""} onChange={(e) => setP({ ...p, narration: e.target.value })} data-testid="voice-narration" /></label>
      {[...(p.issues || []), ...(p.unclear || []).map((u) => `AI assumed: ${u}`)].length > 0 && <ul className="space-y-1 rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900" data-testid="voice-issues">
        {[...(p.issues || []), ...(p.unclear || []).map((u) => `AI assumed: ${u}`)].map((x) => <li key={x} className="flex gap-2"><AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />{x}</li>)}</ul>}
      {open && <div className="flex flex-wrap gap-2">
        <Button variant="outline" onClick={() => recheck()} data-testid="voice-recheck"><RotateCcw className="mr-1 h-4 w-4" />Re-check</Button>
        {canApprove && <Button onClick={approve} disabled={busy} className="bg-emerald-700 hover:bg-emerald-800" data-testid="voice-approve">{busy ? <Loader2 className="mr-1 h-4 w-4 animate-spin" /> : <Check className="mr-1 h-4 w-4" />}{status.can_post ? "Approve & post" : "Send for approval"}</Button>}
        <Button variant="outline" onClick={cancel} data-testid="voice-cancel"><X className="mr-1 h-4 w-4" />Cancel</Button>
      </div>}
      <datalist id="voice-ledgers">{ledgers.map((l) => <option key={l.id} value={l.name} />)}</datalist>
    </div>
  );
};

const LedgerPreview = ({ s, groups, status, onDone }) => {
  const [l, setL] = useState(s.ledger);
  const approve = async () => { try { toast.success((await api.post(`/voice/sessions/${s.id}/approve`, { entry: l })).data.message); onDone(); } catch (e) { toast.error(errMsg(e)); } };
  const cancel = async () => { await api.post(`/voice/sessions/${s.id}/cancel`).catch(() => {}); onDone(); };
  return (
    <div className="space-y-3" data-testid="voice-ledger-preview">
      <div className="grid gap-2 sm:grid-cols-3">
        <label className="space-y-1 text-xs text-slate-500">Ledger name<Input className="h-9" value={l.name} onChange={(e) => setL({ ...l, name: e.target.value })} data-testid="voice-ledger-name" /></label>
        <label className="space-y-1 text-xs text-slate-500">Group<select className="h-9 w-full rounded-md border bg-white px-2 text-sm" value={l.group} onChange={(e) => setL({ ...l, group: e.target.value })} data-testid="voice-ledger-group"><option value="">Choose</option>{groups.map((g) => <option key={g.key} value={g.key}>{g.name}</option>)}</select></label>
        <label className="space-y-1 text-xs text-slate-500">Opening balance<div className="flex gap-1"><Input type="number" className="h-9" value={l.opening_balance || ""} onChange={(e) => setL({ ...l, opening_balance: Number(e.target.value) })} data-testid="voice-ledger-opening" /><select className="h-9 rounded-md border bg-white px-1 text-sm" value={l.opening_type} onChange={(e) => setL({ ...l, opening_type: e.target.value })}><option>Dr</option><option>Cr</option></select></div></label>
        <label className="space-y-1 text-xs text-slate-500">GSTIN<Input className="h-9" value={l.gstin || ""} onChange={(e) => setL({ ...l, gstin: e.target.value.toUpperCase() })} data-testid="voice-ledger-gstin" /></label>
        <label className="space-y-1 text-xs text-slate-500">Phone<Input className="h-9" value={l.phone || ""} onChange={(e) => setL({ ...l, phone: e.target.value })} data-testid="voice-ledger-phone" /></label>
      </div>
      {s.status === "draft" && <div className="flex gap-2">{status.can_post ? <Button onClick={approve} className="bg-emerald-700 hover:bg-emerald-800" data-testid="voice-approve"><Check className="mr-1 h-4 w-4" />Create ledger</Button> : <p className="text-sm text-slate-500">Only an Accountant or Admin can create ledgers.</p>}<Button variant="outline" onClick={cancel} data-testid="voice-cancel">Cancel</Button></div>}
    </div>
  );
};

const Answer = ({ a }) => (
  <div className="space-y-3" data-testid="voice-answer">
    <div className="flex flex-wrap gap-3">{Object.entries(a.figures || {}).map(([k, v]) => <div key={k} className="rounded-lg border bg-white px-4 py-2"><div className="text-xs text-slate-500">{k}</div><div className="font-mono text-lg font-semibold">₹{amt(Math.abs(v))}{v < 0 ? " Cr" : ""}</div></div>)}</div>
    {a.rows?.length > 0 && <div className="max-h-72 overflow-auto"><table className="eb-table w-full text-sm"><tbody>{a.rows.map((r, i) => <tr key={i}><td>{r.label}</td>{"amount" in r ? <td className="text-right font-mono">{amt(r.amount)}</td> : <><td className="text-right font-mono">{r.debit ? amt(r.debit) : ""}</td><td className="text-right font-mono">{r.credit ? amt(r.credit) : ""}</td></>}</tr>)}</tbody></table></div>}
    {a.link && <Link to={a.link} className="text-sm font-semibold text-primary underline" data-testid="voice-answer-link">Open full {a.title}</Link>}
  </div>
);

const Result = ({ s, status, ledgers, groups, onDone }) => {
  const audio = useRef(null);
  const speak = async () => {
    try { const r = await api.post("/voice/speak", { session_id: s.id }, { responseType: "blob" }); audio.current?.pause(); audio.current = new Audio(URL.createObjectURL(r.data)); await audio.current.play(); }
    catch (e) { toast.error("Could not play the spoken reply"); }
  };
  return (
    <div className="space-y-4 rounded-xl border bg-white p-5" data-testid="voice-result">
      <div className="flex flex-wrap items-start justify-between gap-2"><div><div className="text-xs uppercase tracking-wide text-slate-500">{s.intent === "entry" ? `Proposed ${s.proposal?.voucher_type || ""} entry` : s.intent} · {STATUS[s.status] || s.status}</div><p className="mt-1 font-medium" data-testid="voice-reply">{s.reply}</p></div>
        {s.reply && <Button size="sm" variant="outline" onClick={speak} data-testid="voice-speak"><Volume2 className="mr-1 h-4 w-4" />Speak</Button>}</div>
      {s.proposal && <EntryPreview s={s} status={status} ledgers={ledgers} groups={groups} onDone={onDone} />}
      {s.ledger && <LedgerPreview s={s} status={status} groups={groups} onDone={onDone} />}
      {s.answer && <Answer a={s.answer} />}
      {s.unclear?.length > 0 && <ul className="list-disc pl-5 text-sm text-slate-600">{s.unclear.map((u) => <li key={u}>{u}</li>)}</ul>}
    </div>
  );
};

export default function VoiceAccounting() {
  const [status, setStatus] = useState(null);
  const [err, setErr] = useState("");
  const [text, setText] = useState("");
  const [lang, setLang] = useState("");
  const [stage, setStage] = useState("");
  const [cur, setCur] = useState(null);
  const [hist, setHist] = useState([]);
  const [ledgers, setLedgers] = useState([]);
  const [groups, setGroups] = useState([]);
  const [buy, setBuy] = useState(false);
  const load = useCallback(() => {
    api.get("/voice/status").then((r) => setStatus(r.data)).catch((e) => setErr(errMsg(e)));
    api.get("/voice/sessions").then((r) => setHist(r.data)).catch(() => {});
  }, []);
  useEffect(() => { load(); api.get("/ledgers").then((r) => setLedgers(r.data)).catch(() => {}); api.get("/groups").then((r) => setGroups(r.data)).catch(() => {}); }, [load]);
  const onAudio = async (blob) => {
    setStage("transcribing");
    const fd = new FormData(); fd.append("audio", blob, "recording.webm"); fd.append("language", lang);
    try { const { data } = await api.post("/voice/stt", fd); if (!data.text) toast.error("Didn't catch that. Please speak again."); else setText(data.text); }
    catch (e) { toast.error(errMsg(e)); } finally { setStage(""); }
  };
  const { recording, start, stop } = useRecorder(onAudio);
  const ask = async () => {
    setStage("thinking");
    try { const { data } = await api.post("/voice/ask", { text, language: lang }); setCur(data); setStatus((s) => ({ ...s, balance: data.balance })); load(); }
    catch (e) { toast.error(errMsg(e)); if (e?.response?.status === 402) load(); } finally { setStage(""); }
  };
  if (err) return <div className="rounded-xl border bg-white p-6 text-sm" data-testid="voice-unavailable">{err}</div>;
  if (!status) return <div className="p-6 text-sm text-slate-500">Loading…</div>;
  const empty = status.balance < status.per_command;
  return (
    <div className="space-y-6" data-testid="voice-page">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div><h1 className="font-heading text-3xl font-bold tracking-tight sm:text-4xl">Voice Accounting</h1><p className="text-sm text-slate-500">Speak in Hindi or English. The AI prepares the entry, you check and approve. Nothing posts without approval.</p></div>
        <div className="flex items-center gap-2">
          <div className="flex items-center gap-2 rounded-full border bg-white px-4 py-2 text-sm" data-testid="voice-credit-balance"><Wallet className="h-4 w-4 text-emerald-700" /><b>{amt(status.balance).replace(".00", "")}</b> AI credits</div>
          {status.role === "admin" && <Button variant="outline" onClick={() => setBuy(true)} data-testid="voice-buy-button">Buy AI credits</Button>}
        </div>
      </div>
      <div className="space-y-3 rounded-xl border bg-white p-5">
        <div className="flex flex-wrap items-center gap-3">
          {empty ? <Button size="lg" onClick={() => (status.role === "admin" ? setBuy(true) : toast.error("Ask your Admin to buy AI credits"))} data-testid="voice-mic-buy">Buy AI credits</Button>
            : <button type="button" onClick={recording ? stop : start} disabled={!!stage} data-testid="voice-mic-button" aria-label={recording ? "Stop" : "Speak"}
              className={`flex h-16 w-16 items-center justify-center rounded-full text-white shadow-lg transition-colors ${recording ? "animate-pulse bg-rose-600" : "bg-emerald-700 hover:bg-emerald-800"} disabled:opacity-60`}>{recording ? <Square className="h-6 w-6" /> : <Mic className="h-7 w-7" />}</button>}
          <div className="text-sm text-slate-600" data-testid="voice-stage">{recording ? "Listening… tap to stop" : stage === "transcribing" ? "Writing down what you said…" : stage === "thinking" ? "Preparing…" : `Tap the mic and speak. ${status.per_command} credit per command.`}</div>
          <select className="ml-auto h-9 rounded-md border bg-white px-2 text-sm" value={lang} onChange={(e) => setLang(e.target.value)} data-testid="voice-language"><option value="">Hindi / English (auto)</option><option value="hi">हिंदी</option><option value="en">English</option></select>
        </div>
        <Textarea rows={2} placeholder='e.g. "Sharma Traders ko 10 kurti 500 rupaye ki 5% GST pe becha" or "What is my cash balance?"' value={text} onChange={(e) => setText(e.target.value)} data-testid="voice-transcript" />
        <div className="flex flex-wrap gap-2"><Button onClick={ask} disabled={!!stage || text.trim().length < 2 || empty} data-testid="voice-ask-button">{stage === "thinking" && <Loader2 className="mr-1 h-4 w-4 animate-spin" />}Prepare</Button>
          {!status.can_prepare && <span className="self-center text-xs text-slate-500">Your role can ask questions only.</span>}</div>
      </div>
      {cur && <Result key={cur.id} s={cur} status={status} ledgers={ledgers} groups={groups} onDone={() => { setCur(null); load(); api.get("/ledgers").then((r) => setLedgers(r.data)).catch(() => {}); }} />}
      <div className="rounded-xl border bg-white p-5" data-testid="voice-history">
        <h2 className="mb-3 font-heading text-lg font-bold">Voice history &amp; audit trail</h2>
        <div className="overflow-x-auto"><table className="eb-table w-full min-w-[720px] text-sm"><thead><tr><th>When</th><th>By</th><th>Said</th><th>Result</th><th>Credits</th><th /></tr></thead>
          <tbody>{hist.map((h) => <tr key={h.id} data-testid={`voice-hist-${h.id}`}><td className="text-xs">{dmyTime(h.created_at)}</td><td className="text-xs">{h.user_name}{h.approved_by ? <div className="text-slate-500">approved: {h.approved_by}</div> : null}</td>
            <td className="max-w-xs text-xs">{h.transcript}</td><td className="text-xs">{STATUS[h.status] || h.status}{h.voucher_no ? ` · ${h.voucher_no}` : ""}{h.new_ledgers?.length ? ` · new: ${h.new_ledgers.join(", ")}` : ""}</td><td className="text-xs">{h.credits}</td>
            <td>{["draft", "awaiting_review"].includes(h.status) && <Button size="sm" variant="outline" onClick={() => setCur(h)} data-testid={`voice-hist-open-${h.id}`}>Open</Button>}</td></tr>)}
            {!hist.length && <tr><td colSpan={6} className="text-center text-slate-500">No voice commands yet.</td></tr>}</tbody></table></div>
        <details className="mt-3 text-xs text-slate-500"><summary className="cursor-pointer">AI credit ledger</summary><ul className="mt-2 space-y-1" data-testid="voice-credit-log">{status.log.map((l) => <li key={l.id} className="flex justify-between gap-2"><span>{dmyTime(l.at)} · {l.note}</span><span className={`font-mono ${l.credits < 0 ? "text-rose-600" : "text-emerald-700"}`}>{l.credits > 0 ? "+" : ""}{l.credits}</span></li>)}</ul></details>
      </div>
      {buy && <BuyCredits open={buy} onClose={() => { setBuy(false); load(); }} packs={status.packs} />}
    </div>
  );
}
