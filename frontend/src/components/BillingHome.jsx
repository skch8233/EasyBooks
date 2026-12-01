import { Link } from "react-router-dom";
import { FileText, Users } from "lucide-react";
import { useApp } from "@/context/AppContext";
import { DashboardInvoices } from "@/components/DashboardInvoices";

export const BillingHome = ({ d, canWrite }) => {
  const { settings } = useApp();
  return (
    <div className="space-y-6" data-testid="billing-home">
      <div><h1 className="font-heading text-3xl font-extrabold tracking-tight">{settings?.company_name || "Billing"}</h1>
        <p className="text-slate-500 mt-1">Create invoices, track who has paid, and see your sales.</p></div>
      <DashboardInvoices inv={d.invoices} canWrite={canWrite} simple />
      <div className="grid gap-3 sm:grid-cols-2">
        <Link to="/reports/sales-register" className="flex items-center gap-3 rounded-xl border bg-white p-4 hover:shadow-sm transition-shadow" data-testid="billing-sales-register-link">
          <FileText className="h-5 w-5 text-emerald-700" /><div><div className="font-semibold">Sales Register</div><div className="text-sm text-slate-500">All invoices with tax, by date</div></div></Link>
        <Link to="/erp/parties" className="flex items-center gap-3 rounded-xl border bg-white p-4 hover:shadow-sm transition-shadow" data-testid="billing-client-list-link">
          <Users className="h-5 w-5 text-emerald-700" /><div><div className="font-semibold">Client List</div><div className="text-sm text-slate-500">Add and edit your customers</div></div></Link>
      </div>
    </div>
  );
};
