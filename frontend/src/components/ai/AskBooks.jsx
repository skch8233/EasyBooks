import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { toast } from "sonner";
import { Zap, ExternalLink } from "lucide-react";
import { api, errMsg } from "@/lib/api";

const md = (t) => t.split("\n").map((l, i) => <p key={i} className={l.trim().startsWith("-") ? "pl-3" : ""}
  dangerouslySetInnerHTML={{ __html: l.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/\*\*(.+?)\*\*/g, "<b>$1</b>") || "&nbsp;" }} />);

export const QuickAnswers = () => {
  const [list, setList] = useState([]);
  const [ans, setAns] = useState(null);
  const [busy, setBusy] = useState("");
  useEffect(() => { api.get("/quick-answers").then((r) => setList(r.data)).catch(() => {}); }, []);
  const ask = async (k) => {
    setBusy(k);
    try { setAns((await api.post(`/quick-answers/${k}`, {})).data); } catch (e) { toast.error(errMsg(e)); } finally { setBusy(""); }
  };
  return (
    <div className="rounded-2xl border bg-white p-6 space-y-5" data-testid="quick-answers">
      <div className="flex items-center gap-2"><Zap className="h-5 w-5 text-primary" /><h2 className="font-heading text-lg font-bold">Quick Answers</h2>
        <span className="text-xs text-slate-500">Free · straight from your books · read-only</span></div>
      <div className="flex flex-wrap gap-2">{list.map((q) => <button key={q.key} onClick={() => ask(q.key)} disabled={!!busy}
        className={`rounded-full border px-4 py-2 text-sm hover:bg-slate-50 ${ans?.key === q.key ? "border-primary text-primary" : ""}`} data-testid={`quick-${q.key}`}>{busy === q.key ? "..." : q.label}</button>)}</div>
      {ans && <div className="rounded-xl border bg-slate-50 p-5 space-y-3" data-testid="quick-answer">
        <div className="font-semibold">{ans.label}</div>
        <div className="text-sm space-y-1" data-testid="quick-answer-text">{md(ans.answer)}</div>
        {ans.links?.length > 0 && <div className="flex flex-wrap gap-2">{ans.links.map((l) => <Link key={l.id} to={l.to} className="inline-flex items-center gap-1 rounded-full bg-white border px-2.5 py-1 text-xs text-sky-700 hover:bg-sky-50" data-testid={`quick-link-${l.id}`}><ExternalLink className="h-3 w-3" />{l.label}</Link>)}</div>}
      </div>}
    </div>
  );
};
