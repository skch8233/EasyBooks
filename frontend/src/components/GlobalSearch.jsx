import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Search, BookUser, FileText, Package, LayoutGrid } from "lucide-react";
import { api } from "@/lib/api";
import { amt, dmy } from "@/lib/format";
import { CommandDialog, CommandEmpty, CommandGroup, CommandInput, CommandItem, CommandList } from "@/components/ui/command";

const PAGES = [
  ["Dashboard", "/"], ["New sales voucher", "/voucher/sales"], ["New purchase voucher", "/voucher/purchase"], ["New receipt", "/voucher/receipt"],
  ["New payment", "/voucher/payment"], ["New journal", "/voucher/journal"], ["Vouchers / Day Book", "/vouchers"], ["Ledgers", "/ledgers"], ["Stock", "/stock"],
  ["Trial Balance", "/reports/trial-balance"], ["Profit & Loss", "/reports/profit-loss"], ["Balance Sheet", "/reports/balance-sheet"],
  ["Bill-wise receivables", "/reports/bills-receivable"], ["Bill-wise payables", "/reports/bills-payable"], ["Cost centre report", "/reports/cost-centres"],
  ["Group summary", "/reports/group-summary"], ["Approvals", "/approvals"], ["Groups & Cost Centres", "/groups-centres"], ["Year-end Closing", "/year-closing"],
  ["GST Returns", "/reports/gstr-3b"], ["Settings", "/settings"], ["Audit Trail", "/audit"],
];

export const GlobalSearch = () => {
  const [open, setOpen] = useState(false);
  const [q, setQ] = useState("");
  const [r, setR] = useState({ ledgers: [], vouchers: [], items: [] });
  const nav = useNavigate();
  useEffect(() => {
    const h = (e) => { if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") { e.preventDefault(); setOpen((o) => !o); } };
    window.addEventListener("keydown", h);
    return () => window.removeEventListener("keydown", h);
  }, []);
  useEffect(() => {
    if (q.trim().length < 2) { setR({ ledgers: [], vouchers: [], items: [] }); return; }
    const t = setTimeout(() => api.get("/search", { params: { q } }).then((x) => setR(x.data)).catch(() => {}), 250);
    return () => clearTimeout(t);
  }, [q]);
  const go = (to) => { setOpen(false); setQ(""); nav(to); };
  const pages = PAGES.filter(([l]) => !q || l.toLowerCase().includes(q.toLowerCase())).slice(0, 6);
  return (
    <>
      <button onClick={() => setOpen(true)} className="hidden md:flex h-10 items-center gap-2 whitespace-nowrap rounded-md border px-3 text-sm text-slate-500 hover:bg-slate-50 w-72" data-testid="global-search-button">
        <Search className="h-4 w-4 shrink-0" /><span className="truncate">Search ledgers, vouchers...</span><kbd className="ml-auto rounded border bg-slate-50 px-1.5 text-[10px] font-mono">Ctrl K</kbd>
      </button>
      <button onClick={() => setOpen(true)} className="md:hidden p-2 rounded-md hover:bg-slate-100" data-testid="global-search-icon"><Search className="h-5 w-5" /></button>
      <CommandDialog open={open} onOpenChange={setOpen}>
        <div data-testid="global-search-dialog">
          <CommandInput placeholder="Search by name, voucher no., GSTIN, phone, amount..." value={q} onValueChange={setQ} data-testid="global-search-input" />
          <CommandList>
            <CommandEmpty>No results.</CommandEmpty>
            {r.ledgers.length > 0 && <CommandGroup heading="Ledgers">{r.ledgers.map((l) => <CommandItem key={l.id} value={`l-${l.id}-${l.name}`} onSelect={() => go(`/reports/ledger?ledger=${l.id}`)} data-testid={`search-ledger-${l.id}`}>
              <BookUser className="h-4 w-4 mr-2 text-slate-400" />{l.name}<span className="ml-auto text-xs text-slate-400">{l.group_name}</span></CommandItem>)}</CommandGroup>}
            {r.vouchers.length > 0 && <CommandGroup heading="Vouchers">{r.vouchers.map((v) => <CommandItem key={v.id} value={`v-${v.id}-${v.voucher_no}`} onSelect={() => go(`/vouchers?open=${v.id}`)} data-testid={`search-voucher-${v.id}`}>
              <FileText className="h-4 w-4 mr-2 text-slate-400" /><span className="font-mono text-xs mr-2">{v.voucher_no}</span>{v.party_name}<span className="ml-auto text-xs text-slate-400">{dmy(v.date)} · ₹{amt(v.amount)}{v.status === "cancelled" ? " · cancelled" : ""}</span></CommandItem>)}</CommandGroup>}
            {r.items.length > 0 && <CommandGroup heading="Stock items">{r.items.map((i) => <CommandItem key={i.id} value={`i-${i.id}-${i.name}`} onSelect={() => go("/stock")} data-testid={`search-item-${i.id}`}>
              <Package className="h-4 w-4 mr-2 text-slate-400" />{i.name}<span className="ml-auto text-xs text-slate-400">{i.sku || i.unit}</span></CommandItem>)}</CommandGroup>}
            {pages.length > 0 && <CommandGroup heading="Go to">{pages.map(([l, to]) => <CommandItem key={to} value={`p-${l}`} onSelect={() => go(to)} data-testid={`search-page-${to.replace(/\W+/g, "-")}`}>
              <LayoutGrid className="h-4 w-4 mr-2 text-slate-400" />{l}</CommandItem>)}</CommandGroup>}
          </CommandList>
        </div>
      </CommandDialog>
    </>
  );
};
