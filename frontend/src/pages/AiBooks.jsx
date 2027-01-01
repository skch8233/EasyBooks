import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useApp } from "@/context/AppContext";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { AiAssistant } from "@/components/ai/AiAssistant";
import { QuickAnswers } from "@/components/ai/AskBooks";
import { OwnBank } from "@/components/ca/OwnBank";

export default function AiBooks() {
  const { user, canWrite } = useApp();
  const nav = useNavigate();
  const [tab, setTab] = useState("ask");
  return (
    <div className="space-y-6" data-testid="ai-books-page">
      <div><h1 className="font-heading text-3xl font-extrabold tracking-tight">Smart Accounting</h1>
        <p className="text-slate-500 mt-1">Free and private: upload bills, invoices, receipts or Excel - the Smart Accounting Assistant reads them, prepares entries and GST treatment, and you review and approve. Unclear or handwritten bills go to review. Nothing posts without your approval.</p></div>
      <Tabs value={tab} onValueChange={setTab}>
        <TabsList><TabsTrigger value="ask" data-testid="ai-books-tab-ask">Quick Answers</TabsTrigger><TabsTrigger value="docs" data-testid="ai-books-tab-docs">Read documents</TabsTrigger><TabsTrigger value="bank" data-testid="ai-books-tab-bank">Bank statement</TabsTrigger></TabsList>
        <TabsContent value="ask" className="mt-5"><QuickAnswers /></TabsContent>
        <TabsContent value="docs" className="mt-5"><AiAssistant bid="own" ro={!canWrite} role={user?.role} openBooks={(to) => nav(to)}
          toBank={() => setTab("bank")} /></TabsContent>
        <TabsContent value="bank" className="mt-5">{user?.business_id && <OwnBank bid={user.business_id} ro={user.role === "viewer"} />}</TabsContent>
      </Tabs>
    </div>
  );
}
