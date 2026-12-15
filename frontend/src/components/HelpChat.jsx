import { useEffect, useRef, useState } from "react";
import { Link, useLocation } from "react-router-dom";
import { toast } from "sonner";
import { LifeBuoy, MessageCircleQuestion, Send, Sparkles, X } from "lucide-react";
import { api, errMsg } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

const PUBLIC = ["/welcome", "/pricing", "/solutions", "/download", "/login", "/signup", "/forgot-password", "/buy"];
const HELLO = { role: "assistant", text: "Hi! Ask me how to do anything in EASYTALLY BOOKS - in English or Hindi. For example: \"how to make a GST invoice\"." };

const Rich = ({ text }) => String(text).split(/(\*\*[^*]+\*\*)/g).map((p, i) => (p.startsWith("**") && p.endsWith("**") ? <b key={i}>{p.slice(2, -2)}</b> : p.replace(/^#+\s/gm, "")));

const Bubble = ({ m, inApp, close }) => (
  <div className={`flex ${m.role === "user" ? "justify-end" : "justify-start"}`}>
    <div className={`max-w-[85%] whitespace-pre-wrap rounded-2xl px-3 py-2 text-sm ${m.role === "user" ? "bg-primary text-white" : "bg-slate-100 text-slate-800"}`} data-testid={`help-msg-${m.role}`}>
      {m.steps ? <><div className="font-semibold">{m.text}</div><ol className="mt-1 list-decimal pl-4">{m.steps.map((s) => <li key={s}>{s}</li>)}</ol>
        {m.path && inApp && <Link to={m.path} onClick={close} className="mt-1 inline-block font-medium text-primary underline" data-testid="help-open-link">Open this screen</Link>}</> : <Rich text={m.text} />}
      {m.source === "ai" && <div className="mt-1 flex items-center gap-1 text-[10px] text-slate-500"><Sparkles className="h-3 w-3" />AI answer - check before acting</div>}
      {m.articles?.length > 0 && !m.steps && <div className="mt-1 text-xs text-slate-500">Related: {m.articles.map((a) => a.title).join(" · ")}</div>}
    </div>
  </div>
);

const Ticket = ({ msgs, where, done }) => {
  const [f, setF] = useState({ name: "", email: "", phone: "", message: "" });
  const [busy, setBusy] = useState(false);
  const go = async () => {
    setBusy(true);
    try { const { data } = await api.post("/help/ticket", { ...f, where, transcript: msgs.slice(1).slice(-30).map(({ role, text, steps }) => ({ role, text: (steps ? `${text}: ${steps.join(" ")}` : String(text)).slice(0, 2000) })) }); toast.success(`Ticket ${data.number} sent. Support will reply soon.`); done(); }
    catch (e) { toast.error(errMsg(e)); } finally { setBusy(false); }
  };
  return (
    <div className="space-y-2 border-t p-3" data-testid="help-ticket-form">
      <div className="text-sm font-semibold">Talk to support</div>
      {where === "web" && <div className="grid grid-cols-2 gap-2"><Input placeholder="Name" value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} data-testid="help-ticket-name" />
        <Input placeholder="Mobile" value={f.phone} onChange={(e) => setF({ ...f, phone: e.target.value })} data-testid="help-ticket-phone" />
        <Input className="col-span-2" placeholder="Email" value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} data-testid="help-ticket-email" /></div>}
      <textarea className="h-20 w-full rounded-md border p-2 text-sm" placeholder="Describe the problem" value={f.message} onChange={(e) => setF({ ...f, message: e.target.value })} data-testid="help-ticket-message" />
      <div className="flex justify-end gap-2"><Button variant="ghost" size="sm" onClick={done}>Back</Button><Button size="sm" disabled={busy || f.message.length < 5} onClick={go} data-testid="help-ticket-send">Send to support</Button></div>
    </div>
  );
};

export const HelpChat = () => {
  const { pathname } = useLocation();
  const where = PUBLIC.some((p) => pathname.startsWith(p)) || pathname === "/" && !sessionStorage.getItem("eb_token") ? "web" : "app";
  const [open, setOpen] = useState(false);
  const [msgs, setMsgs] = useState([HELLO]);
  const [q, setQ] = useState("");
  const [busy, setBusy] = useState(false);
  const [ticket, setTicket] = useState(false);
  const end = useRef(null);
  useEffect(() => { end.current?.scrollIntoView({ block: "end" }); }, [msgs, open]);
  const ask = async (force = false, text = q) => {
    const question = text.trim();
    if (question.length < 2 || busy) return;
    const hist = msgs.slice(1).map(({ role, text: t }) => ({ role, text: String(t).slice(0, 2000) })).slice(-10);
    if (!force) setMsgs((m) => [...m, { role: "user", text: question }]);
    setQ(""); setBusy(true);
    try {
      const { data } = await api.post("/help/ask", { question, history: hist, where, force_ai: force });
      setMsgs((m) => [...m, { role: "assistant", text: data.answer, steps: data.steps, path: data.path, source: data.source, articles: data.articles, q: question }]);
    } catch (e) { setMsgs((m) => [...m, { role: "assistant", text: errMsg(e) }]); } finally { setBusy(false); }
  };
  const last = msgs[msgs.length - 1];
  return (
    <div className="no-print fixed bottom-5 right-5 z-50">
      {open && <div className="mb-3 flex h-[520px] w-[360px] max-w-[calc(100vw-2.5rem)] flex-col overflow-hidden rounded-2xl border bg-white shadow-2xl" data-testid="help-chat-panel">
        <div className="flex items-center justify-between bg-[#0F172A] px-4 py-3 text-white"><div><div className="font-semibold">EASYTALLY Help</div><div className="text-xs text-slate-300">Free help articles, AI when needed</div></div>
          <button onClick={() => setOpen(false)} data-testid="help-chat-close"><X className="h-5 w-5" /></button></div>
        <div className="flex-1 space-y-2 overflow-y-auto p-3" data-testid="help-chat-messages">{msgs.map((m, i) => <Bubble key={i} m={m} inApp={where === "app"} close={() => setOpen(false)} />)}
          {busy && <div className="text-xs text-slate-400" data-testid="help-chat-typing">Looking for the answer...</div>}
          {!busy && last.role === "assistant" && last.q && <div className="flex flex-wrap gap-2 pt-1">
            {last.source === "help" && <Button size="sm" variant="outline" onClick={() => ask(true, last.q)} data-testid="help-not-helpful">Not what I need - ask AI</Button>}
            <Button size="sm" variant="outline" onClick={() => setTicket(true)} data-testid="help-talk-support"><LifeBuoy className="h-4 w-4 mr-1" />Talk to support</Button></div>}
          <div ref={end} /></div>
        {ticket ? <Ticket msgs={msgs} where={where} done={() => setTicket(false)} /> :
          <form className="flex gap-2 border-t p-3" onSubmit={(e) => { e.preventDefault(); ask(); }}><Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Type your question" maxLength={500} data-testid="help-chat-input" />
            <Button type="submit" size="icon" disabled={busy || q.trim().length < 2} data-testid="help-chat-send"><Send className="h-4 w-4" /></Button></form>}
      </div>}
      <button onClick={() => setOpen(!open)} className="ml-auto flex h-14 w-14 items-center justify-center rounded-full bg-primary text-white shadow-lg transition-transform hover:scale-105" data-testid="help-chat-button" aria-label="Help chat">
        {open ? <X className="h-6 w-6" /> : <MessageCircleQuestion className="h-6 w-6" />}</button>
    </div>
  );
};
