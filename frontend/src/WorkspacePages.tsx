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
  const [localFile, setLocalFile] = useState("");
  const rows = evidence.filter((item) => (item.name + " " + item.id + " " + item.caseId).toLowerCase().includes(query.toLowerCase()));
  const selected = rows.find((item) => item.id === selectedId) ?? rows[0] ?? null;
  return <>
    <ModuleHeader number="03" title="Evidence laboratory" description="Inspect registered artifacts, provenance and integrity metadata." />
    <DemoNote>File selection is local only. These records and digest strings are synthetic placeholders; nothing is uploaded, hashed or verified.</DemoNote>
    <div className="module-metrics"><Metric title="REGISTERED ITEMS" value="04" icon={Fingerprint} note="Synthetic records" /><Metric title="SAMPLE SIZE" value="2.5 GB" icon={HardDrive} note="Illustrative only" /><Metric title="INTEGRITY CHECKS" value="Not run" icon={ShieldCheck} note="No real digest verified" /></div>
    <div className="module-two-column">
      <Panel><PanelTitle eyebrow="EVIDENCE INVENTORY" title="Registered artifacts" right={<span className="module-record-count">SAMPLE / 04</span>} /><SearchInput value={query} onChange={setQuery} placeholder="Search evidence or case ID" /><div className="evidence-list">{rows.map((item) => <button key={item.id} className={"evidence-row " + (selected?.id === item.id ? "evidence-row-selected" : "")} onClick={() => setSelectedId(item.id)}><div className="evidence-file-icon"><FileText size={17} /></div><div className="evidence-file-copy"><strong>{item.name}</strong><span>{item.id} · {item.type}</span><small>{item.size} · {item.caseId}</small></div><ChevronRight size={15} /></button>)}{!rows.length && <div className="module-empty">No evidence matches.</div>}</div></Panel>
      <Panel className="evidence-detail">{selected ? <><PanelTitle eyebrow="ARTIFACT RECORD" title={selected.name} right={<Tag tone="cyan">Demo record</Tag>} /><dl className="detail-grid-list"><div><dt>Evidence ID</dt><dd>{selected.id}</dd></div><div><dt>Case reference</dt><dd>{selected.caseId}</dd></div><div><dt>Source</dt><dd>Synthetic training fixture</dd></div><div><dt>Type / size</dt><dd>{selected.type} · {selected.size}</dd></div><div><dt>Hash algorithm</dt><dd>SHA-256 · sample only</dd></div><div><dt>Digest placeholder</dt><dd className="hash-value">{selected.hash}</dd></div></dl><div className="module-callout"><ShieldCheck size={17} /><div><strong>Trusted integrity service is not connected.</strong><span>The real digest must be calculated and returned by the backend. This value is not a verification result.</span></div></div><div className="module-file-intake"><span className="module-kicker">UPLOAD INTERFACE PREVIEW</span><label className="file-picker" htmlFor="local-evidence-file"><Upload size={17} /><span>{localFile || "Choose a local sample file"}</span><input id="local-evidence-file" className="visually-hidden-file-input" type="file" onChange={(event) => { const file = event.target.files?.[0]; if (file) setLocalFile(file.name + " · " + (file.size / 1024 / 1024).toFixed(2) + " MB"); }} /></label><small>File selection does not send data to a server.</small></div><button className="secondary-button" disabled title="Available after the backend integrity API is implemented"><Activity size={14} /> Request integrity re-check <span className="button-soon">API PENDING</span></button></> : <div className="module-empty evidence-no-selection">No sample evidence matches the search. Clear the search to select an item.</div>}</Panel>
    </div>
  </>;
}

function AgentsPage() {
  return <>
    <ModuleHeader number="05" title="AI operations" description="Inspect agent roles, task boundaries and investigator review." />
    <DemoNote>Agent executions are not connected. No model has run and no AI findings have been generated.</DemoNote>
    <div className="module-metrics"><Metric title="DEFINED AGENT ROLES" value="04" icon={BrainCircuit} note="Design-level roles" /><Metric title="RUNNING TASKS" value="00" icon={Activity} note="No backend worker" /><Metric title="OUTPUTS AWAITING REVIEW" value="00" icon={CheckCircle2} note="No generated outputs" /></div>
    <Panel><PanelTitle eyebrow="ORCHESTRATION WORKSPACE" title="Agent catalogue" right={<Tag>Execution unavailable</Tag>} /><div className="agent-module-grid">{agentRoles.map((agent, index) => <article className="agent-module-card" key={agent.id}><div className="agent-module-icon">{index === 0 ? <ScanSearch size={18} /> : index === 1 ? <GitBranch size={18} /> : index === 2 ? <CalendarClock size={18} /> : <BrainCircuit size={18} />}</div><span className="module-kicker">{agent.id}</span><strong>{agent.name}</strong><span>{agent.role}</span><p>{agent.purpose}</p><Tag>Not connected</Tag></article>)}</div><div className="module-callout"><LockKeyhole size={17} /><div><strong>Investigator remains the decision-maker.</strong><span>When connected, output must include task history and supporting evidence references and remain a suggestion until reviewed.</span></div></div></Panel>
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
  const rows = sampleEvents.filter((event) => filter === "All" || event.category === filter);
  return <>
    <ModuleHeader number="06" title="Timeline reconstruction" description="Review chronological events alongside their source references." />
    <DemoNote>Events are fictional fixtures. No source data has been parsed and timezone normalisation is not implemented.</DemoNote>
    <div className="module-metrics"><Metric title="SAMPLE EVENTS" value="05" icon={CalendarClock} note="Static examples" /><Metric title="SOURCE TYPES" value="04" icon={Layers3} note="Case, evidence, integrity, review" /><Metric title="TIMEZONE NORMALISATION" value="Pending" icon={Clock3} note="Backend service required" /></div>
    <Panel><div className="module-toolbar"><PanelTitle eyebrow="CHRONOLOGY / SAMPLE CASE SET" title="Event sequence" /><label className="module-select"><Filter size={14} /><select aria-label="Filter timeline by event category" value={filter} onChange={(event) => setFilter(event.target.value)}><option>All</option><option>Case</option><option>Evidence</option><option>Integrity</option><option>Review</option></select><ChevronDown size={13} /></label></div><div className="timeline-list">{rows.map((event) => <div className="timeline-item" key={event.id}><div className="timeline-axis"><span /><i /></div><div className="timeline-date"><strong>{event.time}</strong><small>{event.date}</small></div><div className="timeline-content"><div className="timeline-content-top"><strong>{event.title}</strong><Tag tone="violet">{event.category}</Tag></div><p>{event.source}</p><small>{event.id} · Sample event</small></div></div>)}{!rows.length && <div className="module-empty">No events match the selected filter.</div>}</div></Panel>
  </>;
}

function FindingsPage() {
  const [selected, setSelected] = useState(findingRecords[0].id);
  const item = findingRecords.find((row) => row.id === selected) ?? findingRecords[0];
  return <>
    <ModuleHeader number="07" title="Findings review" description="Keep investigative interpretation linked to its supporting sources." />
    <DemoNote>Finding records are draft examples only. No automated or investigator-approved conclusions exist.</DemoNote>
    <Panel><PanelTitle eyebrow="INVESTIGATOR REVIEW" title="Draft findings" right={<Tag tone="amber">Review required</Tag>} /><div className="module-two-column finding-columns"><div className="finding-list">{findingRecords.map((row) => <button key={row.id} className={"finding-row " + (row.id === selected ? "finding-row-selected" : "")} onClick={() => setSelected(row.id)}><div><span className="module-kicker">{row.id} · {row.caseId}</span><strong>{row.title}</strong><Tag tone="amber">{row.state}</Tag></div><ChevronRight size={15} /></button>)}</div><div className="finding-detail"><span className="module-kicker">FINDING DETAIL / SAMPLE</span><h2>{item.title}</h2><p>This draft is not a validated conclusion. A real finding must include its statement, rationale, source artifact/evidence references, author, reviewer and review history.</p><dl className="detail-grid-list"><div><dt>Case</dt><dd>{item.caseId}</dd></div><div><dt>Source references</dt><dd>{item.sourceCount} synthetic links</dd></div><div><dt>Confidence</dt><dd>Not assessed</dd></div><div><dt>Review state</dt><dd>{item.state}</dd></div></dl><div className="module-callout"><LockKeyhole size={16} /><div><strong>Review controls unavailable.</strong><span>Backend review endpoint and permissions are required before acceptance or rejection can be recorded.</span></div></div></div></div></Panel>
  </>;
}

function ReportsPage() {
  const [selected, setSelected] = useState(reportRecords[0].id);
  const report = reportRecords.find((item) => item.id === selected) ?? reportRecords[0];
  return <>
    <ModuleHeader number="08" title="Reports and documentation" description="Prepare structured, traceable investigation reports." />
    <DemoNote>Report entries are sample outlines. No report has been generated, signed or exported.</DemoNote>
    <Panel><PanelTitle eyebrow="REPORT REGISTER" title="Investigation documents" right={<Tag>Export service pending</Tag>} /><div className="report-layout"><div className="report-list">{reportRecords.map((row) => <button key={row.id} className={"report-row " + (selected === row.id ? "report-row-selected" : "")} onClick={() => setSelected(row.id)}><div className="report-icon"><FileText size={17} /></div><div><strong>{row.title}</strong><small>{row.id} · {row.caseId}</small><span>{row.date} · Draft</span></div><ChevronRight size={15} /></button>)}</div><div className="report-preview"><div className="report-paper"><div className="report-paper-brand">TRACE-DF <span>INVESTIGATION INTELLIGENCE</span></div><div className="report-paper-rule" /><span className="module-kicker">PREVIEW / SAMPLE OUTLINE</span><h2>{report.title}</h2><p>Case reference: {report.caseId}</p>{["Case scope","Evidence register","Analysis and timeline","Investigator-reviewed findings"].map((section, index) => <div className="report-paper-section" key={section}><b>{String(index + 1).padStart(2, "0")} / {section}</b><i /></div>)}<div className="report-paper-footer">DRAFT OUTLINE · NOT AN OFFICIAL FORENSIC REPORT</div></div><button className="secondary-button" disabled title="Report generation requires backend data"><FileText size={14} /> Generate / export <span className="button-soon">API PENDING</span></button></div></div></Panel>
  </>;
}

function AuditPage() {
  return <>
    <ModuleHeader number="09" title="Audit trail" description="Understand who performed important actions and when." />
    <DemoNote>These example events are not an authoritative audit log. Live audit records must come from the backend.</DemoNote>
    <Panel><PanelTitle eyebrow="ACTIVITY HISTORY" title="Sample audit events" right={<Tag>Not authoritative</Tag>} /><div className="audit-list">{[
      ["09 Dec 2026 · 09:42:18", "Evidence record shown in prototype", "TRC-EV-0024"],
      ["09 Dec 2026 · 09:21:51", "Case workspace preview opened", "TRC-2026-001"],
      ["08 Dec 2026 · 16:31:22", "Network evidence sample listed", "TRC-EV-0018"],
      ["08 Dec 2026 · 14:08:09", "Sample review requested", "TRC-2026-004"],
    ].map(([time, title, id]) => <div className="audit-row" key={time}><div className="audit-icon"><FileClock size={16} /></div><div className="audit-main"><strong>{title}</strong><span>{id}</span></div><div className="audit-meta"><span>DEMO USER</span><time>{time}</time></div></div>)}</div><div className="module-callout"><ShieldCheck size={16} /><div><strong>Audit integrity is a backend responsibility.</strong><span>The Python/Flask service must record actor, time, action and request context and protect audit history from silent edits.</span></div></div></Panel>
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
      ["06", "Team hand-off", "Vagisha owns the React interface; Vaidika owns Python/Flask/Flask services and the API contract."],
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
