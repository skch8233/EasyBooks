import { useCallback, useEffect, useState } from "react";
import { TdsDialog, TdsRemoveDialog, stripTds, withTds } from "@/components/TdsDialog";
import { useNavigate, useParams } from "react-router-dom";
import { toast } from "sonner";
import { Loader2, Printer, Save, CheckCircle2 } from "lucide-react";
import { api, errMsg } from "@/lib/api";
import { useApp } from "@/context/AppContext";
import { VTYPES, VT, ITEM_TYPES, todayIso } from "@/lib/format";
import { printVoucher } from "@/lib/print";
import { WhatsAppButton } from "@/components/WhatsAppButton";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Switch } from "@/components/ui/switch";
import { DateInput } from "@/components/DateInput";
import { SimpleForm } from "@/components/voucher/SimpleForm";
import { JournalGrid } from "@/components/voucher/JournalGrid";
import { ItemsForm } from "@/components/voucher/ItemsForm";
import { SIMPLE, emptyItem, emptyLine, fromVoucher } from "@/components/voucher/voucherUtils";
import { FormatPicker, GstMetaFields } from "@/components/GstMetaFields";

const blank = (type, date, ledgers) => ({
  date, narration: "", reference_no: "", invoice_no: "", advanced: false,
  simple: { a: ledgers.find((l) => l.system_key === "cash")?.id || "", b: "", amount: "" },
  lines: [emptyLine(), emptyLine()],
  party: "", account: ledgers.find((l) => l.system_key === (["sales", "credit_note"].includes(type) ? "sales" : "purchase"))?.id || "",
  gstType: "intra", items: [emptyItem()], project_id: "", invoice_format: "goods", gst_meta: {},
});

function buildPayload(type, f) {
  const base = { voucher_type: type, date: f.date, narration: f.narration, reference_no: f.reference_no, invoice_no: type === "sales" ? (f.invoice_no || "").trim() : "", project_id: f.project_id || null, invoice_format: f.invoice_format || "goods", gst_meta: f.gst_meta || {} };
  if (ITEM_TYPES.includes(type)) {
    return { ...base, cost_centre_id: f.cost_centre_id || null, location_id: f.location_id || null, party_ledger_id: f.party, account_ledger_id: f.account, gst_type: f.gstType,
      items: f.items.map((i) => ({ ...i, qty: Number(i.qty) || 0, rate: Number(i.rate) || 0, gst_rate: Number(i.gst_rate) || 0 })) };
  }
  if (SIMPLE[type] && !f.advanced) {
    const a = Number(f.simple.amount) || 0, side = SIMPLE[type].aSide, other = side === "debit" ? "credit" : "debit";
    return { ...base, entries: [{ ledger_id: f.simple.a, [side]: a }, { ledger_id: f.simple.b, [other]: a, cost_centre_id: f.simple.cost_centre_id || null, bill_refs: f.simple.bill_refs || [] }] };
  }
  return { ...base, entries: f.lines.filter((l) => l.ledger_id).map((l) => ({ ledger_id: l.ledger_id, debit: Number(l.debit) || 0, credit: Number(l.credit) || 0, cost_centre_id: l.cost_centre_id || null, bill_refs: l.bill_refs || [] })) };
}

export default function VoucherEntry() {
  const { type: pType, id } = useParams();
  const nav = useNavigate();
  const { settings } = useApp();
  const [ledgers, setLedgers] = useState(null);
  const [type, setType] = useState(pType || "sales");
  const [f, setF] = useState(null);
  const [vno, setVno] = useState("");
  const [busy, setBusy] = useState(false);
  const [tdsAsk, setTdsAsk] = useState(null);
  const [tdsDrop, setTdsDrop] = useState(null);
  const [last, setLast] = useState(null);
  const [stock, setStock] = useState([]);
  const [projects, setProjects] = useState([]);
  const [centres, setCentres] = useState([]);
  useEffect(() => { api.get("/cost-centres").then((r) => setCentres(r.data.centres)).catch(() => {}); }, []);
  const [locs, setLocs] = useState([]);
  useEffect(() => { api.get("/stock-locations").then((r) => setLocs(r.data.filter((l) => l.active))).catch(() => {}); }, []);
  useEffect(() => { api.get("/erp/projects").then((r) => setProjects((r.data || []).filter((p) => p.kind !== "event"))).catch(() => setProjects([])); }, []);
  const loadStock = () => api.get("/stock-items").then((r) => setStock(r.data.items)).catch(() => {});
  useEffect(() => { loadStock(); }, []);

  useEffect(() => { api.get("/ledgers").then((r) => setLedgers(r.data)); }, []);
  useEffect(() => setLast(null), [pType]);
  const ledgersLoaded = !!ledgers;
  useEffect(() => {
    if (!ledgers) return;
    if (id) {
      api.get(`/vouchers/${id}`).then((r) => { setType(r.data.voucher_type); setVno(r.data.voucher_no); setF({ ...blank(r.data.voucher_type, r.data.date, ledgers), ...fromVoucher(r.data) }); });
    } else {
      setType(pType || "sales");
      setF((old) => blank(pType || "sales", old?.date || todayIso(), ledgers));
    }
  }, [id, pType, ledgersLoaded]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    if (!id && f?.date) api.get("/vouchers/next-number", { params: { voucher_type: type, date: f.date } }).then((r) => setVno(r.data.voucher_no)).catch(() => setVno("—"));
  }, [type, f?.date, id, last]);

  const save = useCallback(async (override) => {
    if (!f || (busy && !override)) return;
    setBusy(true);
    try {
      const payload = override || buildPayload(type, f);
      if (!ITEM_TYPES.includes(type) && !override) {
        const dr = payload.entries.reduce((s, e) => s + (Number(e.debit) || 0), 0), cr = payload.entries.reduce((s, e) => s + (Number(e.credit) || 0), 0);
        if (Math.abs(dr - cr) > 0.004) { toast.error(`Voucher is not balanced: Debit ${dr.toFixed(2)} vs Credit ${cr.toFixed(2)}`); return; }
      }
      if (type === "payment" && !override) {
        const gross = stripTds(payload, ledgers);
        const { data: chk } = await api.post("/tds/check", { date: gross.date, entries: gross.entries, voucher_id: id || null });
        if (chk.applicable) { setTdsAsk({ payload: gross, chk }); return; }
        if (id && gross !== payload) { setTdsDrop({ payload, gross, chk }); return; }
      }
      setTdsAsk(null); setTdsDrop(null);
      const { data } = id ? await api.put(`/vouchers/${id}`, payload) : await api.post("/vouchers", payload);
      if (data.pending_approval) {
        toast.success(data.message);
        if (id) { nav("/vouchers"); return; }
        setF({ ...blank(type, f.date, ledgers), project_id: f.project_id, invoice_format: f.invoice_format });
        return;
      }
      toast.success(`${VT[type].label} ${data.invoice_no || data.voucher_no} saved${payload.tds?.action === "deduct" ? ` with TDS ₹${payload.tds.tds}` : ""}`);
      const fresh = await api.get("/ledgers");
      setLedgers(fresh.data);
      loadStock();
      if (id) nav("/vouchers");
      else { setLast(data); setF({ ...blank(type, f.date, fresh.data), project_id: f.project_id, invoice_format: f.invoice_format }); }
    } catch (e) { toast.error(errMsg(e)); } finally { setBusy(false); }
  }, [f, busy, type, id, nav, ledgers]);

  useEffect(() => {
    const h = (e) => { if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "s") { e.preventDefault(); save(); } };
    window.addEventListener("keydown", h);
    return () => window.removeEventListener("keydown", h);
  }, [save]);

  if (!ledgers || !f) return <div className="text-slate-500">Loading...</div>;
  const isItem = ITEM_TYPES.includes(type);

  return (
    <div className="space-y-6" data-testid="voucher-entry-page">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="font-heading text-3xl font-extrabold tracking-tight">{id ? "Edit" : "New"} {VT[type].label} Voucher</h1>
          <p className="text-slate-500 mt-1">Ctrl+S to save. Debit and credit must match.</p>
        </div>
      </div>
      {!id && (
        <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-8 gap-2" data-testid="voucher-type-select">
          {VTYPES.map((v) => (
            <button key={v.key} onClick={() => nav(`/voucher/${v.key}`)} data-testid={`voucher-type-${v.key}`}
              className={`flex flex-col items-start gap-1 rounded-lg border px-3 py-3 text-sm font-semibold transition-[background-color,box-shadow] ${type === v.key ? `${v.color} ring-2 ring-offset-1 ring-current` : "bg-white text-slate-700 hover:bg-slate-50"}`}>
              <v.icon className="h-4 w-4" /> {v.label}
              {v.hotkey && <span className="text-[10px] font-mono font-normal opacity-60">Alt+{v.hotkey.toUpperCase()}</span>}
            </button>
          ))}
        </div>
      )}
      {last && !id && (
        <div className="flex flex-wrap items-center gap-3 rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm" data-testid="last-saved-banner">
          <CheckCircle2 className="h-5 w-5 text-emerald-600" /> Saved <b className="font-mono">{last.invoice_no || last.voucher_no}</b> for {last.party_name}
          <span className="ml-auto flex gap-2"><WhatsAppButton voucher={last} testid="whatsapp-last-voucher-button" />
          <Button variant="outline" onClick={() => printVoucher(last, settings)} data-testid="print-last-voucher-button"><Printer className="h-4 w-4 mr-1" /> Print</Button></span>
        </div>
      )}
      <div className="rounded-xl border bg-white p-5 sm:p-6 space-y-6">
        <div className="grid gap-5 sm:grid-cols-3">
          <div className="space-y-2"><Label>Voucher No.</Label><div className="h-11 flex items-center rounded-md bg-slate-100 px-3 font-mono text-sm" data-testid="voucher-number">{vno}</div></div>
          <div className="space-y-2"><Label>Date</Label><DateInput value={f.date} onChange={(date) => setF({ ...f, date })} testid="voucher-date-input" /></div>
          {type === "sales" ? <div className="space-y-2"><Label>Invoice No.</Label><Input className="h-11 font-mono" value={f.invoice_no} placeholder={vno && vno !== "—" ? `${vno} (auto)` : "Auto"} maxLength={40} onChange={(e) => setF({ ...f, invoice_no: e.target.value })} data-testid="voucher-invoice-no-input" /></div>
            : <div className="space-y-2"><Label>{type === "purchase" ? "Supplier Invoice No." : isItem ? "Invoice / Ref No." : "Reference No."}</Label><Input className="h-11" value={f.reference_no} onChange={(e) => setF({ ...f, reference_no: e.target.value })} data-testid="voucher-reference-input" /></div>}
        </div>
        {type === "sales" && <div className="-mt-2 text-xs text-slate-500">Leave Invoice No. blank to use the voucher number. You can change it later; every change is recorded in the audit log.</div>}
        <div className="grid gap-5 sm:grid-cols-3">
          {projects.length > 0 && <div className="space-y-2"><Label>Project (optional)</Label>
            <select className="h-11 w-full rounded-md border px-3 bg-white text-sm" value={f.project_id || ""} onChange={(e) => setF({ ...f, project_id: e.target.value })} data-testid="voucher-project-select">
              <option value="">Not tagged (general / head office)</option>{projects.map((p) => <option key={p.id} value={p.id}>{p.code} · {p.name}</option>)}</select></div>}
          {isItem && centres.length > 0 && <div className="space-y-2"><Label>Cost centre (optional)</Label>
            <select className="h-11 w-full rounded-md border px-3 bg-white text-sm" value={f.cost_centre_id || ""} onChange={(e) => setF({ ...f, cost_centre_id: e.target.value })} data-testid="voucher-cost-centre-select">
              <option value="">None</option>{centres.map((c) => <option key={c.id} value={c.id}>{c.category} › {c.name}</option>)}</select></div>}
          {isItem && locs.length > 1 && <div className="space-y-2"><Label>Stock location</Label>
            <select className="h-11 w-full rounded-md border px-3 bg-white text-sm" value={f.location_id || ""} onChange={(e) => setF({ ...f, location_id: e.target.value })} data-testid="voucher-location-select">
              {locs.map((l) => <option key={l.id} value={l.is_main ? "" : l.id}>{l.name}{l.is_main ? " (main)" : ""}</option>)}</select></div>}
          {type === "sales" && <div className="space-y-2 sm:col-span-2"><Label>Invoice print format</Label><FormatPicker value={f.invoice_format} onChange={(invoice_format) => setF({ ...f, invoice_format })} testid="voucher-invoice-format" /></div>}
        </div>
        {["sales", "credit_note", "debit_note"].includes(type) && isItem && <div className="grid"><GstMetaFields value={f.gst_meta} onChange={(gst_meta) => setF({ ...f, gst_meta })} prefix="voucher-meta" /></div>}
        {SIMPLE[type] && (
          <label className="flex items-center gap-2 text-sm text-slate-600 w-fit">
            <Switch checked={f.advanced} onCheckedChange={(advanced) => setF({ ...f, advanced })} data-testid="advanced-mode-switch" /> Multi-line entry
          </label>
        )}
        {isItem ? <ItemsForm key={last?.voucher_no || "new"} type={type} ledgers={ledgers} value={f} onChange={setF} stock={stock} onStockChanged={loadStock} onLedgerAdded={(l) => setLedgers((x) => [...x, l])} />
          : SIMPLE[type] && !f.advanced ? <SimpleForm type={type} ledgers={ledgers} value={f.simple} onChange={(simple) => setF({ ...f, simple })} centres={centres} voucherId={id} />
          : <JournalGrid ledgers={ledgers} lines={f.lines} setLines={(lines) => setF({ ...f, lines })} centres={centres} voucherId={id} />}
        <div className="space-y-2"><Label>Narration</Label><Textarea rows={2} value={f.narration} onChange={(e) => setF({ ...f, narration: e.target.value })} placeholder="Being..." data-testid="voucher-narration-input" /></div>
        <div className="flex flex-wrap justify-end gap-3">
          {id && <Button variant="outline" className="h-12 px-6" onClick={() => nav("/vouchers")} data-testid="voucher-cancel-edit-button">Back</Button>}
          <Button onClick={() => save()} disabled={busy} className="h-12 px-8 text-base" data-testid="voucher-submit-button">
            {busy ? <Loader2 className="h-4 w-4 animate-spin mr-2" /> : <Save className="h-4 w-4 mr-2" />} {id ? "Update Voucher" : "Save Voucher"}
          </Button>
        </div>
      </div>
      <TdsRemoveDialog drop={tdsDrop} onCancel={() => setTdsDrop(null)} onPick={(p) => save(p)} />
      <TdsDialog ask={tdsAsk} ledgers={ledgers} onCancel={() => setTdsAsk(null)} onPick={(d) => save(withTds(tdsAsk, d, ledgers))} />
    </div>
  );
}
