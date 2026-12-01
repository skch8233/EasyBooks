import { Link, useNavigate } from "react-router-dom";
import { FilePlus2, HandCoins, Receipt, FileText, Clock } from "lucide-react";
import { inr, dmy } from "@/lib/format";
import { Button } from "@/components/ui/button";

const Tile = ({ label, value, sub, icon: I, testid }) => (
  <div className="rounded-xl border bg-white p-4" data-testid={testid}>
    <div className="flex items-center justify-between text-xs font-semibold uppercase tracking-wide text-slate-500">{label}<I className="h-4 w-4" /></div>
    <div className="mt-2 num text-xl font-semibold" data-testid={`${testid}-value`}>{value}</div>
    {sub && <div className="text-xs text-slate-500 mt-0.5">{sub}</div>}
  </div>
);

export const DashboardInvoices = ({ inv, canWrite, simple }) => {
  const nav = useNavigate();
  const erp = inv.source === "erp";
  const newInvoice = erp ? "/erp/invoices/new" : "/voucher/sales";
  const all = erp ? "/erp/invoices" : "/reports/sales-register";
  const actions = [...(simple ? [] : [["Record Payment", HandCoins, "/voucher/receipt", "record-payment"], ["Record Expense", Receipt, erp ? "/erp/expenses" : "/voucher/payment", "record-expense"]]),
    ["All Invoices", FileText, all, "all-invoices"], ["Pending Payments", Clock, erp ? "/erp/invoices?status=overdue" : "/reports/receivables", "pending-payments"]];
  return (
    <section className="rounded-2xl border bg-gradient-to-br from-emerald-50/70 to-white p-5 space-y-5" data-testid="dashboard-invoices">
      <div className="flex flex-wrap items-center gap-3">
        <div className="mr-auto"><h2 className="font-heading text-xl font-bold">Invoices</h2><p className="text-sm text-slate-500">Create and track invoices right from here.</p></div>
        {canWrite && <Button size="lg" className="h-12 px-6 text-base bg-emerald-600 hover:bg-emerald-700 shadow-sm" onClick={() => nav(newInvoice)} data-testid="dashboard-create-invoice-button">
          <FilePlus2 className="h-5 w-5 mr-2" /> Create Invoice</Button>}
      </div>
      <div className="grid gap-3 sm:grid-cols-3">
        <Tile label="Total invoices (FY)" value={inv.count} sub={inr(inv.total)} icon={FileText} testid="dash-total-invoices" />
        <Tile label="Pending payments" value={inr(inv.pending)} sub={inv.pending_count != null ? `${inv.pending_count} invoice${inv.pending_count === 1 ? "" : "s"} unpaid (all years)` : "Customer outstanding"} icon={Clock} testid="dash-pending-payments" />
        <Tile label="Draft invoices" value={inv.drafts} sub={erp ? "Not finalized yet (all years)" : "Sales vouchers post instantly"} icon={FilePlus2} testid="dash-draft-invoices" />
      </div>
      <div className="flex flex-wrap gap-2" data-testid="dashboard-quick-actions">
        {actions.filter(([, , to]) => canWrite || !to.startsWith("/voucher")).map(([l, I, to, id]) => (
          <Link key={id} to={to} data-testid={`quick-action-${id}`} className="flex items-center gap-2 rounded-lg border bg-white px-4 py-2.5 text-sm font-semibold hover:shadow-sm hover:border-slate-300 transition-[box-shadow,border-color]"><I className="h-4 w-4 text-emerald-700" />{l}</Link>))}
      </div>
      <div className="rounded-xl border bg-white">
        <div className="flex items-center justify-between px-4 py-3 border-b"><h3 className="font-semibold">Recent invoices</h3><Link to={all} className="text-sm text-primary font-medium hover:underline" data-testid="view-all-invoices-link">View all</Link></div>
        {inv.recent.length === 0 ? <p className="p-6 text-center text-sm text-slate-500" data-testid="recent-invoices-empty">No invoices yet. Click Create Invoice to make your first one.</p> : (
          <div className="overflow-x-auto"><table className="w-full eb-table" data-testid="recent-invoices-table"><tbody>
            {inv.recent.map((r) => (
              <tr key={r.id} className="cursor-pointer hover:bg-slate-50" onClick={() => nav(r.link)} data-testid={`recent-invoice-${r.id}`}>
                <td><div className="font-mono text-xs text-slate-500">{dmy(r.date)}</div><div className="font-medium truncate max-w-[220px]">{r.party}</div></td>
                <td className="font-mono text-xs hidden sm:table-cell">{r.number}</td>
                <td><span className={`rounded-full px-2 py-0.5 text-xs font-semibold capitalize ${r.status === "draft" ? "bg-slate-100" : r.balance > 0.005 ? "bg-amber-100 text-amber-800" : "bg-emerald-100 text-emerald-800"}`}>
                  {r.status === "draft" ? "draft" : r.balance == null ? "posted" : r.balance > 0.005 ? `due ${inr(r.balance)}` : "paid"}</span></td>
                <td className="text-right num">{inr(r.amount)}</td>
              </tr>))}
          </tbody></table></div>)}
      </div>
    </section>
  );
};
