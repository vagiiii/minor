import { useEffect, useMemo, useState, type FormEvent, type ReactNode } from "react";
import { motion } from "motion/react";
import {
  Activity, ArrowLeft, ArrowUpRight, Bot, CalendarClock, Minus, Pencil, Plus, RotateCcw, Search,
  CheckCircle2, ChevronRight, Clock3, FileClock, FileText, Fingerprint,
  GitBranch, Layers3, LockKeyhole, Network, ScanSearch,
  ShieldCheck, Sparkles, Upload, Workflow
} from "lucide-react";
import { findCase } from "./caseStore";
import { loadCaseEvidenceDrafts, nextEvidenceDraftId, saveCaseEvidenceDraft, type LocalEvidenceDraft } from "./evidenceStore";
import { graphEdges, graphNodes } from "./data";

type EvidenceListItem = {
  id: string; name: string; type: string; size: string; caseId: string; status: string;
  source: string; collectedBy: string; acquiredAt: string; fileName: string; notes: string; isDraft: boolean;
};

export type CaseSection = "overview" | "evidence" | "analysis" | "graph" | "timeline" | "agents" | "findings" | "reports" | "custody" | "audit";
const sections: { id: CaseSection; label: string; icon: typeof Activity }[] = [
  { id: "overview", label: "Overview", icon: Layers3 },
  { id: "evidence", label: "Evidence", icon: Fingerprint },
  { id: "analysis", label: "Forensic analysis", icon: ScanSearch },
  { id: "graph", label: "Intelligence graph", icon: Network },
  { id: "timeline", label: "Timeline", icon: CalendarClock },
  { id: "agents", label: "AI operations", icon: Bot },
  { id: "findings", label: "Findings", icon: CheckCircle2 },
  { id: "reports", label: "Reports", icon: FileText },
  { id: "custody", label: "Chain of custody", icon: ShieldCheck },
  { id: "audit", label: "Case audit", icon: FileClock },
];

const evidenceFixtures = [
  { id: "TRC-EV-0024", name: "endpoint-memory.raw", type: "Memory image", size: "2.4 GB", caseId: "TRC-2026-001", state: "Registered" },
  { id: "TRC-EV-0023", name: "browser-history.json", type: "Structured artifact", size: "842 KB", caseId: "TRC-2026-001", state: "Registered" },
  { id: "TRC-EV-0018", name: "network-session.pcap", type: "Network capture", size: "118 MB", caseId: "TRC-2026-004", state: "Registered" },
  { id: "TRC-EV-0012", name: "system-events.csv", type: "Event log", size: "5.1 MB", caseId: "TRC-2026-007", state: "Registered" },
];
const eventFixtures = [
  { id: "EVT-041", date: "09 Dec 2026", time: "09:42:18", title: "Evidence registration recorded", source: "TRC-EV-0024", caseId: "TRC-2026-001", kind: "Evidence" },
  { id: "EVT-040", date: "09 Dec 2026", time: "09:36:04", title: "Integrity record created", source: "Synthetic digest fixture", caseId: "TRC-2026-001", kind: "Integrity" },
  { id: "EVT-039", date: "09 Dec 2026", time: "09:21:51", title: "Case workspace opened", source: "Demo session", caseId: "TRC-2026-001", kind: "Case" },
  { id: "EVT-038", date: "08 Dec 2026", time: "16:31:22", title: "Network capture registered", source: "TRC-EV-0018", caseId: "TRC-2026-004", kind: "Evidence" },
  { id: "EVT-037", date: "08 Dec 2026", time: "14:08:09", title: "Investigator review requested", source: "Sample workflow", caseId: "TRC-2026-004", kind: "Review" },
];
const agentRoles = [
  ["AGT-01", "Artifact Parser", "Metadata and artifact extraction"],
  ["AGT-02", "Correlation Engine", "Entity and relationship discovery"],
  ["AGT-03", "Timeline Analyst", "Event reconstruction"],
  ["AGT-04", "Investigation Assistant", "Evidence-linked research support"],
];

function CaseNotice({ children = "Case-scoped demonstration data only. Backend services are not connected." }: { children?: ReactNode }) {
  return <div className="module-notice"><Sparkles size={14} /><span><strong>DEMO / CASE WORKSPACE</strong> {children}</span></div>;
}
function EmptyCaseState({ title, detail }: { title: string; detail: string }) {
  return <div className="case-empty-state"><div><Layers3 size={21} /></div><strong>{title}</strong><span>{detail}</span></div>;
}
function CaseStat({ label, value, note, icon: Icon }: { label: string; value: string; note: string; icon: typeof Activity }) {
  return <article className="investigator-metric"><div><span>{label}</span><Icon size={16} /></div><strong>{value}</strong><small>{note}</small></article>;
}

export function CaseWorkspace({ caseId, section, onNavigate, reducedMotion }: {
  caseId: string; section: CaseSection; onNavigate: (path: string) => void; reducedMotion: boolean;
}) {
  const item = findCase(caseId);
  const [query, setQuery] = useState("");
  const [graphQuery, setGraphQuery] = useState("");
  const [graphFilter, setGraphFilter] = useState("All");
  const [graphZoom, setGraphZoom] = useState(1);
  const [selectedNodeId, setSelectedNodeId] = useState<string>(graphNodes[0].id);
  const [evidenceDrafts, setEvidenceDrafts] = useState<LocalEvidenceDraft[]>(() => loadCaseEvidenceDrafts(caseId));
  const [showEvidenceForm, setShowEvidenceForm] = useState(false);
  const [evidenceName, setEvidenceName] = useState("");
  const [evidenceType, setEvidenceType] = useState("Disk image");
  const [evidenceSource, setEvidenceSource] = useState("");
  const [collectedBy, setCollectedBy] = useState(item?.owner ?? "");
  const [acquiredAt, setAcquiredAt] = useState("");
  const [evidenceNotes, setEvidenceNotes] = useState("");
  const [selectedFile, setSelectedFile] = useState<{ name: string; size: string } | null>(null);
  const [timelineQuery, setTimelineQuery] = useState("");
  const [timelineFilter, setTimelineFilter] = useState("All");
  const [selectedTimelineId, setSelectedTimelineId] = useState<string | null>(null);
  const [agentObjective, setAgentObjective] = useState("Review this case's training context and identify questions the investigator should verify.");
  const [agentPreviewReady, setAgentPreviewReady] = useState(false);
  const [findingChecks, setFindingChecks] = useState<string[]>([]);
  const [findingNote, setFindingNote] = useState("");
  const [findingPrepared, setFindingPrepared] = useState(false);
  const [reportSections, setReportSections] = useState<string[]>(["Case scope", "Evidence register", "Analysis and timeline", "Investigator-reviewed findings"]);
  const [reportNote, setReportNote] = useState("");
  const [reportPreviewReady, setReportPreviewReady] = useState(false);
  const [auditQuery, setAuditQuery] = useState("");
  const [selectedAuditId, setSelectedAuditId] = useState<string | null>(null);
  const evidence = useMemo(() => evidenceFixtures.filter((record) => record.caseId === caseId && (record.name + " " + record.id).toLowerCase().includes(query.toLowerCase())), [caseId, query]);
  const events = eventFixtures.filter((event) => event.caseId === caseId);
  const visibleTimelineEvents = events.filter((event) =>
    (timelineFilter === "All" || event.kind === timelineFilter) &&
    (event.id + " " + event.title + " " + event.source + " " + event.date).toLowerCase().includes(timelineQuery.trim().toLowerCase()),
  );
  const selectedTimelineEvent = visibleTimelineEvents.find((event) => event.id === selectedTimelineId) ?? visibleTimelineEvents[0] ?? null;
  const visibleAuditEvents = events.filter((event) =>
    (event.id + " " + event.title + " " + event.source).toLowerCase().includes(auditQuery.trim().toLowerCase()),
  );
  const selectedAuditEvent = visibleAuditEvents.find((event) => event.id === selectedAuditId) ?? visibleAuditEvents[0] ?? null;
  const visibleEvidence = useMemo<EvidenceListItem[]>(() => [
    ...evidenceFixtures.filter((record) => record.caseId === caseId).map((record) => ({
      id: record.id, name: record.name, type: record.type, size: record.size, caseId: record.caseId,
      status: record.state, source: "Synthetic training fixture", collectedBy: "—", acquiredAt: "—",
      fileName: "—", notes: "—", isDraft: false,
    })),
    ...evidenceDrafts.map((record) => ({
      id: record.id, name: record.name, type: record.type, size: record.size, caseId: record.caseId,
      status: record.status, source: record.source, collectedBy: record.collectedBy,
      acquiredAt: record.acquiredAt, fileName: record.fileName || "No training file selected",
      notes: record.notes || "None", isDraft: true,
    })),
  ].filter((record) => (record.name + " " + record.id).toLowerCase().includes(query.toLowerCase())), [caseId, evidenceDrafts, query]);
  const graphActive = caseId === "TRC-2026-001";
  const visibleGraphNodes = useMemo(() => graphNodes.filter((node) =>
    (graphFilter === "All" || node.kind === graphFilter) &&
    (!graphQuery.trim() || node.label.toLowerCase().includes(graphQuery.trim().toLowerCase()) || node.id.toLowerCase().includes(graphQuery.trim().toLowerCase())),
  ), [graphFilter, graphQuery]);
  const selectedGraphNode = graphNodes.find((node) => node.id === selectedNodeId) ?? graphNodes[0];
  const visibleNodeIds = new Set<string>(visibleGraphNodes.map((node) => node.id));
  useEffect(() => {
    if (visibleGraphNodes.length > 0 && !visibleNodeIds.has(selectedNodeId)) {
      setSelectedNodeId(visibleGraphNodes[0].id);
    }
  }, [visibleGraphNodes, selectedNodeId]);
  if (!item) {
    return <div className="case-not-found"><span className="module-kicker">CASE NOT FOUND</span><h1>This case is unavailable.</h1><p>The case may have been removed from this browser's demo records.</p><button className="button-primary" onClick={() => onNavigate("/cases")}><ArrowLeft size={15} /> Return to cases log</button></div>;
  }

  const sectionTitle = sections.find((entry) => entry.id === section)?.label ?? "Overview";
  const transition = reducedMotion ? { duration: 0 } : { duration: 0.42, ease: [0.2, 0.8, 0.2, 1] as const };
  const navigateSection = (next: CaseSection) => onNavigate("/cases/" + encodeURIComponent(caseId) + "/" + next);
  const submitEvidenceDraft = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const cleanName = evidenceName.trim();
    if (!cleanName || !evidenceSource.trim() || !collectedBy.trim() || !acquiredAt) return;
    const draft: LocalEvidenceDraft = {
      id: nextEvidenceDraftId(caseId), caseId, name: cleanName, type: evidenceType,
      size: selectedFile?.size ?? "Not selected", source: evidenceSource.trim(),
      collectedBy: collectedBy.trim(), acquiredAt: new Date(acquiredAt).toISOString(), notes: evidenceNotes.trim(),
      fileName: selectedFile?.name ?? "", status: "Local draft — not uploaded",
      createdAt: new Date().toISOString(),
    };
    saveCaseEvidenceDraft(draft);
    setEvidenceDrafts((current) => [draft, ...current]);
    setShowEvidenceForm(false);
    setEvidenceName(""); setEvidenceSource(""); setEvidenceNotes(""); setSelectedFile(null);
  };

  return (
    <motion.div className="case-workspace" initial={reducedMotion ? false : { opacity: 0, y: 16, filter: "blur(7px)" }} animate={{ opacity: 1, y: 0, filter: "blur(0px)" }} transition={transition}>
      <div className="case-workspace-breadcrumb"><button onClick={() => onNavigate("/cases")}><ArrowLeft size={14} /> All cases</button><ChevronRight size={13} /><span>{item.id}</span><ChevronRight size={13} /><strong>{sectionTitle}</strong></div>
      <header className="case-workspace-heading">
        <div><div className="eyebrow"><span className="eyebrow-line" /> INVESTIGATION WORKSPACE <span className="eyebrow-index">/ {item.id}</span></div><h1>{item.name}<span>.</span></h1><p>{item.category} · Case owner: {item.owner}</p></div>
        <div className="case-workspace-status"><span className={"case-status-chip case-status-" + item.status.toLowerCase()}>{item.status}</span><button className="secondary-button case-edit-button" onClick={() => onNavigate("/cases?edit=" + encodeURIComponent(item.id))}><Pencil size={13}/> Edit case</button><span className="module-kicker">CASE-SCOPED VIEW</span></div>
      </header>
      <CaseNotice>Every module below is scoped to {item.id}. Example records are synthetic; the backend is not connected.</CaseNotice>
      <nav className="case-section-nav" aria-label="Case workspace sections">
        {sections.map((entry) => {
          const Icon = entry.icon;
          return <button key={entry.id} className={section === entry.id ? "case-section-active" : ""} onClick={() => navigateSection(entry.id)} aria-current={section === entry.id ? "page" : undefined}><Icon size={15} /><span>{entry.label}</span>{section === entry.id && <motion.i layoutId="case-section-indicator" />}</button>;
        })}
      </nav>
      <motion.div key={section} className="case-section-content" initial={reducedMotion ? false : { opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} transition={transition}>
        {section === "overview" && <>
          <div className="case-overview-grid">
            <CaseStat label="REGISTERED EVIDENCE" value={String(item.evidence).padStart(2, "0")} note="Case register count · sample" icon={Fingerprint} />
            <CaseStat label="CASE STATUS" value={item.status} note="Illustrative workflow state" icon={Activity} />
            <CaseStat label="RECENT EVENTS" value={String(events.length).padStart(2, "0")} note="Synthetic event fixtures" icon={Clock3} />
            <CaseStat label="AGENT TASKS" value="00" note="No agent has executed" icon={Workflow} />
          </div>
          <div className="investigator-dashboard-grid">
            <section className="panel case-overview-panel"><div className="panel-header"><div><div className="panel-kicker">CASE CONTROL <span>01.01</span></div><h2>Investigation summary</h2></div><span className="module-kicker">{item.id}</span></div><dl className="detail-grid-list"><div><dt>Case title</dt><dd>{item.name}</dd></div><div><dt>Category</dt><dd>{item.category}</dd></div><div><dt>Assigned investigator</dt><dd>{item.owner}</dd></div><div><dt>Last demo update</dt><dd>{item.updatedAt}</dd></div></dl><div className="module-callout"><LockKeyhole size={16} /><div><strong>Case record is browser-local demo data.</strong><span>Role permissions, server persistence and authoritative case history will be provided by the Python/Flask backend.</span></div></div></section>
            <section className="panel case-overview-panel"><div className="panel-header"><div><div className="panel-kicker">CASE MODULES <span>01.02</span></div><h2>Continue investigation</h2></div><ArrowUpRight size={16} /></div><div className="case-module-quicklinks">{sections.filter((entry) => entry.id !== "overview").slice(0, 6).map((entry) => { const Icon = entry.icon; return <button key={entry.id} onClick={() => navigateSection(entry.id)}><Icon size={16} /><span>{entry.label}</span><ChevronRight size={14} /></button>; })}</div></section>
          </div>
        </>}
        {section === "evidence" && <section className="panel case-module-panel"><div className="panel-header"><div><div className="panel-kicker">CASE EVIDENCE REGISTER <span>02.01</span></div><h2>Evidence locker</h2></div><div className="case-evidence-actions"><span className="module-record-count">{visibleEvidence.length} RECORDS</span><button className="button-primary" onClick={()=>setShowEvidenceForm(true)}><Plus size={14}/> Add evidence draft</button></div></div><label className="module-search case-evidence-search"><ScanSearch size={15}/><input value={query} onChange={(event)=>setQuery(event.target.value)} placeholder="Search this case's evidence" aria-label="Search this case's evidence"/></label>{visibleEvidence.length ? <div className="case-evidence-list">{visibleEvidence.map((record)=><article className="case-evidence-row" key={record.id}><div className="evidence-file-icon"><Fingerprint size={17}/></div><div className="case-evidence-copy"><strong>{record.name}</strong><small>{record.id} · {record.type}</small>{record.isDraft && <details className="evidence-draft-details"><summary>View draft metadata</summary><dl className="detail-grid-list"><div><dt>Source</dt><dd>{record.source}</dd></div><div><dt>Collected by</dt><dd>{record.collectedBy}</dd></div><div><dt>Acquired (UTC)</dt><dd>{new Date(record.acquiredAt).toLocaleString("en-GB",{timeZone:"UTC",dateStyle:"medium",timeStyle:"short"})} UTC</dd></div><div><dt>File reference</dt><dd>{record.fileName}</dd></div><div><dt>Notes</dt><dd>{record.notes}</dd></div></dl></details>}</div><span>{record.size}</span><span className={record.status === "Local draft — not uploaded" ? "module-tag tag-amber" : "case-status-chip case-status-active"}>{record.status}</span></article>)}</div> : <EmptyCaseState title="No evidence registered in this case" detail="Create a metadata-only evidence draft to preview the intake flow. The file itself is not sent to a server."/>}<div className="module-callout"><ShieldCheck size={16}/><div><strong>Integrity is not yet verified.</strong><span>No file is uploaded, hashed or stored by this preview. Evidence drafts contain metadata only. Do not use real evidence.</span></div></div></section>}
        {section === "analysis" && <section className="panel case-module-panel"><div className="panel-header"><div><div className="panel-kicker">FORENSIC PROCESSING <span>03.01</span></div><h2>Artifact examination</h2></div><TagLabel>PROCESSING SERVICE PENDING</TagLabel></div><div className="case-pipeline">{[["01","Acquire","Register source material"],["02","Preserve","Record hash and custody"],["03","Extract","Parse supported artifacts"],["04","Normalise","Create structured records"],["05","Review","Investigator validates output"]].map(([n,title,desc],index)=><div className={"case-pipeline-step " + (index===0 && evidence.length ? "step-ready" : "")} key={n}><span>{n}</span><strong>{title}</strong><small>{desc}</small></div>)}</div><EmptyCaseState title="No processing jobs" detail="A real processing job will be created by the backend after evidence registration. This is a workflow blueprint, not an execution result." /></section>}
        {section === "graph" && <section className="panel case-module-panel"><div className="panel-header"><div><div className="panel-kicker">RELATIONSHIP INTELLIGENCE <span>04.01</span></div><h2>Case relationship map</h2></div><span className="module-record-count">{graphActive ? visibleGraphNodes.length + " / 6 SYNTHETIC NODES" : "NO CASE GRAPH"}</span></div>{graphActive ? <><div className="case-graph-toolbar"><label className="module-search"><Search size={14}/><input aria-label="Search graph nodes" placeholder="Find a node or entity" value={graphQuery} onChange={(event)=>setGraphQuery(event.target.value)}/></label><label className="module-select"><span className="module-kicker">TYPE</span><select aria-label="Filter graph node type" value={graphFilter} onChange={(event)=>setGraphFilter(event.target.value)}><option>All</option><option value="core">Case</option><option value="entity">Entity</option><option value="evidence">Evidence</option><option value="event">Event</option><option value="verified">Integrity</option></select></label><div className="case-graph-controls"><button className="icon-button" aria-label="Zoom out" onClick={()=>setGraphZoom((value)=>Math.max(.65,Number((value-.15).toFixed(2))))} disabled={graphZoom<=.65}><Minus size={15}/></button><span>{Math.round(graphZoom*100)}%</span><button className="icon-button" aria-label="Zoom in" onClick={()=>setGraphZoom((value)=>Math.min(1.6,Number((value+.15).toFixed(2))))} disabled={graphZoom>=1.6}><Plus size={15}/></button><button className="icon-button" aria-label="Reset zoom" onClick={()=>setGraphZoom(1)}><RotateCcw size={14}/></button></div></div><div className="case-graph-explorer"><div className="case-graph-stage"><div className="network-grid"/><div className="case-graph-viewport" style={{transform:"scale("+graphZoom+")"}}><svg viewBox="0 0 100 100" preserveAspectRatio="none">{graphEdges.filter(([from,to])=>visibleNodeIds.has(from)&&visibleNodeIds.has(to)).map(([from,to])=>{const a=graphNodes.find((node)=>node.id===from);const b=graphNodes.find((node)=>node.id===to);return a&&b?<line key={from+"-"+to} x1={a.x} y1={a.y} x2={b.x} y2={b.y}/>:null;})}</svg>{visibleGraphNodes.map((node,index)=><motion.button type="button" key={node.id} className={"case-graph-node graph-node-"+node.kind+(selectedNodeId===node.id?" graph-node-selected":"")} style={{left:node.x+"%",top:node.y+"%"}} onClick={()=>setSelectedNodeId(node.id)} initial={reducedMotion?false:{opacity:0,scale:.4}} animate={{opacity:1,scale:1}} transition={{delay:reducedMotion?0:index*.06,type:"spring",stiffness:150}} aria-pressed={selectedNodeId===node.id}><i/><span>{node.label}</span></motion.button>)}</div>{visibleGraphNodes.length===0&&<div className="case-graph-empty">No nodes match this filter.</div>}<span className="graph-canvas-caption">SAMPLE CASE GRAPH · SELECT A NODE</span></div><aside className="case-graph-inspector"><span className="module-kicker">NODE INSPECTOR</span><div className={"case-graph-inspector-icon graph-node-"+selectedGraphNode.kind}><Network size={18}/></div><strong>{selectedGraphNode.label}</strong><small>NODE / {selectedGraphNode.id.toUpperCase()}</small><dl className="detail-grid-list"><div><dt>Type</dt><dd>{selectedGraphNode.kind}</dd></div><div><dt>Position</dt><dd>{selectedGraphNode.x}, {selectedGraphNode.y}</dd></div><div><dt>Provenance</dt><dd>Synthetic fixture</dd></div></dl><p>Sample relationship data only. A production node must link to the source evidence/artifact and the processing operation that created it.</p></aside></div></> : <EmptyCaseState title="No relationship graph for this case" detail="Graph nodes will be created from normalised artifacts and must retain source provenance."/>}<div className="module-callout"><Network size={16}/><div><strong>Graph is a visual fixture.</strong><span>It is not generated from evidence and does not establish a real relationship.</span></div></div></section>}
        {section === "timeline" && <section className="panel case-module-panel">
          <div className="panel-header"><div><div className="panel-kicker">CHRONOLOGY <span>05.01</span></div><h2>Case event timeline</h2></div><span className="module-record-count">{visibleTimelineEvents.length} / {events.length} SAMPLE EVENTS</span></div>
          {events.length ? <>
            <div className="case-timeline-toolbar">
              <label className="module-search"><Search size={14}/><input value={timelineQuery} onChange={(event)=>setTimelineQuery(event.target.value)} placeholder="Search this case's events" aria-label="Search this case's timeline"/></label>
              <label className="module-select"><span className="module-kicker">TYPE</span><select aria-label="Filter case timeline by type" value={timelineFilter} onChange={(event)=>setTimelineFilter(event.target.value)}><option>All</option><option>Case</option><option>Evidence</option><option>Integrity</option><option>Review</option></select></label>
            </div>
            <div className="case-timeline-browser">
              <div className="timeline-list">{visibleTimelineEvents.map((event)=><button type="button" className={"case-timeline-row "+(selectedTimelineEvent?.id===event.id?"case-timeline-row-active":"")} key={event.id} onClick={()=>setSelectedTimelineId(event.id)} aria-pressed={selectedTimelineEvent?.id===event.id}>
                <span className="timeline-date"><strong>{event.time}</strong><small>{event.date}</small></span>
                <span className="case-timeline-row-content"><strong>{event.title}</strong><small>{event.source}</small><span className="module-tag">{event.kind}</span></span>
                <ChevronRight size={14}/>
              </button>)}{!visibleTimelineEvents.length&&<div className="module-empty">No case events match these filters.</div>}</div>
              <aside className="case-timeline-inspector" aria-live="polite">{selectedTimelineEvent?<><span className="module-kicker">EVENT / {selectedTimelineEvent.id}</span><h3>{selectedTimelineEvent.title}</h3><dl className="detail-grid-list"><div><dt>Date shown</dt><dd>{selectedTimelineEvent.date}</dd></div><div><dt>Time shown</dt><dd>{selectedTimelineEvent.time}</dd></div><div><dt>Event type</dt><dd>{selectedTimelineEvent.kind}</dd></div><div><dt>Source</dt><dd>{selectedTimelineEvent.source}</dd></div><div><dt>Provenance</dt><dd>Synthetic fixture</dd></div></dl><p>Timezone reconciliation has not been performed. This is not a parsed or authoritative event.</p></>:<div className="module-empty">Select an event to inspect its sample context.</div>}</aside>
            </div>
          </> : <EmptyCaseState title="No timeline events for this case" detail="Events will be added from case activity and parsed artifacts after backend integration."/>}
          <div className="module-callout"><Clock3 size={16}/><div><strong>Timezone reconciliation is not implemented.</strong><span>All displayed timestamps are static examples; production events must retain source record references and timezone assumptions.</span></div></div>
        </section>}
{section === "agents" && <section className="panel case-module-panel">
          <div className="panel-header"><div><div className="panel-kicker">AI-ASSISTED INVESTIGATION <span>06.01</span></div><h2>Case agent operations</h2></div><span className="module-record-count">0 EXECUTED TASKS</span></div>
          <div className="agent-module-grid">{agentRoles.map(([id,name,role],index)=><article className="agent-module-card" key={id}><div className="agent-module-icon">{index===0?<ScanSearch size={18}/>:index===1?<GitBranch size={18}/>:index===2?<CalendarClock size={18}/>:<Bot size={18}/>}</div><span className="module-kicker">{id}</span><strong>{name}</strong><span>{role}</span><p>Designed role only. No model or worker has run.</p><span className="module-tag">NOT CONNECTED</span></article>)}</div>
          <div className="case-agent-builder">
            <div className="module-panel-head"><div><span className="module-kicker">CASE TASK SPECIFICATION</span><h2>Prepare an agent request</h2></div><span className="module-tag tag-amber">Preview only</span></div>
            <label className="case-agent-objective">Task objective<textarea rows={3} maxLength={600} value={agentObjective} onChange={(event)=>{setAgentObjective(event.target.value);setAgentPreviewReady(false);}} placeholder="Describe a bounded task for this case."/></label>
            <div className="module-callout"><LockKeyhole size={16}/><div><strong>Execution is unavailable.</strong><span>A production task needs evidence scope, allowed tools, output schema, provenance and mandatory investigator review.</span></div></div>
            <div className="module-modal-actions"><button type="button" className="button-primary" disabled={!agentObjective.trim()} onClick={()=>setAgentPreviewReady(true)}>Build local task specification</button><span className="module-record-count">CASE {item.id}</span></div>
            {agentPreviewReady&&<div className="agent-task-preview"><div className="agent-task-preview-head"><div><span className="module-kicker">LOCAL TASK SPECIFICATION</span><strong>Case investigation assistant</strong></div><span className="module-tag tag-amber">Not executed</span></div><dl className="detail-grid-list"><div><dt>Case</dt><dd>{item.id}</dd></div><div><dt>Task status</dt><dd>Not submitted</dd></div><div><dt>Authority</dt><dd>Investigator remains responsible</dd></div><div><dt>Result requirement</dt><dd>Source-linked suggestions only</dd></div></dl><p>{agentObjective}</p></div>}
          </div>
          <div className="module-callout"><Bot size={16}/><div><strong>Investigator oversight remains mandatory.</strong><span>Every result must include task inputs, model/tool provenance, source references and a review decision.</span></div></div>
        </section>}
{section === "findings" && <section className="panel case-module-panel">
          <div className="panel-header"><div><div className="panel-kicker">INVESTIGATOR REVIEW <span>07.01</span></div><h2>Case findings</h2></div><span className="module-tag tag-amber">Draft only</span></div>
          {caseId==="TRC-2026-001" ? <>
            <article className="case-record-placeholder"><span className="module-kicker">FND-004 · DRAFT FIXTURE</span><strong>Chronology requires verification</strong><p>Example finding record. It has no verified evidence references and is not a conclusion.</p><span className="module-tag tag-amber">DRAFT — NOT VALIDATED</span></article>
            <div className="finding-preparation">
              <div className="finding-preparation-head"><span className="module-kicker">REVIEW PREPARATION</span><span className="module-record-count">{findingChecks.length} / 3 CHECKS</span></div>
              <div className="finding-checklist">{["Supporting source references located","Limitations and assumptions acknowledged","Alternative explanations considered"].map((label)=><label key={label}><input type="checkbox" checked={findingChecks.includes(label)} onChange={(event)=>{setFindingChecks((current)=>event.target.checked?[...current,label]:current.filter((value)=>value!==label));setFindingPrepared(false);}}/><span>{label}</span></label>)}</div>
              <label className="finding-review-note">Investigator preparation note<textarea rows={3} maxLength={500} value={findingNote} onChange={(event)=>{setFindingNote(event.target.value);setFindingPrepared(false);}} placeholder="Record what should be checked before this draft is considered."/></label>
              <div className="module-modal-actions"><button type="button" className="button-primary" onClick={()=>setFindingPrepared(true)}>Save local review preparation</button><span className="module-record-count">{findingPrepared?"PREPARED IN THIS SESSION":"NOT SAVED"}</span></div>
              {findingPrepared&&<p className="finding-prepared-note" role="status">Preparation saved in this component session only. No finding approval or audit event has been created.</p>}
            </div>
          </> : <EmptyCaseState title="No findings recorded" detail="Investigator-reviewed findings will be stored and linked to source artifacts here."/>}
          <div className="module-callout"><LockKeyhole size={16}/><div><strong>Formal review controls are unavailable.</strong><span>Approval, rejection, reviewer identity and immutable review history must come from the authenticated backend.</span></div></div>
        </section>}
{section === "reports" && <section className="panel case-module-panel">
          <div className="panel-header"><div><div className="panel-kicker">CASE DOCUMENTS <span>08.01</span></div><h2>Investigation reports</h2></div><span className="module-record-count">EXPORT PENDING</span></div>
          {caseId==="TRC-2026-001" ? <>
            <article className="case-record-placeholder"><span className="module-kicker">RPT-004 · DRAFT OUTLINE</span><strong>Northstar — preliminary review</strong><p>Sample report outline only. No official report has been generated, signed or exported.</p></article>
            <div className="case-report-builder">
              <span className="module-kicker">REPORT OUTLINE CONTENTS</span>
              <div className="report-section-checks">{["Case scope","Evidence register","Analysis and timeline","Investigator-reviewed findings","Methodology and limitations","Source reference appendix"].map((label)=><label key={label}><input type="checkbox" checked={reportSections.includes(label)} onChange={(event)=>{setReportSections((current)=>event.target.checked?[...current,label]:current.filter((value)=>value!==label));setReportPreviewReady(false);}}/><span>{label}</span></label>)}</div>
              <label className="report-preparation-note">Preparation note<textarea rows={3} maxLength={500} value={reportNote} onChange={(event)=>{setReportNote(event.target.value);setReportPreviewReady(false);}} placeholder="Add a note for the eventual report author."/></label>
              <div className="module-modal-actions"><button type="button" className="button-primary" disabled={!reportSections.length} onClick={()=>setReportPreviewReady(true)}>Build local draft preview</button><button type="button" className="secondary-button" disabled={!reportPreviewReady} onClick={()=>{
                const preview=["TRACE-DF · DRAFT REPORT PREVIEW","Report: Northstar — preliminary review","Case: "+item.id,"","INCLUDED SECTIONS",...reportSections.map((value,index)=>String(index+1).padStart(2,"0")+" / "+value),"","PREPARATION NOTE",reportNote.trim()||"None supplied.","","DRAFT ONLY — NOT GENERATED FROM CASE EVIDENCE OR AN OFFICIAL FORENSIC REPORT."].join("\n");
                const blob=new Blob([preview],{type:"text/plain;charset=utf-8"});
                const url=window.URL.createObjectURL(blob);
                const anchor=document.createElement("a");anchor.href=url;anchor.download=item.id.toLowerCase()+"-trace-df-draft-preview.txt";document.body.appendChild(anchor);anchor.click();anchor.remove();window.URL.revokeObjectURL(url);
              }}><FileText size={14}/> Export text preview</button></div>
              {reportPreviewReady&&<p className="report-preview-status" role="status">A sample outline has been assembled locally. It contains no verified evidence or findings.</p>}
            </div>
          </> : <EmptyCaseState title="No reports created for this case" detail="Reports will be composed from approved findings, evidence references and case metadata."/>}
        </section>}
{section === "custody" && <section className="panel case-module-panel"><div className="panel-header"><div><div className="panel-kicker">EVIDENCE PROVENANCE <span>09.01</span></div><h2>Chain of custody</h2></div><ShieldCheck size={18}/></div><EmptyCaseState title="No authoritative custody events" detail="Custody records must be appended by the backend with actor, timestamp, action and evidence reference. No such service exists yet." /></section>}
        {section === "audit" && <section className="panel case-module-panel">
          <div className="panel-header"><div><div className="panel-kicker">CASE HISTORY <span>10.01</span></div><h2>Case audit log</h2></div><FileClock size={18}/></div>
          {events.length ? <>
            <label className="module-search case-audit-search"><Search size={14}/><input value={auditQuery} onChange={(event)=>setAuditQuery(event.target.value)} placeholder="Search this case's activity" aria-label="Search case audit events"/></label>
            <div className="audit-browser-grid">
              <div className="audit-list">{visibleAuditEvents.map((event)=><button type="button" key={event.id} className={"audit-row audit-row-button "+(selectedAuditEvent?.id===event.id?"audit-row-selected":"")} aria-pressed={selectedAuditEvent?.id===event.id} onClick={()=>setSelectedAuditId(event.id)}><div className="audit-icon"><Clock3 size={16}/></div><div className="audit-main"><strong>{event.title}</strong><span>{event.id} · {event.source}</span></div><div className="audit-meta"><span>DEMO ACTOR</span><time>{event.date} · {event.time}</time></div></button>)}{!visibleAuditEvents.length&&<div className="module-empty">No case activity matches this search.</div>}</div>
              <aside className="audit-inspector" aria-live="polite">{selectedAuditEvent?<><span className="module-kicker">EVENT DETAIL / {selectedAuditEvent.id}</span><h3>{selectedAuditEvent.title}</h3><dl className="detail-grid-list"><div><dt>Displayed time</dt><dd>{selectedAuditEvent.date} · {selectedAuditEvent.time}</dd></div><div><dt>Source reference</dt><dd>{selectedAuditEvent.source}</dd></div><div><dt>Actor</dt><dd>Not established</dd></div><div><dt>Provenance</dt><dd>Synthetic case event</dd></div></dl></>:<div className="module-empty">Choose a case activity record to inspect.</div>}</aside>
            </div>
          </> : <EmptyCaseState title="No case activity recorded" detail="Authoritative audit records will be supplied by the backend. This panel does not create audit events."/>}
          <div className="module-callout"><LockKeyhole size={16}/><div><strong>This is not an authoritative audit log.</strong><span>Server-side actor identity, trusted timestamps, request context and append-only history are still required.</span></div></div>
        </section>}
{showEvidenceForm && <div className="module-modal-backdrop" onMouseDown={(event)=>{if(event.target===event.currentTarget)setShowEvidenceForm(false);}}><form className="module-modal evidence-draft-modal" role="dialog" aria-modal="true" aria-labelledby="evidence-draft-title" onSubmit={submitEvidenceDraft}>
        <div className="module-modal-head"><div><span className="module-kicker">EVIDENCE INTAKE / LOCAL PREVIEW</span><h2 id="evidence-draft-title">Register evidence metadata</h2></div><button type="button" className="icon-button" onClick={()=>setShowEvidenceForm(false)} aria-label="Close"><span aria-hidden="true">×</span></button></div>
        <div className="evidence-draft-warning"><ShieldCheck size={16}/><span><strong>Metadata-only draft.</strong> The selected file will not be uploaded, read, hashed or copied. Do not select real case evidence in this preview.</span></div>
        <label>Evidence name<input required maxLength={120} value={evidenceName} onChange={(event)=>setEvidenceName(event.target.value)} placeholder="e.g. workstation-memory-image"/></label>
        <label>Evidence type<select value={evidenceType} onChange={(event)=>setEvidenceType(event.target.value)}><option>Disk image</option><option>Memory image</option><option>Mobile extraction</option><option>Network capture</option><option>Log / structured data</option><option>Document / media</option><option>Other</option></select></label>
        <label>Source / acquisition location<input required maxLength={160} value={evidenceSource} onChange={(event)=>setEvidenceSource(event.target.value)} placeholder="e.g. Examiner-provided training sample"/></label>
        <div className="evidence-draft-fields"><label>Collected by<input required maxLength={80} value={collectedBy} onChange={(event)=>setCollectedBy(event.target.value)} placeholder="Investigator"/></label><label>Acquired at<input required type="datetime-local" value={acquiredAt} onChange={(event)=>setAcquiredAt(event.target.value)}/></label></div>
        <label>Optional training file reference<input type="file" onChange={(event)=>{const file=event.target.files?.[0];setSelectedFile(file?{name:file.name,size:(file.size/1024/1024).toFixed(2)+" MB"}:null);}}/><small className="evidence-file-note">{selectedFile ? selectedFile.name+" · "+selectedFile.size+" · name/size only" : "Optional. Only the file name and size will be recorded in this browser."}</small></label>
        <label>Notes<textarea rows={3} maxLength={500} value={evidenceNotes} onChange={(event)=>setEvidenceNotes(event.target.value)} placeholder="Training notes or acquisition context"/></label>
        <div className="module-modal-actions"><button type="button" className="secondary-button" onClick={()=>setShowEvidenceForm(false)}>Cancel</button><button type="submit" className="button-primary"><Upload size={14}/> Save local draft</button></div>
      </form></div>}
      </motion.div>
    </motion.div>
  );
}

function TagLabel({ children }: { children: ReactNode }) {
  return <span className="module-tag tag-amber">{children}</span>;
}
