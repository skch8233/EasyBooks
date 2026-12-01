import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { useList, Pick, Card } from "@/components/industry/common";

const KEY = "eb_con_project";

export const useConProject = () => {
  const [projects] = useList("/erp/projects");
  const [pid, setPid] = useState(() => localStorage.getItem(KEY) || "");
  useEffect(() => {
    if (projects && projects.length && !projects.some((p) => p.id === pid)) setPid(projects[0].id);
  }, [projects, pid]);
  useEffect(() => { if (pid) localStorage.setItem(KEY, pid); }, [pid]);
  return { projects, pid, setPid, project: (projects || []).find((p) => p.id === pid) };
};

export const ProjectBar = ({ projects, pid, setPid }) => {
  if (projects && projects.length === 0) return (
    <Card data-testid="con-no-projects"><div className="font-semibold">No projects yet</div>
      <p className="text-sm text-slate-500 mt-1">Create the project (work order) first, with its client and contract value.</p>
      <Link to="/erp/projects" className="mt-3 inline-block text-sm font-semibold text-primary hover:underline" data-testid="con-create-project-link">Create a project</Link></Card>
  );
  return (
    <div className="flex flex-wrap items-center gap-3">
      <span className="text-sm font-semibold text-slate-600">Project / site</span>
      <Pick className="min-w-[280px]" value={pid} onChange={setPid} data-testid="con-project-select">
        {(projects || []).map((p) => <option key={p.id} value={p.id}>{p.code} · {p.name}</option>)}
      </Pick>
    </div>
  );
};

export const Tabs = ({ tabs, tab, setTab }) => (
  <div className="flex flex-wrap gap-2 border-b" data-testid="con-tabs">
    {tabs.map(([id, label]) => <button key={id} onClick={() => setTab(id)} data-testid={`con-tab-${id}`}
      className={`-mb-px border-b-2 px-4 py-2.5 text-sm font-medium transition-colors ${tab === id ? "border-primary text-primary" : "border-transparent text-slate-500 hover:text-slate-800"}`}>{label}</button>)}
  </div>
);

export const num = (v) => (v === "" || v == null ? undefined : Number(v));
