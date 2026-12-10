import { useMemo, useState } from "react";
import {
  Activity,
  ArrowDownRight,
  ArrowUpRight,
  Bell,
  ChevronDown,
  ChevronRight,
  CircleHelp,
  Clock3,
  Command,
  FileChartColumn,
  FileCheck2,
  FileClock,
  FolderSearch,
  Grid2X2,
  Hexagon,
  Layers3,
  Menu,
  Network,
  Plus,
  ScanSearch,
  Search,
  Settings2,
  ShieldCheck,
  Sparkles,
  Workflow,
  X,
  Zap,
} from "lucide-react";
import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import { activity, graphEdges, graphNodes, navigation } from "./data";
import { WorkspacePage, type WorkspacePageName } from "./WorkspacePages";

const iconMap = {
  grid: Grid2X2,
  "folder-search": FolderSearch,
  "scan-search": ScanSearch,
  network: Network,
  "clock-3": Clock3,
  workflow: Workflow,
  "file-chart-column": FileChartColumn,
  "file-check": FileCheck2,
  "file-clock": FileClock,
} as const;

type Status = "verified" | "processing" | "review";

const statusLabels: Record<Status, string> = {
  verified: "Verified",
  processing: "Processing",
  review: "Review required",
};

function StatusPill({ status }: { status: Status }) {
  return (
    <span className={`status-pill status-${status}`}>
      <span className="status-dot" />
      {statusLabels[status]}
    </span>
  );
}

function NetworkPreview({ reducedMotion }: { reducedMotion: boolean }) {
  const nodeById = useMemo(
    () => Object.fromEntries(graphNodes.map((node) => [node.id, node])),
    [],
  );

  return (
    <div className="network-preview" aria-label="Illustrative sample evidence relationship graph">
      <div className="network-grid" />
      <svg className="network-lines" viewBox="0 0 100 100" role="img" aria-label="Sample graph connections">
        <defs>
          <linearGradient id="edge-gradient" x1="0%" y1="0%" x2="100%" y2="100%">
            <stop offset="0%" stopColor="#39d8f2" stopOpacity=".82" />
            <stop offset="100%" stopColor="#8978ff" stopOpacity=".18" />
          </linearGradient>
        </defs>
        {graphEdges.map(([from, to]) => {
          const a = nodeById[from];
          const b = nodeById[to];
          return (
            <motion.line
              key={`${from}-${to}`}
              x1={a.x}
              y1={a.y}
              x2={b.x}
              y2={b.y}
              stroke="url(#edge-gradient)"
              strokeWidth=".34"
              strokeDasharray="1.5 1.2"
              initial={reducedMotion ? false : { pathLength: 0, opacity: 0 }}
              animate={{ pathLength: 1, opacity: 1 }}
              transition={{ duration: 1.1, delay: reducedMotion ? 0 : 0.2 }}
            />
          );
        })}
      </svg>
      {graphNodes.map((node, index) => (
        <motion.div
          key={node.id}
          className={`graph-node graph-node-${node.kind}`}
          style={{ left: `${node.x}%`, top: `${node.y}%` }}
          initial={reducedMotion ? false : { opacity: 0, scale: 0.55 }}
          animate={{ opacity: 1, scale: 1 }}
          transition={{ duration: 0.55, delay: reducedMotion ? 0 : index * 0.08, type: "spring", stiffness: 160 }}
        >
          <span className="node-orbit" />
          <span className="node-core" />
          <span className="node-label">{node.label}</span>
        </motion.div>
      ))}
      <div className="graph-caption"><span className="live-indicator" /> SAMPLE RELATIONSHIP MODEL</div>
      <span className="graph-coordinates">X 042.18 / Y 018.62</span>
    </div>
  );
}

function App() {
  const [activePage, setActivePage] = useState("Overview");
  const [search, setSearch] = useState("");
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const [showAllActivity, setShowAllActivity] = useState(false);
  const [motionEnabled, setMotionEnabled] = useState(true);
  const [density, setDensity] = useState<"Comfortable" | "Compact">("Comfortable");
  const systemPrefersReducedMotion = useReducedMotion();
  const reducedMotion = Boolean(systemPrefersReducedMotion) || !motionEnabled;

  const filteredActivity = activity.filter((item) =>
    `${item.title} ${item.detail}`.toLowerCase().includes(search.toLowerCase()),
  );
  const displayedActivity = showAllActivity ? filteredActivity : filteredActivity.slice(0, 3);

  const transition = reducedMotion
    ? { duration: 0 }
    : { duration: 0.28, ease: [0.22, 1, 0.36, 1] as const };

  return (
    <div className={`app-shell ${density === "Compact" ? "density-compact" : ""} ${!motionEnabled ? "motion-disabled" : ""}`}>
      <div className="ambient ambient-one" />
      <div className="ambient ambient-two" />
      <aside className={`sidebar ${mobileNavOpen ? "sidebar-open" : ""}`}>
        <div className="brand-row">
          <div className="brand-mark"><Hexagon size={22} strokeWidth={1.7} /><span /></div>
          <div>
            <div className="brand-name">TRACE<span>-DF</span></div>
            <div className="brand-caption">FORENSIC INTELLIGENCE</div>
          </div>
          <button className="icon-button mobile-close" aria-label="Close navigation" onClick={() => setMobileNavOpen(false)}><X size={18} /></button>
        </div>

        <div className="workspace-switcher">
          <div className="workspace-avatar">TF</div>
          <div className="workspace-copy"><strong>Investigation unit</strong><span>Academic workspace</span></div>
          <ChevronDown size={15} />
        </div>

        <div className="nav-heading">WORKSPACE <span>⌘ 1</span></div>
        <nav className="main-nav" aria-label="Main navigation">
          {navigation.map((item) => {
            const Icon = iconMap[item.icon as keyof typeof iconMap];
            const selected = activePage === item.label;
            return (
              <button
                className={`nav-item ${selected ? "nav-item-active" : ""}`}
                key={item.label}
                onClick={() => { setActivePage(item.label); setMobileNavOpen(false); }}
                aria-current={selected ? "page" : undefined}
              >
                <Icon size={17} strokeWidth={1.8} />
                <span>{item.label}</span>
                {item.label === "AI agents" && <span className="nav-count">04</span>}
                {selected && <motion.span className="nav-active-rail" layoutId="nav-rail" transition={transition} />}
              </button>
            );
          })}
        </nav>

        <div className="sidebar-spacer" />
        <div className="storage-card">
          <div className="storage-top"><Layers3 size={15} /><span>WORKSPACE CAPACITY</span></div>
          <div className="storage-value">02.4 <small>GB / 10 GB</small></div>
          <div className="storage-track"><span /></div>
          <div className="storage-note">Demo workspace · no evidence stored</div>
        </div>
        <button className={`nav-item bottom-nav ${activePage === "Settings" ? "nav-item-active" : ""}`} aria-current={activePage === "Settings" ? "page" : undefined} onClick={() => setActivePage("Settings")}><Settings2 size={17} /><span>Settings</span></button>
        <button className={`nav-item bottom-nav ${activePage === "Help" ? "nav-item-active" : ""}`} aria-current={activePage === "Help" ? "page" : undefined} onClick={() => setActivePage("Help")}><CircleHelp size={17} /><span>Help & documentation</span></button>
        <div className="profile-row">
          <div className="profile-avatar">VG</div>
          <div className="profile-copy"><strong>Investigator</strong><span>Demo session</span></div>
          <button className="icon-button" aria-label="Profile options unavailable in preview" title="Profile settings are not connected" disabled><ChevronDown size={16} /></button>
        </div>
      </aside>

      {mobileNavOpen && <button className="mobile-backdrop" aria-label="Close navigation" onClick={() => setMobileNavOpen(false)} />}

      <main className="main-area">
        <header className="topbar">
          <div className="breadcrumbs">
            <button className="mobile-menu icon-button" aria-label="Open navigation" onClick={() => setMobileNavOpen(true)}><Menu size={19} /></button>
            <span>Workspace</span><ChevronRight size={14} /><strong>{activePage}</strong>
            <span className="topbar-separator">/</span><span className="environment-label">PREVIEW</span>
          </div>
          <div className="topbar-actions">
            {activePage === "Overview" && (
              <label className="search-box">
                <Search size={15} />
                <input value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Search activity..." aria-label="Search activity" />
                <kbd><Command size={10} /> K</kbd>
              </label>
            )}
            <button className="icon-button notification-button" aria-label="Notifications unavailable in preview" title="Notifications will be available after backend integration" disabled><Bell size={17} /></button>
            <div className="topbar-avatar" aria-label="Demo user avatar">VG</div>
          </div>
        </header>

        <div className="page-content">
          <AnimatePresence mode="wait">
            {activePage === "Overview" ? (
            <motion.div
              key={activePage}
              initial={reducedMotion ? false : { opacity: 0, y: 10, filter: "blur(5px)" }}
              animate={{ opacity: 1, y: 0, filter: "blur(0px)" }}
              exit={reducedMotion ? undefined : { opacity: 0, y: -6, filter: "blur(3px)" }}
              transition={transition}
            >
              <div className="page-heading">
                <div>
                  <div className="eyebrow"><span className="eyebrow-line" /> INVESTIGATION OPERATIONS <span className="eyebrow-index">/ 001</span></div>
                  <h1>{activePage === "Overview" ? <>Command <span>centre.</span></> : <>{activePage}<span>.</span></>}</h1>
                  <p className="page-subtitle">
                    {activePage === "Overview"
                      ? "A live view of your investigative workspace."
                      : "This section is a visual prototype. Backend workflows are not connected yet."}
                  </p>
                </div>
                <div className="heading-actions">
                  <span className="sync-label"><span className="sync-dot" /> DEMO ENVIRONMENT</span>
                  <button className="button-primary" onClick={() => setActivePage("Investigations")}><Plus size={16} /> New investigation <span className="button-shortcut">↗</span></button>
                </div>
              </div>

              <div className="demo-banner"><Sparkles size={14} /><span><strong>Prototype mode</strong> — all activity, metrics and graph nodes below are illustrative sample data, not live forensic results.</span><span className="demo-banner-code">TD / LAB-00</span></div>

              <section className="metrics-grid" aria-label="Sample workspace metrics">
                <article className="metric-card metric-card-featured">
                  <div className="metric-card-top"><span>ACTIVE CASES</span><span className="metric-icon"><FolderSearch size={16} /></span></div>
                  <div className="metric-value">08 <span className="metric-change positive"><ArrowUpRight size={13} /> +02</span></div>
                  <div className="metric-foot"><span className="metric-bar"><i style={{ width: "68%" }} /></span><span>Illustrative count</span></div>
                  <div className="metric-index">01</div>
                </article>
                <article className="metric-card">
                  <div className="metric-card-top"><span>REGISTERED EVIDENCE</span><span className="metric-icon"><Layers3 size={16} /></span></div>
                  <div className="metric-value">124 <span className="metric-change positive"><ArrowUpRight size={13} /> +18</span></div>
                  <div className="metric-foot"><span>Across sample cases</span><span className="metric-mini-spark"><i /><i /><i /><i /><i /><i /><i /></span></div>
                  <div className="metric-index">02</div>
                </article>
                <article className="metric-card">
                  <div className="metric-card-top"><span>INTEGRITY VERIFIED</span><span className="metric-icon"><ShieldCheck size={16} /></span></div>
                  <div className="metric-value">96.8<span className="metric-unit">%</span> <span className="metric-change positive"><ArrowUpRight size={13} /> 2.4</span></div>
                  <div className="metric-foot"><span>Sample verification ratio</span><span className="metric-ring"><i /></span></div>
                  <div className="metric-index">03</div>
                </article>
                <article className="metric-card">
                  <div className="metric-card-top"><span>AGENT TASKS</span><span className="metric-icon"><Workflow size={16} /></span></div>
                  <div className="metric-value">04 <span className="metric-change neutral"><Activity size={13} /> DEMO</span></div>
                  <div className="metric-foot"><span>Illustrative agent states</span><span className="agent-mini"><i /><i /><i /><i /></span></div>
                  <div className="metric-index">04</div>
                </article>
              </section>

              <section className="content-grid">
                <article className="panel graph-panel">
                  <div className="panel-header">
                    <div><div className="panel-kicker">RELATIONSHIP INTELLIGENCE <span>02.01</span></div><h2>Evidence network</h2></div>
                    <button className="panel-action" onClick={() => setActivePage("Intelligence graph")}>Explore graph <ArrowUpRight size={14} /></button>
                  </div>
                  <NetworkPreview reducedMotion={reducedMotion} />
                  <div className="graph-legend">
                    <span><i className="legend-core" /> Case</span><span><i className="legend-entity" /> Entity</span><span><i className="legend-evidence" /> Evidence</span><span><i className="legend-event" /> Event</span>
                    <span className="graph-legend-note">ILLUSTRATIVE MODEL</span>
                  </div>
                </article>

                <article className="panel activity-panel">
                  <div className="panel-header">
                    <div><div className="panel-kicker">SYSTEM TRACE <span>02.02</span></div><h2>Recent activity</h2></div>
                    <button className="icon-button panel-more" aria-label="Show all activity" onClick={() => setShowAllActivity((value) => !value)}><ArrowDownRight size={17} /></button>
                  </div>
                  <div className="activity-list">
                    {displayedActivity.length > 0 ? displayedActivity.map((item, index) => (
                      <motion.div className="activity-item" key={item.id} initial={reducedMotion ? false : { opacity: 0, x: 12 }} animate={{ opacity: 1, x: 0 }} transition={reducedMotion ? { duration: 0 } : { delay: index * 0.07 }}>
                        <div className={`activity-icon activity-icon-${item.status}`}>{item.status === "verified" ? <ShieldCheck size={16} /> : item.status === "processing" ? <Activity size={16} /> : <Clock3 size={16} />}</div>
                        <div className="activity-copy"><strong>{item.title}</strong><span>{item.detail}</span><StatusPill status={item.status} /></div>
                        <time>{item.time}</time>
                      </motion.div>
                    )) : <div className="empty-state">No sample activity matches “{search}”.</div>}
                  </div>
                  <button className="activity-footer" onClick={() => setShowAllActivity((value) => !value)}>{showAllActivity ? "Show less" : "View activity log"} <ChevronRight size={14} /></button>
                </article>
              </section>

              <section className="bottom-grid">
                <article className="panel pipeline-panel">
                  <div className="panel-header">
                    <div><div className="panel-kicker">INVESTIGATION LIFECYCLE <span>03.01</span></div><h2>Processing pipeline</h2></div>
                    <span className="pipeline-label"><span className="sync-dot" /> DEMO FLOW</span>
                  </div>
                  <div className="pipeline">
                    {[
                      ["01", "Acquire", "Source registration"],
                      ["02", "Verify", "Integrity checks"],
                      ["03", "Extract", "Metadata & artifacts"],
                      ["04", "Correlate", "Entity relationships"],
                      ["05", "Review", "Investigator decision"],
                    ].map(([number, title, description], index) => (
                      <div className={`pipeline-step ${index < 2 ? "pipeline-step-done" : index === 2 ? "pipeline-step-current" : ""}`} key={number}>
                        <div className="pipeline-node">{index < 2 ? <ShieldCheck size={14} /> : number}</div>
                        <div className="pipeline-copy"><strong>{title}</strong><span>{description}</span></div>
                        {index < 4 && <div className="pipeline-connector"><i /></div>}
                      </div>
                    ))}
                  </div>
                  <div className="pipeline-note"><Zap size={13} /> Sample lifecycle only — execution will be driven by verified backend job states.</div>
                </article>
                <article className="panel integrity-panel">
                  <div className="panel-header">
                    <div><div className="panel-kicker">TRUST & PROVENANCE <span>03.02</span></div><h2>Integrity overview</h2></div>
                    <ShieldCheck className="integrity-shield" size={19} />
                  </div>
                  <div className="integrity-score"><span>96.8</span><small>%</small><div className="integrity-score-label">SAMPLE VERIFICATION RATE</div></div>
                  <div className="integrity-progress"><span /></div>
                  <div className="integrity-stats"><div><span className="integrity-stat-dot verified" /><strong>120</strong><small>Verified</small></div><div><span className="integrity-stat-dot pending" /><strong>03</strong><small>Pending</small></div><div><span className="integrity-stat-dot flagged" /><strong>01</strong><small>Review</small></div></div>
                  <div className="integrity-foot">Illustrative values · No real evidence processed</div>
                </article>
              </section>

              <footer className="page-footer">
                <div><span className="footer-mark">T</span><span>TRACE-DF <small>INVESTIGATION INTELLIGENCE</small></span></div>
                <span>PROTOTYPE BUILD <b>0.1.0</b></span>
                <span>DESIGNED FOR INVESTIGATOR OVERSIGHT</span>
              </footer>
            </motion.div>
            ) : (
              <WorkspacePage
                page={activePage as WorkspacePageName}
                reducedMotion={reducedMotion}
                motionEnabled={motionEnabled}
                onMotionEnabledChange={setMotionEnabled}
                density={density}
                onDensityChange={setDensity}
              />
            )}
          </AnimatePresence>
        </div>
      </main>
    </div>
  );
}

export default App;
