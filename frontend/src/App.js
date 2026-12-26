import "@/App.css";
import VoiceAccounting from "@/pages/VoiceAccounting";
import { NetStatus, TestLinkNotice } from "@/components/NetStatus";
import { BrowserRouter, Navigate, Route, Routes, useLocation } from "react-router-dom";
import { Toaster } from "@/components/ui/sonner";
import { AppProvider, useApp } from "@/context/AppContext";
import Layout from "@/components/Layout";
import Login from "@/pages/Login";
import Dashboard from "@/pages/Dashboard";
import VoucherEntry from "@/pages/VoucherEntry";
import Vouchers from "@/pages/Vouchers";
import Ledgers from "@/pages/Ledgers";
import Reports from "@/pages/Reports";
import Settings from "@/pages/Settings";
import AuditLog from "@/pages/AuditLog";
import Signup from "@/pages/Signup";
import { ForgotPassword, ResetPassword } from "@/pages/ForgotPassword";
import Subscription from "@/pages/Subscription";
import SuperAdmin from "@/pages/SuperAdmin";
import Landing from "@/pages/Landing";
import PublicInvoice from "@/pages/PublicInvoice";
import Stock from "@/pages/Stock";
import Reminders from "@/pages/Reminders";
import PayPage from "@/pages/PayPage";
import Buy from "@/pages/Buy";
import DownloadPage from "@/pages/Download";
import OfflineLicence from "@/pages/OfflineLicence";
import Activate from "@/pages/Activate";
import ErpShell from "@/pages/erp/ErpShell";
import ErpDashboard from "@/pages/erp/ErpDashboard";
import Projects from "@/pages/erp/Projects";
import ProjectView from "@/pages/erp/ProjectView";
import Parties from "@/pages/erp/Parties";
import DocRegister from "@/pages/erp/DocRegister";
import DocEditor from "@/pages/erp/DocEditor";
import ErpSettings from "@/pages/erp/ErpSettings";
import Purchases from "@/pages/erp/Purchases";
import RfqView from "@/pages/erp/RfqView";
import PoEditor from "@/pages/erp/PoEditor";
import BillEditor from "@/pages/erp/BillEditor";
import Expenses from "@/pages/erp/Expenses";
import FinalAccounts from "@/pages/FinalAccounts";
import EwayBill from "@/pages/EwayBill";
import YearEnd from "@/pages/YearEnd";
import CaClients from "@/pages/CaClients";
import ClientProfile from "@/pages/ca/ClientProfile";
import TdsRules from "@/pages/TdsRules";
import Approvals from "@/pages/Approvals";
import GstReconPage from "@/pages/GstReconPage";
import Migration from "@/pages/Migration";
import ShareEarn from "@/pages/ShareEarn";
import AuditSchedules from "@/pages/catools/AuditSchedules";
import Recon26AS from "@/pages/catools/Recon26AS";
import UdinRegister from "@/pages/catools/UdinRegister";
import Gstr9 from "@/pages/catools/Gstr9";
import PayablesAlerts from "@/pages/PayablesAlerts";
import Itr from "@/pages/Itr";
import AdvanceTax from "@/pages/AdvanceTax";
import Roc from "@/pages/Roc";
import Banking from "@/pages/Banking";
import AiBooks from "@/pages/AiBooks";
import GroupsCentres from "@/pages/GroupsCentres";
import YearClosing from "@/pages/YearClosing";
import Pricing from "@/pages/Pricing";
import Solutions from "@/pages/Solutions";
import About, { Features } from "@/pages/About";
import { DeleteAccount, Privacy, Terms } from "@/pages/Legal";
import Demo from "@/pages/Demo";
import Pos from "@/pages/industry/Pos";
import Students from "@/pages/industry/Students";
import Payroll from "@/pages/industry/Payroll";
import Patients from "@/pages/industry/Patients";
import Pharmacy from "@/pages/industry/Pharmacy";
import Recurring from "@/pages/industry/Recurring";
import Tds from "@/pages/industry/Tds";
import ConBilling from "@/pages/industry/ConBilling";
import Events from "@/pages/industry/Events";
import HotelTables from "@/pages/industry/HotelTables";
import HotelKitchen from "@/pages/industry/HotelKitchen";
import HotelRooms from "@/pages/industry/HotelRooms";
import Practice from "@/pages/catools/Practice";
import Hr from "@/pages/Hr";
import Hardware from "@/pages/Hardware";
import { HelpChat } from "@/components/HelpChat";
import ConLabour from "@/pages/industry/ConLabour";
import MfgDashboard from "@/pages/mfg/MfgDashboard";
import MfgBoms from "@/pages/mfg/MfgBoms";
import MfgOrders from "@/pages/mfg/MfgOrders";
import MfgOrderView from "@/pages/mfg/MfgOrderView";
import MfgPlanning from "@/pages/mfg/MfgPlanning";
import MfgJobwork from "@/pages/mfg/MfgJobwork";
import MfgReports from "@/pages/mfg/MfgReports";
import FinancialAnalysis from "@/pages/FinancialAnalysis";
import ErpReports from "@/pages/erp/ErpReports";
import { OFFLINE } from "@/lib/offline";
import { OfflineUnlock } from "@/components/OfflineLock";
import { isBillingOnly } from "@/lib/industry";

const BILLING_PATHS = ["/", "/erp/invoices", "/erp/parties", "/erp/settings", "/reports/sales-register", "/settings", "/subscription", "/platform", "/licence"];

const Protected = ({ children, write }) => {
  const { user, fy, fys, fysLoaded, canWrite, biz, industry, locked } = useApp();
  const loc = useLocation();
  if (user && !fy && fys.length === 0 && fysLoaded) return <div className="min-h-screen flex items-center justify-center text-slate-600 p-6 text-center" data-testid="no-fy-message">No financial year was found for this business. Please refresh the page; if it persists, contact support.</div>;
  if (user === null || (user && !fy)) return <div className="min-h-screen flex items-center justify-center text-slate-500">Loading...</div>;
  if (!user && OFFLINE && locked) return <OfflineUnlock />;
  if (!user) return OFFLINE ? <div className="min-h-screen flex items-center justify-center text-slate-500" data-testid="offline-start-error">EASYTALLY BOOKS could not start. Close and open it again.</div> : <Navigate to="/welcome" replace />;
  if (OFFLINE && biz?.status === "expired" && loc.pathname !== "/licence") return <Navigate to="/licence" replace />;
  if (isBillingOnly(industry) && !BILLING_PATHS.some((b) => loc.pathname === b || loc.pathname.startsWith(`${b}/`))) return <Navigate to="/" replace />;
  if (write && !canWrite) return <Navigate to={user.role === "viewer" ? "/" : OFFLINE ? "/licence" : "/subscription"} replace />;
  return children;
};

function App() {
  return (
    <AppProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/login" element={OFFLINE ? <Navigate to="/" replace /> : <Login />} />
          <Route path="/signup" element={OFFLINE ? <Navigate to="/" replace /> : <Signup />} />
          <Route path="/forgot-password" element={OFFLINE ? <Navigate to="/" replace /> : <ForgotPassword />} />
          <Route path="/reset-password" element={OFFLINE ? <Navigate to="/" replace /> : <ResetPassword />} />
          <Route path="/welcome" element={OFFLINE ? <Navigate to="/login" replace /> : <Landing />} />
          <Route path="/pricing" element={<Pricing />} />
          <Route path="/solutions/:industry" element={<Solutions />} />
          <Route path="/about" element={<About />} />
          <Route path="/features" element={<Features />} />
          <Route path="/demo" element={OFFLINE ? <Navigate to="/" replace /> : <Demo />} />
          <Route path="/buy" element={<Buy />} />
          <Route path="/download" element={<DownloadPage />} />
          <Route path="/privacy" element={<Privacy />} />
          <Route path="/terms" element={<Terms />} />
          <Route path="/delete-account" element={<DeleteAccount />} />
          <Route path="/activate" element={<Activate />} />
          <Route path="/i/:token" element={<PublicInvoice />} />
          <Route path="/pay/:token" element={<PayPage />} />
          <Route element={<Protected><Layout /></Protected>}>
            <Route index element={<Dashboard />} />
            <Route path="voucher/edit/:id" element={<Protected write><VoucherEntry /></Protected>} />
            <Route path="voucher/:type" element={<Protected write><VoucherEntry /></Protected>} />
            <Route path="vouchers" element={<Vouchers />} />
            <Route path="ledgers" element={<Ledgers />} />
            <Route path="stock" element={<Stock />} />
            <Route path="reminders" element={<Reminders />} />
            <Route path="reports" element={<Navigate to="/reports/trial-balance" replace />} />
            <Route path="reports/analysis" element={<FinancialAnalysis />} />
            <Route path="tds-rules" element={<TdsRules />} />
            <Route path="approvals" element={<Approvals />} />
            <Route path="gst-recon" element={<GstReconPage />} />
            <Route path="migration" element={<Migration />} />
            <Route path="share-earn" element={<ShareEarn />} />
            <Route path="ca-tools/audit" element={<AuditSchedules />} />
            <Route path="ca-tools/26as" element={<Recon26AS />} />
            <Route path="ca-tools/udin" element={<UdinRegister />} />
            <Route path="ca-tools/gstr9" element={<Gstr9 />} />
            <Route path="alerts/payables" element={<PayablesAlerts />} />
            <Route path="itr" element={<Itr />} />
            <Route path="advance-tax" element={<AdvanceTax />} />
            <Route path="roc" element={<Roc />} />
            <Route path="banking" element={<Banking />} />
            <Route path="ai-books" element={<AiBooks />} />
            {!OFFLINE && <Route path="voice" element={<VoiceAccounting />} />}
            <Route path="groups-centres" element={<GroupsCentres />} />
            <Route path="year-closing" element={<YearClosing />} />
            <Route path="reports/:report" element={<Reports />} />
            <Route path="audit" element={<AuditLog />} />
            <Route path="settings" element={<Settings />} />
            <Route path="final-accounts" element={<FinalAccounts />} />
            <Route path="eway-bill" element={<EwayBill />} />
            <Route path="year-end" element={<YearEnd />} />
            <Route path="ca" element={<CaClients />} />
            <Route path="ca/clients/:bid" element={<ClientProfile />} />
            <Route path="pos" element={<Protected write><Pos /></Protected>} />
            <Route path="students" element={<Students />} />
            <Route path="payroll" element={<Payroll />} />
            <Route path="patients" element={<Patients />} />
            <Route path="pharmacy" element={<Pharmacy />} />
            <Route path="recurring" element={<Recurring />} />
            <Route path="tds" element={<Tds />} />
            <Route path="con/billing" element={<ConBilling />} />
            <Route path="con/labour" element={<ConLabour />} />
            <Route path="events" element={<Events />} />
            <Route path="hotel/tables" element={<HotelTables />} />
            <Route path="hotel/kitchen" element={<HotelKitchen />} />
            <Route path="hotel/rooms" element={<HotelRooms />} />
            <Route path="practice" element={<Practice />} />
            <Route path="hr" element={<Hr />} />
            <Route path="hardware" element={<Hardware />} />
            <Route path="mfg" element={<MfgDashboard />} />
            <Route path="mfg/boms" element={<MfgBoms />} />
            <Route path="mfg/orders" element={<MfgOrders />} />
            <Route path="mfg/orders/:id" element={<MfgOrderView />} />
            <Route path="mfg/planning" element={<MfgPlanning />} />
            <Route path="mfg/jobwork" element={<MfgJobwork />} />
            <Route path="mfg/reports" element={<MfgReports />} />
            <Route path="subscription" element={<Subscription />} />
            <Route path="platform" element={<Navigate to="/super-admin" replace />} />
            <Route path="super-admin" element={<SuperAdmin />} />
            <Route path="licence" element={<OfflineLicence />} />
            <Route path="erp" element={<ErpShell />}>
              <Route index element={<ErpDashboard />} />
              <Route path="projects" element={<Projects />} />
              <Route path="projects/:id" element={<ProjectView />} />
              <Route path="parties" element={<Parties />} />
              <Route path="quotations" element={<DocRegister kind="quotations" />} />
              <Route path="quotations/new" element={<DocEditor key="qn" kind="quotation" />} />
              <Route path="quotations/:id" element={<DocEditor key="qe" kind="quotation" />} />
              <Route path="invoices" element={<DocRegister kind="invoices" />} />
              <Route path="invoices/new" element={<DocEditor key="in" kind="invoice" />} />
              <Route path="invoices/:id" element={<DocEditor key="ie" kind="invoice" />} />
              <Route path="purchases" element={<Navigate to="/erp/purchases/prs" replace />} />
              <Route path="purchases/prs" element={<Purchases tab="prs" />} />
              <Route path="purchases/rfqs" element={<Purchases tab="rfqs" />} />
              <Route path="purchases/rfqs/:id" element={<RfqView />} />
              <Route path="purchases/pos" element={<Purchases tab="pos" />} />
              <Route path="purchases/pos/:id" element={<PoEditor />} />
              <Route path="purchases/grns" element={<Purchases tab="grns" />} />
              <Route path="purchases/bills" element={<Purchases tab="bills" />} />
              <Route path="purchases/bills/:id" element={<BillEditor />} />
              <Route path="expenses" element={<Expenses />} />
              <Route path="reports" element={<ErpReports />} />
              <Route path="settings" element={<ErpSettings />} />
            </Route>
          </Route>
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
        <HelpChat />
      </BrowserRouter>
      <Toaster richColors position="top-right" />
      {!OFFLINE && <NetStatus />}
      {!OFFLINE && <TestLinkNotice />}
    </AppProvider>
  );
}

export default App;
