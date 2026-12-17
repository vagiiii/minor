import { useEffect, useMemo, useRef, useState, type FormEvent, type ReactNode } from "react";
import {
  Activity, AlertTriangle, BrainCircuit, CalendarClock, CheckCircle2,
  ChevronDown, ChevronRight, Clock3, FileClock, FileText, Filter,
  Fingerprint, FolderOpen, GitBranch, HardDrive, Layers3, Network, Plus,
  ScanSearch, Search, ShieldCheck, Sparkles, UserRound, X, LockKeyhole
} from "lucide-react";
import { motion } from "motion/react";
import { graphEdges, graphNodes } from "./data";
import { useCaseRecords, saveCases, setApiCases, type CaseRecord as CaseItem } from "./caseStore";
import { useEvidenceRecords } from "./evidenceStore";
import { useInvestigationActivity } from "./activityStore";
import { useInvestigatorSession } from "./sessionStore";

export type WorkspacePageName =
  | "Investigations" | "Evidence lab" | "Intelligence graph" | "Timeline"
  | "AI agents" | "Findings" | "Reports" | "Audit trail" | "Settings" | "Help";

const agentRoles = [
  { id: "AGT-01", name: "Artifact Parser", role: "Metadata and artifact extraction", purpose: "Normalise supported artifacts and preserve parser provenance." },
  { id: "AGT-02", name: "Correlation Engine", role: "Entity and relationship discovery", purpose: "Suggest relationships from normalised entities and evidence references." },
  { id: "AGT-03", name: "Timeline Analyst", role: "Event reconstruction", purpose: "Organise source events and identify chronology conflicts." },
  { id: "AGT-04", name: "Investigation Assistant", role: "Evidence inventory review", purpose: "Summarise case evidence records and integrity metadata." },
  { id: "AGT-05", name: "Cited LLM Synthesis", role: "Optional provider-assisted review", purpose: "Synthesize bounded structured summaries with exact source references; human review is mandatory." },
];
function DemoNote({ children = "Illustrative sample data only. This module is not connected to forensic services." }: { children?: string }) {
  return <div className="module-notice"><Sparkles size={14} /><span><strong>DEMO / PROTOTYPE</strong> {children}</span></div>;
}
function ModuleHeader({ number, title, description, action }: { number: string; title: string; description: string; action?: ReactNode }) {
  return <div className="module-heading"><div><div className="eyebrow"><span className="eyebrow-line" /> TRACE-DF / MODULE {number}</div><h1>{title}<span>.</span></h1><p>{description}</p></div>{action ?? <span className="module-status"><i /> BACKEND NOT CONNECTED</span>}</div>;
}
function Panel({ children, className = "" }: { children: ReactNode; className?: string }) {
  return <section className={"module-card " + className}>{children}</section>;
}
function Metric({ title, value, note, icon: Icon }: { title: string; value: string; note: string; icon: typeof Activity }) {
  return <div className="module-metric"><div><span>{title}</span><Icon size={15} /></div><strong>{value}</strong><small>{note}</small></div>;
}
function Tag({ children, tone = "muted" }: { children: string; tone?: "cyan" | "violet" | "amber" | "green" | "muted" }) {
  return <span className={"module-tag tag-" + tone}><i />{children}</span>;
}
function PanelTitle({ eyebrow, title, right }: { eyebrow: string; title: string; right?: ReactNode }) {
  return <div className="module-panel-head"><div><span className="module-kicker">{eyebrow}</span><h2>{title}</h2></div>{right}</div>;
}
function SearchInput({ value, onChange, placeholder }: { value: string; onChange: (value: string) => void; placeholder: string }) {
  return <label className="module-search"><Search size={15} /><input aria-label={placeholder} value={value} onChange={(event) => onChange(event.target.value)} placeholder={placeholder} /></label>;
}

function CasesPage({ onNavigate }: { onNavigate: (path: string) => void }) {
  const items = useCaseRecords();
  const session = useInvestigatorSession();
  const sourceIsApi = session?.mode === "api";
  const [query, setQuery] = useState("");
  const [status, setStatus] = useState("All");
  const [selected, setSelected] = useState<CaseItem | null>(null);
  const [creating, setCreating] = useState(false);
  const [name, setName] = useState("");
  const [category, setCategory] = useState("Digital evidence review");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const createCaseButtonRef = useRef<HTMLButtonElement>(null);
  const selectedCaseHeadingRef = useRef<HTMLHeadingElement>(null);
  const dialogRef = useRef<HTMLFormElement>(null);
  const focusReturnRef = useRef<HTMLElement | null>(null);
  useEffect(() => {
    if (creating) { dialogRef.current?.querySelector<HTMLElement>("[autofocus]")?.focus(); return; }
    if (focusReturnRef.current?.isConnected) focusReturnRef.current.focus();
    else selectedCaseHeadingRef.current?.focus();
    focusReturnRef.current = null;
  }, [creating]);
  const openCreateDialog = () => {
    setError(""); setNotice("");
    focusReturnRef.current = document.activeElement instanceof HTMLElement ? document.activeElement : createCaseButtonRef.current;
    setCreating(true);
  };
  const filtered = useMemo(() => items.filter((item) =>
    (item.id + " " + item.name + " " + item.category + " " + item.owner).toLowerCase().includes(query.toLowerCase()) &&
    (status === "All" || item.status === status)), [items, query, status]);
  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const value = name.trim();
    if (!value || busy) return;
    setBusy(true); setError(""); setNotice("");
    try {
      if (sourceIsApi && session?.api) {
        const created = await session.api.createCase(value, category);
        const latest = await session.api.listCases();
        const evidence = await session.api.listEvidence();
        const counts = new Map<string, number>();
        evidence.forEach((record) => counts.set(record.caseId, (counts.get(record.caseId) ?? 0) + 1));
        const records = latest.map((record) => ({ ...record, evidence: counts.get(record.id) ?? 0 }));
        setApiCases(records);
        setSelected(created);
        setNotice("Case " + created.id + " was created by the Flask API.");
      } else {
        const item: CaseItem = {
          id: "TRC-LOCAL-" + String(items.length + 1).padStart(3, "0"),
          name: value, category, owner: "Current demo investigator", evidence: 0,
          status: "Active", updatedAt: new Date().toLocaleDateString("en-GB"), source: "demo",
        };
        saveCases([item, ...items]);
        setSelected(item);
        setNotice("A browser-session demo case was created; it is not a server record.");
      }
      setName(""); setCreating(false);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not create the case.");
    } finally { setBusy(false); }
  };
  const nextStatus = selected?.status === "Active" ? "in_progress" : selected?.status === "Processing" ? "under_review" : selected?.status === "Review" ? "closed" : null;
  const transitionCase = async () => {
    if (!session?.api || !selected || !nextStatus || busy) return;
    setBusy(true); setError(""); setNotice("");
    try {
      await session.api.changeCaseStatus(selected.id, nextStatus);
      const latest = await session.api.listCases();
      const evidence = await session.api.listEvidence();
      const counts = new Map<string, number>();
      evidence.forEach((record) => counts.set(record.caseId, (counts.get(record.caseId) ?? 0) + 1));
      const records = latest.map((record) => ({ ...record, evidence: counts.get(record.id) ?? 0 }));
      setApiCases(records);
      setSelected(records.find((record) => record.id === selected.id) ?? null);
      setNotice("Case lifecycle updated by the Flask API.");
    } catch (cause) { setError(cause instanceof Error ? cause.message : "Case transition failed."); }
    finally { setBusy(false); }
  };
  return <>
    <ModuleHeader number="02" title="Investigations" description="Create, organise and review case workspaces."
      action={<button ref={createCaseButtonRef} className="button-primary" onClick={openCreateDialog}><Plus size={15}/> {sourceIsApi ? "New case" : "New demo case"}</button>} />
    <DemoNote>{sourceIsApi ? "Case records and lifecycle changes are backed by the authenticated Flask API." : "Case records are shared demo fixtures. They are browser-session examples only."}</DemoNote>
    {notice && <p className="report-preview-status" role="status">{notice}</p>}
    {error && <p className="login-error" role="alert">{error}</p>}
    {selected ? <Panel className="case-detail-card">
      <button className="module-back" onClick={() => setSelected(null)}>← Back to investigations</button>
      <div className="case-detail-head"><div><span className="module-kicker">{selected.id} / CASE WORKSPACE</span><h2 ref={selectedCaseHeadingRef} tabIndex={-1}>{selected.name}</h2><p>{selected.category} · Owner: {selected.owner}</p></div><Tag tone={selected.status === "Active" ? "cyan" : selected.status === "Review" ? "violet" : selected.status === "Closed" ? "green" : "amber"}>{selected.status}</Tag></div>
      <div className="module-metrics"><Metric title="REGISTERED EVIDENCE" value={String(selected.evidence).padStart(2,"0")} icon={Fingerprint} note="Server record count"/><Metric title="CASE OWNER" value={selected.owner} icon={UserRound} note="Creator identity returned by API"/><Metric title="CASE STATE" value={selected.status} icon={FolderOpen} note="Current backend lifecycle"/></div>
      {sourceIsApi && nextStatus && <button className="button-primary" disabled={busy} onClick={()=>void transitionCase()}>{busy?"Updating…": "Move case to " + (nextStatus==="in_progress"?"In progress":nextStatus==="under_review"?"Under review":"Closed")} <ChevronRight size={15}/></button>}
      <button className="secondary-button" onClick={() => onNavigate("/cases/" + encodeURIComponent(selected.id) + "/overview")}>Open case workspace <ChevronRight size={15}/></button>
    </Panel> : <Panel>
      <div className="module-toolbar"><SearchInput value={query} onChange={setQuery} placeholder="Search case ID, name, category or owner"/><label className="module-select"><Filter size={14}/><select aria-label="Filter cases by status" value={status} onChange={(event)=>setStatus(event.target.value)}><option>All</option><option>Active</option><option>Review</option><option>Processing</option><option>Closed</option></select><ChevronDown size={13}/></label><span className="module-record-count">{filtered.length} / {items.length} CASES</span></div>
      <div className="module-table-wrap"><table className="module-table"><thead><tr><th>CASE</th><th>CATEGORY</th><th>OWNER</th><th>EVIDENCE</th><th>STATUS</th><th/></tr></thead><tbody>{filtered.map((item)=><tr key={item.id}><td><button type="button" className="case-row-open" aria-label={item.name + ", case " + item.id} onClick={()=>setSelected(item)}><strong>{item.name}</strong><small>{item.id}</small></button></td><td>{item.category}</td><td>{item.owner}</td><td className="mono-value">{String(item.evidence).padStart(2,"0")}</td><td><Tag tone={item.status==="Active"?"cyan":item.status==="Review"?"violet":item.status==="Closed"?"green":"amber"}>{item.status}</Tag></td><td><ChevronRight size={15}/></td></tr>)}{!filtered.length&&<tr><td colSpan={6} className="module-empty">No cases match your search.</td></tr>}</tbody></table></div>
    </Panel>}
    {creating && <div className="module-modal-backdrop" onMouseDown={(event)=>{if(event.target===event.currentTarget&&!busy)setCreating(false);}}><form ref={dialogRef} className="module-modal" role="dialog" aria-modal="true" aria-labelledby="create-case-title" onSubmit={(event)=>void submit(event)}><div className="module-modal-head"><div><span className="module-kicker">{sourceIsApi?"CONNECTED CASE REGISTER":"LOCAL INTERACTION / DEMO"}</span><h2 id="create-case-title">{sourceIsApi?"Create investigation case":"Create sample case"}</h2></div><button type="button" className="icon-button" onClick={()=>setCreating(false)} disabled={busy} aria-label="Close"><X size={17}/></button></div><label>Case title<input autoFocus required maxLength={200} value={name} onChange={(event)=>setName(event.target.value)} placeholder="e.g. Operation Northstar"/></label><label>Case description / category<input required maxLength={200} value={category} onChange={(event)=>setCategory(event.target.value)} placeholder="e.g. Endpoint investigation"/></label>{sourceIsApi?<div className="module-callout"><ShieldCheck size={16}/><div><strong>Server-backed case creation.</strong><span>The Flask API assigns the authoritative case ID, creator and timestamps. The case will appear only after the server confirms creation.</span></div></div>:<div className="module-callout"><AlertTriangle size={16}/><div><strong>Demo-only record.</strong><span>This creates a browser-session sample, not a backend investigation.</span></div></div>}{error&&<p className="login-error" role="alert">{error}</p>}<div className="module-modal-actions"><button type="button" className="secondary-button" onClick={()=>setCreating(false)} disabled={busy}>Cancel</button><button type="submit" className="button-primary" disabled={busy||!name.trim()||!category.trim()}>{busy?<><span className="login-spinner"/> Creating…</>:<><Plus size={15}/> {sourceIsApi?"Create case":"Create demo case"}</>}</button></div></form></div>}
  </>;
}

function EvidencePage({ onNavigate }: { onNavigate: (path: string) => void }) {
  const [query, setQuery] = useState("");
  const [selectedId, setSelectedId] = useState("");
  const [caseFilter, setCaseFilter] = useState("All");
  const [typeFilter, setTypeFilter] = useState("All");
  const records = useEvidenceRecords();
  const caseOptions = Array.from(new Set(records.map((item) => item.caseId)));
  const typeOptions = Array.from(new Set(records.map((item) => item.type)));
  const rows = records.filter((item) =>
    (item.name + " " + item.id + " " + item.caseId).toLowerCase().includes(query.trim().toLowerCase()) &&
    (caseFilter === "All" || item.caseId === caseFilter) &&
    (typeFilter === "All" || item.type === typeFilter),
  );
  const selected = rows.find((item) => item.id === selectedId) ?? rows[0] ?? null;
  const session = useInvestigatorSession();
  const sourceIsApi = session?.mode === "api";
  return <>
    <ModuleHeader number="03" title="Evidence laboratory" description="Inspect registered artifacts, provenance and integrity metadata." />
    <DemoNote>{sourceIsApi ? "Evidence records are loaded from the authenticated Flask API. Uploads and integrity re-checks are available inside the relevant case workspace." : "Evidence records are shared demo fixtures. Use a case workspace to preview the metadata-only intake form; no demo file is uploaded or hashed."}</DemoNote>
    <div className="module-metrics"><Metric title="REGISTERED ITEMS" value={String(records.length).padStart(2,"0")} icon={Fingerprint} note="Shared repository"/><Metric title="SOURCE" value={sourceIsApi?"API":"DEMO"} icon={HardDrive} note="Current data source"/><Metric title="INTEGRITY CHECKS" value="Server only" icon={ShieldCheck} note="No client-side digest"/></div>
    <div className="module-two-column">
      <Panel><PanelTitle eyebrow="EVIDENCE INVENTORY" title="Registered artifacts" right={<span className="module-record-count">{rows.length} / {records.length} RECORDS</span>}/>
        <div className="evidence-filter-stack"><SearchInput value={query} onChange={setQuery} placeholder="Search evidence or case ID"/><div className="evidence-filter-row">
          <label className="module-select"><Filter size={14}/><select aria-label="Filter evidence by case" value={caseFilter} onChange={(event)=>setCaseFilter(event.target.value)}><option>All</option>{caseOptions.map((value)=><option key={value}>{value}</option>)}</select><ChevronDown size={13}/></label>
          <label className="module-select"><span className="module-kicker">TYPE</span><select aria-label="Filter evidence by type" value={typeFilter} onChange={(event)=>setTypeFilter(event.target.value)}><option>All</option>{typeOptions.map((value)=><option key={value}>{value}</option>)}</select><ChevronDown size={13}/></label>
        </div></div>
        <div className="evidence-list">{rows.map((item)=><button type="button" key={item.id} className={"evidence-row "+(selected?.id===item.id?"evidence-row-selected":"")} aria-pressed={selected?.id===item.id} onClick={()=>setSelectedId(item.id)}><div className="evidence-file-icon"><FileText size={17}/></div><div className="evidence-file-copy"><strong>{item.name}</strong><span>{item.id} · {item.type}</span><small>{item.size} · {item.caseId}</small></div><ChevronRight size={15}/></button>)}{!rows.length&&<div className="module-empty">No evidence matches. Clear the filters to view the inventory.</div>}</div>
        {(query||caseFilter!=="All"||typeFilter!=="All")&&<button className="module-reset-link" onClick={()=>{setQuery("");setCaseFilter("All");setTypeFilter("All");}}>Clear evidence filters</button>}
      </Panel>
      <Panel className="evidence-detail">{selected?<><PanelTitle eyebrow="ARTIFACT RECORD" title={selected.name} right={<Tag tone={selected.origin==="api"?"green":selected.origin==="local-draft"?"amber":"muted"}>{selected.origin==="api"?"Server record":selected.origin==="local-draft"?"Local draft":"Demo record"}</Tag>}/>
        <dl className="detail-grid-list"><div><dt>Evidence ID</dt><dd>{selected.id}</dd></div><div><dt>Case reference</dt><dd>{selected.caseId}</dd></div><div><dt>Source</dt><dd>{selected.source}</dd></div><div><dt>Type / size</dt><dd>{selected.type} · {selected.size}</dd></div><div><dt>Digest algorithm</dt><dd>{selected.sha256?"SHA-256 · server supplied":"Not calculated"}</dd></div><div><dt>Digest state</dt><dd className="hash-value">{selected.sha256??"Not calculated — awaiting trusted backend response"}</dd></div></dl>
        <div className="module-callout"><ShieldCheck size={17}/><div><strong>{selected.sha256?"Server digest available":"No trusted digest available"}</strong><span>A browser selection or local draft is never a verification result. Run verification in the case workspace after server acquisition.</span></div></div>
        <button type="button" className="secondary-button" onClick={()=>onNavigate("/cases/"+encodeURIComponent(selected.caseId)+"/evidence")}>Open case evidence workflow <ChevronRight size={14}/></button>
      </>:<div className="module-empty evidence-no-selection">No evidence matches. Clear the search or filters.</div>}</Panel>
    </div>
  </>;
}

function AgentsPage() {
  const cases = useCaseRecords();
  const [selectedAgentId, setSelectedAgentId] = useState(agentRoles[0].id);
  const [caseId, setCaseId] = useState("");
  const [objective, setObjective] = useState("Review the selected case context and list the questions an investigator should verify.");
  const [preview, setPreview] = useState<{ agentId: string; caseId: string; objective: string } | null>(null);
  const session = useInvestigatorSession();
  const [execution, setExecution] = useState<unknown>(null);
  const [executionError, setExecutionError] = useState("");
  const [executing, setExecuting] = useState(false);
  const executionAgentIds: Record<string, "evidence_inventory" | "artifact_review" | "timeline_review" | "correlation_review" | "historical_review"> = {
    "AGT-01": "artifact_review", "AGT-02": "correlation_review",
    "AGT-03": "timeline_review", "AGT-04": "evidence_inventory",
  };
  useEffect(() => {
    if (!caseId && cases.length) setCaseId(cases[0].id);
    else if (caseId && !cases.some((item) => item.id === caseId)) setCaseId(cases[0]?.id ?? "");
  }, [cases, caseId]);
  const selectedAgent = agentRoles.find((agent) => agent.id === selectedAgentId) ?? agentRoles[0];
  const selectedCase = cases.find((item) => item.id === caseId) ?? null;
  const createPreview = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const cleanObjective = objective.trim();
    if (!cleanObjective || !selectedCase) return;
    setPreview({ agentId: selectedAgent.id, caseId: selectedCase.id, objective: cleanObjective });
    setExecution(null);
    setExecutionError("");
  };
  const executeAgent = async () => {
    if (!session?.api || !selectedCase || !preview) return;
    setExecuting(true);
    setExecutionError("");
    setExecution(null);
    try {
      const result = preview.agentId === "AGT-05"
        ? await session.api.runLLMSynthesis(selectedCase.id, preview.objective)
        : await session.api.runAgent(selectedCase.id, executionAgentIds[preview.agentId], preview.objective);
      setExecution(result);
    } catch (error) {
      setExecutionError(error instanceof Error ? error.message : "Agent task failed.");
    } finally {
      setExecuting(false);
    }
  };
  const previewCase = cases.find((item) => item.id === preview?.caseId);
  return <>
    <ModuleHeader number="05" title="AI operations" description="Configure evidence-linked task specifications and inspect agent responsibilities." />
    <DemoNote>{session?.mode === "api" ? "Four deterministic workflows and one optional provider-assisted LLM synthesis task are available. LLM synthesis is disabled until the server is explicitly configured; every output remains a human-reviewed suggestion." : "Demo mode supports task design only. Sign in to the connected Flask API to execute bounded analyst workflows."}</DemoNote>
    <div className="module-metrics"><Metric title="DEFINED AGENT ROLES" value={String(agentRoles.length).padStart(2,"0")} icon={BrainCircuit} note="Bounded workflow roles"/><Metric title="EXECUTION MODE" value={session?.mode === "api" ? "API" : "DEMO"} icon={Activity} note={session?.mode === "api" ? "Read-only tasks available" : "Preview only"}/><Metric title="TASK SPEC PREVIEWS" value={preview?"01":"00"} icon={CheckCircle2} note="Local UI state only"/></div>
    <Panel>
      <PanelTitle eyebrow="ORCHESTRATION WORKSPACE" title="Analyst task catalogue" right={<Tag tone={session?.mode === "api" ? "green" : "amber"}>{session?.mode === "api" ? "Read-only execution" : "Preview only"}</Tag>}/>
      <div className="agent-module-grid">{agentRoles.map((agent,index)=><article className={"agent-module-card "+(selectedAgentId===agent.id?"agent-module-card-selected":"")} key={agent.id}>
        <div className="agent-module-icon">{index===0?<ScanSearch size={18}/>:index===1?<GitBranch size={18}/>:index===2?<CalendarClock size={18}/>:<BrainCircuit size={18}/>}</div>
        <span className="module-kicker">{agent.id}</span><strong>{agent.name}</strong><span>{agent.role}</span><p>{agent.purpose}</p>
        <button type="button" className="secondary-button agent-configure-button" aria-pressed={selectedAgentId===agent.id} onClick={()=>{setSelectedAgentId(agent.id);setPreview(null);}}>Configure task <ChevronRight size={13}/></button>
      </article>)}</div>
    </Panel>
    <Panel className="agent-task-builder">
      <PanelTitle eyebrow="TASK SPECIFICATION BUILDER" title="Prepare a bounded task" right={<Tag tone="amber">Preview only</Tag>}/>
      <form onSubmit={createPreview} className="agent-task-form">
        <label>Agent role<select value={selectedAgentId} onChange={(event)=>{setSelectedAgentId(event.target.value);setPreview(null);}}>{agentRoles.map((agent)=><option key={agent.id} value={agent.id}>{agent.id} · {agent.name}</option>)}</select></label>
        <label>Case context<select value={caseId} onChange={(event)=>{setCaseId(event.target.value);setPreview(null);}} disabled={!cases.length}>{cases.map((item)=><option key={item.id} value={item.id}>{item.id} · {item.name}</option>)}</select></label>
        <label className="agent-objective-field">Task objective<textarea rows={3} maxLength={600} value={objective} onChange={(event)=>{setObjective(event.target.value);setPreview(null);}} placeholder="Describe what the agent should prepare for investigator review."/></label>
        <div className="module-callout"><LockKeyhole size={16}/><div><strong>Bounded execution and human review.</strong><span>Deterministic tasks read only the selected case's stored records. The optional LLM task sends bounded structured summaries to the explicitly configured HTTPS provider, never original evidence bytes; uncited claims are discarded. No task can modify evidence, create findings or approve decisions.</span></div></div>
        <div className="module-modal-actions"><button type="submit" className="button-primary" disabled={!objective.trim()||!selectedCase}>Build task specification <ChevronRight size={14}/></button><button type="button" className="secondary-button" onClick={()=>{setPreview(null);setObjective("");}}>Clear preview</button></div>
      </form>
      {preview&&<div className="agent-task-preview" aria-live="polite"><div className="agent-task-preview-head"><div><span className="module-kicker">LOCAL TASK SPECIFICATION</span><strong>{agentRoles.find((agent)=>agent.id===preview.agentId)?.name}</strong></div><Tag tone="amber">Not executed</Tag></div><dl className="detail-grid-list"><div><dt>Task owner</dt><dd>Investigator review required</dd></div><div><dt>Case context</dt><dd>{preview.caseId} · {previewCase?.name ?? "Case no longer available"}</dd></div><div><dt>Data source</dt><dd>{previewCase?.source === "api" ? "Flask API case" : "Demo case record"}</dd></div><div><dt>Execution status</dt><dd>Not requested</dd></div><div><dt>Output rule</dt><dd>Suggestions with source references only</dd></div></dl><p>{preview.objective}</p></div>}
      <div className="module-modal-actions">
        <button type="button" className="button-primary" disabled={!preview || session?.mode !== "api" || executing} onClick={executeAgent}>
          {executing ? "Running task…" : preview?.agentId === "AGT-05" ? "Run optional LLM synthesis" : "Run read-only analyst task"} <ChevronRight size={14}/>
        </button>
        <span className="module-muted">{session?.mode !== "api" ? "Connected API sign-in required." : "Execution is recorded in the case audit trail."}</span>
      </div>
      {executionError && <div className="module-callout" role="alert"><AlertTriangle size={16}/><div><strong>Task could not run</strong><span>{executionError}</span></div></div>}
      {Boolean(execution) && <div className="agent-task-preview" aria-live="polite"><div className="agent-task-preview-head"><strong>Completed task result</strong><Tag tone="green">Completed · review required</Tag></div><pre className="agent-result-json">{JSON.stringify(execution, null, 2)}</pre></div>}
    </Panel>
    <div className="module-callout"><BrainCircuit size={17}/><div><strong>Investigator remains the decision-maker.</strong><span>AI outputs must be suggestions, preserve source references and tool/model provenance, and require an explicit review before they can influence a case finding.</span></div></div>
  </>;
}

function GraphPage({ reducedMotion }: { reducedMotion: boolean }) {
  const [selected, setSelected] = useState<string>(graphNodes[0].id);
  const [hovered, setHovered] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  const [filter, setFilter] = useState("All");
  const visibleNodes = useMemo(() => graphNodes.filter((item) =>
    (filter === "All" || item.kind === filter) &&
    (!query.trim() || (item.label + " " + item.id).toLowerCase().includes(query.trim().toLowerCase())),
  ), [filter, query]);
  const visibleIds = new Set<string>(visibleNodes.map((item) => item.id));
  useEffect(() => {
    if (visibleNodes.length > 0 && !visibleIds.has(selected)) setSelected(visibleNodes[0].id);
  }, [visibleNodes, selected]);
  const node = visibleNodes.find((item) => item.id === selected) ?? visibleNodes[0] ?? graphNodes[0];
  const activeId = hovered ?? node.id;
  const positions = Object.fromEntries(graphNodes.map((item) => [item.id, item]));
  const descriptions: Record<string, string> = {
    case: "Central case reference for this synthetic relationship example.",
    device: "Illustrative device entity. A real entity must reference its source artifact.",
    account: "Illustrative account entity. No account data has been extracted.",
    file: "Illustrative evidence artifact. No original file is stored in this graph.",
    event: "Illustrative event node. It is not a parsed event or verified timestamp.",
    hash: "Illustrative integrity-related node. It is not a real digest or verification result.",
  };
  return <>
    <ModuleHeader number="04" title="Intelligence graph" description="Explore the relationships that connect evidence, entities and events." />
    <DemoNote>The graph is synthetic. It is not derived from uploaded evidence or a persisted knowledge graph.</DemoNote>
    <Panel>
      <PanelTitle eyebrow="RELATIONSHIP EXPLORER" title="Case context map" right={<Tag>Sample graph</Tag>} />
      <div className="relationship-graph-toolbar">
        <SearchInput value={query} onChange={setQuery} placeholder="Find a node or identifier" />
        <label className="module-select"><Filter size={14} /><select aria-label="Filter relationship node type" value={filter} onChange={(event) => setFilter(event.target.value)}>
          <option>All</option><option value="core">Case</option><option value="entity">Entity</option><option value="evidence">Evidence</option><option value="event">Event</option><option value="verified">Integrity</option>
        </select><ChevronDown size={13} /></label>
        <span className="module-record-count">{visibleNodes.length} / {graphNodes.length} NODES</span>
      </div>
      <div className="intelligence-workspace">
        <div className="intelligence-canvas" role="group" aria-label="Synthetic evidence relationship graph">
          <div className="network-grid" />
          <svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
            {graphEdges.filter(([from, to]) => visibleIds.has(from) && visibleIds.has(to)).map(([from, to]) => {
              const a = positions[from];
              const b = positions[to];
              const active = activeId === from || activeId === to;
              return <motion.line key={from + "-" + to} x1={a.x} y1={a.y} x2={b.x} y2={b.y}
                stroke="#c78761" strokeDasharray="1.8 1.4"
                initial={reducedMotion ? false : { opacity: 0 }}
                animate={{ opacity: active ? 0.9 : 0.28, strokeWidth: active ? 0.55 : 0.3 }}
                transition={{ duration: reducedMotion ? 0 : 0.24 }} />;
            })}
          </svg>
          {visibleNodes.map((item, index) => (
            <motion.button type="button" key={item.id}
              className={"intelligence-node node-" + item.kind + (node.id === item.id ? " node-selected" : "")}
              style={{ left: item.x + "%", top: item.y + "%", x: "-50%", y: "-50%" }}
              aria-label={item.label + " node, " + item.kind}
              aria-pressed={node.id === item.id}
              onClick={() => setSelected(item.id)}
              onMouseEnter={() => setHovered(item.id)}
              onMouseLeave={() => setHovered(null)}
              onFocus={() => setHovered(item.id)}
              onBlur={() => setHovered(null)}
              initial={reducedMotion ? false : { opacity: 0, scale: 0.82 }}
              animate={{ opacity: 1, scale: node.id === item.id ? 1.08 : 1 }}
              whileHover={reducedMotion ? undefined : { scale: 1.14 }}
              whileTap={reducedMotion ? undefined : { scale: 0.96 }}
              transition={{ duration: reducedMotion ? 0 : 0.3, delay: reducedMotion ? 0 : index * 0.045 }}
            ><i /><span>{item.label}</span></motion.button>
          ))}
          {!visibleNodes.length && <div className="case-graph-empty">No nodes match this search or filter.</div>}
          <span className="graph-canvas-caption">SYNTHETIC TRAINING FIXTURE · SELECT A NODE</span>
        </div>
        <aside className="intelligence-inspector" aria-live="polite">
          <span className="module-kicker">SELECTED NODE / {node.id.toUpperCase()}</span>
          <div className={"inspector-node-icon inspector-" + node.kind}><Network size={20} /></div>
          <h3>{node.label}</h3>
          <p>NODE TYPE · {node.kind.toUpperCase()}</p>
          <p className="relationship-node-description">{descriptions[node.id]}</p>
          <dl className="detail-grid-list">
            <div><dt>Fixture ID</dt><dd>{node.id}</dd></div>
            <div><dt>Source reference</dt><dd>Not available</dd></div>
            <div><dt>Provenance</dt><dd>Synthetic only</dd></div>
          </dl>
          <div className="module-callout"><AlertTriangle size={15} /><div><strong>Not an evidentiary conclusion</strong><span>A production edge must retain the method and source artifact references that support it.</span></div></div>
        </aside>
      </div>
      <div className="relationship-legend" aria-label="Graph node legend">
        <span><i className="legend-core" /> Case</span><span><i className="legend-entity" /> Entity</span>
        <span><i className="legend-evidence" /> Evidence</span><span><i className="legend-event" /> Event</span>
        <span><i className="legend-integrity" /> Integrity</span>
      </div>
    </Panel>
  </>;
}
function TimelinePage() {
  const { events, loading, error } = useInvestigationActivity();
  const session = useInvestigatorSession();
  const [filter, setFilter] = useState("All");
  const [query, setQuery] = useState("");
  const [selectedId, setSelectedId] = useState("");
  const rows = events.filter((event) =>
    (filter === "All" || event.kind === filter) &&
    (event.id + " " + event.title + " " + event.source + " " + event.caseId + " " + event.date).toLowerCase().includes(query.trim().toLowerCase()),
  );
  const selected = rows.find((event) => event.id === selectedId) ?? rows[0] ?? null;
  const sourceLabel = session?.mode === "api" ? "Flask case activity" : "Synthetic fixtures";
  return <>
    <ModuleHeader number="06" title="Timeline reconstruction" description="Review chronological events alongside their source references." />
    <DemoNote>{session?.mode === "api" ? "Events are loaded from authenticated case-activity endpoints. Timestamps are displayed in this browser's locale; timezone reconciliation is not implemented." : "Events are fictional fixtures. No source data has been parsed and timezone normalisation is not implemented."}</DemoNote>
    <div className="module-metrics"><Metric title="ACTIVITY EVENTS" value={String(events.length).padStart(2,"0")} icon={CalendarClock} note={sourceLabel}/><Metric title="SOURCE TYPES" value={String(new Set(events.map((event)=>event.kind)).size).padStart(2,"0")} icon={Layers3} note="Event categories"/><Metric title="TIMEZONE NORMALISATION" value="Pending" icon={Clock3} note="Requires source-aware handling"/></div>
    <Panel>
      <PanelTitle eyebrow="CHRONOLOGY / ALL ACCESSIBLE CASES" title="Event sequence" right={<span className="module-record-count">{rows.length} / {events.length} EVENTS</span>}/>
      <div className="timeline-browser-toolbar"><SearchInput value={query} onChange={setQuery} placeholder="Search event, evidence ID or case reference"/><label className="module-select"><Filter size={14}/><select aria-label="Filter timeline by event category" value={filter} onChange={(event)=>setFilter(event.target.value)}><option>All</option><option>Case</option><option>Evidence</option><option>Integrity</option><option>Review</option><option>Activity</option></select><ChevronDown size={13}/></label></div>
      {loading ? <div className="module-empty">Loading case activity…</div> : error ? <div className="module-empty">{error}</div> : <div className="timeline-browser-grid">
        <div className="timeline-list">{rows.map((event)=><div className={"timeline-item timeline-item-selectable "+(selected?.id===event.id?"timeline-item-active":"")} key={event.id}>
          <div className="timeline-axis"><span/><i/></div>
          <div className="timeline-date"><strong>{event.time}</strong><small>{event.date}</small></div>
          <div className="timeline-content"><div className="timeline-content-top"><button type="button" className="timeline-event-title" onClick={()=>setSelectedId(event.id)}>{event.title}</button><Tag tone="violet">{event.kind}</Tag></div><p>{event.source} · {event.caseId}</p><small>{event.id} · {event.actor || (session?.mode==="api"?"Actor not returned":"Demo investigator")}</small></div>
        </div>)}{!rows.length&&<div className="module-empty">No events match your search or category filter.</div>}</div>
        <aside className="timeline-selection-card" aria-live="polite">{selected?<><span className="module-kicker">SELECTED EVENT / {selected.id}</span><h3>{selected.title}</h3><Tag tone="violet">{selected.kind}</Tag><dl className="detail-grid-list"><div><dt>Case</dt><dd>{selected.caseId}</dd></div><div><dt>Date shown</dt><dd>{selected.date}</dd></div><div><dt>Time shown</dt><dd>{selected.time}</dd></div><div><dt>Source reference</dt><dd>{selected.source}</dd></div><div><dt>Actor</dt><dd>{selected.actor || "Not returned"}</dd></div><div><dt>Provenance</dt><dd>{sourceLabel}</dd></div></dl><div className="module-callout"><AlertTriangle size={15}/><div><strong>Not a parser-derived chronology.</strong><span>These records represent case custody/activity events only. Parsed artifact events and timezone reconciliation remain future backend work.</span></div></div></>:<div className="module-empty">Select an event to inspect its details.</div>}</aside>
      </div>}
    </Panel>
  </>;
}

function AuditPage() {
  const { events, loading, error } = useInvestigationActivity();
  const session = useInvestigatorSession();
  const [query, setQuery] = useState("");
  const [filter, setFilter] = useState("All");
  const [selectedId, setSelectedId] = useState("");
  const rows = events.filter((event) =>
    (filter === "All" || event.kind === filter) &&
    (event.id + " " + event.title + " " + event.source + " " + event.caseId + " " + (event.actor ?? "")).toLowerCase().includes(query.trim().toLowerCase()),
  );
  const selected = rows.find((event) => event.id === selectedId) ?? rows[0] ?? null;
  const sourceLabel = session?.mode === "api" ? "Flask custody/activity record" : "Frontend demo fixture";
  return <>
    <ModuleHeader number="09" title="Audit trail" description="Inspect case activity and understand which records are authoritative." />
    <DemoNote>{session?.mode === "api" ? "Events are returned by the Flask custody/activity endpoint. They represent application custody events, not a complete operating-system audit log." : "These examples are not an authoritative audit log and cannot establish who performed a real action. Live records must come from the backend."}</DemoNote>
    <Panel>
      <PanelTitle eyebrow="ACTIVITY HISTORY" title="Case activity records" right={<Tag>{session?.mode === "api" ? "API records" : "Demo records"}</Tag>}/>
      <div className="audit-browser-toolbar"><SearchInput value={query} onChange={setQuery} placeholder="Search event, case, evidence or actor"/><label className="module-select"><Filter size={14}/><select aria-label="Filter audit events by category" value={filter} onChange={(event)=>setFilter(event.target.value)}><option>All</option><option>Case</option><option>Evidence</option><option>Integrity</option><option>Review</option><option>Activity</option></select><ChevronDown size={13}/></label></div>
      {loading ? <div className="module-empty">Loading case activity…</div> : error ? <div className="module-empty">{error}</div> : <div className="audit-browser-grid">
        <div className="audit-list">{rows.map((event)=><button type="button" key={event.id} className={"audit-row audit-row-button "+(selected?.id===event.id?"audit-row-selected":"")} aria-pressed={selected?.id===event.id} onClick={()=>setSelectedId(event.id)}><div className="audit-icon"><FileClock size={16}/></div><div className="audit-main"><strong>{event.title}</strong><span>{event.id} · {event.caseId} · {event.source}</span></div><div className="audit-meta"><span>{event.actor || "ACTOR NOT RETURNED"}</span><time>{event.date} · {event.time}</time></div></button>)}{!rows.length&&<div className="module-empty">No activity records match your filters.</div>}</div>
        <aside className="audit-inspector" aria-live="polite">{selected?<><span className="module-kicker">EVENT DETAIL / {selected.id}</span><h3>{selected.title}</h3><Tag tone="muted">{selected.kind}</Tag><dl className="detail-grid-list"><div><dt>Case</dt><dd>{selected.caseId}</dd></div><div><dt>Displayed time</dt><dd>{selected.date} · {selected.time}</dd></div><div><dt>Reference</dt><dd>{selected.source}</dd></div><div><dt>Actor</dt><dd>{selected.actor || "Not returned by API"}</dd></div><div><dt>Event source</dt><dd>{sourceLabel}</dd></div></dl><p>Event title and details are supplied by the application custody log. This view does not extend or alter the backend record.</p></>:<div className="module-empty">Choose an event to inspect its details.</div>}</aside>
      </div>}
      <div className="module-callout"><ShieldCheck size={16}/><div><strong>Audit completeness is a backend responsibility.</strong><span>Server-side actor identity, trusted timestamps, request context, append-only protection and appropriate retention are still required for a defensible production audit trail.</span></div></div>
    </Panel>
  </>;
}

function SettingsPage({
  motionEnabled,
  onMotionEnabledChange,
  density,
  onDensityChange,
}: {
  motionEnabled: boolean;
  onMotionEnabledChange: (enabled: boolean) => void;
  density: "Comfortable" | "Compact";
  onDensityChange: (density: "Comfortable" | "Compact") => void;
}) {
  return <>
    <ModuleHeader number="10" title="Workspace settings" description="Presentation preferences and accessibility options." />
    <DemoNote>Motion and density preferences apply across this app session. System-level reduced-motion settings always take precedence. Account-wide settings will require authentication APIs.</DemoNote>
    <Panel className="settings-module"><PanelTitle eyebrow="ACCESSIBILITY AND PRESENTATION" title="Interface preferences" /><div className="settings-row"><div><strong>Enhanced interface motion</strong><span>Enable page transitions and decorative motion when your system allows it.</span></div><button type="button" className={"toggle-switch " + (motionEnabled ? "toggle-on" : "")} role="switch" aria-label="Enhanced interface motion" aria-checked={motionEnabled} onClick={() => onMotionEnabledChange(!motionEnabled)}><i /></button></div><div className="settings-row"><div><strong>Interface density</strong><span>Compact mode reduces spacing in module cards, metrics and tables.</span></div><select aria-label="Interface density" value={density} onChange={(event) => onDensityChange(event.target.value as "Comfortable" | "Compact")}><option>Comfortable</option><option>Compact</option></select></div><div className="settings-row"><div><strong>Forensic data handling</strong><span>Evidence access, retention and audit policies are controlled by the backend.</span></div><Tag>Server controlled</Tag></div></Panel>
  </>;
}


function HelpPage() {
  return <>
    <ModuleHeader number="11" title="Help and project guide" description="Understand the prototype and the workflow it is intended to support." />
    <DemoNote>This build is a frontend prototype. Do not use it to perform or document a real investigation.</DemoNote>
    <div className="help-grid">{[
      ["01", "Case first", "Every evidence item, event, finding and report belongs to a case workspace."],
      ["02", "Evidence provenance", "Preserve source details and distinguish original evidence from derived artifacts."],
      ["03", "Integrity is server-side", "The authoritative digest and re-check result must be calculated and recorded by the trusted backend."],
      ["04", "AI supports investigators", "Machine-generated suggestions require source references and investigator review."],
      ["05", "Prototype data is fictional", "Names, timestamps, hashes, metrics and relationships in this build are synthetic examples."],
      ["06", "Team hand-off", "Vagisha owns the React interface; Vaidika owns the Python/Flask backend services and the API contract."],
    ].map(([number, title, description]) => <Panel className="help-card" key={number}><span className="module-kicker">GUIDE / {number}</span><h3>{title}</h3><p>{description}</p></Panel>)}</div>
  </>;
}



function ConnectedGraphPage({ initialCaseId }: { initialCaseId?: string }) {
  const session=useInvestigatorSession();
  const cases=useCaseRecords().filter((item)=>item.source==="api");
  const [caseId,setCaseId]=useState(initialCaseId??cases[0]?.id??"");
  const [graph,setGraph]=useState<{nodes:Array<Record<string,unknown>>;edges:Array<Record<string,unknown>>;note?:string}|null>(null);
  const [historical,setHistorical]=useState<Array<Record<string,unknown>>>([]);
  const [historicalGraph,setHistoricalGraph]=useState<{nodes?:Array<Record<string,unknown>>;edges?:Array<Record<string,unknown>>;note?:string}|null>(null);
  const [loading,setLoading]=useState(false);
  const [historyLoading,setHistoryLoading]=useState(false);
  const [error,setError]=useState("");
  const [historyError,setHistoryError]=useState("");
  const [query,setQuery]=useState("");
  const [selected,setSelected]=useState("");
  const [rationales,setRationales]=useState<Record<number,string>>({});
  const [busyId,setBusyId]=useState<number|null>(null);
  const [notice,setNotice]=useState("");
  useEffect(()=>{
    if(!session?.api||!caseId){setGraph(null);setHistorical([]);setHistoricalGraph(null);return;}
    let active=true;setLoading(true);setError("");setHistoryLoading(true);setHistoryError("");
    Promise.all([session.api.getGraph(caseId),session.api.getHistoricalCandidates(caseId),session.api.getHistoricalGraph(caseId)]).then(([raw,candidates,history])=>{
      if(!active)return;
      const value=raw as {nodes?:Array<Record<string,unknown>>;edges?:Array<Record<string,unknown>>;note?:string};
      const candidateValue=candidates as {items?:Array<Record<string,unknown>>};
      const historyValue=history as {nodes?:Array<Record<string,unknown>>;edges?:Array<Record<string,unknown>>;note?:string};
      setGraph({nodes:Array.isArray(value.nodes)?value.nodes:[],edges:Array.isArray(value.edges)?value.edges:[],note:value.note});
      setHistorical(Array.isArray(candidateValue.items)?candidateValue.items:[]);
      setHistoricalGraph(historyValue);
      setSelected("");
    }).catch((cause)=>{
      if(!active)return;
      const message=cause instanceof Error?cause.message:"Could not load intelligence relationships.";
      setError(message);setHistoryError(message);
    }).finally(()=>{if(active){setLoading(false);setHistoryLoading(false);}});
    return()=>{active=false;};
  },[session?.api,caseId]);
  const nodes=(graph?.nodes??[]).filter((node)=>(String(node.label??"")+" "+String(node.id??"")).toLowerCase().includes(query.toLowerCase()));
  const active=nodes.find((node)=>String(node.id)===selected)??nodes[0]??null;
  const edges=(graph?.edges??[]).filter((edge)=>!active||String(edge.source)===String(active.id)||String(edge.target)===String(active.id));
  const linkReference=async (item:Record<string,unknown>)=>{
    const id=Number(item.id);
    const rationale=(rationales[id]??"").trim();
    if(!session?.api||!Number.isSafeInteger(id)||!rationale)return;
    setBusyId(id);setNotice("");setHistoryError("");
    try{
      await session.api.linkHistoricalCase(caseId,id,rationale);
      const [candidates,history]=await Promise.all([session.api.getHistoricalCandidates(caseId),session.api.getHistoricalGraph(caseId)]);
      setHistorical((candidates as {items?:Array<Record<string,unknown>>}).items??[]);
      setHistoricalGraph(history as {nodes?:Array<Record<string,unknown>>;edges?:Array<Record<string,unknown>>;note?:string});
      setRationales((current)=>({...current,[id]:""}));
      setNotice("Historical reference linked for investigator review. It remains contextual, not active-case evidence.");
    }catch(cause){setHistoryError(cause instanceof Error?cause.message:"Could not link historical reference.");}
    finally{setBusyId(null);}
  };
  return <>
    <ModuleHeader number="04" title="Intelligence graph" description="Inspect evidence-derived relationships and separately reviewed historical context." action={<Tag>Connected API</Tag>}/>
    <Panel><PanelTitle eyebrow="ACTIVE-CASE RELATIONSHIPS" title="Evidence intelligence graph"/>
      <label>Case<select aria-label="Graph case" value={caseId} onChange={(event)=>setCaseId(event.target.value)}>{cases.map((item)=><option key={item.id} value={item.id}>{item.id} · {item.name}</option>)}</select></label>
      <SearchInput value={query} onChange={setQuery} placeholder="Search graph nodes"/>
      {loading?<div className="module-empty">Loading graph…</div>:error?<p role="alert">{error}</p>:<div className="module-two-column">
        <div className="finding-list">{nodes.map((node)=><button type="button" className="finding-row" key={String(node.id)} aria-pressed={String(active?.id)===String(node.id)} onClick={()=>setSelected(String(node.id))}><div><span className="module-kicker">{String(node.type??"node")}</span><strong>{String(node.label??node.id)}</strong><small>{String(node.id)}</small></div></button>)}{!nodes.length&&<div className="module-empty">No graph nodes are available for this case yet. Process evidence in the case workspace first.</div>}</div>
        <aside className="finding-detail">{active?<><span className="module-kicker">SELECTED NODE</span><h3>{String(active.label??active.id)}</h3><dl className="detail-grid-list"><div><dt>Node ID</dt><dd>{String(active.id)}</dd></div><div><dt>Type</dt><dd>{String(active.type)}</dd></div><div><dt>Indicator type</dt><dd>{String(active.indicator_type??"Not applicable")}</dd></div></dl><h3>Related edges</h3>{edges.map((edge,index)=><p key={index}>{String(edge.source)} — {String(edge.relation)} → {String(edge.target)} <small>{String(edge.run_id??"")}</small></p>)}{!edges.length&&<p>No related edges for this node.</p>}</>:<div className="module-empty">Select a node to inspect relationships.</div>}</aside>
      </div>}
      {graph?.note&&<div className="module-callout"><Network size={16}/><div><strong>Graph provenance</strong><span>{graph.note} Exact indicator matches are not proof of attribution.</span></div></div>}
    </Panel>
    <Panel><PanelTitle eyebrow="HISTORICAL INTELLIGENCE · SEPARATE DATA DOMAIN" title="Historical case references" right={<Tag>Context only</Tag>}/>
      <div className="module-callout"><ShieldCheck size={16}/><div><strong>Evidence separation is enforced.</strong><span>Historical records are not active-case evidence. Candidate matches use transparent keyword overlap; an investigator must supply a rationale before a contextual link is recorded.</span></div></div>
      {historyError&&<p role="alert">{historyError}</p>}{notice&&<p className="module-success-note" role="status">{notice}</p>}
      {historyLoading?<div className="module-empty">Retrieving historical candidates…</div>:historical.length?historical.map((item)=>{
        const id=Number(item.id);
        const sources=Array.isArray(item.source_refs)?item.source_refs as Array<Record<string,unknown>>:[];
        return <article className="historical-reference-card" key={id}>
          <div className="historical-reference-heading"><div><span className="module-kicker">{String(item.jurisdiction??"Jurisdiction unavailable")} · {String(item.case_year??"Year unavailable")}</span><h3>{String(item.title??"Untitled reference")}</h3></div><Tag>{String(item.retrieval_score??"") ? "Keyword match "+String(item.retrieval_score) : "Reference"}</Tag></div>
          <p>{String(item.summary??"")}</p><small>{String(item.procedural_status??"Status unavailable")} · {String(item.category??"")}</small>
          {Array.isArray(item.match_terms)&&<p className="historical-match-terms">Matched terms: {(item.match_terms as string[]).join(", ")||"None"}</p>}
          <div className="historical-source-list">{sources.map((source,index)=><a key={index} href={String(source.url)} target="_blank" rel="noreferrer">{String(source.label??"Source")}</a>)}</div>
          <label>Investigator rationale<textarea rows={2} value={rationales[id]??""} onChange={(event)=>setRationales((current)=>({...current,[id]:event.target.value}))} placeholder="Explain why this historical reference is relevant to this active case."/></label>
          <button type="button" className="secondary-button" disabled={!rationales[id]?.trim()||busyId===id} onClick={()=>void linkReference(item)}>{busyId===id?"Recording link…":"Submit contextual link for review"}</button>
        </article>;
      }):<div className="module-empty">No historical candidates found. Add only source-verified historical references to the repository dataset; this system does not invent case records.</div>}
      <div className="module-kicker">HISTORICAL LINKS · {historicalGraph?.edges?.length??0}</div>
      {(historicalGraph?.edges??[]).map((edge,index)=><div className="historical-link-row" key={index}><strong>{String(edge.target)}</strong><span>{String(edge.relevance)} · {String(edge.review_status)} · linked by {String(edge.linked_by)}</span><p>{String(edge.rationale)}</p>{(session?.profile.role==="reviewer"||session?.profile.role==="admin")&&edge.review_status==="pending"&&<div className="historical-review-actions"><button type="button" className="secondary-button" onClick={()=>void session.api?.reviewHistoricalLink(caseId,Number(String(edge.target).replace("HIST:","")),"accepted").then(()=>session.api?.getHistoricalGraph(caseId)).then((value)=>setHistoricalGraph(value as {nodes?:Array<Record<string,unknown>>;edges?:Array<Record<string,unknown>>;note?:string})).catch((cause)=>setHistoryError(cause instanceof Error?cause.message:"Review failed."))}>Accept context</button><button type="button" className="secondary-button" onClick={()=>void session.api?.reviewHistoricalLink(caseId,Number(String(edge.target).replace("HIST:","")),"rejected").then(()=>session.api?.getHistoricalGraph(caseId)).then((value)=>setHistoricalGraph(value as {nodes?:Array<Record<string,unknown>>;edges?:Array<Record<string,unknown>>;note?:string})).catch((cause)=>setHistoryError(cause instanceof Error?cause.message:"Review failed."))}>Reject context</button></div>}</div>)}
      <p className="historical-scope-note">{historicalGraph?.note??"Historical graph unavailable."} Retrieval coverage is limited to records actually ingested into this repository; no nationwide or worldwide completeness is implied.</p>
    </Panel>
  </>;
}
function ConnectedTimelinePage() {
  const session=useInvestigatorSession();
  const cases=useCaseRecords().filter((item)=>item.source==="api");
  const [caseId,setCaseId]=useState(cases[0]?.id??"");
  const [events,setEvents]=useState<Array<Record<string,unknown>>>([]);
  const [loading,setLoading]=useState(false);
  const [error,setError]=useState("");
  const [query,setQuery]=useState("");
  const [selected,setSelected]=useState(-1);
  useEffect(()=>{
    if(!session?.api||!caseId){setEvents([]);return;}
    let active=true;setLoading(true);setError("");
    session.api.getTimeline(caseId).then((raw)=>{
      if(!active)return;
      const value=raw as {events?:Array<Record<string,unknown>>};
      setEvents(Array.isArray(value.events)?value.events:[]);setSelected(-1);
    }).catch((cause)=>{if(active){setEvents([]);setError(cause instanceof Error?cause.message:"Could not load parsed timeline.");}})
      .finally(()=>{if(active)setLoading(false);});
    return()=>{active=false;};
  },[session?.api,caseId]);
  const rows=events.map((event,index)=>({event,index})).filter(({event})=>(String(event.description??"")+" "+String(event.evidence_ref??"")+" "+String(event.source_file??"")).toLowerCase().includes(query.toLowerCase()));
  const current=rows.find(({index})=>index===selected)?.event??rows[0]?.event??null;
  return <>
    <ModuleHeader number="06" title="Timeline reconstruction" description="Review parsed events with timestamps, source evidence and parser provenance." action={<Tag>Connected API</Tag>}/>
    <Panel><PanelTitle eyebrow="PARSER-DERIVED CHRONOLOGY" title="Evidence timeline"/>
      <label>Case<select aria-label="Timeline case" value={caseId} onChange={(event)=>setCaseId(event.target.value)}>{cases.map((item)=><option key={item.id} value={item.id}>{item.id} · {item.name}</option>)}</select></label>
      <SearchInput value={query} onChange={setQuery} placeholder="Search event description, evidence or source file"/>
      {loading?<div className="module-empty">Loading parsed events…</div>:error?<p role="alert">{error}</p>:<div className="module-two-column">
        <div className="timeline-list">{rows.map(({event,index})=><button type="button" className="timeline-event-title" key={index} onClick={()=>setSelected(index)}><strong>{String(event.timestamp??"Timestamp unavailable")}</strong> · {String(event.description??"Event")}<small>{String(event.evidence_ref??"")} · line {String(event.line_no??"—")}</small></button>)}{!rows.length&&<div className="module-empty">No parsed log events yet. Upload and process supported text evidence.</div>}</div>
        <aside className="timeline-selection-card">{current?<><span className="module-kicker">SOURCE EVENT</span><h3>{String(current.description??"Event")}</h3><dl className="detail-grid-list"><div><dt>Timestamp (UTC)</dt><dd>{String(current.timestamp??"—")}</dd></div><div><dt>Evidence ID</dt><dd>{String(current.evidence_ref??"—")}</dd></div><div><dt>Source file</dt><dd>{String(current.source_file??"—")}</dd></div><div><dt>Line</dt><dd>{String(current.line_no??"—")}</dd></div><div><dt>Processing run</dt><dd>{String(current.run_id??"—")}</dd></div><div><dt>Evidence SHA-256</dt><dd>{String(current.evidence_sha256??"—")}</dd></div><div><dt>Format</dt><dd>{String(current.format??"—")}</dd></div></dl><p>Timezone: UTC. Parser assumptions and source details are retained in the event payload.</p></>:<div className="module-empty">Select an event to inspect its source.</div>}</aside>
      </div>}
    </Panel>
  </>;
}

function ConnectedFindingsPage({ initialCaseId }: { initialCaseId?: string } = {}) {
  const session = useInvestigatorSession();
  const cases = useCaseRecords().filter((item) => item.source === "api");
  const evidence = useEvidenceRecords().filter((item) => item.origin === "api");
  const [caseId, setCaseId] = useState(initialCaseId ?? cases[0]?.id ?? "");
  const [items, setItems] = useState<Array<Record<string, unknown>>>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [title, setTitle] = useState("");
  const [statement, setStatement] = useState("");
  const [evidenceId, setEvidenceId] = useState("");
  const [rationale, setRationale] = useState("");
  const [confidence, setConfidence] = useState("undetermined");
  const [reviewNote, setReviewNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");
  const refresh = async () => {
    if (!session?.api || !caseId) { setItems([]); return; }
    setLoading(true); setError("");
    try {
      const result = await session.api.listFindings(caseId);
      setItems(result.items as Array<Record<string, unknown>>);
    } catch (cause) { setError(cause instanceof Error ? cause.message : "Could not load findings."); }
    finally { setLoading(false); }
  };
  useEffect(() => { void refresh(); }, [session?.api, caseId]);
  const caseEvidence = evidence.filter((item) => item.caseId === caseId);
  useEffect(() => { if (!caseEvidence.some((item) => item.id === evidenceId)) setEvidenceId(caseEvidence[0]?.id ?? ""); }, [caseId, evidenceId, caseEvidence]);
  const create = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!session?.api || !caseId || !evidenceId) return;
    setBusy(true); setError(""); setNotice("");
    try {
      await session.api.createFinding(caseId, { title, statement, confidence, sources: [{ evidence_id: evidenceId, rationale }] });
      setTitle(""); setStatement(""); setRationale("");
      setNotice("Finding draft saved to the Flask API with its evidence source.");
      await refresh();
    } catch (cause) { setError(cause instanceof Error ? cause.message : "Could not save finding."); }
    finally { setBusy(false); }
  };
  const act = async (id: string, action: "submit" | "accept" | "reject") => {
    if (!session?.api) return;
    setBusy(true); setError(""); setNotice("");
    try {
      if (action === "submit") await session.api.submitFinding(id);
      else await session.api.reviewFinding(id, action === "accept" ? "accepted" : "rejected", reviewNote.trim());
      setNotice("Finding workflow updated by the backend.");
      await refresh();
    } catch (cause) { setError(cause instanceof Error ? cause.message : "Finding action failed."); }
    finally { setBusy(false); }
  };
  return <>
    <ModuleHeader number="07" title="Findings review" description="Create source-linked findings and submit them for an attributed reviewer decision." action={<Tag>Connected API</Tag>} />
    <Panel>
      <PanelTitle eyebrow="CASE FINDINGS" title="Persisted findings" />
      <label className="agent-task-form">Case<select aria-label="Findings case" value={caseId} onChange={(event)=>setCaseId(event.target.value)}>{cases.map((item)=><option key={item.id} value={item.id}>{item.id} · {item.name}</option>)}</select></label>
      {loading ? <div className="module-empty">Loading findings…</div> : items.map((item) => {
        const id = String(item.finding_id ?? "");
        const status = String(item.status ?? "unknown");
        const sources = Array.isArray(item.sources) ? item.sources as Array<Record<string, unknown>> : [];
        const reviews = Array.isArray(item.reviews) ? item.reviews as Array<Record<string, unknown>> : [];
        return <article className="finding-row" key={id}><div><span className="module-kicker">{id} · {status.toUpperCase()}</span><strong>{String(item.title ?? "Untitled finding")}</strong><p>{String(item.statement ?? "")}</p><small>{sources.map((source)=>String(source.evidence_id)).join(", ")}</small>{reviews.map((review,index)=><small key={index}>Review: {String(review.decision)} by {String(review.reviewer)}</small>)}</div><div className="module-modal-actions">{status==="draft"&&session?.profile.role!=="reviewer"&&<button className="secondary-button" disabled={busy} onClick={()=>void act(id,"submit")}>Submit for review</button>}{status==="submitted"&&(session?.profile.role==="reviewer"||session?.profile.role==="admin")&&<><button className="button-primary" disabled={busy} onClick={()=>void act(id,"accept")}>Accept</button><button className="secondary-button" disabled={busy} onClick={()=>void act(id,"reject")}>Reject</button></>}</div></article>;
      })}
      {!loading && !items.length && <div className="module-empty">No persisted findings for this case yet.</div>}
      {(session?.profile.role==="reviewer"||session?.profile.role==="admin")&&items.some((item)=>item.status==="submitted")&&<label>Reviewer note (optional)<textarea rows={2} maxLength={3000} value={reviewNote} onChange={(event)=>setReviewNote(event.target.value)} placeholder="Record the basis for the review decision."/></label>}
      <form className="agent-task-form" onSubmit={(event)=>void create(event)}>
        <PanelTitle eyebrow="NEW FINDING" title="Create evidence-linked draft" />
        <label>Title<input required maxLength={200} value={title} onChange={(event)=>setTitle(event.target.value)} /></label>
        <label>Statement<textarea required maxLength={10000} rows={3} value={statement} onChange={(event)=>setStatement(event.target.value)} /></label>
        <label>Confidence<select value={confidence} onChange={(event)=>setConfidence(event.target.value)}><option value="undetermined">Undetermined</option><option value="low">Low</option><option value="moderate">Moderate</option><option value="high">High</option></select></label>
        <label>Supporting evidence<select required value={evidenceId} onChange={(event)=>setEvidenceId(event.target.value)}>{caseEvidence.map((item)=><option key={item.id} value={item.id}>{item.id} · {item.name}</option>)}</select></label>
        <label>Source rationale<textarea required rows={2} value={rationale} onChange={(event)=>setRationale(event.target.value)} /></label>
        <button className="button-primary" disabled={busy || !caseEvidence.length}>Save finding draft</button>
      </form>
      {error&&<p role="alert" className="login-error">{error}</p>}{notice&&<p role="status" className="report-preview-status">{notice}</p>}
    </Panel>
  </>;
}

function ConnectedReportsPage({ initialCaseId }: { initialCaseId?: string } = {}) {
  const session = useInvestigatorSession();
  const cases = useCaseRecords().filter((item)=>item.source==="api");
  const [caseId,setCaseId]=useState(initialCaseId??cases[0]?.id??"");
  const [items,setItems]=useState<Array<Record<string,unknown>>>([]);
  const [title,setTitle]=useState("TRACE-DF investigation report");
  const [loading,setLoading]=useState(false);
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState("");
  const [notice,setNotice]=useState("");
  const refresh=async()=>{
    if(!session?.api||!caseId){setItems([]);return;}
    setLoading(true);setError("");
    try{const result=await session.api.listReports(caseId);setItems(result.items as Array<Record<string,unknown>>);}
    catch(cause){setError(cause instanceof Error?cause.message:"Could not load reports.");}
    finally{setLoading(false);}
  };
  useEffect(()=>{void refresh();},[session?.api,caseId]);
  const generate=async()=>{
    if(!session?.api||!caseId)return;
    setBusy(true);setError("");setNotice("");
    try{await session.api.createReport(caseId,title);setNotice("Report snapshot generated from persisted case records.");await refresh();}
    catch(cause){setError(cause instanceof Error?cause.message:"Report generation failed.");}
    finally{setBusy(false);}
  };
  const exportReport=async(item:Record<string,unknown>,format:"md"|"json"|"pdf"|"docx")=>{
    if(!session?.api)return;
    setError("");
    try{
      const blob=await session.api.exportReport(String(item.report_id??""),format);
      const url=window.URL.createObjectURL(blob);const anchor=document.createElement("a");
      anchor.href=url;anchor.download=String(item.report_id??"trace-df-report")+"."+format;
      document.body.appendChild(anchor);anchor.click();anchor.remove();window.URL.revokeObjectURL(url);
    }catch(cause){setError(cause instanceof Error?cause.message:"Report export failed.");}
  };
  return <>
    <ModuleHeader number="08" title="Reports and documentation" description="Generate versioned report snapshots from persisted case data." action={<Tag>Connected API</Tag>} />
    <Panel><PanelTitle eyebrow="REPORT REGISTER" title="Backend-generated reports" />
      <label>Case<select aria-label="Reports case" value={caseId} onChange={(event)=>setCaseId(event.target.value)}>{cases.map((item)=><option key={item.id} value={item.id}>{item.id} · {item.name}</option>)}</select></label>
      <label>Report title<input value={title} maxLength={200} onChange={(event)=>setTitle(event.target.value)} /></label>
      <button className="button-primary" disabled={busy||!caseId||!title.trim()} onClick={()=>void generate()}>{busy?"Generating…":"Generate report snapshot"}</button>
      {loading?<div className="module-empty">Loading reports…</div>:items.map((item)=><article className="report-row" key={String(item.report_id)}><div><strong>{String(item.title)}</strong><small>{String(item.report_id)} · version {String(item.version)} · {String(item.status)}</small><small>Created by {String(item.created_by)} · {String(item.created_at)}</small></div><div className="report-export-actions"><button className="secondary-button" onClick={()=>void exportReport(item,"md")}>Export Markdown</button><button className="secondary-button" onClick={()=>void exportReport(item,"json")}>Export JSON</button><button className="secondary-button" onClick={()=>void exportReport(item,"pdf")}>Export PDF</button><button className="secondary-button" onClick={()=>void exportReport(item,"docx")}>Export DOCX</button></div></article>)}
      {!loading&&!items.length&&<div className="module-empty">No generated reports for this case yet.</div>}
      {error&&<p role="alert" className="login-error">{error}</p>}{notice&&<p role="status" className="report-preview-status">{notice}</p>}
      <div className="module-callout"><ShieldCheck size={16}/><div><strong>Report limitations</strong><span>The backend report snapshot includes case metadata, evidence register and accepted findings. All exports are unsigned drafts and do not certify findings or establish admissibility.</span></div></div>
    </Panel>
  </>;
}

export function WorkspacePage({
  page,
  onNavigate,
  caseId,
  reducedMotion,
  motionEnabled,
  onMotionEnabledChange,
  density,
  onDensityChange,
}: {
  page: WorkspacePageName;
  onNavigate: (path: string) => void;
  caseId?: string;
  reducedMotion: boolean;
  motionEnabled: boolean;
  onMotionEnabledChange: (enabled: boolean) => void;
  density: "Comfortable" | "Compact";
  onDensityChange: (density: "Comfortable" | "Compact") => void;
}) {
  const pages: Record<Exclude<WorkspacePageName, "Settings" | "Intelligence graph">, (props: { onNavigate: (path: string) => void }) => ReactNode> = {
    Investigations: CasesPage,
    "Evidence lab": EvidencePage,
    Timeline: TimelinePage,
    "AI agents": AgentsPage,
    Findings: () => <ConnectedFindingsPage />,
    Reports: () => <ConnectedReportsPage />,
    "Audit trail": AuditPage,
    Help: HelpPage,
  };
  const connected = useInvestigatorSession()?.mode === "api";
  const content = page === "Settings"
    ? <SettingsPage
        motionEnabled={motionEnabled}
        onMotionEnabledChange={onMotionEnabledChange}
        density={density}
        onDensityChange={onDensityChange}
      />
    : page === "Intelligence graph"
      ? (connected ? <ConnectedGraphPage initialCaseId={caseId} /> : <GraphPage reducedMotion={reducedMotion} />)
      : page === "Timeline" && connected
        ? <ConnectedTimelinePage />
      : (() => {
        if (connected && page === "Findings") return <ConnectedFindingsPage initialCaseId={caseId} />;
        if (connected && page === "Reports") return <ConnectedReportsPage initialCaseId={caseId} />;
        const Page = pages[page];
        return <Page onNavigate={onNavigate} />;
      })();

  return (
    <motion.div
      className="workspace-module"
      initial={reducedMotion ? false : { opacity: 0, y: 10 }}
      animate={{ opacity: 1, y: 0 }}
      exit={reducedMotion ? undefined : { opacity: 0, y: -7 }}
      transition={reducedMotion ? { duration: 0 } : { duration: 0.28, ease: [0.22, 1, 0.36, 1] }}
    >
      {content}
    </motion.div>
  );
}
