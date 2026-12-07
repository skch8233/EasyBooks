import { useEffect } from "react";
import { AiUpload } from "@/components/ai/AiUpload";
import { AiEntries } from "@/components/ai/AiEntries";
import { AiInstruct } from "@/components/ai/AiInstruct";
import { AiLedgers } from "@/components/ai/AiLedgers";
import { AiFinal, AiStats } from "@/components/ai/AiFinal";
import { useGet } from "@/components/ai/common";

export const AiAssistant = ({ bid, ro, role, openBooks, toBank }) => {
  const [s, loadS] = useGet(`/ca/clients/${bid}/ai/summary`);
  const [docs, loadD] = useGet(`/ca/clients/${bid}/ai/docs`);
  const [entries, loadE] = useGet(`/ca/clients/${bid}/ai/entries`);
  const [ledgers, loadL] = useGet(`/ca/clients/${bid}/ai/ledgers`);
  const [hist, loadH] = useGet(`/ca/clients/${bid}/ai/instructions`);
  const [rules, loadR] = useGet(`/ca/clients/${bid}/ai/rules`);
  const all = () => { loadS(); loadD(); loadE(); loadL(); loadH(); loadR(); };
  const reading = (docs || []).some((d) => d.status === "processing");
  useEffect(() => {
    if (!reading) return undefined;
    const t = setInterval(() => { loadD(); loadE(); loadS(); loadL(); }, 3000);
    return () => clearInterval(t);
  }, [reading]); // eslint-disable-line react-hooks/exhaustive-deps
  return (
    <div className="space-y-5" data-testid="ai-assistant">
      <AiStats s={s} />
      <AiUpload bid={bid} ro={ro} docs={docs} onChange={all} toBank={toBank} />
      <AiEntries bid={bid} ro={ro} entries={entries} ledgers={ledgers} onChange={all} />
      <AiInstruct bid={bid} ro={ro} history={hist} rules={rules} onChange={all} />
      <AiLedgers bid={bid} ro={ro} ledgers={ledgers} onChange={all} />
      <AiFinal bid={bid} s={s} isAdmin={role === "admin"} open={(to) => (to === "bank" ? toBank("recon") : openBooks(to))} onChange={all} />
    </div>
  );
};
