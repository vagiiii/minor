import { useMemo } from "react";
import { motion } from "motion/react";
import {
  Activity, ArrowUpRight, BellRing, CheckCircle2, Clock3, FolderKanban,
  Plus, ShieldAlert, Sparkles, Workflow
} from "lucide-react";
import { useCaseRecords } from "./caseStore";
import { useEvidenceRecords } from "./evidenceStore";
import { useInvestigatorSession } from "./sessionStore";
import { ForensicTraceCanvas } from "./ForensicTraceCanvas";
import { InvestigationJourney } from "./InvestigationJourney";

const reveal = {
  hidden: { opacity: 0, y: 18, filter: "blur(7px)" },
  visible: { opacity: 1, y: 0, filter: "blur(0px)" },
};

export function InvestigatorDashboard({ onNavigate, reducedMotion, investigatorName }: {
  onNavigate: (path: string) => void;
  reducedMotion: boolean;
  investigatorName: string;
}) {
  const cases = useCaseRecords();
  const evidenceRecords = useEvidenceRecords();
  const session = useInvestigatorSession();
  const active = useMemo(() => cases.filter((item) => item.status === "Active" || item.status === "Processing"), [cases]);
  const review = cases.filter((item) => item.status === "Review").length;
  const assigned = cases.filter((item) => item.owner === investigatorName && item.status !== "Closed");
  const evidenceTotal = evidenceRecords.length;
  const variants = reducedMotion ? undefined : {
    hidden: {},
    visible: { transition: { staggerChildren: 0.075, delayChildren: 0.04 } },
  };

  return (
    <motion.div className="investigator-dashboard" initial={reducedMotion ? false : "hidden"} animate="visible" variants={variants}>
      <motion.section className="dashboard-hero" variants={reducedMotion ? undefined : reveal} aria-labelledby="dashboard-title">
        <div className="dashboard-hero-copy">
          <div className="eyebrow"><span className="eyebrow-line" /> INVESTIGATOR CONSOLE <span className="eyebrow-index">/ 001</span></div>
          <div className="dashboard-hero-overline">EVIDENCE / CONTEXT / INTELLIGENCE</div>
          <h1 id="dashboard-title">Find the signal.<br/><em>Preserve the truth.</em></h1>
          <p className="page-subtitle">A case-centred workspace for collecting, examining and connecting digital evidence—with the investigator in control.</p>
          <div className="dashboard-hero-actions">
            <button className="button-primary" onClick={() => onNavigate("/cases?create=1")}><Plus size={16}/> Start an investigation <span className="button-shortcut">↗</span></button>
            <button className="dashboard-text-action" onClick={() => onNavigate("/cases")}>Explore case register <ArrowUpRight size={15}/></button>
          </div>
          <div className="dashboard-hero-foot"><span><i/> {session?.mode === "api" ? "CONNECTED API WORKSPACE" : "LOCAL DEMONSTRATION ENVIRONMENT"}</span><span>TRACE-DF / FIELD CONSOLE 01</span></div>
        </div>
        <div className="dashboard-hero-visual" aria-label="Decorative cursor-reactive forensic trace visual">
          <ForensicTraceCanvas reducedMotion={reducedMotion}/>
          <div className="dashboard-hero-visual-caption"><span>RELATIONSHIP FIELD</span><strong>01—05 / SIGNAL MAP</strong></div>
        </div>
        <div className="dashboard-hero-index" aria-hidden="true">T—DF</div>
      </motion.section>

      <motion.div className="investigator-banner" variants={reducedMotion ? undefined : reveal}>
        <div className="investigator-banner-mark"><Sparkles size={18} /></div>
        <div><strong>Investigator workspace</strong><span>Start from your assigned cases, review queue or the complete cases register. {session?.mode === "api" ? "Case and evidence records are loaded from the authenticated Flask API where supported." : "All displayed records are synthetic demo data."}</span></div>
        <span className="investigator-banner-code">TRACE-DF / 0.2</span>
      </motion.div>

      <motion.section className="investigator-metrics" aria-label="Investigator metrics" variants={reducedMotion ? undefined : reveal}>
        <article className="investigator-metric metric-cyan"><div><span>MY OPEN CASES</span><FolderKanban size={16} /></div><strong>{String(assigned.length).padStart(2, "0")}</strong><small>Assigned to {investigatorName}</small></article>
        <article className="investigator-metric"><div><span>ACTIVE / PROCESSING</span><Activity size={16} /></div><strong>{String(active.length).padStart(2, "0")}</strong><small>Across the current workspace</small></article>
        <article className="investigator-metric metric-amber"><div><span>AWAITING REVIEW</span><ShieldAlert size={16} /></div><strong>{String(review).padStart(2, "0")}</strong><small>Cases marked for review</small></article>
        <article className="investigator-metric"><div><span>REGISTERED EVIDENCE</span><CheckCircle2 size={16} /></div><strong>{String(evidenceTotal).padStart(2, "0")}</strong><small>Server records or synthetic fixtures</small></article>
      </motion.section>

      <section className="investigator-dashboard-grid">
        <motion.article className="panel investigator-cases-panel" variants={reducedMotion ? undefined : reveal}>
          <div className="panel-header">
            <div><div className="panel-kicker">ASSIGNED WORK <span>01.01</span></div><h2>My investigations</h2></div>
            <button className="panel-action" onClick={() => onNavigate("/cases")}>Open cases log <ArrowUpRight size={14} /></button>
          </div>
          <div className="investigator-case-list">
            {assigned.length ? assigned.map((item, index) => (
              <motion.button key={item.id} className="investigator-case-row" onClick={() => onNavigate("/cases/" + encodeURIComponent(item.id) + "/overview")} initial={reducedMotion ? false : { opacity: 0, x: 14 }} animate={{ opacity: 1, x: 0 }} transition={{ delay: reducedMotion ? 0 : index * 0.07 }}>
                <span className="investigator-case-index">0{index + 1}</span>
                <span className="investigator-case-main"><strong>{item.name}</strong><small>{item.id} · {item.category}</small></span>
                <span className={"case-status-chip case-status-" + item.status.toLowerCase()}>{item.status}</span>
                <ArrowUpRight size={15} />
              </motion.button>
            )) : <div className="investigator-empty">No cases are assigned to this investigator yet.</div>}
          </div>
          <button className="investigator-panel-footer" onClick={() => onNavigate("/cases")}>View all {cases.length} cases <ArrowUpRight size={14} /></button>
        </motion.article>

        <motion.article className="panel investigator-queue-panel" variants={reducedMotion ? undefined : reveal}>
          <div className="panel-header"><div><div className="panel-kicker">REVIEW QUEUE <span>01.02</span></div><h2>Needs attention</h2></div><BellRing size={17} className="dashboard-muted-icon" /></div>
          {cases.filter((item) => item.status === "Review" || item.status === "Processing").map((item) => (
            <button className="review-queue-row" key={item.id} onClick={() => onNavigate("/cases/" + encodeURIComponent(item.id) + "/overview")}>
              <span className="review-queue-icon"><Clock3 size={15} /></span><span><strong>{item.name}</strong><small>{item.id} · {item.status === "Review" ? "Investigator review" : "Processing status"}</small></span><ArrowUpRight size={14} />
            </button>
          ))}
          <div className="queue-note">No live alerts are connected. Queue items are derived from sample case statuses.</div>
        </motion.article>

        <motion.article className="panel investigator-shortcuts-panel" variants={reducedMotion ? undefined : reveal}>
          <div className="panel-header"><div><div className="panel-kicker">WORKSPACE ACCESS <span>01.03</span></div><h2>Jump back into work</h2></div><Workflow size={17} className="dashboard-muted-icon" /></div>
          <div className="investigator-shortcuts">
            <button onClick={() => onNavigate("/cases")}><FolderKanban size={17} /><span><strong>Cases log</strong><small>Browse and open investigations</small></span><ArrowUpRight size={14} /></button>
            <button onClick={() => onNavigate("/evidence")}><CheckCircle2 size={17} /><span><strong>Evidence register</strong><small>Cross-case evidence inventory</small></span><ArrowUpRight size={14} /></button>
            <button onClick={() => onNavigate("/audit")}><Clock3 size={17} /><span><strong>Activity & audit</strong><small>Review demo activity records</small></span><ArrowUpRight size={14} /></button>
          </div>
        </motion.article>
      </section>
      <InvestigationJourney reducedMotion={reducedMotion}/>
      <motion.footer className="page-footer" variants={reducedMotion ? undefined : reveal}>
        <div><span className="footer-mark">T</span><span>TRACE-DF <small>INVESTIGATION INTELLIGENCE</small></span></div>
        <span>INVESTIGATOR CONSOLE <b>0.2.0</b></span><span>ALL VALUES ARE ILLUSTRATIVE</span>
      </motion.footer>
    </motion.div>
  );
}
