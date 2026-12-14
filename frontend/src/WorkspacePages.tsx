import { useEffect, useMemo, useRef, useState, type FormEvent, type ReactNode } from "react";
import {
  Activity, AlertTriangle, BrainCircuit, CalendarClock, CheckCircle2,
  ChevronDown, ChevronRight, Clock3, FileClock, FileText, Filter,
  Fingerprint, FolderOpen, GitBranch, HardDrive, Layers3, Network, Plus,
  ScanSearch, Search, ShieldCheck, Sparkles, Upload, UserRound, X, LockKeyhole
} from "lucide-react";
import { motion } from "motion/react";
import { graphEdges, graphNodes } from "./data";

export type WorkspacePageName =
  | "Investigations" | "Evidence lab" | "Intelligence graph" | "Timeline"
  | "AI agents" | "Findings" | "Reports" | "Audit trail" | "Settings" | "Help";

type CaseItem = {
  id: string; name: string; category: string; owner: string; evidence: number;
  status: "Active" | "Review" | "Processing" | "Closed";
};
const initialCases: CaseItem[] = [
  { id: "TRC-2026-001", name: "Northstar / Device Cluster", category: "Endpoint investigation", owner: "Vagisha Goyal", evidence: 24, status: "Active" },
  { id: "TRC-2026-004", name: "Glasshouse / Identity Trail", category: "Account compromise", owner: "Vaidika Rai", evidence: 18, status: "Review" },
  { id: "TRC-2026-007", name: "Silent Current / Network", category: "Network forensics", owner: "Vagisha Goyal", evidence: 9, status: "Processing" },
  { id: "TRC-2026-009", name: "Blue Meridian / Archive", category: "Artifact examination", owner: "Vaidika Rai", evidence: 6, status: "Closed" },
];
const evidence = [
  { id: "TRC-EV-0024", name: "endpoint-memory.raw", type: "Memory image", size: "2.4 GB", caseId: "TRC-2026-001", hash: "8f14e45fceea167a5a36dedd4bea25438f14e45fceea167a5a36dedd4bea2543" },
  { id: "TRC-EV-0023", name: "browser-history.json", type: "Structured artifact", size: "842 KB", caseId: "TRC-2026-001", hash: "c9f0f895fb98ab9159f51fd0297e236dc9f0f895fb98ab9159f51fd0297e236d" },
  { id: "TRC-EV-0018", name: "network-session.pcap", type: "Network capture", size: "118 MB", caseId: "TRC-2026-004", hash: "45c48cce2e2d7fbdea1afc51c7c6ad2645c48cce2e2d7fbdea1afc51c7c6ad26" },
  { id: "TRC-EV-0012", name: "system-events.csv", type: "Event log", size: "5.1 MB", caseId: "TRC-2026-007", hash: "d3d9446802a44259755d38e6d163e820d3d9446802a44259755d38e6d163e820" },
];
const sampleEvents = [
  { id: "EVT-041", time: "09:42:18", date: "09 Dec 2026", title: "Evidence registration recorded", source: "TRC-EV-0024 · endpoint-memory.raw", category: "Evidence" },
  { id: "EVT-040", time: "09:36:04", date: "09 Dec 2026", title: "Integrity record created", source: "TRC-EV-0024 · synthetic digest fixture", category: "Integrity" },
  { id: "EVT-039", time: "09:21:51", date: "09 Dec 2026", title: "Case workspace opened", source: "TRC-2026-001 · demo session", category: "Case" },
  { id: "EVT-038", time: "16:31:22", date: "08 Dec 2026", title: "Network capture registered", source: "TRC-EV-0018 · network-session.pcap", category: "Evidence" },
  { id: "EVT-037", time: "14:08:09", date: "08 Dec 2026", title: "Investigator review requested", source: "TRC-2026-004 · sample workflow", category: "Review" },
];
const agentRoles = [
  { id: "AGT-01", name: "Artifact Parser", role: "Metadata and artifact extraction", purpose: "Normalise supported artifacts and preserve parser provenance." },
  { id: "AGT-02", name: "Correlation Engine", role: "Entity and relationship discovery", purpose: "Suggest relationships from normalised entities and evidence references." },
  { id: "AGT-03", name: "Timeline Analyst", role: "Event reconstruction", purpose: "Organise source events and identify chronology conflicts." },
  { id: "AGT-04", name: "Investigation Assistant", role: "Evidence-linked research support", purpose: "Prepare traceable suggestions for investigator review." },
];
const findingRecords = [
  { id: "FND-006", title: "Unusual account activity cluster", caseId: "TRC-2026-004", state: "Needs investigator review", sourceCount: 3 },
  { id: "FND-004", title: "Chronology requires verification", caseId: "TRC-2026-001", state: "Draft", sourceCount: 2 },
  { id: "FND-002", title: "Network event grouping", caseId: "TRC-2026-007", state: "Draft", sourceCount: 4 },
];
const reportRecords = [
  { id: "RPT-004", title: "Northstar — preliminary review", caseId: "TRC-2026-001", date: "09 Dec 2026" },
  { id: "RPT-003", title: "Glasshouse — evidence inventory", caseId: "TRC-2026-004", date: "08 Dec 2026" },
  { id: "RPT-001", title: "Silent Current — case summary", caseId: "TRC-2026-007", date: "07 Dec 2026" },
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

function CasesPage() {
  const [items, setItems] = useState(initialCases);
  const [query, setQuery] = useState("");
  const [status, setStatus] = useState("All");
  const [selected, setSelected] = useState<CaseItem | null>(null);
  const [creating, setCreating] = useState(false);
  const [name, setName] = useState("");
  const [category, setCategory] = useState("Digital evidence review");
  const createCaseButtonRef = useRef<HTMLButtonElement>(null);
  const selectedCaseHeadingRef = useRef<HTMLHeadingElement>(null);
  const dialogRef = useRef<HTMLFormElement>(null);
  const focusReturnRef = useRef<HTMLElement | null>(null);
  useEffect(() => {
    if (creating) {
      dialogRef.current?.querySelector<HTMLElement>("[autofocus]")?.focus();
      return;
    }
    if (focusReturnRef.current?.isConnected) {
      focusReturnRef.current.focus();
    } else {
      selectedCaseHeadingRef.current?.focus();
    }
    focusReturnRef.current = null;
  }, [creating]);
  const openCreateDialog = () => {
    focusReturnRef.current = document.activeElement instanceof HTMLElement
      ? document.activeElement
      : createCaseButtonRef.current;
    setCreating(true);
  };
  const filtered = useMemo(() => items.filter((item) =>
    (item.id + " " + item.name + " " + item.category).toLowerCase().includes(query.toLowerCase())
    && (status === "All" || item.status === status)), [items, query, status]);
  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const value = name.trim();
    if (!value) return;
    const item: CaseItem = { id: "DEMO-" + String(items.length + 1).padStart(3, "0"), name: value, category, owner: "Current demo user", evidence: 0, status: "Active" };
    focusReturnRef.current = null;
    setItems((current) => [item, ...current]);
    setSelected(item); setName(""); setCreating(false);
  };
  return <>
    <ModuleHeader number="02" title="Investigations" description="Create, organise and review case workspaces." action={<button ref={createCaseButtonRef} className="button-primary" onClick={openCreateDialog}><Plus size={15} /> New demo case</button>} />
    <DemoNote>Case records and changes are local to this page only. No backend case is created.</DemoNote>
    {selected ? <Panel className="case-detail-card">
      <button className="module-back" onClick={() => setSelected(null)}>← Back to investigations</button>
      <div className="case-detail-head"><div><span className="module-kicker">{selected.id} / CASE WORKSPACE</span><h2 ref={selectedCaseHeadingRef} tabIndex={-1}>{selected.name}</h2><p>{selected.category} · Owner: {selected.owner}</p></div><Tag tone={selected.status === "Active" ? "cyan" : selected.status === "Review" ? "violet" : selected.status === "Closed" ? "green" : "amber"}>{selected.status}</Tag></div>
      <div className="module-metrics"><Metric title="REGISTERED EVIDENCE" value={String(selected.evidence).padStart(2, "0")} icon={Fingerprint} note="Illustrative count" /><Metric title="CASE OWNER" value="Demo user" icon={UserRound} note="No auth service connected" /><Metric title="CASE STATE" value={selected.status} icon={FolderOpen} note="Temporary local record" /></div>
      <div className="module-callout"><LockKeyhole size={17} /><div><strong>Backend case services are pending.</strong><span>Persistence, permissions, assignments and audit history will be supplied by Vaidika's Flask APIs.</span></div></div>
    </Panel> : <Panel>
      <div className="module-toolbar"><SearchInput value={query} onChange={setQuery} placeholder="Search case ID, name or category" /><label className="module-select"><Filter size={14} /><select aria-label="Filter cases by status" value={status} onChange={(event) => setStatus(event.target.value)}><option>All</option><option>Active</option><option>Review</option><option>Processing</option><option>Closed</option></select><ChevronDown size={13} /></label><span className="module-record-count">{filtered.length} SAMPLE CASES</span></div>
      <div className="module-table-wrap"><table className="module-table"><thead><tr><th>CASE</th><th>CATEGORY</th><th>OWNER</th><th>EVIDENCE</th><th>STATUS</th><th /></tr></thead><tbody>{filtered.map((item) => <tr key={item.id}><td><button type="button" className="case-row-open" aria-label={`Open ${item.name}, case ${item.id}`} onClick={() => setSelected(item)}><strong>{item.name}</strong><small>{item.id}</small></button></td><td>{item.category}</td><td>{item.owner}</td><td className="mono-value">{String(item.evidence).padStart(2, "0")}</td><td><Tag tone={item.status === "Active" ? "cyan" : item.status === "Review" ? "violet" : item.status === "Closed" ? "green" : "amber"}>{item.status}</Tag></td><td><ChevronRight size={15} /></td></tr>)}{!filtered.length && <tr><td colSpan={6} className="module-empty">No sample cases match your search.</td></tr>}</tbody></table></div>
    </Panel>}
    {creating && <div className="module-modal-backdrop" onMouseDown={(event) => { if (event.target === event.currentTarget) setCreating(false); }}><form ref={dialogRef} className="module-modal" role="dialog" aria-modal="true" aria-labelledby="create-demo-case-title" onKeyDown={(event) => {
      if (event.key === "Escape") { event.preventDefault(); setCreating(false); return; }
      if (event.key === "Tab") {
        const focusable = Array.from(dialogRef.current?.querySelectorAll<HTMLElement>('button:not([disabled]), input:not([disabled]), select:not([disabled]), [tabindex]:not([tabindex="-1"])') ?? []);
        if (!focusable.length) return;
        const first = focusable[0];
        const last = focusable[focusable.length - 1];
        if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last.focus(); }
        else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first.focus(); }
      }
    }} onSubmit={submit}><div className="module-modal-head"><div><span className="module-kicker">LOCAL INTERACTION / DEMO</span><h2 id="create-demo-case-title">Create sample case</h2></div><button type="button" className="icon-button" onClick={() => setCreating(false)} aria-label="Close"><X size={17} /></button></div><label>Case title<input autoFocus required maxLength={90} value={name} onChange={(event) => setName(event.target.value)} placeholder="e.g. Operation Northstar" /></label><label>Category<select value={category} onChange={(event) => setCategory(event.target.value)}><option>Digital evidence review</option><option>Endpoint investigation</option><option>Network forensics</option><option>Account compromise</option><option>Artifact examination</option></select></label><div className="module-callout"><AlertTriangle size={16} /><div><strong>This creates a temporary demo record only.</strong><span>It is not saved to TRACE-DF's server and will disappear when the page is refreshed.</span></div></div><div className="module-modal-actions"><button type="button" className="secondary-button" onClick={() => setCreating(false)}>Cancel</button><button type="submit" className="button-primary"><Plus size={15} /> Create demo case</button></div></form></div>}
  </>;
}

function EvidencePage() {
  const [query, setQuery] = useState("");
  const [selectedId, setSelectedId] = useState(evidence[0].id);
  const [caseFilter, setCaseFilter] = useState("All");
  const [typeFilter, setTypeFilter] = useState("All");
  const [localFile, setLocalFile] = useState("");
  const fileInputRef = useRef<HTMLInputElement>(null);
  const caseOptions = Array.from(new Set(evidence.map((item) => item.caseId)));
  const typeOptions = Array.from(new Set(evidence.map((item) => item.type)));
  const rows = evidence.filter((item) =>
    (item.name + " " + item.id + " " + item.caseId).toLowerCase().includes(query.trim().toLowerCase()) &&
    (caseFilter === "All" || item.caseId === caseFilter) &&
    (typeFilter === "All" || item.type === typeFilter),
  );
  const selected = rows.find((item) => item.id === selectedId) ?? rows[0] ?? null;
  const clearSelection = () => {
    setLocalFile("");
    if (fileInputRef.current) fileInputRef.current.value = "";
  };
  return <>
    <ModuleHeader number="03" title="Evidence laboratory" description="Inspect registered artifacts, provenance and integrity metadata." />
    <DemoNote>All records and digest strings are synthetic placeholders. This screen does not upload, read, hash or verify files. Do not select real evidence.</DemoNote>
    <div className="module-metrics"><Metric title="REGISTERED ITEMS" value={String(evidence.length).padStart(2, "0")} icon={Fingerprint} note="Synthetic records" /><Metric title="SAMPLE SIZE" value="2.5 GB" icon={HardDrive} note="Illustrative only" /><Metric title="INTEGRITY CHECKS" value="Not run" icon={ShieldCheck} note="No real digest verified" /></div>
    <div className="module-two-column">
      <Panel>
        <PanelTitle eyebrow="EVIDENCE INVENTORY" title="Registered artifacts" right={<span className="module-record-count">{rows.length} / {evidence.length} RECORDS</span>} />
        <div className="evidence-filter-stack">
          <SearchInput value={query} onChange={setQuery} placeholder="Search evidence or case ID" />
          <div className="evidence-filter-row">
            <label className="module-select"><Filter size={14} /><select aria-label="Filter evidence by case" value={caseFilter} onChange={(event) => setCaseFilter(event.target.value)}><option>All</option>{caseOptions.map((value) => <option key={value}>{value}</option>)}</select><ChevronDown size={13} /></label>
            <label className="module-select"><span className="module-kicker">TYPE</span><select aria-label="Filter evidence by type" value={typeFilter} onChange={(event) => setTypeFilter(event.target.value)}><option>All</option>{typeOptions.map((value) => <option key={value}>{value}</option>)}</select><ChevronDown size={13} /></label>
          </div>
        </div>
        <div className="evidence-list">{rows.map((item) => <button type="button" key={item.id} className={"evidence-row " + (selected?.id === item.id ? "evidence-row-selected" : "")} aria-pressed={selected?.id === item.id} onClick={() => setSelectedId(item.id)}><div className="evidence-file-icon"><FileText size={17} /></div><div className="evidence-file-copy"><strong>{item.name}</strong><span>{item.id} · {item.type}</span><small>{item.size} · {item.caseId}</small></div><ChevronRight size={15} /></button>)}{!rows.length && <div className="module-empty">No evidence matches. Clear one or more filters to see the sample register.</div>}</div>
        {(query || caseFilter !== "All" || typeFilter !== "All") && <button className="module-reset-link" onClick={() => { setQuery(""); setCaseFilter("All"); setTypeFilter("All"); }}>Clear evidence filters</button>}
      </Panel>
      <Panel className="evidence-detail">{selected ? <>
        <PanelTitle eyebrow="ARTIFACT RECORD" title={selected.name} right={<Tag tone="muted">Demo record</Tag>} />
        <dl className="detail-grid-list"><div><dt>Evidence ID</dt><dd>{selected.id}</dd></div><div><dt>Case reference</dt><dd>{selected.caseId}</dd></div><div><dt>Source</dt><dd>Synthetic training fixture</dd></div><div><dt>Type / size</dt><dd>{selected.type} · {selected.size}</dd></div><div><dt>Hash algorithm</dt><dd>SHA-256 · sample only</dd></div><div><dt>Digest placeholder</dt><dd className="hash-value">{selected.hash}</dd></div></dl>
        <div className="module-callout"><ShieldCheck size={17} /><div><strong>Trusted integrity service is not connected.</strong><span>This digest is illustrative text, not a verification result. A real digest must be calculated and returned by the backend.</span></div></div>
        <div className="module-file-intake"><span className="module-kicker">UPLOAD INTERFACE PREVIEW</span><label className="file-picker" htmlFor="local-evidence-file"><Upload size={17} /><span>{localFile || "Choose a harmless test file name only"}</span><input ref={fileInputRef} id="local-evidence-file" className="visually-hidden-file-input" type="file" onChange={(event) => { const file = event.target.files?.[0]; if (file) setLocalFile(file.name + " · " + (file.size / 1024 / 1024).toFixed(2) + " MB"); }} /></label><small>Only the selected file name and size are displayed. The file bytes are not read or uploaded. Do not select real or confidential evidence.</small>{localFile && <button type="button" className="module-reset-link" onClick={clearSelection}>Clear local file selection</button>}</div>
        <button className="secondary-button" disabled title="Available after the backend integrity API is integrated"><Activity size={14} /> Request integrity re-check <span className="button-soon">API PENDING</span></button>
      </> : <div className="module-empty evidence-no-selection">No sample evidence matches. Clear the search or filters to select an item.</div>}</Panel>
    </div>
  </>;
}

function AgentsPage() {
  const [selectedAgentId, setSelectedAgentId] = useState(agentRoles[0].id);
  const [caseId, setCaseId] = useState(initialCases[0].id);
  const [objective, setObjective] = useState("Review the selected training case context and list the questions that an investigator should verify.");
  const [preview, setPreview] = useState<{ agentId: string; caseId: string; objective: string } | null>(null);
  const selectedAgent = agentRoles.find((agent) => agent.id === selectedAgentId) ?? agentRoles[0];
  const selectedCase = initialCases.find((item) => item.id === caseId) ?? initialCases[0];
  const createPreview = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const cleanObjective = objective.trim();
    if (!cleanObjective) return;
    setPreview({ agentId: selectedAgent.id, caseId: selectedCase.id, objective: cleanObjective });
  };
  return <>
    <ModuleHeader number="05" title="AI operations" description="Configure evidence-linked task specifications and inspect agent responsibilities." />
    <DemoNote>This is a task-design preview only. No model call, agent execution, background worker or AI finding is created.</DemoNote>
    <div className="module-metrics"><Metric title="DEFINED AGENT ROLES" value={String(agentRoles.length).padStart(2, "0")} icon={BrainCircuit} note="Design-level roles" /><Metric title="EXECUTED TASKS" value="00" icon={Activity} note="No worker connected" /><Metric title="TASK SPEC PREVIEWS" value={preview ? "01" : "00"} icon={CheckCircle2} note="Local UI state only" /></div>
    <Panel>
      <PanelTitle eyebrow="ORCHESTRATION WORKSPACE" title="Agent catalogue" right={<Tag>Execution unavailable</Tag>} />
      <div className="agent-module-grid">{agentRoles.map((agent, index) => <article className={"agent-module-card " + (selectedAgentId === agent.id ? "agent-module-card-selected" : "")} key={agent.id}>
        <div className="agent-module-icon">{index === 0 ? <ScanSearch size={18} /> : index === 1 ? <GitBranch size={18} /> : index === 2 ? <CalendarClock size={18} /> : <BrainCircuit size={18} />}</div>
        <span className="module-kicker">{agent.id}</span><strong>{agent.name}</strong><span>{agent.role}</span><p>{agent.purpose}</p>
        <button type="button" className="secondary-button agent-configure-button" aria-pressed={selectedAgentId === agent.id} onClick={() => { setSelectedAgentId(agent.id); setPreview(null); }}>Configure task <ChevronRight size={13} /></button>
      </article>)}</div>
    </Panel>
    <Panel className="agent-task-builder">
      <PanelTitle eyebrow="TASK SPECIFICATION BUILDER" title="Prepare a bounded task" right={<Tag tone="amber">Preview only</Tag>} />
      <form onSubmit={createPreview} className="agent-task-form">
        <label>Agent role<select value={selectedAgentId} onChange={(event) => { setSelectedAgentId(event.target.value); setPreview(null); }}>{agentRoles.map((agent) => <option key={agent.id} value={agent.id}>{agent.id} · {agent.name}</option>)}</select></label>
        <label>Sample case context<select value={caseId} onChange={(event) => { setCaseId(event.target.value); setPreview(null); }}>{initialCases.map((item) => <option key={item.id} value={item.id}>{item.id} · {item.name}</option>)}</select></label>
        <label className="agent-objective-field">Task objective<textarea rows={3} maxLength={600} value={objective} onChange={(event) => { setObjective(event.target.value); setPreview(null); }} placeholder="Describe what the agent should prepare for investigator review." /></label>
        <div className="module-callout"><LockKeyhole size={16} /><div><strong>Guardrails required before execution.</strong><span>Production tasks must specify allowed tools, evidence scope, output schema, provenance requirements, resource limits and mandatory investigator review.</span></div></div>
        <div className="module-modal-actions"><button type="submit" className="button-primary" disabled={!objective.trim()}>Build task specification <ChevronRight size={14} /></button><button type="button" className="secondary-button" onClick={() => { setPreview(null); setObjective(""); }}>Clear preview</button></div>
      </form>
      {preview && <div className="agent-task-preview" aria-live="polite"><div className="agent-task-preview-head"><div><span className="module-kicker">LOCAL TASK SPECIFICATION</span><strong>{agentRoles.find((agent) => agent.id === preview.agentId)?.name}</strong></div><Tag tone="amber">Not executed</Tag></div><dl className="detail-grid-list"><div><dt>Task owner</dt><dd>Investigator review required</dd></div><div><dt>Case context</dt><dd>{preview.caseId} · {initialCases.find((item) => item.id === preview.caseId)?.name}</dd></div><div><dt>Execution status</dt><dd>Not requested</dd></div><div><dt>Output rule</dt><dd>Suggestions with source references only</dd></div></dl><p>{preview.objective}</p></div>}
    </Panel>
    <div className="module-callout"><BrainCircuit size={17} /><div><strong>Investigator remains the decision-maker.</strong><span>AI outputs must be suggestions, preserve source references and tool/model provenance, and require an explicit review before they can influence a case finding.</span></div></div>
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
  const [filter, setFilter] = useState("All");
  const [query, setQuery] = useState("");
  const [selectedId, setSelectedId] = useState(sampleEvents[0].id);
  const rows = sampleEvents.filter((event) =>
    (filter === "All" || event.category === filter) &&
    (event.id + " " + event.title + " " + event.source + " " + event.date).toLowerCase().includes(query.trim().toLowerCase()),
  );
  const selected = rows.find((event) => event.id === selectedId) ?? rows[0] ?? null;
  return <>
    <ModuleHeader number="06" title="Timeline reconstruction" description="Review chronological events alongside their source references." />
    <DemoNote>Events are fictional fixtures. No source data has been parsed and timezone normalisation is not implemented.</DemoNote>
    <div className="module-metrics"><Metric title="SAMPLE EVENTS" value={String(sampleEvents.length).padStart(2, "0")} icon={CalendarClock} note="Static examples" /><Metric title="SOURCE TYPES" value="04" icon={Layers3} note="Case, evidence, integrity, review" /><Metric title="TIMEZONE NORMALISATION" value="Pending" icon={Clock3} note="Backend service required" /></div>
    <Panel>
      <PanelTitle eyebrow="CHRONOLOGY / SAMPLE CASE SET" title="Event sequence" right={<span className="module-record-count">{rows.length} / {sampleEvents.length} EVENTS</span>} />
      <div className="timeline-browser-toolbar"><SearchInput value={query} onChange={setQuery} placeholder="Search event, evidence ID or case reference" /><label className="module-select"><Filter size={14} /><select aria-label="Filter timeline by event category" value={filter} onChange={(event) => setFilter(event.target.value)}><option>All</option><option>Case</option><option>Evidence</option><option>Integrity</option><option>Review</option></select><ChevronDown size={13} /></label></div>
      <div className="timeline-browser-grid">
        <div className="timeline-list">{rows.map((event) => <div className={"timeline-item timeline-item-selectable " + (selected?.id === event.id ? "timeline-item-active" : "")} key={event.id}>
          <div className="timeline-axis"><span /><i /></div>
          <div className="timeline-date"><strong>{event.time}</strong><small>{event.date}</small></div>
          <div className="timeline-content"><div className="timeline-content-top"><button type="button" className="timeline-event-title" onClick={() => setSelectedId(event.id)}>{event.title}</button><Tag tone="violet">{event.category}</Tag></div><p>{event.source}</p><small>{event.id} · Sample event</small></div>
        </div>)}{!rows.length && <div className="module-empty">No events match your search or category filter.</div>}</div>
        <aside className="timeline-selection-card" aria-live="polite">{selected ? <>
          <span className="module-kicker">SELECTED EVENT / {selected.id}</span><h3>{selected.title}</h3><Tag tone="violet">{selected.category}</Tag>
          <dl className="detail-grid-list"><div><dt>Date shown</dt><dd>{selected.date}</dd></div><div><dt>Time shown</dt><dd>{selected.time}</dd></div><div><dt>Source reference</dt><dd>{selected.source}</dd></div><div><dt>Timezone</dt><dd>Not normalised</dd></div><div><dt>Provenance</dt><dd>Synthetic fixture</dd></div></dl>
          <div className="module-callout"><AlertTriangle size={15} /><div><strong>Not a verified event record.</strong><span>A production event must link to a parsed artifact, line/record reference, timezone assumption and processing run.</span></div></div>
        </> : <div className="module-empty">Choose an event to inspect its sample details.</div>}</aside>
      </div>
    </Panel>
  </>;
}

function FindingsPage() {
  const [selected, setSelected] = useState(findingRecords[0].id);
  const [query, setQuery] = useState("");
  const [filter, setFilter] = useState("All");
  const [checks, setChecks] = useState<Record<string, string[]>>({});
  const [notes, setNotes] = useState<Record<string, string>>({});
  const [prepared, setPrepared] = useState<Record<string, boolean>>({});
  const checklistItems = ["Supporting source references located", "Limitations and assumptions acknowledged", "Alternative explanations considered"];
  const rows = findingRecords.filter((row) =>
    (filter === "All" || row.state === filter) &&
    (row.id + " " + row.title + " " + row.caseId).toLowerCase().includes(query.trim().toLowerCase()),
  );
  const item = rows.find((row) => row.id === selected) ?? rows[0] ?? null;
  const completed = item ? checks[item.id] ?? [] : [];
  const note = item ? notes[item.id] ?? "" : "";
  return <>
    <ModuleHeader number="07" title="Findings review" description="Prepare a traceable investigator review without turning a draft into a conclusion." />
    <DemoNote>Finding records are synthetic drafts. The review checklist below is local preparation only; it does not approve, reject or audit a finding.</DemoNote>
    <Panel>
      <PanelTitle eyebrow="INVESTIGATOR REVIEW" title="Draft findings" right={<Tag tone="amber">Review required</Tag>} />
      <div className="finding-browser-toolbar"><SearchInput value={query} onChange={setQuery} placeholder="Search finding ID, title or case" /><label className="module-select"><Filter size={14} /><select aria-label="Filter findings by state" value={filter} onChange={(event) => setFilter(event.target.value)}><option>All</option><option>Draft</option><option>Needs investigator review</option></select><ChevronDown size={13} /></label></div>
      {item ? <div className="module-two-column finding-columns">
        <div className="finding-list">{rows.map((row) => <button type="button" key={row.id} className={"finding-row " + (row.id === item.id ? "finding-row-selected" : "")} aria-pressed={row.id === item.id} onClick={() => setSelected(row.id)}><div><span className="module-kicker">{row.id} · {row.caseId}</span><strong>{row.title}</strong><Tag tone="amber">{row.state}</Tag></div><ChevronRight size={15} /></button>)}</div>
        <div className="finding-detail">
          <span className="module-kicker">FINDING DETAIL / SAMPLE</span><h2>{item.title}</h2>
          <p>This draft is not a validated conclusion. A real finding must include its statement, rationale, source artifact/evidence references, author, reviewer and review history.</p>
          <dl className="detail-grid-list"><div><dt>Case</dt><dd>{item.caseId}</dd></div><div><dt>Source references</dt><dd>{item.sourceCount} synthetic links</dd></div><div><dt>Confidence</dt><dd>Not assessed</dd></div><div><dt>Review state</dt><dd>{item.state}</dd></div></dl>
          <div className="finding-preparation">
            <div className="finding-preparation-head"><span className="module-kicker">REVIEW PREPARATION</span><span className="module-record-count">{completed.length} / {checklistItems.length} CHECKS</span></div>
            <div className="finding-checklist">{checklistItems.map((label) => <label key={label}><input type="checkbox" checked={completed.includes(label)} onChange={(event) => { setChecks((current) => ({ ...current, [item.id]: event.target.checked ? [...completed, label] : completed.filter((value) => value !== label) })); setPrepared((current) => ({ ...current, [item.id]: false })); }} /><span>{label}</span></label>)}</div>
            <label className="finding-review-note">Investigator preparation note<textarea rows={3} maxLength={500} value={note} onChange={(event) => { setNotes((current) => ({ ...current, [item.id]: event.target.value })); setPrepared((current) => ({ ...current, [item.id]: false })); }} placeholder="Record what must be checked before any conclusion is considered." /></label>
            <div className="module-modal-actions"><button type="button" className="button-primary" onClick={() => setPrepared((current) => ({ ...current, [item.id]: true }))}>Save local review preparation</button><span className="module-record-count">{prepared[item.id] ? "PREPARED IN THIS SESSION" : "NOT SAVED"}</span></div>
            {prepared[item.id] && <p className="finding-prepared-note" role="status">Preparation saved in this page session only. No formal review decision has been made.</p>}
          </div>
          <div className="module-callout"><LockKeyhole size={16} /><div><strong>Formal review controls are not connected.</strong><span>Approval, rejection, reviewer identity and immutable review history must come from the authenticated backend.</span></div></div>
        </div>
      </div> : <div className="module-empty">No findings match the selected filters.</div>}
    </Panel>
  </>;
}

function ReportsPage() {
  const [selected, setSelected] = useState(reportRecords[0].id);
  const [includedSections, setIncludedSections] = useState<string[]>(["Case scope", "Evidence register", "Analysis and timeline", "Investigator-reviewed findings"]);
  const [preparationNote, setPreparationNote] = useState("");
  const [previewReady, setPreviewReady] = useState(false);
  const report = reportRecords.find((item) => item.id === selected) ?? reportRecords[0];
  const availableSections = ["Case scope", "Evidence register", "Analysis and timeline", "Investigator-reviewed findings", "Methodology and limitations", "Source reference appendix"];
  const previewContent = [
    "TRACE-DF · DRAFT REPORT PREVIEW",
    "Report: " + report.title,
    "Report ID: " + report.id,
    "Case reference: " + report.caseId,
    "Sample date: " + report.date,
    "",
    "INCLUDED SECTIONS",
    ...includedSections.map((section, index) => String(index + 1).padStart(2, "0") + " / " + section),
    "",
    "INVESTIGATOR PREPARATION NOTE",
    preparationNote.trim() || "No preparation note supplied.",
    "",
    "DRAFT ONLY — NOT GENERATED FROM CASE EVIDENCE, NOT SIGNED, NOT AN OFFICIAL FORENSIC REPORT.",
  ].join("\n");
  const downloadPreview = () => {
    const blob = new Blob([previewContent], { type: "text/plain;charset=utf-8" });
    const url = window.URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = report.id.toLowerCase() + "-trace-df-draft-preview.txt";
    document.body.appendChild(anchor);
    anchor.click();
    anchor.remove();
    window.URL.revokeObjectURL(url);
  };
  const toggleSection = (section: string, checked: boolean) => {
    setIncludedSections((current) => checked ? [...current, section] : current.filter((value) => value !== section));
    setPreviewReady(false);
  };
  return <>
    <ModuleHeader number="08" title="Reports and documentation" description="Compose a structured report outline and inspect its contents before backend export exists." />
    <DemoNote>These are sample outlines. The text export below is a local draft preview only; no case evidence is assembled, signed or exported as an official report.</DemoNote>
    <Panel>
      <PanelTitle eyebrow="REPORT REGISTER" title="Investigation documents" right={<Tag>Backend export pending</Tag>} />
      <div className="report-layout">
        <div className="report-list">{reportRecords.map((row) => <button type="button" key={row.id} className={"report-row " + (selected === row.id ? "report-row-selected" : "")} aria-pressed={selected === row.id} onClick={() => { setSelected(row.id); setPreviewReady(false); }}><div className="report-icon"><FileText size={17} /></div><div><strong>{row.title}</strong><small>{row.id} · {row.caseId}</small><span>{row.date} · Draft</span></div><ChevronRight size={15} /></button>)}</div>
        <div className="report-preview">
          <div className="report-paper">
            <div className="report-paper-brand">TRACE-DF <span>INVESTIGATION INTELLIGENCE</span></div><div className="report-paper-rule" />
            <span className="module-kicker">PREVIEW / SAMPLE OUTLINE</span><h2>{report.title}</h2><p>Case reference: {report.caseId}</p>
            <div className="report-paper-sections">{includedSections.map((section, index) => <div className="report-paper-section" key={section}><b>{String(index + 1).padStart(2, "0")} / {section}</b><i /></div>)}</div>
            <p className="report-paper-note">{preparationNote.trim() || "No investigator preparation note supplied."}</p>
            <div className="report-paper-footer">DRAFT OUTLINE · NOT AN OFFICIAL FORENSIC REPORT</div>
          </div>
          <div className="report-builder-controls">
            <span className="module-kicker">OUTLINE CONTENTS</span>
            <div className="report-section-checks">{availableSections.map((section) => <label key={section}><input type="checkbox" checked={includedSections.includes(section)} onChange={(event) => toggleSection(section, event.target.checked)} /><span>{section}</span></label>)}</div>
            <label className="report-preparation-note">Preparation note<textarea rows={3} maxLength={500} value={preparationNote} onChange={(event) => { setPreparationNote(event.target.value); setPreviewReady(false); }} placeholder="Add a note for the eventual report author." /></label>
            <div className="module-modal-actions"><button type="button" className="button-primary" disabled={!includedSections.length} onClick={() => setPreviewReady(true)}>Build local draft preview <ChevronRight size={14} /></button><button type="button" className="secondary-button" disabled={!previewReady} onClick={downloadPreview}><FileText size={14} /> Export text preview</button></div>
            {previewReady && <p className="report-preview-status" role="status">Draft text assembled in this browser only. This is not a backend-generated forensic report.</p>}
          </div>
        </div>
      </div>
    </Panel>
  </>;
}

function AuditPage() {
  const auditEvents = [
    { id: "AUD-041", time: "09 Dec 2026 · 09:42:18", title: "Evidence record shown in prototype", reference: "TRC-EV-0024", category: "Evidence", detail: "The evidence laboratory displayed a synthetic evidence fixture. No server-side action occurred." },
    { id: "AUD-040", time: "09 Dec 2026 · 09:21:51", title: "Case workspace preview opened", reference: "TRC-2026-001", category: "Case", detail: "A local browser view of the sample case workspace was opened." },
    { id: "AUD-039", time: "08 Dec 2026 · 16:31:22", title: "Network evidence sample listed", reference: "TRC-EV-0018", category: "Evidence", detail: "A synthetic network capture record was displayed in the sample register." },
    { id: "AUD-038", time: "08 Dec 2026 · 14:08:09", title: "Sample review requested", reference: "TRC-2026-004", category: "Review", detail: "A fictional review queue item was shown. No reviewer decision was saved." },
  ];
  const [query, setQuery] = useState("");
  const [filter, setFilter] = useState("All");
  const [selectedId, setSelectedId] = useState(auditEvents[0].id);
  const rows = auditEvents.filter((event) =>
    (filter === "All" || event.category === filter) &&
    (event.id + " " + event.title + " " + event.reference + " " + event.detail).toLowerCase().includes(query.trim().toLowerCase()),
  );
  const selected = rows.find((event) => event.id === selectedId) ?? rows[0] ?? null;
  return <>
    <ModuleHeader number="09" title="Audit trail" description="Inspect sample activity and understand what a trustworthy audit record must contain." />
    <DemoNote>These examples are not an authoritative audit log and cannot establish who performed a real action. Live audit records must come from the backend.</DemoNote>
    <Panel>
      <PanelTitle eyebrow="ACTIVITY HISTORY" title="Sample audit events" right={<Tag>Not authoritative</Tag>} />
      <div className="audit-browser-toolbar"><SearchInput value={query} onChange={setQuery} placeholder="Search event, case or evidence reference" /><label className="module-select"><Filter size={14} /><select aria-label="Filter audit events by category" value={filter} onChange={(event) => setFilter(event.target.value)}><option>All</option><option>Case</option><option>Evidence</option><option>Review</option></select><ChevronDown size={13} /></label></div>
      <div className="audit-browser-grid"><div className="audit-list">{rows.map((event) => <button type="button" key={event.id} className={"audit-row audit-row-button " + (selected?.id === event.id ? "audit-row-selected" : "")} aria-pressed={selected?.id === event.id} onClick={() => setSelectedId(event.id)}><div className="audit-icon"><FileClock size={16} /></div><div className="audit-main"><strong>{event.title}</strong><span>{event.id} · {event.reference}</span></div><div className="audit-meta"><span>{event.category.toUpperCase()}</span><time>{event.time}</time></div></button>)}{!rows.length && <div className="module-empty">No audit samples match your filters.</div>}</div>
        <aside className="audit-inspector" aria-live="polite">{selected ? <><span className="module-kicker">EVENT DETAIL / {selected.id}</span><h3>{selected.title}</h3><Tag tone="muted">{selected.category}</Tag><dl className="detail-grid-list"><div><dt>Displayed time</dt><dd>{selected.time}</dd></div><div><dt>Reference</dt><dd>{selected.reference}</dd></div><div><dt>Event source</dt><dd>Frontend demonstration</dd></div><div><dt>Actor identity</dt><dd>Not established</dd></div></dl><p>{selected.detail}</p></> : <div className="module-empty">Choose an event to inspect its sample context.</div>}</aside></div>
      <div className="module-callout"><ShieldCheck size={16} /><div><strong>Audit integrity is a backend responsibility.</strong><span>The Flask service must record actor, time, action and request context and protect audit history from silent edits.</span></div></div>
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

export function WorkspacePage({
  page,
  reducedMotion,
  motionEnabled,
  onMotionEnabledChange,
  density,
  onDensityChange,
}: {
  page: WorkspacePageName;
  reducedMotion: boolean;
  motionEnabled: boolean;
  onMotionEnabledChange: (enabled: boolean) => void;
  density: "Comfortable" | "Compact";
  onDensityChange: (density: "Comfortable" | "Compact") => void;
}) {
  const pages: Record<Exclude<WorkspacePageName, "Settings" | "Intelligence graph">, () => ReactNode> = {
    Investigations: CasesPage,
    "Evidence lab": EvidencePage,
    Timeline: TimelinePage,
    "AI agents": AgentsPage,
    Findings: FindingsPage,
    Reports: ReportsPage,
    "Audit trail": AuditPage,
    Help: HelpPage,
  };
  const content = page === "Settings"
    ? <SettingsPage
        motionEnabled={motionEnabled}
        onMotionEnabledChange={onMotionEnabledChange}
        density={density}
        onDensityChange={onDensityChange}
      />
    : page === "Intelligence graph"
      ? <GraphPage reducedMotion={reducedMotion} />
      : (() => {
        const Page = pages[page];
        return <Page />;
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
