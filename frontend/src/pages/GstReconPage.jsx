import { useApp } from "@/context/AppContext";
import { GstRecon } from "@/components/gst/GstRecon";

export default function GstReconPage() {
  const { canWrite, settings } = useApp();
  return (
    <div className="space-y-6" data-testid="gst-recon-page">
      <div><h1 className="font-heading text-3xl font-extrabold tracking-tight">GSTR-2A / 2B Reconciliation</h1>
        <p className="text-slate-500 mt-1">Match the supplier invoices on the GST portal with your purchase bills, see ITC at risk and follow up with suppliers. Bills or ITC holds you create here go to Approvals first.</p></div>
      <GstRecon bid="own" ro={!canWrite} company={settings?.company_name} />
    </div>
  );
}
