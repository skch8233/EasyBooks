import { useState } from "react";
import { AccessCard } from "@/pages/CaClients";
import { useSearchParams } from "react-router-dom";
import { toast } from "sonner";
import { api, errMsg, setToken } from "@/lib/api";
import { useApp } from "@/context/AppContext";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { CompanySettings, BrandingSettings } from "@/components/settings/CompanySettings";
import { FinancialYears } from "@/components/settings/FinancialYears";
import { UsersSettings } from "@/components/settings/UsersSettings";
import { BackupRestore } from "@/components/settings/BackupRestore";
import { IndustrySettings } from "@/components/settings/IndustrySettings";
import { OFFLINE } from "@/lib/offline";
import { PwMeter } from "@/lib/password";
import { MessagingSettings } from "@/components/settings/MessagingSettings";
import { ModulesSettings } from "@/components/settings/ModulesSettings";

const Password = () => {
  const [f, setF] = useState({ current_password: "", new_password: "" });
  const save = async () => {
    try { const { data } = await api.post("/auth/change-password", f); if (data.token) setToken(data.token); toast.success("Password changed. Other devices are signed out."); setF({ current_password: "", new_password: "" }); } catch (e) { toast.error(errMsg(e)); }
  };
  return (
    <div className="rounded-xl border bg-white p-6 space-y-3 max-w-md" data-testid="password-settings">
      <Input className="h-11" type="password" placeholder="Current password" value={f.current_password} onChange={(e) => setF({ ...f, current_password: e.target.value })} data-testid="current-password-input" />
      <Input className="h-11" type="password" placeholder="New password (8+ chars, A-z, 0-9, symbol)" value={f.new_password} onChange={(e) => setF({ ...f, new_password: e.target.value })} data-testid="new-password-input" />
      <PwMeter value={f.new_password} />
      <Button className="h-11" onClick={save} data-testid="change-password-button">Change Password</Button>
    </div>
  );
};

export default function Settings() {
  const [sp] = useSearchParams();
  const tabParam = sp.get("tab");
  const { isAdmin } = useApp();
  return (
    <div className="space-y-6" data-testid="settings-page">
      <h1 className="font-heading text-3xl font-extrabold tracking-tight">Settings</h1>
      <Tabs defaultValue={tabParam || "company"}>
        <TabsList className="h-auto flex-wrap">
          <TabsTrigger value="company" className="px-4 py-2" data-testid="settings-tab-company">Company & GST</TabsTrigger>
          <TabsTrigger value="branding" className="px-4 py-2" data-testid="settings-tab-branding">Invoice Branding</TabsTrigger>
          <TabsTrigger value="fy" className="px-4 py-2" data-testid="settings-tab-fy">Financial Years</TabsTrigger>
          {isAdmin && <TabsTrigger value="users" className="px-4 py-2" data-testid="settings-tab-users">Users & Roles</TabsTrigger>}
          {isAdmin && <TabsTrigger value="backup" className="px-4 py-2" data-testid="settings-tab-backup">Backup & Restore</TabsTrigger>}
          {<TabsTrigger value="industry" className="px-4 py-2" data-testid="settings-tab-industry">Industry</TabsTrigger>}
          <TabsTrigger value="modules" className="px-4 py-2" data-testid="settings-tab-modules">Modules</TabsTrigger>
          {isAdmin && !OFFLINE && <TabsTrigger value="ca-access" className="px-4 py-2" data-testid="settings-tab-ca-access">CA access</TabsTrigger>}
          {!OFFLINE && <TabsTrigger value="messaging" className="px-4 py-2" data-testid="settings-tab-messaging">Email & WhatsApp</TabsTrigger>}
          <TabsTrigger value="password" className="px-4 py-2" data-testid="settings-tab-password">My Password</TabsTrigger>
        </TabsList>
        <TabsContent value="company" className="mt-5"><CompanySettings /></TabsContent>
        <TabsContent value="branding" className="mt-5"><BrandingSettings /></TabsContent>
        <TabsContent value="fy" className="mt-5"><FinancialYears /></TabsContent>
        {isAdmin && <TabsContent value="users" className="mt-5"><UsersSettings /></TabsContent>}
        {isAdmin && <TabsContent value="backup" className="mt-5"><BackupRestore /></TabsContent>}
        {<TabsContent value="industry" className="mt-5"><IndustrySettings /></TabsContent>}
        <TabsContent value="modules" className="mt-5"><ModulesSettings /></TabsContent>
        {isAdmin && !OFFLINE && <TabsContent value="ca-access" className="mt-5"><AccessCard /></TabsContent>}
        {!OFFLINE && <TabsContent value="messaging" className="mt-5"><MessagingSettings /></TabsContent>}
        <TabsContent value="password" className="mt-5"><Password /></TabsContent>
      </Tabs>
    </div>
  );
}
