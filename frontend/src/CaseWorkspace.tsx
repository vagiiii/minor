import { useEffect, useMemo, useRef, useState, type FormEvent, type ReactNode } from "react";
import { motion } from "motion/react";
import {
  Activity, ArrowLeft, ArrowUpRight, Bot, CalendarClock, Minus, Pencil, Plus, RotateCcw, Search,
  AlertTriangle, CheckCircle2, ChevronRight, Clock3, FileClock, FileText, Fingerprint,
  GitBranch, Layers3, LockKeyhole, Network, ScanSearch,
  ShieldCheck, Sparkles, Upload, Workflow
} from "lucide-react";
import { useCaseRecords } from "./caseStore";
import { useEvidenceRecords, nextEvidenceDraftId, saveCaseEvidenceDraft, type LocalEvidenceDraft } from "./evidenceStore";
import { useInvestigatorSession, refreshSessionData } from "./sessionStore";
import { useInvestigationActivity } from "./activityStore";
import { graphEdges, graphNodes } from "./data";
import type { ApiArtifactDto, ApiProcessingRunDto } from "./apiClient";

type EvidenceListItem = import("./models").EvidenceRecord & { isDraft: boolean };

export type CaseSection = "overview" | "evidence" | "analysis" | "graph" | "timeline" | "agents" | "findings" | "reports" | "custody" | "audit" | "historical" | "stories";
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
  { id: "historical", label: "Historical cases", icon: Network },
  { id: "stories", label: "Case Stories", icon: FileText },
];

const agentRoles = [
  ["AGT-01", "Artifact Parser", "Metadata and artifact extraction"],
  ["AGT-02", "Correlation Engine", "Entity and relationship discovery"],
  ["AGT-03", "Timeline Analyst", "Event reconstruction"],
  ["AGT-04", "Investigation Assistant", "Evidence-linked research support"],
];

function CaseNotice({ children = "Case-scoped records use the active session. Demo records are fictional; connected data is supplied by the Flask API." }: { children?: ReactNode }) {
  return <div className="module-notice"><Sparkles size={14} /><span><strong>DEMO / CASE WORKSPACE</strong> {children}</span></div>;
}
function EmptyCaseState({ title, detail }: { title: string; detail: string }) {
  return <div className="case-empty-state"><div><Layers3 size={21} /></div><strong>{title}</strong><span>{detail}</span></div>;
}
function CaseStat({ label, value, note, icon: Icon }: { label: string; value: string; note: string; icon: typeof Activity }) {
  return <article className="investigator-metric"><div><span>{label}</span><Icon size={16} /></div><strong>{value}</strong><small>{note}</small></article>;
}

function formatFileSize(size: number): string {
  if (size < 1024) return size + " B";
  if (size < 1024 * 1024) return (size / 1024).toFixed(1) + " KB";
  if (size < 1024 * 1024 * 1024) return (size / (1024 * 1024)).toFixed(1) + " MB";
  return (size / (1024 * 1024 * 1024)).toFixed(2) + " GB";
}

export function CaseWorkspace({ caseId, section, onNavigate, reducedMotion }: {
  caseId: string; section: CaseSection; onNavigate: (path: string) => void; reducedMotion: boolean;
}) {
  const cases = useCaseRecords();
  const item = cases.find((record) => record.id === caseId);
  const session = useInvestigatorSession();
  const evidenceRecords = useEvidenceRecords(caseId);
  const [query, setQuery] = useState("");
  const [graphQuery, setGraphQuery] = useState("");
  const [graphFilter, setGraphFilter] = useState("All");
  const [graphZoom, setGraphZoom] = useState(1);
  const [apiGraph, setApiGraph] = useState<{nodes:Array<{id:string;type:string;label:string;indicator_type?:string}>;edges:Array<{source:string;target:string;relation:string;run_id?:string;count?:number}>}|null>(null);
  const [graphLoading, setGraphLoading] = useState(false);
  const [graphError, setGraphError] = useState("");
  const [apiTimelineEvents, setApiTimelineEvents] = useState<Array<{id:string;timestamp:string;description:string;evidence_ref:string;source_file:string;line_no:number|null;run_id:string;evidence_sha256:string;assumptions:Record<string,unknown>;format:string|null}>>([]);
  const [apiTimelineLoading, setApiTimelineLoading] = useState(false);
  const [apiTimelineError, setApiTimelineError] = useState("");
  const [timelinePage, setTimelinePage] = useState(1);
  const [timelinePages, setTimelinePages] = useState(0);
  const [timelineTotal, setTimelineTotal] = useState(0);
  const [timelineAnalysis, setTimelineAnalysis] = useState<Record<string, unknown> | null>(null);
  const [timelineAnalysisLoading, setTimelineAnalysisLoading] = useState(false);
  const [timelineAnalysisError, setTimelineAnalysisError] = useState("");
  const [correlationFindings, setCorrelationFindings] = useState<Array<Record<string, unknown>>>([]);
  const [correlationLoading, setCorrelationLoading] = useState(false);
  const [correlationError, setCorrelationError] = useState("");
  const [selectedNodeId, setSelectedNodeId] = useState<string>(graphNodes[0].id);
  const [showEvidenceForm, setShowEvidenceForm] = useState(false);
  const evidenceDialogRef = useRef<HTMLFormElement>(null);
  const evidenceTriggerRef = useRef<HTMLButtonElement>(null);
  const hadEvidenceDialogOpen = useRef(false);
  const [evidenceName, setEvidenceName] = useState("");
  const [evidenceType, setEvidenceType] = useState("Disk image");
  const [evidenceSource, setEvidenceSource] = useState("");
  const [collectedBy, setCollectedBy] = useState(item?.owner ?? session?.profile.displayName ?? "");
  const [acquiredAt, setAcquiredAt] = useState("");
  const [evidenceNotes, setEvidenceNotes] = useState("");
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [uploadBusy, setUploadBusy] = useState(false);
  const [uploadError, setUploadError] = useState("");
  const [uploadNotice, setUploadNotice] = useState("");
  const [verificationResults, setVerificationResults] = useState<Record<string, {status:string;match:boolean|null;checkedAt:string}>>({});
  const [verifyingId, setVerifyingId] = useState<string | null>(null);
  const [comparisonResults, setComparisonResults] = useState<Record<string, {status:"MATCH"|"MISMATCH";checkedAt:string;algorithms:string[]}>>({});
  const [comparisonBusyId, setComparisonBusyId] = useState<string | null>(null);
  const [withdrawingEvidenceId, setWithdrawingEvidenceId] = useState<string | null>(null);
  const [timelineQuery, setTimelineQuery] = useState("");
  const [timelineFilter, setTimelineFilter] = useState("All");
  const [selectedTimelineId, setSelectedTimelineId] = useState<string | null>(null);
  const [agentObjective, setAgentObjective] = useState("Review this case's training context and identify questions the investigator should verify.");
  const [agentPreviewReady, setAgentPreviewReady] = useState(false);
  const [agentId, setAgentId] = useState<"evidence_inventory"|"artifact_review"|"timeline_review"|"correlation_review"|"historical_review">("evidence_inventory");
  const [agentTasks, setAgentTasks] = useState<Array<Record<string, unknown>>>([]);
  const [agentLoading, setAgentLoading] = useState(false);
  const [agentBusy, setAgentBusy] = useState(false);
  const [agentError, setAgentError] = useState("");
  const [agentNotice, setAgentNotice] = useState("");
  const [llmBusy, setLlmBusy] = useState(false);
  const [llmError, setLlmError] = useState("");
  const [llmNotice, setLlmNotice] = useState("");
  const [storyBusy, setStoryBusy] = useState(false);
  const [storyError, setStoryError] = useState("");
  const [storyResult, setStoryResult] = useState<Awaited<ReturnType<NonNullable<NonNullable<typeof session>["api"]>["createCaseStory"]>> | null>(null);
  const [storyPlaying, setStoryPlaying] = useState(false);
  const [storyAudioBusy, setStoryAudioBusy] = useState(false);
  const [storyChapterIndex, setStoryChapterIndex] = useState(0);
  const [storyHistoricalIds, setStoryHistoricalIds] = useState<number[]>([]);
  const [historicalQuery, setHistoricalQuery] = useState("");
  const [historicalLoading, setHistoricalLoading] = useState(false);
  const [historicalError, setHistoricalError] = useState("");
  const [historicalItems, setHistoricalItems] = useState<Array<Record<string, unknown>>>([]);
  const [selectedHistoricalId, setSelectedHistoricalId] = useState<number | null>(null);
  const [selectedHistoricalProfile, setSelectedHistoricalProfile] = useState<Record<string, unknown> | null>(null);
  const [historicalRationale, setHistoricalRationale] = useState("");
  const [historicalLinkBusy, setHistoricalLinkBusy] = useState(false);
  const [historicalNotice, setHistoricalNotice] = useState("");
  const [semanticQuestion, setSemanticQuestion] = useState("");
  const [semanticPrivacyConsent, setSemanticPrivacyConsent] = useState(false);
  const [semanticBusy, setSemanticBusy] = useState(false);
  const [semanticError, setSemanticError] = useState("");
  const [semanticResult, setSemanticResult] = useState<Record<string, unknown> | null>(null);
  const [reportSections, setReportSections] = useState<string[]>(["Case scope", "Evidence register", "Analysis and timeline", "Investigator-reviewed findings"]);
  const [reportNote, setReportNote] = useState("");
  const [reportPreviewReady, setReportPreviewReady] = useState(false);
  const [serverReports, setServerReports] = useState<Array<{report_id:string;title:string;version:number;created_at:string}>>([]);
  const [reportTitle, setReportTitle] = useState(item?.name ? item.name + " — investigation report" : "Investigation report");
  const [reportBusy, setReportBusy] = useState(false);
  const [reportError, setReportError] = useState("");
  const [reportNotice, setReportNotice] = useState("");
  const [findingPage, setFindingPage] = useState(1);
  const [findingPages, setFindingPages] = useState(1);
  const [findingTotal, setFindingTotal] = useState(0);
  const [reportPage, setReportPage] = useState(1);
  const [reportPages, setReportPages] = useState(1);
  const [reportTotal, setReportTotal] = useState(0);
  const [findingRecords, setFindingRecords] = useState<Array<{finding_id:string;title:string;statement:string;status:string;confidence:string;sources:Array<{evidence_id:string;rationale:string;artifact_id?:number}>}>>([]);
  const [findingTitle, setFindingTitle] = useState("");
  const [editingFindingId, setEditingFindingId] = useState<string | null>(null);
  const [findingStatement, setFindingStatement] = useState("");
  const [findingConfidence, setFindingConfidence] = useState<"low"|"moderate"|"high"|"undetermined">("undetermined");
  const [findingSourceId, setFindingSourceId] = useState("");
  const [findingSourceArtifactId, setFindingSourceArtifactId] = useState<number | undefined>(undefined);
  const [findingRationale, setFindingRationale] = useState("");
  const [findingLimitations, setFindingLimitations] = useState("Requires independent investigator review against the original source.");
  const [findingBusy, setFindingBusy] = useState(false);
  const [findingError, setFindingError] = useState("");
  const [findingNotice, setFindingNotice] = useState("");
  const [reviewerDecisionNote, setReviewerDecisionNote] = useState("");
  const [auditQuery, setAuditQuery] = useState("");
  const [selectedAuditId, setSelectedAuditId] = useState<string | null>(null);
  const [custodyEvents, setCustodyEvents] = useState<Array<Record<string, unknown>>>([]);
  const [custodyLoading, setCustodyLoading] = useState(false);
  const [custodyError, setCustodyError] = useState("");
  const [custodyVerification, setCustodyVerification] = useState<{valid:boolean;events_checked:number;first_invalid_event_id:number|null}|null>(null);
  const [custodyVerificationLoading, setCustodyVerificationLoading] = useState(false);
  const [custodyVerificationError, setCustodyVerificationError] = useState("");
  const [closureAcknowledged, setClosureAcknowledged] = useState(false);
  const [closureBusy, setClosureBusy] = useState(false);
  const [closureError, setClosureError] = useState("");
  const [closureNotice, setClosureNotice] = useState("");
  const [eventsRevision, setEventsRevision] = useState(0);
  const { events } = useInvestigationActivity(caseId, eventsRevision);
  const [processingProfile, setProcessingProfile] = useState<"identify" | "indicators" | "full">("full");
  const [processingEvidenceId, setProcessingEvidenceId] = useState("");
  const [processingRuns, setProcessingRuns] = useState<ApiProcessingRunDto[]>([]);
  const [selectedProcessingRunId, setSelectedProcessingRunId] = useState("");
  const [processingArtifacts, setProcessingArtifacts] = useState<ApiArtifactDto[]>([]);
  const [processingLoading, setProcessingLoading] = useState(false);
  const [artifactsLoading, setArtifactsLoading] = useState(false);
  const [processingBusy, setProcessingBusy] = useState(false);
  const [processingError, setProcessingError] = useState("");
  const [processingNotice, setProcessingNotice] = useState("");
  const [autoProcessingJobId, setAutoProcessingJobId] = useState("");
  const apiEvidenceRecords = useMemo(
    () => evidenceRecords.filter((record) => record.origin === "api"),
    [evidenceRecords],
  );
  const apiEvidenceKey = apiEvidenceRecords.map((record) => record.id).join("|");

  useEffect(() => {
    if (!showEvidenceForm) {
      if (hadEvidenceDialogOpen.current) evidenceTriggerRef.current?.focus();
      hadEvidenceDialogOpen.current = false;
      return;
    }

    hadEvidenceDialogOpen.current = true;
    const dialog = evidenceDialogRef.current;
    const getFocusable = () => Array.from(dialog?.querySelectorAll<HTMLElement>(
      'button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), a[href], [tabindex]:not([tabindex="-1"])',
    ) ?? []);
    (getFocusable()[0] ?? dialog)?.focus();

    const handleDialogKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape" && !uploadBusy) {
        event.preventDefault();
        setShowEvidenceForm(false);
        setEvidenceName("");
        setEvidenceSource("");
        setAcquiredAt("");
        setEvidenceNotes("");
        setSelectedFile(null);
        setUploadError("");
        setUploadNotice("");
        return;
      }
      if (event.key !== "Tab") return;
      const focusable = getFocusable();
      if (!focusable.length) {
        event.preventDefault();
        dialog?.focus();
        return;
      }
      const first = focusable[0];
      const last = focusable[focusable.length - 1];
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first.focus();
      }
    };

    dialog?.addEventListener("keydown", handleDialogKeyDown);
    return () => dialog?.removeEventListener("keydown", handleDialogKeyDown);
  }, [showEvidenceForm, uploadBusy]);
  const selectedProcessingRun = processingRuns.find((run) => run.run_id === selectedProcessingRunId) ?? null;

  // Follow automatically queued uploads through the real worker lifecycle.
  // The job remains persisted server-side if the investigator leaves this view.
  useEffect(() => {
    if (!autoProcessingJobId || session?.mode !== "api" || !session.api) return;
    let active = true;
    let timer: number | undefined;
    let attempts = 0;
    const poll = async () => {
      try {
        const job = await session.api!.getProcessingJob(autoProcessingJobId);
        if (!active) return;
        if (job.status === "completed" && job.run_id) {
          const latestRuns = await session.api!.listProcessingRuns(job.evidence_id);
          if (!active) return;
          setProcessingRuns(latestRuns.sort((left, right) =>
            Date.parse(right.started_at) - Date.parse(left.started_at)));
          setSelectedProcessingRunId(job.run_id);
          setProcessingNotice("Automatic forensic processing completed. Review each extracted artifact against its original evidence and recorded limitations.");
          setEventsRevision((value) => value + 1);
          setAutoProcessingJobId("");
          return;
        }
        if (job.status === "failed") {
          setProcessingError(job.error || "Automatic forensic processing failed. The failure is recorded in the job history.");
          setProcessingNotice("Automatic processing failed for job " + job.job_id + ".");
          setAutoProcessingJobId("");
          return;
        }
        attempts += 1;
        setProcessingNotice("Automatic forensic job " + job.job_id + " is " + job.status + ". Attempts: " + job.attempts + ".");
        if (attempts < 180) timer = window.setTimeout(poll, 1500);
        else {
          setProcessingNotice("Automatic forensic job " + job.job_id + " is still pending or running. Its status is saved on the server; reopen processing history to check it.");
          setAutoProcessingJobId("");
        }
      } catch (cause) {
        if (!active) return;
        setProcessingError(cause instanceof Error ? cause.message : "Could not retrieve automatic processing status.");
        setAutoProcessingJobId("");
      }
    };
    timer = window.setTimeout(poll, 500);
    return () => { active = false; if (timer !== undefined) window.clearTimeout(timer); };
  }, [autoProcessingJobId, session?.mode, session?.api]);

  useEffect(() => {
    if (section !== "agents" || session?.mode !== "api" || !session.api) {
      setAgentTasks([]); setAgentLoading(false); setAgentError("");
      return;
    }
    let active = true;
    setAgentLoading(true); setAgentError("");
    session.api.listAgentTasks(caseId).then((payload) => {
      if (!active) return;
      if (!payload || !Array.isArray(payload.items)) throw new Error("The agent task endpoint returned an invalid response.");
      setAgentTasks(payload.items.filter((item): item is Record<string,unknown> => !!item && typeof item === "object"));
    }).catch((cause: unknown) => {
      if (active) setAgentError(cause instanceof Error ? cause.message : "Could not load persisted agent tasks.");
    }).finally(() => { if (active) setAgentLoading(false); });
    return () => { active = false; };
  }, [caseId, section, session?.mode, session?.api]);

  const extractAgentFinding = (task: Record<string, unknown>) => {
    const result = task.result && typeof task.result === "object" ? task.result as Record<string, unknown>
      : task.output && typeof task.output === "object" ? task.output as Record<string, unknown> : {};
    const observations = Array.isArray(result.observations) ? result.observations : [];
    const raw = Array.isArray(result.suggested_findings) ? result.suggested_findings[0]
      : result.suggested_finding ?? result.finding ?? (Array.isArray(result.findings) ? result.findings[0]
      : observations[0] ?? null);
    if (!raw || typeof raw !== "object") return null;
    const finding = raw as Record<string, unknown>;
    const sourceRefs = Array.isArray(finding.source_refs) ? finding.source_refs.map(String) : [];
    const explicitEvidenceIds = [
      finding.evidence_id, finding.source_evidence_id, finding.evidence_ref,
      ...(Array.isArray(finding.evidence_refs) ? finding.evidence_refs : []),
      ...sourceRefs,
    ].filter((value): value is string => typeof value === "string" && apiEvidenceRecords.some((record) => record.id === value));
    const uniqueEvidenceIds = [...new Set(explicitEvidenceIds)];
    // Single-source finding records cannot faithfully represent a multi-evidence correlation.
    if (uniqueEvidenceIds.length !== 1) return null;
    const evidenceId = uniqueEvidenceIds[0];
    const artifactValue = finding.artifact_id ?? sourceRefs.find((ref) => /^\d+$/.test(ref));
    const artifactId = typeof artifactValue === "number" && Number.isSafeInteger(artifactValue) && artifactValue > 0
      ? artifactValue : typeof artifactValue === "string" && /^\d+$/.test(artifactValue) ? Number(artifactValue) : undefined;
    const title = typeof finding.title === "string" ? finding.title.trim()
      : typeof finding.kind === "string" ? "Agent observation: " + finding.kind.replaceAll("_", " ")
      : typeof finding.classification === "string" ? "Agent " + finding.classification : "";
    const statement = typeof finding.statement === "string" ? finding.statement.trim()
      : typeof finding.description === "string" ? finding.description.trim()
      : typeof finding.claim === "string" ? finding.claim.trim()
      : typeof finding.value === "string" ? "The processing result recorded this value: " + finding.value
      : typeof finding.message === "string" ? finding.message.trim()
      : typeof finding.interpretation === "string" ? finding.interpretation.trim() : "";
    const suppliedRationale = typeof finding.source_rationale === "string" ? finding.source_rationale.trim()
      : typeof finding.rationale === "string" ? finding.rationale.trim() : "";
    const rationale = suppliedRationale || (
      "Agent task " + String(task.task_id ?? task.id ?? "unknown") +
      " cited this evidence record. This is an investigative lead only; verify the original evidence and the exact source location before relying on it."
    );
    if (!title || !statement || !apiEvidenceRecords.some((record) => record.id === evidenceId)) return null;
    const confidence = ["low","moderate","high","undetermined"].includes(String(finding.confidence))
      ? String(finding.confidence) as typeof findingConfidence : "undetermined";
    return { title, statement, rationale, evidenceId, artifactId, confidence };
  };

  const prepareFindingFromAgent = (task: Record<string, unknown>) => {
    const suggestion = extractAgentFinding(task);
    if (!suggestion) return;
    setFindingTitle(suggestion.title.slice(0, 200));
    setFindingStatement(suggestion.statement.slice(0, 10000));
    setFindingRationale(suggestion.rationale.slice(0, 2000));
    setFindingLimitations("Agent-generated suggestion; independently verify against original source.");
    setFindingSourceId(suggestion.evidenceId);
    setFindingSourceArtifactId(suggestion.artifactId);
    setFindingConfidence(suggestion.confidence);
    setFindingNotice("Agent observation copied into an editable finding draft. This is not a finding yet: inspect the original evidence and rewrite or discard unsupported wording before saving.");
    onNavigate("/cases/" + encodeURIComponent(caseId) + "/findings");
  };

  const loadHistoricalCatalogue = async () => {
    if (!session?.api || session.mode !== "api" || historicalLoading) return;
    setHistoricalLoading(true); setHistoricalError("");
    try {
      const result = await session.api.listHistoricalCases(historicalQuery);
      setHistoricalItems(result.items.filter((item): item is Record<string, unknown> =>
        Boolean(item) && typeof item === "object"));
    } catch (cause) {
      setHistoricalError(cause instanceof Error ? cause.message : "Could not load historical references.");
    } finally { setHistoricalLoading(false); }
  };
  const openHistoricalProfile = async (id: number) => {
    if (!session?.api) return;
    setSelectedHistoricalId(id); setSelectedHistoricalProfile(null); setHistoricalError("");
    try {
      const result = await session.api.getHistoricalCase(id);
      if (result && typeof result === "object") setSelectedHistoricalProfile(result as Record<string, unknown>);
    } catch (cause) {
      setHistoricalError(cause instanceof Error ? cause.message : "Could not load the selected historical profile.");
    }
  };
  const runHistoricalSemanticSearch = async () => {
    if (!session?.api || !semanticQuestion.trim() || semanticBusy) return;
    setSemanticBusy(true); setSemanticError(""); setSemanticResult(null);
    try {
      const result = await session.api.runHistoricalGraphRag(caseId, semanticQuestion.trim(), semanticPrivacyConsent);
      setSemanticResult(result as unknown as Record<string, unknown>);
    } catch (cause) {
      setSemanticError(cause instanceof Error ? cause.message : "Semantic retrieval is unavailable.");
    } finally { setSemanticBusy(false); }
  };

  const linkHistoricalReference = async () => {
    if (!session?.api || !selectedHistoricalId || !historicalRationale.trim() || historicalLinkBusy) return;
    setHistoricalLinkBusy(true); setHistoricalError(""); setHistoricalNotice("");
    try {
      await session.api.linkHistoricalCase(caseId, selectedHistoricalId, historicalRationale.trim(), "contextual");
      setHistoricalNotice("Historical reference linked as contextual material and marked pending investigator review.");
      setHistoricalRationale("");
    } catch (cause) {
      setHistoricalError(cause instanceof Error ? cause.message : "Could not link the historical reference.");
    } finally { setHistoricalLinkBusy(false); }
  };

  const generateCaseStory = async () => {
    if (!session?.api || session.mode !== "api" || storyBusy) return;
    setStoryBusy(true); setStoryError(""); setStoryResult(null); setStoryPlaying(false);
    try {
      const result = await session.api.createCaseStory([caseId], storyHistoricalIds);
      setStoryResult(result); setStoryChapterIndex(0);
    } catch (cause) {
      setStoryError(cause instanceof Error ? cause.message : "Could not compile the source-grounded case story.");
    } finally { setStoryBusy(false); }
  };

  const storyChapters = storyResult ? [
    ...storyResult.cases.flatMap((entry) => entry.chapters),
    ...storyResult.historical_chapters,
  ] : [];
  const speakStoryChapter = (index: number) => {
    if (!storyChapters.length || !("speechSynthesis" in window)) {
      setStoryError("This browser does not support local speech narration.");
      return;
    }
    window.speechSynthesis.cancel();
    const chapter = storyChapters[index];
    if (!chapter) return;
    const utterance = new SpeechSynthesisUtterance(chapter.narration_text);
    utterance.rate = 1;
    utterance.onend = () => {
      if (index + 1 < storyChapters.length) speakStoryChapter(index + 1);
      else setStoryPlaying(false);
    };
    utterance.onerror = () => { setStoryPlaying(false); setStoryError("Browser narration could not finish this chapter."); };
    setStoryChapterIndex(index); setStoryPlaying(true); window.speechSynthesis.speak(utterance);
  };
  const stopStoryNarration = () => {
    if ("speechSynthesis" in window) window.speechSynthesis.cancel();
    setStoryPlaying(false);
  };

  const exportStoryAudio = async () => {
    if (!session?.api || !storyChapters.length || storyAudioBusy) return;
    setStoryAudioBusy(true); setStoryError("");
    try {
      const text = storyChapters.map((chapter) => chapter.title + ". " + chapter.narration_text).join("\\n\\n");
      const sources = storyChapters.flatMap((chapter) => chapter.sources);
      const blob = await session.api.renderCaseStoryAudio([caseId], text, sources, storyHistoricalIds);
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url; anchor.download = "tracedf-case-story.wav";
      document.body.appendChild(anchor); anchor.click(); anchor.remove();
      URL.revokeObjectURL(url);
    } catch (cause) {
      setStoryError(cause instanceof Error ? cause.message : "Could not export narrated Case Story audio.");
    } finally { setStoryAudioBusy(false); }
  };

  const executeCaseAgent = async () => {
    if (!session?.api || session.mode !== "api" || agentBusy || !agentObjective.trim()) return;
    if (!apiEvidenceRecords.length) {
      setAgentError("Register server-backed evidence before running an investigation agent.");
      return;
    }
    setAgentBusy(true); setAgentError(""); setAgentNotice("");
    try {
      const result = await session.api.runAgent(caseId, agentId, agentObjective.trim());
      const refreshed = await session.api.listAgentTasks(caseId);
      if (!Array.isArray(refreshed.items)) throw new Error("The agent run completed, but task history could not be refreshed.");
      setAgentTasks(refreshed.items.filter((item): item is Record<string,unknown> => !!item && typeof item === "object"));
      setAgentPreviewReady(false);
      setAgentNotice("Agent request submitted. The server response and persisted task history are shown below; all generated conclusions require investigator review.");
      setEventsRevision((value) => value + 1);
      if (result && typeof result === "object" && "error" in result && (result as {error?:unknown}).error) setAgentNotice("Agent request returned: " + String((result as {error:unknown}).error));
    } catch (cause) {
      setAgentError(cause instanceof Error ? cause.message : "The agent request failed.");
    } finally { setAgentBusy(false); }
  };

  const executeLLMSynthesis = async () => {
    if (!session?.api || session.mode !== "api" || llmBusy) return;
    if (!apiEvidenceRecords.length) {
      setLlmError("Upload and process server-backed evidence before running AI synthesis.");
      return;
    }
    setLlmBusy(true); setLlmError(""); setLlmNotice("");
    try {
      await session.api.runLLMSynthesis(
        caseId,
        "Review extracted metadata, GPS coordinates, timestamps and indicators. Identify evidence-linked observations, possible correlations and verification questions. Distinguish observations from hypotheses and cite exact source references.",
      );
      const refreshed = await session.api.listAgentTasks(caseId);
      if (!Array.isArray(refreshed.items)) throw new Error("AI synthesis completed, but persisted task history could not be refreshed.");
      setAgentTasks(refreshed.items.filter((item): item is Record<string,unknown> => !!item && typeof item === "object"));
      setLlmNotice("Cited AI synthesis completed and saved. It used bounded metadata and extracted artifact summaries; original evidence bytes were not sent. Verify every cited observation before using it.");
      setEventsRevision((value) => value + 1);
    } catch (cause) {
      setLlmError(cause instanceof Error ? cause.message : "The AI synthesis request failed.");
    } finally {
      setLlmBusy(false);
    }
  };

  useEffect(() => {
    if (section !== "custody" || session?.mode !== "api" || !session.api) {
      setCustodyEvents([]); setCustodyLoading(false); setCustodyError("");
      setCustodyVerification(null); setCustodyVerificationError(""); setCustodyVerificationLoading(false);
      return;
    }
    const ids = evidenceRecords.filter((record) => record.origin === "api").map((record) => record.id);
    if (!ids.length) { setCustodyEvents([]); setCustodyLoading(false); setCustodyError(""); return; }
    let active = true;
    setCustodyLoading(true); setCustodyError("");
    Promise.all(ids.map(async (evidenceId) => {
      const rows = await session.api!.getEvidenceCustody(evidenceId);
      if (!Array.isArray(rows)) throw new Error("The API returned an invalid custody event list.");
      return rows.map((row) => {
        if (!row || typeof row !== "object") throw new Error("The API returned an invalid custody event.");
        return { ...(row as Record<string, unknown>), evidence_id: evidenceId };
      });
    })).then((groups) => {
      if (active) setCustodyEvents(groups.flat().sort((left,right) =>
        String((left as Record<string,unknown>).ts ?? "").localeCompare(String((right as Record<string,unknown>).ts ?? "")) || Number((left as Record<string,unknown>).id ?? 0) - Number((right as Record<string,unknown>).id ?? 0)));
    }).catch((cause: unknown) => {
      if (active) { setCustodyEvents([]); setCustodyError(cause instanceof Error ? cause.message : "Could not load evidence custody history."); }
    }).finally(() => { if (active) setCustodyLoading(false); });
    return () => { active = false; };
  }, [caseId, section, session?.mode, session?.api, evidenceRecords]);

  useEffect(() => {
    if (section !== "custody" || session?.mode !== "api" || !session.api || session.profile.role !== "admin") {
      setCustodyVerification(null); setCustodyVerificationError(""); setCustodyVerificationLoading(false); return;
    }
    let active = true;
    setCustodyVerificationLoading(true); setCustodyVerificationError("");
    session.api.verifyCustodyChain().then((result) => { if (active) setCustodyVerification(result); })
      .catch((cause: unknown) => {
        if (active) { setCustodyVerification(null); setCustodyVerificationError(cause instanceof Error ? cause.message : "Could not verify the custody chain."); }
      }).finally(() => { if (active) setCustodyVerificationLoading(false); });
    return () => { active = false; };
  }, [section, session?.mode, session?.api, session?.profile.role]);

  useEffect(() => {
    if (section !== "graph" || session?.mode !== "api" || !session.api) {
      setApiGraph(null); setGraphLoading(false); setGraphError(""); return;
    }
    let active = true;
    setGraphLoading(true); setGraphError("");
    session.api.getGraph(caseId).then((payload) => {
      const value = payload && typeof payload === "object" ? payload as Record<string, unknown> : {};
      const nodes = Array.isArray(value.nodes) ? value.nodes : [];
      const edges = Array.isArray(value.edges) ? value.edges : [];
      if (!nodes.every((node) => node && typeof node === "object" &&
        typeof (node as Record<string, unknown>).id === "string" &&
        typeof (node as Record<string, unknown>).label === "string" &&
        typeof (node as Record<string, unknown>).type === "string")) throw new Error("The API returned an invalid graph node payload.");
      if (!edges.every((edge) => edge && typeof edge === "object" &&
        typeof (edge as Record<string, unknown>).source === "string" &&
        typeof (edge as Record<string, unknown>).target === "string")) throw new Error("The API returned an invalid graph edge payload.");
      if (active) setApiGraph({
        nodes: nodes as Array<{id:string;type:string;label:string;indicator_type?:string}>,
        edges: edges as Array<{source:string;target:string;relation:string;run_id?:string;count?:number}>,
      });
    }).catch((cause: unknown) => {
      if (active) { setApiGraph(null); setGraphError(cause instanceof Error ? cause.message : "Could not load the connected case graph."); }
    }).finally(() => { if (active) setGraphLoading(false); });
    return () => { active = false; };
  }, [caseId, section, session?.mode, session?.api]);

  useEffect(() => {
    if (section !== "timeline" || session?.mode !== "api" || !session.api) {
      setApiTimelineEvents([]); setApiTimelineLoading(false); setApiTimelineError(""); return;
    }
    let active = true;
    setApiTimelineLoading(true); setApiTimelineError("");
    session.api.getTimeline(caseId, timelinePage, 100).then((payload) => {
      const value = payload && typeof payload === "object" ? payload as Record<string, unknown> : {};
      const rows = Array.isArray(value.events) ? value.events : [];
      const pagination = value.pagination && typeof value.pagination === "object" ? value.pagination as Record<string, unknown> : null;
      if (!pagination || pagination.page !== timelinePage || typeof pagination.pages !== "number" || typeof pagination.total !== "number" || pagination.total < 0 || pagination.pages < 0) throw new Error("The API returned invalid timeline pagination metadata.");
      if (!rows.every((event) => event && typeof event === "object" &&
        typeof (event as Record<string, unknown>).timestamp === "string" &&
        typeof (event as Record<string, unknown>).evidence_ref === "string" &&
        typeof (event as Record<string, unknown>).description === "string")) throw new Error("The API returned an invalid parsed timeline payload.");
      if (active) {
        setTimelinePages(pagination.pages as number);
        setTimelineTotal(pagination.total as number);
        setApiTimelineEvents(rows.map((raw, index) => {
        const event = raw as Record<string, unknown>;
        return {
          id: caseId + "/PARSED/" + index + "/" + String(event.evidence_ref),
          timestamp: event.timestamp as string, description: event.description as string,
          evidence_ref: event.evidence_ref as string,
          source_file: typeof event.source_file === "string" ? event.source_file : "Unknown source file",
          line_no: typeof event.line_no === "number" ? event.line_no : null,
          run_id: typeof event.run_id === "string" ? event.run_id : "Unknown run",
          evidence_sha256: typeof event.evidence_sha256 === "string" ? event.evidence_sha256 : "",
          assumptions: event.assumptions && typeof event.assumptions === "object" ? event.assumptions as Record<string, unknown> : {},
          format: typeof event.format === "string" ? event.format : null,
        };
        }));
      }
    }).catch((cause: unknown) => {
      if (active) { setApiTimelineEvents([]); setApiTimelineError(cause instanceof Error ? cause.message : "Could not load parsed case events."); }
    }).finally(() => { if (active) setApiTimelineLoading(false); });
    return () => { active = false; };
  }, [caseId, section, session?.mode, session?.api, timelinePage]);

  useEffect(() => {
    if (section !== "timeline" || session?.mode !== "api" || !session.api) {
      setTimelineAnalysis(null); setTimelineAnalysisError(""); setTimelineAnalysisLoading(false); return;
    }
    let active = true;
    setTimelineAnalysisLoading(true); setTimelineAnalysisError("");
    session.api.getTimelineAnalysis(caseId).then((payload) => {
      const value = payload && typeof payload === "object" ? payload as Record<string, unknown> : {};
      if (!Number.isSafeInteger(value.event_count) || !Array.isArray(value.timestamp_collisions) ||
          !Array.isArray(value.limitations)) throw new Error("The API returned an invalid timeline analysis.");
      if (active) setTimelineAnalysis(value);
    }).catch((cause: unknown) => {
      if (active) { setTimelineAnalysis(null); setTimelineAnalysisError(cause instanceof Error ? cause.message : "Could not load timeline analysis."); }
    }).finally(() => { if (active) setTimelineAnalysisLoading(false); });
    return () => { active = false; };
  }, [caseId, section, session?.mode, session?.api]);

  useEffect(() => {
    if (section !== "graph" || session?.mode !== "api" || !session.api) {
      setCorrelationFindings([]); setCorrelationError(""); setCorrelationLoading(false); return;
    }
    let active = true;
    setCorrelationLoading(true); setCorrelationError("");
    session.api.getCorrelation(caseId).then((payload) => {
      const value = payload && typeof payload === "object" ? payload as Record<string, unknown> : {};
      if (!Array.isArray(value.findings)) throw new Error("The API returned an invalid correlation response.");
      if (active) setCorrelationFindings(value.findings.filter((item): item is Record<string, unknown> =>
        Boolean(item) && typeof item === "object" && !Array.isArray(item)));
    }).catch((cause: unknown) => {
      if (active) { setCorrelationFindings([]); setCorrelationError(cause instanceof Error ? cause.message : "Could not load cross-evidence correlations."); }
    }).finally(() => { if (active) setCorrelationLoading(false); });
    return () => { active = false; };
  }, [caseId, section, session?.mode, session?.api]);

  useEffect(() => {
    if (section !== "analysis" || session?.mode !== "api" || !session.api) return;
    const evidenceIds = apiEvidenceKey ? apiEvidenceKey.split("|") : [];
    let active = true;
    setProcessingError("");
    setProcessingNotice("");
    setSelectedProcessingRunId("");
    setProcessingArtifacts([]);
    if (!evidenceIds.length) {
      setProcessingRuns([]);
      setProcessingEvidenceId("");
      setProcessingLoading(false);
      return;
    }
    setProcessingEvidenceId((current) => evidenceIds.includes(current) ? current : evidenceIds[0]);
    setProcessingLoading(true);
    Promise.all(evidenceIds.map((id) => session.api!.listProcessingRuns(id)))
      .then((groups) => {
        if (!active) return;
        const runs = groups.flat().sort((left, right) =>
          Date.parse(right.started_at) - Date.parse(left.started_at),
        );
        setProcessingRuns(runs);
        setSelectedProcessingRunId(runs[0]?.run_id ?? "");
      })
      .catch((cause: unknown) => {
        if (!active) return;
        setProcessingRuns([]);
        setProcessingError(cause instanceof Error ? cause.message : "Could not load processing history.");
      })
      .finally(() => {
        if (active) setProcessingLoading(false);
      });
    return () => { active = false; };
  }, [caseId, section, session?.mode, session?.api, apiEvidenceKey]);

  useEffect(() => {
    if (section !== "analysis" || session?.mode !== "api" || !session.api || !selectedProcessingRunId) {
      setProcessingArtifacts([]);
      setArtifactsLoading(false);
      return;
    }
    let active = true;
    setArtifactsLoading(true);
    setProcessingError("");
    session.api.listArtifacts(selectedProcessingRunId)
      .then((artifacts) => {
        if (active) setProcessingArtifacts(artifacts);
      })
      .catch((cause: unknown) => {
        if (active) {
          setProcessingArtifacts([]);
          setProcessingError(cause instanceof Error ? cause.message : "Could not load artifacts for this run.");
        }
      })
      .finally(() => {
        if (active) setArtifactsLoading(false);
      });
    return () => { active = false; };
  }, [section, session?.mode, session?.api, selectedProcessingRunId]);

  useEffect(() => {
    if ((section !== "findings" && section !== "overview") || session?.mode !== "api" || !session.api) return;
    let active = true;
    setFindingError("");
    session.api.listFindings(caseId, findingPage, 25)
      .then((payload) => { if (active) {
        setFindingRecords(payload.items as typeof findingRecords);
        setFindingPages(payload.pagination.pages);
        setFindingTotal(payload.pagination.total);
      } })
      .catch((cause: unknown) => { if (active) setFindingError(cause instanceof Error ? cause.message : "Could not load findings."); });
    return () => { active = false; };
  }, [caseId, section, session?.mode, session?.api, findingPage]);

  const closureChecks = [
    { label: "At least one evidence item is registered", complete: apiEvidenceRecords.length > 0, detail: apiEvidenceRecords.length + " server-backed evidence item(s)" },
    { label: "Every finding has an accepted reviewer decision", complete: findingRecords.length > 0 && findingRecords.every((finding) => finding.status === "accepted"), detail: findingRecords.length + " finding(s); " + findingRecords.filter((finding) => finding.status === "accepted").length + " accepted" },
    { label: "A server-generated report snapshot exists", complete: serverReports.length > 0, detail: serverReports.length + " saved report(s)" },
  ];
  const closureReady = session?.mode === "api" && findingTotal <= 25 && closureChecks.every((check) => check.complete);
  const transitionCaseStatus = async (nextStatus: "under_review" | "closed") => {
    if (!session?.api || session.mode !== "api" || closureBusy || !closureReady || !closureAcknowledged) return;
    setClosureBusy(true); setClosureError(""); setClosureNotice("");
    try {
      await session.api.changeCaseStatus(caseId, nextStatus, closureAcknowledged);
      await refreshSessionData();
      setClosureAcknowledged(false);
      setClosureNotice(nextStatus === "closed"
        ? "The backend accepted the case-closure transition. Confirm the refreshed status before treating the investigation as closed."
        : "The backend accepted the move to independent review. The reviewer must complete the review before closure.");
      setEventsRevision((value) => value + 1);
    } catch (cause) {
      setClosureError(cause instanceof Error ? cause.message : "The backend rejected the case status transition.");
    } finally { setClosureBusy(false); }
  };

  const createServerFinding = async () => {
    if (!session?.api || session.mode !== "api" || findingBusy) return;
    setFindingBusy(true); setFindingError(""); setFindingNotice("");
    try {
      await session.api.createFinding(caseId, {
        title: findingTitle.trim(), statement: findingStatement.trim(), confidence: findingConfidence,
        sources: [{ evidence_id: findingSourceId, ...(findingSourceArtifactId !== undefined ? { artifact_id: findingSourceArtifactId } : {}), rationale: findingRationale.trim() }],
        limitations: findingLimitations.split("\n").map((value) => value.trim()).filter(Boolean),
      });
      const latest = await session.api.listFindings(caseId, findingPage, 25);
      setFindingRecords(latest.items as typeof findingRecords);
      setFindingPages(latest.pagination.pages);
      setFindingTotal(latest.pagination.total);
      setFindingTitle(""); setFindingStatement(""); setFindingRationale(""); setFindingSourceId(""); setFindingSourceArtifactId(undefined); setFindingLimitations("Requires independent investigator review against the original source.");
      setFindingNotice("Source-linked finding draft saved and reloaded from the backend. It has not been approved.");
    } catch (cause) { setFindingError(cause instanceof Error ? cause.message : "Could not create finding."); }
    finally { setFindingBusy(false); }
  };

  const beginFindingRevision = (finding: typeof findingRecords[number]) => {
    const source = finding.sources[0];
    if (!source) { setFindingError("This finding has no source record and cannot be revised."); return; }
    setEditingFindingId(finding.finding_id);
    setFindingTitle(finding.title);
    setFindingStatement(finding.statement);
    setFindingConfidence(finding.confidence as typeof findingConfidence);
    setFindingSourceId(source.evidence_id);
    setFindingSourceArtifactId(source.artifact_id);
    setFindingRationale(source.rationale);
    setFindingLimitations(Array.isArray((finding as unknown as {limitations?:string[]}).limitations)
      ? (finding as unknown as {limitations:string[]}).limitations.join("\n") : "");
    setFindingNotice("Revision editor loaded. Update the finding and source rationale, then save it as a new draft for resubmission.");
  };

  const saveFindingRevision = async () => {
    if (!session?.api || !editingFindingId || findingBusy) return;
    setFindingBusy(true); setFindingError(""); setFindingNotice("");
    try {
      await session.api.reviseFinding(editingFindingId, {
        title: findingTitle.trim(), statement: findingStatement.trim(),
        confidence: findingConfidence,
        limitations: findingLimitations.split("\n").map((value)=>value.trim()).filter(Boolean),
        sources: [{ evidence_id: findingSourceId, ...(findingSourceArtifactId !== undefined ? { artifact_id: findingSourceArtifactId } : {}), rationale: findingRationale.trim() }],
      });
      const latest = await session.api.listFindings(caseId);
      setFindingRecords(latest.items as typeof findingRecords);
      setEditingFindingId(null); setFindingTitle(""); setFindingStatement("");
      setFindingRationale(""); setFindingSourceId(""); setFindingSourceArtifactId(undefined);
      setFindingNotice("Revised finding saved as a draft. It must be submitted and independently reviewed again.");
    } catch(cause) { setFindingError(cause instanceof Error ? cause.message : "Could not save finding revision."); }
    finally { setFindingBusy(false); }
  };

  const reviewServerFinding = async (findingId: string, decision: "accepted" | "rejected" | "needs_revision") => {
    if (!session?.api || findingBusy) return;
    if (reviewerDecisionNote.trim().length < 12) {
      setFindingError("Enter a specific reviewer rationale of at least 12 characters before recording a decision.");
      return;
    }
    setFindingBusy(true); setFindingError(""); setFindingNotice("");
    try {
      const note = reviewerDecisionNote.trim();
      await session.api.reviewFinding(findingId, decision, note);
      const latest = await session.api.listFindings(caseId);
      setFindingRecords(latest.items as typeof findingRecords);
      setReviewerDecisionNote("");
      setFindingNotice("Reviewer decision and rationale recorded and confirmed from the backend: " + decision.replace("_", " ") + ".");
    } catch (cause) { setFindingError(cause instanceof Error ? cause.message : "Could not record reviewer decision."); }
    finally { setFindingBusy(false); }
  };

  const submitServerFinding = async (findingId: string) => {
    if (!session?.api || findingBusy) return;
    setFindingBusy(true); setFindingError(""); setFindingNotice("");
    try {
      await session.api.submitFinding(findingId);
      const latest = await session.api.listFindings(caseId);
      setFindingRecords(latest.items as typeof findingRecords);
      setFindingNotice("Finding submission confirmed by the backend; refreshed reviewer state is displayed.");
    } catch (cause) { setFindingError(cause instanceof Error ? cause.message : "Could not submit finding."); }
    finally { setFindingBusy(false); }
  };

  useEffect(() => {
    if ((section !== "reports" && section !== "overview") || session?.mode !== "api" || !session.api) return;
    let active = true;
    setReportError("");
    session.api.listReports(caseId, reportPage, 25)
      .then((payload) => { if (active) {
        setServerReports(payload.items as typeof serverReports);
        setReportPages(payload.pagination.pages);
        setReportTotal(payload.pagination.total);
      } })
      .catch((cause: unknown) => { if (active) setReportError(cause instanceof Error ? cause.message : "Could not load reports."); });
    return () => { active = false; };
  }, [caseId, section, session?.mode, session?.api, reportPage]);

  const generateServerReport = async () => {
    if (!session?.api || session.mode !== "api" || !reportTitle.trim() || reportBusy) return;
    setReportBusy(true); setReportError(""); setReportNotice("");
    try {
      const created = await session.api.createReport(caseId, reportTitle.trim()) as {report_id?:string};
      setReportPage(1);
      const refreshed = await session.api.listReports(caseId, 1, 25);
      if (!Array.isArray(refreshed.items)) throw new Error("The report was created, but the server returned an invalid report list.");
      setServerReports(refreshed.items as typeof serverReports);
      setReportPages(refreshed.pagination.pages);
      setReportTotal(refreshed.pagination.total);
      setReportNotice("Report snapshot generated and report history refreshed from the backend. It is unsigned and must be reviewed." + (created.report_id ? " Reference: " + created.report_id : ""));
    } catch (cause) { setReportError(cause instanceof Error ? cause.message : "Could not generate the report."); }
    finally { setReportBusy(false); }
  };

  const downloadServerReport = async (reportId: string, format: "md" | "json" | "pdf" | "docx") => {
    if (!session?.api || reportBusy) return;
    setReportBusy(true); setReportError(""); setReportNotice("");
    try {
      const blob = await session.api.exportReport(reportId, format);
      const url = window.URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url; anchor.download = reportId + "." + format;
      document.body.appendChild(anchor); anchor.click(); anchor.remove();
      window.setTimeout(() => window.URL.revokeObjectURL(url), 1000);
      setReportNotice(format.toUpperCase() + " export downloaded.");
    } catch (cause) { setReportError(cause instanceof Error ? cause.message : "Could not export report."); }
    finally { setReportBusy(false); }
  };

  const executeProcessing = async () => {
    if (session?.mode !== "api" || !session.api || !apiEvidenceRecords.some((record) => record.id === processingEvidenceId)) {
      setProcessingError("Select evidence acquired by the connected Flask API.");
      return;
    }
    setProcessingBusy(true);
    setProcessingError("");
    setProcessingNotice("");
    try {
      const job = await session.api.enqueueProcessing(processingEvidenceId, processingProfile);
      setProcessingNotice("Processing job " + job.job_id + " queued. Waiting for the worker…");
      let completed = false;
      for (let attempt = 0; attempt < 120; attempt += 1) {
        await new Promise((resolve) => window.setTimeout(resolve, 1000));
        const status = await session.api.getProcessingJob(job.job_id);
        if (status.status === "completed" && status.run_id) {
          const latestRuns = await session.api.listProcessingRuns(processingEvidenceId);
          setProcessingRuns(latestRuns.sort((left, right) =>
            Date.parse(right.started_at) - Date.parse(left.started_at)));
          setSelectedProcessingRunId(status.run_id);
          setProcessingNotice("Background processing completed. Review every extracted artifact against its source before using it in a finding.");
          setEventsRevision((value) => value + 1);
          completed = true;
          break;
        }
        if (status.status === "failed") {
          throw new Error(status.error || "The background processing job failed.");
        }
        setProcessingNotice("Processing job " + job.job_id + " is " + status.status + "…");
      }
      if (!completed) {
        setProcessingNotice("The job is still running. Its status is saved on the server and can be checked again in processing history.");
        const latestRuns = await session.api.listProcessingRuns(processingEvidenceId);
        setProcessingRuns(latestRuns);
      }
    } catch (cause) {
      setProcessingError(cause instanceof Error ? cause.message : "The processing request failed.");
      try {
        const latestRuns = await session.api.listProcessingRuns(processingEvidenceId);
        setProcessingRuns((current) => [
          ...latestRuns,
          ...current.filter((item) => !latestRuns.some((latest) => latest.run_id === item.run_id)),
        ].sort((left, right) => Date.parse(right.started_at) - Date.parse(left.started_at)));
      } catch {
        // Preserve the original processing error; history can be refreshed when the panel is reopened.
      }
    } finally {
      setProcessingBusy(false);
    }
  };
  const timelineEvents = session?.mode === "api" ? apiTimelineEvents.map((event) => {
    const parsed = new Date(event.timestamp);
    return { id:event.id,
      date:Number.isNaN(parsed.getTime())?"Date unavailable":parsed.toLocaleDateString("en-GB",{timeZone:"UTC"}),
      time:Number.isNaN(parsed.getTime())?"Time unavailable":parsed.toLocaleTimeString("en-GB",{timeZone:"UTC",timeZoneName:"short"}),
      title:event.description,source:event.evidence_ref+" · "+event.source_file,caseId,kind:"Parsed event",actor:undefined };
  }) : events;
  const visibleTimelineEvents = timelineEvents.filter((event) =>
    (timelineFilter === "All" || event.kind === timelineFilter) &&
    (event.id + " " + event.title + " " + event.source + " " + event.date).toLowerCase().includes(timelineQuery.trim().toLowerCase()),
  );
  const selectedTimelineEvent = visibleTimelineEvents.find((event) => event.id === selectedTimelineId) ?? visibleTimelineEvents[0] ?? null;
  const visibleAuditEvents = events.filter((event) =>
    (event.id + " " + event.title + " " + event.source).toLowerCase().includes(auditQuery.trim().toLowerCase()),
  );
  const selectedAuditEvent = visibleAuditEvents.find((event) => event.id === selectedAuditId) ?? visibleAuditEvents[0] ?? null;
  const visibleEvidence = useMemo<EvidenceListItem[]>(() => evidenceRecords
    .filter((record) => (record.name + " " + record.id).toLowerCase().includes(query.toLowerCase()))
    .map((record) => ({ ...record, isDraft: record.origin === "local-draft" })), [evidenceRecords, query]);
  const displayGraphNodes = useMemo(() => {
    if (session?.mode !== "api") return graphNodes;
    const nodes = apiGraph?.nodes ?? [];
    return nodes.map((node, index) => {
      const angle = (Math.PI * 2 * index) / Math.max(nodes.length, 1) - Math.PI / 2;
      const radius = nodes.length <= 1 ? 0 : 31;
      return { id:node.id,label:node.label,x:nodes.length<=1?50:50+Math.cos(angle)*radius,
        y:nodes.length<=1?50:50+Math.sin(angle)*radius,size:node.type==="evidence"?11:9,
        kind:node.type==="evidence"?"evidence":"entity",type:node.type,indicatorType:node.indicator_type };
    });
  }, [session?.mode, apiGraph]);
  const displayGraphEdges = session?.mode === "api" ? (apiGraph?.edges ?? []).map((edge) => [edge.source,edge.target] as const) : graphEdges;
  const graphActive = session?.mode === "api" ? displayGraphNodes.length > 0 : caseId === "TRC-2026-001";
  const visibleGraphNodes = useMemo(() => displayGraphNodes.filter((node) =>
    (graphFilter === "All" || node.kind === graphFilter) &&
    (!graphQuery.trim() || node.label.toLowerCase().includes(graphQuery.trim().toLowerCase()) || node.id.toLowerCase().includes(graphQuery.trim().toLowerCase())),
  ), [displayGraphNodes, graphFilter, graphQuery]);
  const selectedGraphNode = displayGraphNodes.find((node) => node.id === selectedNodeId) ?? displayGraphNodes[0] ?? { id: "none", label: "No node selected", x: 50, y: 50, size: 0, kind: "entity", type: "none", indicatorType: undefined };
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
  const clearUploadForm = () => {
    setShowEvidenceForm(false);
    setEvidenceName("");
    setEvidenceSource("");
    setAcquiredAt("");
    setEvidenceNotes("");
    setSelectedFile(null);
    setUploadError("");
    setUploadNotice("");
  };

  const submitEvidenceDraft = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setUploadError("");
    setUploadNotice("");
    if (!item) return;
    if (session?.mode === "api" && session.api) {
      if (!selectedFile) {
        setUploadError("Choose an evidence file to upload.");
        return;
      }
      if (selectedFile.size <= 0) {
        setUploadError("The selected file is empty.");
        return;
      }
      if (selectedFile.size > 512 * 1024 * 1024) {
        setUploadError("The current Flask API limit is 512 MiB. Choose a smaller file.");
        return;
      }
      if (item.status === "Closed") {
        setUploadError("This case is closed. The backend will not accept additional evidence.");
        return;
      }
      setUploadBusy(true);
      try {
        const uploaded = await session.api.uploadEvidence(caseId, selectedFile, evidenceType);
        // The backend atomically queued this evidence during acquisition.
        // Do not enqueue a second job from the browser.
        const processingJob = uploaded.processing_job;
        if (!processingJob?.job_id) {
          throw new Error("Evidence was acquired but the API did not return its automatic processing receipt. Check the processing queue before retrying the upload.");
        }
        setProcessingEvidenceId(uploaded.id);
        setAutoProcessingJobId(processingJob.job_id);
        setProcessingProfile("full");
        setSelectedProcessingRunId("");
        setProcessingRuns([]);
        setProcessingArtifacts([]);
        setProcessingNotice("Evidence " + uploaded.id + " was accepted and automatically queued for full forensic examination (job " + processingJob.job_id + "). Track its status in Forensic analysis.");
        await refreshSessionData();
        setEventsRevision((value) => value + 1);
        clearUploadForm();
        setUploadNotice("Evidence " + uploaded.id + " was preserved and automatically queued for full forensic examination (job " + processingJob.job_id + "). Open Forensic analysis to monitor the job and inspect source-linked results.");
      } catch (error) {
        setUploadError(error instanceof Error ? error.message : "The evidence upload failed.");
      } finally {
        setUploadBusy(false);
      }
      return;
    }

    const cleanName = evidenceName.trim();
    if (!cleanName || !evidenceSource.trim() || !collectedBy.trim() || !acquiredAt) {
      setUploadError("Complete the evidence name, source, collector and acquisition time.");
      return;
    }
    const draft: LocalEvidenceDraft = {
      id: nextEvidenceDraftId(caseId),
      caseId,
      name: cleanName,
      type: evidenceType,
      size: selectedFile ? formatFileSize(selectedFile.size) : "Not selected",
      status: "Local draft — not uploaded",
      source: evidenceSource.trim(),
      collectedBy: collectedBy.trim(),
      acquiredAt: new Date(acquiredAt).toISOString(),
      notes: evidenceNotes.trim(),
      fileName: selectedFile?.name ?? "",
      createdAt: new Date().toISOString(),
    };
    saveCaseEvidenceDraft(draft);
    clearUploadForm();
    setUploadNotice("Local metadata draft saved. The file itself was not read, copied, hashed or uploaded.");
  };

  const withdrawEvidence = async (record: EvidenceListItem) => {
    if (!session?.api || record.origin !== "api" || withdrawingEvidenceId) return;
    if (!window.confirm("Withdraw " + record.id + " from active analysis? The original file, fingerprints, processing history and custody records will be retained.")) return;
    setWithdrawingEvidenceId(record.id); setUploadError(""); setUploadNotice("");
    try {
      await session.api.deleteEvidence(record.id);
      await refreshSessionData();
      setEventsRevision((value) => value + 1);
      setUploadNotice(record.id + " was withdrawn from active use. Original bytes and forensic provenance were retained.");
    } catch (error) { setUploadError(error instanceof Error ? error.message : "Evidence withdrawal failed."); }
    finally { setWithdrawingEvidenceId(null); }
  };

  const verifyEvidence = async (evidenceId: string) => {
    if (!session?.api) return;
    setVerifyingId(evidenceId);
    setUploadError("");
    try {
      const result = await session.api.verifyEvidence(evidenceId);
      setVerificationResults((current) => ({
        ...current,
        [evidenceId]: { status: result.status, match: result.match, checkedAt: result.checked_at },
      }));
      await refreshSessionData();
      setEventsRevision((value) => value + 1);
    } catch (error) {
      setUploadError(error instanceof Error ? error.message : "Integrity verification failed.");
    } finally {
      setVerifyingId(null);
    }
  };


  const verifyComparisonCopy = async (evidenceId: string, file?: File) => {
    if (!session?.api || !file) return;
    setComparisonBusyId(evidenceId);
    setUploadError("");
    try {
      const result = await session.api.verifyComparisonCopy(evidenceId, file);
      setComparisonResults((current) => ({
        ...current,
        [evidenceId]: { status: result.status, checkedAt: result.checked_at, algorithms: result.compared_algorithms },
      }));
      setUploadNotice("Comparison copy " + result.status + " for " + evidenceId + ". The comparison file was not retained.");
      setEventsRevision((value) => value + 1);
    } catch (error) {
      setUploadError(error instanceof Error ? error.message : "Comparison-copy verification failed.");
    } finally {
      setComparisonBusyId(null);
    }
  };


  return (
    <motion.div className="case-workspace" initial={reducedMotion ? false : { opacity: 0, y: 16, filter: "blur(7px)" }} animate={{ opacity: 1, y: 0, filter: "blur(0px)" }} transition={transition}>
      <div className="case-workspace-breadcrumb"><button onClick={() => onNavigate("/cases")}><ArrowLeft size={14} /> All cases</button><ChevronRight size={13} /><span>{item.id}</span><ChevronRight size={13} /><strong>{sectionTitle}</strong></div>
      <header className="case-workspace-heading">
        <div><div className="eyebrow"><span className="eyebrow-line" /> INVESTIGATION WORKSPACE <span className="eyebrow-index">/ {item.id}</span></div><h1>{item.name}<span>.</span></h1><p>{item.category} · Case owner: {item.owner}</p></div>
        <div className="case-workspace-status"><span className={"case-status-chip case-status-" + item.status.toLowerCase()}>{item.status}</span>{session?.mode !== "api" && <button className="secondary-button case-edit-button" onClick={() => onNavigate("/cases?edit=" + encodeURIComponent(item.id))}><Pencil size={13}/> Edit case</button>}<span className="module-kicker">CASE-SCOPED VIEW</span></div>
      </header>
      <CaseNotice>{session?.mode === "api" ? "Connected to the Flask API. Server-backed records are authoritative; unsupported workflows remain read-only previews." : "Every module below is scoped to " + item.id + ". Example records are synthetic and stay in this browser session."}</CaseNotice>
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
            <CaseStat label="AGENT TASKS" value={String(agentTasks.length).padStart(2,"0")} note="Persisted agent task records" icon={Workflow} />
          </div>
          {session?.mode === "api" && <section className="panel case-overview-panel case-closure-panel">
            <div className="panel-header"><div><div className="panel-kicker">CASE CONTROL <span>01.03</span></div><h2>Closure readiness</h2></div><ShieldCheck size={17}/></div>
            <p className="module-panel-description">Closure is a backend-controlled status transition. The checklist below is calculated from persisted case records; it does not certify that evidence interpretation is correct.</p>
            <div className="module-record-list">{closureChecks.map((check) => <div className="module-callout" key={check.label}>
              {check.complete ? <CheckCircle2 size={16}/> : <AlertTriangle size={16}/>}
              <div><strong>{check.label}</strong><span>{check.detail}</span></div>
              <span className="module-record-count">{check.complete ? "READY" : "PENDING"}</span>
            </div>)}</div>
            <label className="case-closure-ack"><input type="checkbox" checked={closureAcknowledged} onChange={(event)=>setClosureAcknowledged(event.target.checked)} disabled={!closureReady || closureBusy}/> I have reviewed the source evidence, accepted findings and report snapshot, and confirm this workflow transition.</label>
            {closureError && <p className="login-error" role="alert">{closureError}</p>}
            {closureNotice && <p className="module-success" role="status">{closureNotice}</p>}
            <div className="module-modal-actions">
              {item.status === "Processing" && <button type="button" className="secondary-button" disabled={!closureReady || !closureAcknowledged || closureBusy} onClick={()=>void transitionCaseStatus("under_review")}>{closureBusy ? "Updating…" : "Submit case for review"}</button>}
              {item.status === "Review" && <button type="button" className="button-primary" disabled={!closureReady || !closureAcknowledged || closureBusy} onClick={()=>void transitionCaseStatus("closed")}>{closureBusy ? "Updating…" : "Close case"}</button>}
              {item.status === "Closed" && <span className="module-record-count">CASE CLOSED BY SERVER</span>}
              {!["Processing","Review","Closed"].includes(item.status) && <span className="module-record-count">Current status: {item.status}</span>}
            </div>
            {!closureReady && <p className="module-footnote">Complete every pending requirement above before requesting the next status transition.</p>}
          </section>}
          <div className="investigator-dashboard-grid">
            <section className="panel case-overview-panel"><div className="panel-header"><div><div className="panel-kicker">CASE CONTROL <span>01.01</span></div><h2>Investigation summary</h2></div><span className="module-kicker">{item.id}</span></div><dl className="detail-grid-list"><div><dt>Case title</dt><dd>{item.name}</dd></div><div><dt>Category</dt><dd>{item.category}</dd></div><div><dt>Assigned investigator</dt><dd>{item.owner}</dd></div><div><dt>Last demo update</dt><dd>{item.updatedAt}</dd></div></dl><div className="module-callout"><LockKeyhole size={16} /><div><strong>{item.source === "api" ? "Case record returned by the Flask API." : "Case record is browser-session demo data."}</strong><span>{session?.mode === "api" ? "This API currently exposes case read and create operations, but not general edit, assignment or case-level permission endpoints." : "Role permissions, server persistence and authoritative case history require the authenticated backend."}</span></div></div></section>
            <section className="panel case-overview-panel"><div className="panel-header"><div><div className="panel-kicker">CASE MODULES <span>01.02</span></div><h2>Continue investigation</h2></div><ArrowUpRight size={16} /></div><div className="case-module-quicklinks">{sections.filter((entry) => entry.id !== "overview").slice(0, 6).map((entry) => { const Icon = entry.icon; return <button key={entry.id} onClick={() => navigateSection(entry.id)}><Icon size={16} /><span>{entry.label}</span><ChevronRight size={14} /></button>; })}</div></section>
          </div>
        </>}
        {section === "historical" && <section className="panel case-module-panel">
          <div className="panel-header"><div><div className="panel-kicker">HISTORICAL REFERENCE LIBRARY <span>11.00</span></div><h2>Historical case comparison</h2></div><Network size={18}/></div>
          <div className="module-callout"><div><strong>Semantic historical GraphRAG (local embedding service)</strong>
            <span>Configure TRACE_DF_EMBEDDING_MODEL and TRACE_DF_EMBEDDING_URL on the server. Uses semantic vector similarity plus a graph expanded from structured, source-cited profile entities. No semantic result is fabricated when the embedding service is unavailable.</span>
            <label>Investigation question
              <textarea rows={3} value={semanticQuestion} onChange={(event)=>setSemanticQuestion(event.target.value)} placeholder="Which historical cases discuss similar evidence types, legal issues or forensic methods?"/>
            </label>
            <button type="button" className="secondary-button" disabled={semanticBusy||!semanticQuestion.trim()||!semanticPrivacyConsent} onClick={()=>void runHistoricalSemanticSearch()}>{semanticBusy?"Retrieving semantic context…":"Run semantic GraphRAG"}</button>
            <label className="module-footnote"><input type="checkbox" checked={semanticPrivacyConsent} onChange={(event)=>setSemanticPrivacyConsent(event.target.checked)}/> I authorize sending this case's title, description and extracted indicators to the configured embedding service for this comparison. Use a trusted, institution-approved endpoint only.</label>
          </div></div>
          {semanticError&&<p className="login-error" role="alert">{semanticError}</p>}
          {semanticResult&&<article className="module-callout"><div>
            <strong>Retrieval method: {String(semanticResult.retrieval_method??"unknown")}</strong>
            <span>Embedding model: {String(semanticResult.embedding_model??"not reported")}</span>
            <span>Retrieved historical profiles: {JSON.stringify(semanticResult.retrieved_cases??[])}</span>
            <span>Knowledge graph: {JSON.stringify(semanticResult.graph??{})}</span>
            <span>Grounding limitations: {JSON.stringify(semanticResult.limitations??[])}</span>
            {Boolean(semanticResult.synthesis)&&<span>Source-constrained synthesis: {JSON.stringify(semanticResult.synthesis)}</span>}
          </div></article>}
          <div className="module-search"><input value={historicalQuery} onChange={(event)=>setHistoricalQuery(event.target.value)} placeholder="Search title, jurisdiction, category or forensic lesson" aria-label="Search historical case catalogue"/><button type="button" className="secondary-button" disabled={historicalLoading} onClick={()=>void loadHistoricalCatalogue()}>{historicalLoading?"Loading…":"Search catalogue"}</button></div>
          {historicalError&&<p className="login-error" role="alert">{historicalError}</p>}
          {historicalNotice&&<div className="module-callout"><ShieldCheck size={16}/><div><strong>Contextual link recorded</strong><span>{historicalNotice}</span></div></div>}
          {!historicalItems.length&&<button type="button" className="secondary-button" onClick={()=>void loadHistoricalCatalogue()} disabled={historicalLoading}>Load curated historical references</button>}
          {historicalItems.length>0&&<div className="case-evidence-list">{historicalItems.map((entry)=>{
            const id=Number(entry.id); return <article className="case-evidence-row" key={id}>
              <div className="evidence-file-icon"><FileText size={17}/></div>
              <div className="case-evidence-copy"><strong>{String(entry.title??"Untitled historical reference")}</strong>
                <small>{String(entry.jurisdiction??"Jurisdiction not recorded")} · {String(entry.case_year??"Year not recorded")} · {String(entry.procedural_status??"Status not recorded")}</small>
                <p>{String(entry.summary??"")}</p>
                <button type="button" className="secondary-button" onClick={()=>void openHistoricalProfile(id)}>Inspect profile</button>
                <label className="module-search"><input type="checkbox" checked={storyHistoricalIds.includes(id)} onChange={(event)=>setStoryHistoricalIds((previous)=>event.target.checked?[...new Set([...previous,id])]:previous.filter((value)=>value!==id))}/> Include in Case Story</label>
              </div></article>;
          })}</div>}
          {selectedHistoricalProfile&&<article className="module-callout">
            <div><strong>{String(selectedHistoricalProfile.title??"Historical case profile")}</strong>
              <span>{String(selectedHistoricalProfile.narrative??"")}</span>
              <span>Structured profile: {JSON.stringify(selectedHistoricalProfile.profile??{})}</span>
              <span>Primary sources: {JSON.stringify(selectedHistoricalProfile.source_refs??[])}</span>
              <label>Why is this contextual reference relevant to the active case?
                <textarea rows={3} value={historicalRationale} onChange={(event)=>setHistoricalRationale(event.target.value)} placeholder="Explain the specific forensic or legal context; do not claim the cases are factually connected."/>
              </label>
              <button type="button" className="secondary-button" disabled={!historicalRationale.trim()||historicalLinkBusy} onClick={()=>void linkHistoricalReference()}>{historicalLinkBusy?"Recording…":"Link as contextual reference (pending review)"}</button>
            </div>
          </article>}
          <div className="module-callout"><ShieldCheck size={16}/><div><strong>Historical context is not evidence.</strong><span>Candidate matching uses lexical overlap, not semantic GraphRAG. Each link requires a written investigator rationale and reviewer decision. Read original cited sources before relying on case facts.</span></div></div>
          <hr />
        </section>}
        {section === "stories" && <section className="panel case-module-panel">
          <div className="panel-header"><div><div className="panel-kicker">SOURCE-BACKED INVESTIGATION NARRATIVE <span>11.01</span></div><h2>Case Stories</h2></div><FileText size={18}/></div>
          <p className="module-panel-description">Compile a chronological narrative from this case's recorded background, evidence acquisition and completed parser artifacts. Every chapter carries source references and limitations. Historical context remains a separate chapter, never active-case evidence.</p>
          {session?.mode === "api" && session.api ? <>
            <label className="module-search">Historical case reference IDs (comma-separated)
              <input type="text" inputMode="numeric" value={storyHistoricalIds.join(", ")}
                onChange={(event)=>setStoryHistoricalIds([...new Set(event.target.value.split(",").map((value)=>Number(value.trim())).filter((value)=>Number.isSafeInteger(value)&&value>0))])}
                placeholder="Optional: e.g. 1, 2" aria-label="Historical case reference IDs"/>
            </label>
            <div className="module-modal-actions">
              <button type="button" className="button-primary" disabled={storyBusy} onClick={()=>void generateCaseStory()}>{storyBusy?"Compiling source-backed story…":"Generate Case Story"}</button>
              {storyPlaying ? <button type="button" className="secondary-button" onClick={stopStoryNarration}>Stop narration</button>
                : <button type="button" className="secondary-button" disabled={!storyChapters.length} onClick={()=>speakStoryChapter(storyChapterIndex)}>Narrate chapters</button>}
            </div>
            <button type="button" className="secondary-button" disabled={!storyChapters.length||storyAudioBusy} onClick={()=>void exportStoryAudio()}>{storyAudioBusy?"Rendering downloadable narration…":"Download narrated Case Story (WAV)"}</button>
            <p className="module-footnote">Browser narration is local. WAV export uses the server's local espeak-ng engine when installed; no external audio provider is required.</p>
            {storyError&&<p className="login-error" role="alert">{storyError}</p>}
            {storyResult&&<>
              <div className="module-callout"><ShieldCheck size={16}/><div><strong>Deterministic source compilation.</strong><span>{storyResult.generation_method}. This is not an LLM-generated account. Missing facts are not inferred.</span></div></div>
              <div className="module-record-list">{storyChapters.map((chapter,index)=><article className="module-callout" key={chapter.chapter_id}>
                <div><strong>{index+1}. {chapter.title}</strong><span>{chapter.narration_text}</span>
                  <span>Sources: {chapter.sources.length ? chapter.sources.map((source)=>String(source.evidence_id??source.artifact_id??source.label??source.type??"reference")).join(", ") : "No source references available"}</span>
                  {chapter.limitations.map((limitation)=><span key={limitation}>Limitation: {limitation}</span>)}
                  <button type="button" className="secondary-button" onClick={()=>speakStoryChapter(index)}>Narrate this chapter</button>
                </div>
              </article>)}</div>
              <p className="module-footnote">{storyResult.limitations.join(" ")}</p>
            </>}
          </> : <EmptyCaseState title="Connect an investigator API session" detail="Case Stories use server-authorized evidence and historical records. Local demo fixtures are not represented as verified forensic narratives."/>}
        </section>}
        {section === "evidence" && <section className="panel case-module-panel">
          <div className="panel-header"><div><div className="panel-kicker">CASE EVIDENCE REGISTER <span>02.01</span></div><h2>Evidence locker</h2></div><div className="case-evidence-actions"><span className="module-record-count">{visibleEvidence.length} RECORDS</span><button ref={evidenceTriggerRef} className="button-primary" onClick={()=>{setUploadError("");setUploadNotice("");setShowEvidenceForm(true);}}><Plus size={14}/> {session?.mode==="api"?"Upload evidence":"Add evidence draft"}</button></div></div>
          <label className="module-search case-evidence-search"><ScanSearch size={15}/><input value={query} onChange={(event)=>setQuery(event.target.value)} placeholder="Search this case's evidence" aria-label="Search this case's evidence"/></label>
          {uploadNotice&&<div className="module-callout evidence-upload-success"><ShieldCheck size={16}/><div><strong>Evidence workflow update</strong><span>{uploadNotice}</span></div></div>}
          {visibleEvidence.length ? <div className="case-evidence-list">{visibleEvidence.map((record)=><article className="case-evidence-row" key={record.id}>
            <div className="evidence-file-icon"><Fingerprint size={17}/></div>
            <div className="case-evidence-copy"><strong>{record.name}</strong><small>{record.id} · {record.type}</small>
              {record.isDraft&&<details className="evidence-draft-details"><summary>View local draft metadata</summary><dl className="detail-grid-list"><div><dt>Source</dt><dd>{record.source}</dd></div><div><dt>Collected by</dt><dd>{record.collectedBy}</dd></div><div><dt>Acquired (UTC)</dt><dd>{record.acquiredAt!=="—"?new Date(record.acquiredAt).toLocaleString("en-GB",{timeZone:"UTC",dateStyle:"medium",timeStyle:"short"})+" UTC":"—"}</dd></div><div><dt>File reference</dt><dd>{record.fileName||"Not selected"}</dd></div><div><dt>Notes</dt><dd>{record.notes||"None"}</dd></div></dl></details>}
              {record.origin==="api"&&<div className="evidence-server-meta"><small>SERVER / {record.status}</small><small>SHA-256: {record.sha256||"Not returned"}</small><small>SHA-1: {record.sha1||"Not returned"}</small><small>MD5: {record.md5||"Not returned"}</small>{verificationResults[record.id]&&<small className={verificationResults[record.id].match?"evidence-verified":"evidence-not-verified"}>LAST CHECK: {verificationResults[record.id].status.toUpperCase()} · {new Date(verificationResults[record.id].checkedAt).toLocaleString("en-GB")}</small>}</div>}
            </div>
            <span>{record.size}</span>
            <span className={record.isDraft?"module-tag tag-amber":record.origin==="api"?"case-status-chip case-status-active":"module-tag"}>{record.status}</span>
            {record.origin==="api"&&session?.api&&<><button type="button" className="secondary-button evidence-verify-button" disabled={verifyingId===record.id||withdrawingEvidenceId!==null} onClick={()=>void verifyEvidence(record.id)}>{verifyingId===record.id?"Verifying…":"Verify integrity"}</button><label className="secondary-button evidence-verify-button" aria-label={"Upload comparison copy for " + record.id}>{comparisonBusyId===record.id?"Comparing…":"Verify re-uploaded copy"}<input type="file" hidden disabled={comparisonBusyId!==null||withdrawingEvidenceId!==null} onChange={(event)=>{const file=event.currentTarget.files?.[0];event.currentTarget.value="";if(file)void verifyComparisonCopy(record.id,file);}} /></label>{comparisonResults[record.id]&&<small className={comparisonResults[record.id].status==="MATCH"?"evidence-verified":"evidence-not-verified"}>COMPARISON COPY: {comparisonResults[record.id].status} · {new Date(comparisonResults[record.id].checkedAt).toLocaleString("en-GB")}</small>}{(session.profile.role==="admin"||session.profile.role==="investigator")&&<button type="button" className="secondary-button evidence-verify-button" disabled={withdrawingEvidenceId!==null} onClick={()=>void withdrawEvidence(record)}>{withdrawingEvidenceId===record.id?"Withdrawing…":"Delete evidence"}</button>}</>}
          </article>)}</div> : <EmptyCaseState title="No evidence registered in this case" detail="Use the evidence intake form to upload to the connected Flask API or prepare a metadata-only demo draft."/>}
          <div className="module-callout"><ShieldCheck size={16}/><div><strong>{session?.mode==="api"?"Server-side integrity verification":"Demo evidence is not integrity verified"}</strong><span>{session?.mode==="api"?"SHA-256 is calculated by the backend at acquisition and rechecked against the stored original. A mismatch, missing original or failed request must be investigated.":"No file is uploaded, hashed or stored by this demo preview. Never enter real evidence in demo mode."}</span></div></div>
        </section>}
{section === "analysis" && <section className="panel case-module-panel">
          <div className="panel-header">
            <div><div className="panel-kicker">FORENSIC PROCESSING <span>03.01</span></div><h2>Artifact examination</h2></div>
            <span className="module-tag">{session?.mode === "api" ? "FLASK PROCESSOR" : "PREVIEW ONLY"}</span>
          </div>
          <div className="case-pipeline">
            {[
              ["01", "Acquire", "Register source material"],
              ["02", "Preserve", "Verify the acquisition digest"],
              ["03", "Extract", "Run a supported deterministic profile"],
              ["04", "Normalise", "Store source-linked artifacts"],
              ["05", "Review", "Investigator validates output"],
            ].map(([number, title, description], index) => (
              <div className={"case-pipeline-step " + (index < 2 && evidenceRecords.length ? "step-ready" : "")} key={number}>
                <span>{number}</span><strong>{title}</strong><small>{description}</small>
              </div>
            ))}
          </div>
          {session?.mode === "api" && session.api ? <>
            <div className="processing-controls">
              <label>
                Evidence item
                <select aria-label="Evidence to process" value={processingEvidenceId} onChange={(event) => setProcessingEvidenceId(event.target.value)} disabled={!apiEvidenceRecords.length || processingBusy}>
                  {apiEvidenceRecords.map((record) => <option key={record.id} value={record.id}>{record.id} · {record.name}</option>)}
                </select>
              </label>
              <label>
                Processing profile
                <select aria-label="Processing profile" value={processingProfile} onChange={(event) => setProcessingProfile(event.target.value as "identify" | "indicators" | "full")} disabled={processingBusy}>
                  <option value="identify">Identify file</option>
                  <option value="indicators">Extract indicators</option>
                  <option value="full">Full supported profile</option>
                </select>
              </label>
              <button type="button" className="button-primary" onClick={() => void executeProcessing()} disabled={!apiEvidenceRecords.length || !processingEvidenceId || processingBusy}>
                {processingBusy ? "Processing…" : "Run forensic processing"}
              </button>
            </div>
            {processingLoading && <div className="module-empty">Loading saved processing runs…</div>}
            {!processingLoading && !apiEvidenceRecords.length && <EmptyCaseState title="No server-acquired evidence" detail="Upload synthetic training evidence through the Evidence tab before starting a processing run." />}
            {processingError && <p className="login-error" role="alert">{processingError}</p>}
            {processingNotice && <div className="module-callout" role="status"><ShieldCheck size={16}/><div><strong>Processing service response</strong><span>{processingNotice}</span></div></div>}
            <div className="processing-history">
              <div className="panel-header"><div><div className="panel-kicker">PERSISTED RUN HISTORY</div><h3>Processing runs</h3></div><span className="module-record-count">{processingRuns.length} RUNS</span></div>
              {processingRuns.length ? <div className="processing-run-list">
                {processingRuns.map((run) => <button type="button" key={run.run_id} className={"processing-run-row " + (selectedProcessingRunId === run.run_id ? "processing-run-selected" : "")} aria-pressed={selectedProcessingRunId === run.run_id} onClick={() => setSelectedProcessingRunId(run.run_id)}>
                  <span><strong>{run.run_id}</strong><small>{run.evidence_id} · {run.profile} · {run.started_at ? new Date(run.started_at).toLocaleString() : "Time unavailable"}</small></span>
                  <span className="module-tag">{run.status.replace(/_/g, " ")}</span>
                  <span className="module-record-count">{run.artifact_count ?? "—"} ARTIFACTS</span>
                </button>)}
              </div> : !processingLoading && <div className="module-empty">No processing runs have been recorded for this case.</div>}
            </div>
            {selectedProcessingRun && <div className="processing-results">
              <div className="panel-header"><div><div className="panel-kicker">RUN DETAIL / {selectedProcessingRun.run_id}</div><h3>Extracted artifacts</h3></div><span className="module-tag">{selectedProcessingRun.status.replace(/_/g, " ")}</span></div>
              <dl className="detail-grid-list">
                <div><dt>Evidence</dt><dd>{selectedProcessingRun.evidence_id}</dd></div>
                <div><dt>Profile</dt><dd>{selectedProcessingRun.profile}</dd></div>
                <div><dt>Processor version</dt><dd>{selectedProcessingRun.tool_version}</dd></div>
                <div><dt>Started by</dt><dd>{selectedProcessingRun.started_by}</dd></div>
                <div><dt>Started</dt><dd>{selectedProcessingRun.started_at ? new Date(selectedProcessingRun.started_at).toLocaleString() : "—"}</dd></div>
                <div><dt>Finished</dt><dd>{selectedProcessingRun.finished_at ? new Date(selectedProcessingRun.finished_at).toLocaleString() : "—"}</dd></div>
              </dl>
              {artifactsLoading ? <div className="module-empty">Loading source-linked artifacts…</div> : processingArtifacts.length ? <div className="processing-artifact-list">
                {processingArtifacts.map((artifact) => {
                  const latitude = typeof artifact.data?.latitude === "number" ? artifact.data.latitude : Number.NaN;
                  const longitude = typeof artifact.data?.longitude === "number" ? artifact.data.longitude : Number.NaN;
                  const hasGps = artifact.type === "gps_coordinate" && Number.isFinite(latitude)
                    && Number.isFinite(longitude) && Math.abs(latitude) <= 90 && Math.abs(longitude) <= 180;
                  const mapUrl = hasGps ? "https://www.google.com/maps?q=" + latitude + "," + longitude : "";
                  return <article className="processing-artifact-row" key={artifact.id}>
                    <div><span className="module-tag">{artifact.type === "metasleuth_assessment" ? "MetaSleuth assessment" : artifact.type === "forensic_indicator" ? "Forensic indicator" : artifact.type.replace(/_/g, " ")}</span><strong>{artifact.value}</strong><small>{artifact.evidence_id} · {artifact.ts || "No parsed timestamp"}{artifact.line_no !== null ? " · line " + artifact.line_no : ""}</small>{artifact.type === "metasleuth_assessment" && <p className="artifact-guidance">Heuristic triage only · {String(artifact.data?.level || "review").toUpperCase()} · {String(artifact.data?.indicator_count ?? 0)} indicators · human review required</p>}{artifact.type === "forensic_indicator" && <p className="artifact-guidance">{artifact.data?.severity ? String(artifact.data.severity).toUpperCase() + " severity · " : ""}{String(artifact.data?.detail || artifact.data?.recommendation || "Review this indicator against the original evidence.")}</p>}{hasGps&&<a className="secondary-button" href={mapUrl} target="_blank" rel="noreferrer">View extracted GPS location on map</a>}</div>
                    <details><summary>Artifact data</summary><pre>{JSON.stringify(artifact.data, null, 2)}</pre></details>
                  </article>;
                })}
              </div> : !artifactsLoading && <div className="module-empty">This run returned no artifacts.</div>}
              {selectedProcessingRun.limitations.length > 0 && <div className="module-callout"><AlertTriangle size={16}/><div><strong>Parser limitations</strong><span>{selectedProcessingRun.limitations.join(" ")}</span></div></div>}
            </div>}
          </> : <>
            <EmptyCaseState title="Processing is available in connected API mode" detail="Demo records cannot be submitted to the forensic processor. Connect to a local Flask API and use synthetic training evidence to exercise this workflow." />
          </>}
          <div className="module-callout"><ShieldCheck size={16}/><div><strong>Investigative aid — not an automated conclusion.</strong><span>The processor combines deterministic parsers with bounded image/EXIF/GPS, PDF, DOCX, audio and video metadata adapters. Unsupported formats and missing native tools are reported as limitations. Provider-assisted AI synthesis is available separately in AI operations and requires source-by-source investigator review.</span></div></div>
        </section>}
        {section === "graph" && <section className="panel case-module-panel"><div className="panel-header"><div><div className="panel-kicker">RELATIONSHIP INTELLIGENCE <span>04.01</span></div><h2>Case relationship map</h2></div><span className="module-record-count">{session?.mode === "api" ? visibleGraphNodes.length + " / " + displayGraphNodes.length + " API NODES" : graphActive ? visibleGraphNodes.length + " / 6 SYNTHETIC NODES" : "NO CASE GRAPH"}</span></div>{session?.mode === "api" && graphLoading ? <div className="module-empty">Loading graph from persisted evidence artifacts…</div> : session?.mode === "api" && graphError ? <p className="login-error" role="alert">{graphError}</p> : graphActive ? <><div className="case-graph-toolbar"><label className="module-search"><Search size={14}/><input aria-label="Search graph nodes" placeholder="Find a node or entity" value={graphQuery} onChange={(event)=>setGraphQuery(event.target.value)}/></label><label className="module-select"><span className="module-kicker">TYPE</span><select aria-label="Filter graph node type" value={graphFilter} onChange={(event)=>setGraphFilter(event.target.value)}><option>All</option><option value="core">Case</option><option value="entity">Entity</option><option value="evidence">Evidence</option><option value="event">Event</option><option value="verified">Integrity</option></select></label><div className="case-graph-controls"><button className="icon-button" aria-label="Zoom out" onClick={()=>setGraphZoom((value)=>Math.max(.65,Number((value-.15).toFixed(2))))} disabled={graphZoom<=.65}><Minus size={15}/></button><span>{Math.round(graphZoom*100)}%</span><button className="icon-button" aria-label="Zoom in" onClick={()=>setGraphZoom((value)=>Math.min(1.6,Number((value+.15).toFixed(2))))} disabled={graphZoom>=1.6}><Plus size={15}/></button><button className="icon-button" aria-label="Reset zoom" onClick={()=>setGraphZoom(1)}><RotateCcw size={14}/></button></div></div><div className="case-graph-explorer"><div className="case-graph-stage"><div className="network-grid"/><div className="case-graph-viewport" style={{transform:"scale("+graphZoom+")"}}><svg viewBox="0 0 100 100" preserveAspectRatio="none">{displayGraphEdges.filter(([from,to])=>visibleNodeIds.has(from)&&visibleNodeIds.has(to)).map(([from,to])=>{const a=displayGraphNodes.find((node)=>node.id===from);const b=displayGraphNodes.find((node)=>node.id===to);return a&&b?<line key={from+"-"+to} x1={a.x} y1={a.y} x2={b.x} y2={b.y}/>:null;})}</svg>{visibleGraphNodes.map((node,index)=><motion.button type="button" key={node.id} className={"case-graph-node graph-node-"+node.kind+(selectedNodeId===node.id?" graph-node-selected":"")} style={{left:node.x+"%",top:node.y+"%"}} onClick={()=>setSelectedNodeId(node.id)} initial={reducedMotion?false:{opacity:0,scale:.4}} animate={{opacity:1,scale:1}} transition={{delay:reducedMotion?0:index*.06,type:"spring",stiffness:150}} aria-pressed={selectedNodeId===node.id}><i/><span>{node.label}</span></motion.button>)}</div>{visibleGraphNodes.length===0&&<div className="case-graph-empty">No nodes match this filter.</div>}<span className="graph-canvas-caption">SAMPLE CASE GRAPH · SELECT A NODE</span></div><aside className="case-graph-inspector"><span className="module-kicker">NODE INSPECTOR</span><div className={"case-graph-inspector-icon graph-node-"+selectedGraphNode.kind}><Network size={18}/></div><strong>{selectedGraphNode.label}</strong><small>NODE / {selectedGraphNode.id.toUpperCase()}</small><dl className="detail-grid-list"><div><dt>Type</dt><dd>{selectedGraphNode.kind}</dd></div><div><dt>Position</dt><dd>{selectedGraphNode.x}, {selectedGraphNode.y}</dd></div><div><dt>Node type</dt><dd>{session?.mode === "api" ? (selectedGraphNode as {type?:string}).type ?? selectedGraphNode.kind : selectedGraphNode.kind}</dd></div><div><dt>Provenance</dt><dd>{session?.mode === "api" ? "Persisted processing artifacts; exact indicator matches only" : "Synthetic relationship fixture"}</dd></div></dl><p>{session?.mode === "api" ? "Edges indicate an exact indicator occurrence in an evidence item; they do not establish attribution or causation." : "Sample relationship data only. A production node must link to source evidence and its processing run."}</p></aside></div></> : <EmptyCaseState title="No relationship graph for this case" detail="Graph nodes will be created from normalised artifacts and must retain source provenance."/>}{session?.mode === "api" && <section className="panel case-module-panel" aria-labelledby="correlation-panel-title">
            <div className="panel-header"><div><div className="panel-kicker">INVESTIGATION INTELLIGENCE</div><h2 id="correlation-panel-title">Cross-evidence correlations</h2></div><span className="module-record-count">{correlationLoading ? "CHECKING" : correlationFindings.length + " REVIEW LEADS"}</span></div>
            {correlationLoading ? <p role="status">Comparing normalized indicators across active evidence…</p>
              : correlationError ? <p className="login-error" role="alert">{correlationError}</p>
              : correlationFindings.length ? correlationFindings.map((finding,index) => {
                const details = finding.details && typeof finding.details === "object" ? finding.details as Record<string,unknown> : {};
                return <article className="processing-artifact-row" key={String(finding.finding_id ?? finding.id ?? index)}>
                  <div><span className="module-tag">REQUIRES REVIEW · {String(finding.method ?? "correlation")}</span>
                    <strong>{String(details.indicator_type ?? "Shared indicator")}: {String(details.normalized_value ?? finding.title ?? "Normalized match")}</strong>
                    <p>{String(finding.summary ?? "The same normalized indicator occurs in multiple evidence items. Verify each original source before drawing conclusions.")}</p>
                    <small>Evidence: {Array.isArray(finding.evidence_refs) ? (finding.evidence_refs as string[]).join(" · ") : "Source references unavailable"}</small>
                    {Array.isArray(details.original_values) && <p className="artifact-guidance">Original observations: {(details.original_values as string[]).join(" | ")}</p>}
                  </div><details><summary>Occurrences and limitations</summary><pre>{JSON.stringify({occurrences:details.occurrences,limitations:finding.limitations},null,2)}</pre></details>
                </article>;
              }) : <p>No cross-evidence indicator matches are currently available.</p>}
          </section>}
          <div className="module-callout"><Network size={16}/><div><strong>Graph relationships require source review.</strong><span>Shared indicators are investigative leads, not proof of attribution or causation.</span></div></div></section>}
        {section === "timeline" && <section className="panel case-module-panel">
          <div className="panel-header"><div><div className="panel-kicker">CHRONOLOGY <span>05.01</span></div><h2>Case event timeline</h2></div><span className="module-record-count">{visibleTimelineEvents.length} / {timelineEvents.length} {session?.mode === "api" ? "PARSED EVENTS" : "SAMPLE EVENTS"}</span></div>
          {session?.mode === "api" && apiTimelineLoading ? <div className="module-empty">Loading parsed events from completed processing runs…</div> : session?.mode === "api" && apiTimelineError ? <p className="login-error" role="alert">{apiTimelineError}</p> : timelineEvents.length ? <>
            <div className="case-timeline-toolbar">
              <label className="module-search"><Search size={14}/><input value={timelineQuery} onChange={(event)=>setTimelineQuery(event.target.value)} placeholder="Search this case's events" aria-label="Search this case's timeline"/></label>
              <label className="module-select"><span className="module-kicker">TYPE</span><select aria-label="Filter case timeline by type" value={timelineFilter} onChange={(event)=>setTimelineFilter(event.target.value)}><option>All</option>{session?.mode === "api" ? <option>Parsed event</option> : <><option>Case</option><option>Evidence</option><option>Integrity</option><option>Review</option></>}</select></label>
            </div>
            <div className="case-timeline-browser">
              <div className="timeline-list">{visibleTimelineEvents.map((event)=><button type="button" className={"case-timeline-row "+(selectedTimelineEvent?.id===event.id?"case-timeline-row-active":"")} key={event.id} onClick={()=>setSelectedTimelineId(event.id)} aria-pressed={selectedTimelineEvent?.id===event.id}>
                <span className="timeline-date"><strong>{event.time}</strong><small>{event.date}</small></span>
                <span className="case-timeline-row-content"><strong>{event.title}</strong><small>{event.source}</small><span className="module-tag">{event.kind}</span></span>
                <ChevronRight size={14}/>
              </button>)}{!visibleTimelineEvents.length&&<div className="module-empty">No case events match these filters.</div>}</div>
              <aside className="case-timeline-inspector" aria-live="polite">{selectedTimelineEvent?<><span className="module-kicker">EVENT / {selectedTimelineEvent.id}</span><h3>{selectedTimelineEvent.title}</h3><dl className="detail-grid-list"><div><dt>Date shown</dt><dd>{selectedTimelineEvent.date}</dd></div><div><dt>Time shown</dt><dd>{selectedTimelineEvent.time}</dd></div><div><dt>Event type</dt><dd>{selectedTimelineEvent.kind}</dd></div><div><dt>Source</dt><dd>{selectedTimelineEvent.source}</dd></div><div><dt>Actor</dt><dd>{selectedTimelineEvent.actor || (session?.mode === "api" ? "Not supplied by parser" : "Demo investigator")}</dd></div><div><dt>Provenance</dt><dd>{session?.mode === "api" ? "Completed parser run" : "Synthetic fixture"}</dd></div>{session?.mode === "api" && apiTimelineEvents.find((event) => event.id === selectedTimelineEvent.id) && <><div><dt>Evidence digest</dt><dd>{apiTimelineEvents.find((event) => event.id === selectedTimelineEvent.id)?.evidence_sha256 || "Not supplied"}</dd></div><div><dt>Processing run</dt><dd>{apiTimelineEvents.find((event) => event.id === selectedTimelineEvent.id)?.run_id}</dd></div><div><dt>Source line</dt><dd>{apiTimelineEvents.find((event) => event.id === selectedTimelineEvent.id)?.line_no ?? "Not available"}</dd></div><div><dt>Timestamp assumptions</dt><dd>{JSON.stringify(apiTimelineEvents.find((event) => event.id === selectedTimelineEvent.id)?.assumptions ?? {})}</dd></div></>}</dl><p>{session?.mode === "api" ? "Parser-derived UTC event. Validate the source file and timestamp assumptions before relying on chronology." : "Timezone reconciliation has not been performed. This is not a parsed or authoritative event."}</p></>:<div className="module-empty">Select an event to inspect its sample context.</div>}</aside>
            </div>
            {session?.mode === "api" && timelinePages > 1 && <nav className="module-modal-actions" aria-label="Timeline result pages"><span className="module-footnote">Showing page {timelinePage} of {timelinePages} · {timelineTotal} parsed events</span><button type="button" className="secondary-button" disabled={timelinePage <= 1 || apiTimelineLoading} onClick={()=>setTimelinePage((page)=>Math.max(1,page-1))}>Previous timeline</button><button type="button" className="secondary-button" disabled={timelinePage >= timelinePages || apiTimelineLoading} onClick={()=>setTimelinePage((page)=>Math.min(timelinePages,page+1))}>Next timeline</button></nav>}
          </> : <EmptyCaseState title="No timeline events for this case" detail="Events will be added from case activity and parsed artifacts after backend integration."/>}
          {session?.mode === "api" && <section className="panel case-module-panel" aria-labelledby="timeline-conflict-title">
            <div className="panel-header"><div><div className="panel-kicker">CHRONOLOGY INTELLIGENCE</div><h2 id="timeline-conflict-title">Timestamp conflict review</h2></div>
              <span className="module-record-count">{timelineAnalysisLoading ? "CHECKING" : Array.isArray(timelineAnalysis?.timestamp_collisions) ? (timelineAnalysis!.timestamp_collisions as unknown[]).length + " REVIEW LEADS" : "ANALYSIS"}</span></div>
            {timelineAnalysisLoading ? <p role="status">Checking parsed events and timestamp assumptions…</p>
              : timelineAnalysisError ? <p className="login-error" role="alert">{timelineAnalysisError}</p>
              : timelineAnalysis ? <>
                <p>{String(timelineAnalysis.event_count)} parsed events · {String(timelineAnalysis.assumption_count ?? 0)} timestamp assumptions.</p>
                {(timelineAnalysis.timestamp_collisions as Array<Record<string,unknown>>).length
                  ? (timelineAnalysis.timestamp_collisions as Array<Record<string,unknown>>).map((collision) => <article className="processing-artifact-row" key={String(collision.event_id)}>
                    <div><span className="module-tag">REQUIRES REVIEW · {String(collision.event_id)}</span><strong>{String(collision.timestamp)}</strong>
                      {Array.isArray(collision.occurrences) && (collision.occurrences as Array<Record<string,unknown>>).map((occurrence,index) => <p className="artifact-guidance" key={String(occurrence.evidence_id)+String(occurrence.run_id)+index}>
                        {String(occurrence.description)} · {String(occurrence.source_file)} · {String(occurrence.evidence_id)} · line {String(occurrence.line_no ?? "n/a")} · run {String(occurrence.run_id)} · SHA-256 {String(occurrence.evidence_sha256)}
                      </p>)}
                    </div><details><summary>Review limitations</summary><ul>{Array.isArray(collision.limitations) && (collision.limitations as string[]).map((item) => <li key={item}>{item}</li>)}</ul></details>
                  </article>) : <p>No divergent same-time observations were detected.</p>}
                <p className="artifact-guidance">{(timelineAnalysis.limitations as string[]).join(" ")}</p>
              </> : null}
          </section>}
          <div className="module-callout"><Clock3 size={16}/><div><strong>{session?.mode === "api" ? "Parser-derived UTC chronology." : "Timezone reconciliation is not implemented."}</strong><span>{session?.mode === "api" ? "Only log events from each evidence item’s latest completed run are shown. Original timestamp assumptions and source references are retained above." : "All displayed timestamps are static examples; production events must retain source record references and timezone assumptions."}</span></div></div>
        </section>}
{section === "agents" && <section className="panel case-module-panel">
          <div className="panel-header"><div><div className="panel-kicker">AI-ASSISTED INVESTIGATION <span>06.01</span></div><h2>Case agent operations</h2></div><span className="module-record-count">{agentTasks.length} PERSISTED TASKS</span></div>
          {session?.mode === "api" ? <>
            <div className="agent-module-grid">{agentRoles.map(([id,name,role],index)=><article className="agent-module-card" key={id}><div className="agent-module-icon">{index===0?<ScanSearch size={18}/>:index===1?<GitBranch size={18}/>:index===2?<CalendarClock size={18}/>:<Bot size={18}/>}</div><span className="module-kicker">{id}</span><strong>{name}</strong><span>{role}</span><span className="module-tag">SERVER TASK</span></article>)}</div>
            <div className="case-agent-builder">
              <div className="module-panel-head"><div><span className="module-kicker">SERVER-BACKED TASK EXECUTION</span><h2>Run an investigation agent</h2></div><span className="module-tag">API CONNECTED</span></div>
              <label className="case-agent-objective">Agent task<select value={agentId} onChange={(event)=>setAgentId(event.target.value as typeof agentId)}><option value="evidence_inventory">Evidence inventory</option><option value="artifact_review">Artifact review</option><option value="timeline_review">Timeline review</option><option value="correlation_review">Correlation review</option><option value="historical_review">Historical review</option></select></label>
              <label className="case-agent-objective">Task objective<textarea rows={3} maxLength={600} value={agentObjective} onChange={(event)=>setAgentObjective(event.target.value)} placeholder="Describe a bounded, verifiable task for this case."/></label>
              <div className="module-callout"><LockKeyhole size={16}/><div><strong>Evidence-scoped execution.</strong><span>Only server-registered evidence is in scope. Agent output is advisory and must be checked against source material before becoming a finding.</span></div></div>
              <div className="module-modal-actions"><button type="button" className="button-primary" disabled={!agentObjective.trim()||!apiEvidenceRecords.length||agentBusy} onClick={()=>void executeCaseAgent()}>{agentBusy?"Submitting agent task…":"Run agent task"}</button><span className="module-record-count">{apiEvidenceRecords.length} API evidence item(s)</span></div>
              {agentError&&<p className="login-error" role="alert">{agentError}</p>}
              {agentNotice&&<p className="module-success" role="status">{agentNotice}</p>}
              {!apiEvidenceRecords.length&&<p className="module-footnote">Upload or register evidence through the connected API before agent execution is enabled.</p>}
            </div>
            <div className="case-agent-builder">
              <div className="module-panel-head"><div><span className="module-kicker">PROVIDER-ASSISTED CASE SYNTHESIS</span><h2>Run cited AI analysis</h2></div><span className="module-tag">READ-ONLY</span></div>
              <p className="case-module-intro">Uses extracted metadata and source-linked artifact summaries, not original evidence bytes. Configure an HTTPS LLM provider or a local Ollama model on the Flask server. Provider output is advisory and must be checked against the cited source artifacts.</p>
              <div className="module-modal-actions"><button type="button" className="button-primary" disabled={!apiEvidenceRecords.length||llmBusy} onClick={()=>void executeLLMSynthesis()}>{llmBusy?"Running cited AI analysis…":"Run cited AI analysis"}</button><span className="module-record-count">SOURCE-REFERENCED</span></div>
              {llmError&&<p className="login-error" role="alert">{llmError}</p>}
              {llmNotice&&<p className="module-success" role="status">{llmNotice}</p>}
            </div>
            <div className="case-agent-builder"><div className="module-panel-head"><div><span className="module-kicker">PERSISTED EXECUTION HISTORY</span><h2>Agent tasks and results</h2></div><span className="module-record-count">{agentTasks.length} TASK(S)</span></div>
              {agentLoading?<div className="module-empty">Loading persisted agent tasks…</div>:agentTasks.length===0?<EmptyCaseState title="No agent tasks recorded" detail="Agent executions submitted for this case will appear here after the backend persists them."/>:
                <div className="module-record-list">{agentTasks.map((task,index)=>{const taskId=String(task.task_id??task.id??index);const status=String(task.status??"unknown");const output=task.result??task.output??task.artifacts??null;const suggestion=extractAgentFinding(task);return <article className="module-callout" key={taskId}><Bot size={16}/><div><strong>{String(task.agent_id??task.agent??"Investigation agent")} · {status}</strong><span>{String(task.objective??"No objective returned")}</span>{suggestion&&<button type="button" className="secondary-button" onClick={()=>prepareFindingFromAgent(task)}>Prepare source-linked finding draft</button>}<details><summary>Inspect persisted task result and provenance</summary><pre className="agent-result-json">{JSON.stringify({task_id:taskId,status,created_at:task.created_at??task.started_at??null,completed_at:task.completed_at??null,result:output,provenance:task.provenance??task.metadata??null},null,2)}</pre></details></div></article>;})}</div>}
            </div>
          </> : <div className="case-agent-builder"><div className="module-panel-head"><div><span className="module-kicker">DEMO MODE</span><h2>Prepare an agent request</h2></div><span className="module-tag tag-amber">Preview only</span></div><label className="case-agent-objective">Task objective<textarea rows={3} maxLength={600} value={agentObjective} onChange={(event)=>{setAgentObjective(event.target.value);setAgentPreviewReady(false);}} placeholder="Describe a bounded task for this case."/></label><div className="module-callout"><LockKeyhole size={16}/><div><strong>Demo execution is disabled.</strong><span>Connect to the backend to submit agent tasks and retrieve persisted results.</span></div></div><div className="module-modal-actions"><button type="button" className="button-primary" disabled={!agentObjective.trim()} onClick={()=>setAgentPreviewReady(true)}>Build local task specification</button><span className="module-record-count">CASE {item.id}</span></div>{agentPreviewReady&&<div className="agent-task-preview"><p>{agentObjective}</p><span className="module-tag tag-amber">Not executed</span></div>}</div>}
          <div className="module-callout"><Bot size={16}/><div><strong>Investigator oversight remains mandatory.</strong><span>Every result must include task inputs, model/tool provenance, source references and a review decision.</span></div></div>
        </section>}
{section === "findings" && <section className="panel case-module-panel">
          <div className="panel-header"><div><div className="panel-kicker">SOURCE-LINKED CONCLUSIONS <span>07.01</span></div><h2>Investigator findings</h2></div><span className="module-record-count">{session?.mode === "api" ? "BACKEND WORKFLOW" : "DEMO ONLY"}</span></div>
          {session?.mode === "api" && session.api ? <>
            <p className="case-module-intro">Create a draft only when it is tied to evidence in this case. Submission requests an independent reviewer decision; it does not approve the finding.</p>
            <div className="case-report-builder">
              <label className="report-preparation-note">Finding title<input maxLength={200} value={findingTitle} onChange={(event)=>setFindingTitle(event.target.value)} /></label>
              <label className="report-preparation-note">Statement<textarea rows={4} maxLength={10000} value={findingStatement} onChange={(event)=>setFindingStatement(event.target.value)} /></label>
              <label className="report-preparation-note">Confidence<select value={findingConfidence} onChange={(event)=>setFindingConfidence(event.target.value as typeof findingConfidence)}><option value="undetermined">Undetermined</option><option value="low">Low</option><option value="moderate">Moderate</option><option value="high">High</option></select></label>
              <label className="report-preparation-note">Source evidence<select value={findingSourceId} onChange={(event)=>{setFindingSourceId(event.target.value);setFindingSourceArtifactId(undefined);}}><option value="">Select evidence…</option>{apiEvidenceRecords.map((record)=><option key={record.id} value={record.id}>{record.id} · {record.name}</option>)}</select></label>
              <label className="report-preparation-note">Source rationale<input maxLength={2000} value={findingRationale} onChange={(event)=>setFindingRationale(event.target.value)} placeholder="Explain exactly what this source supports."/></label>
              <label className="report-preparation-note">Limitations (one per line)<textarea rows={3} maxLength={4000} value={findingLimitations} onChange={(event)=>setFindingLimitations(event.target.value)} placeholder="Record uncertainty, gaps, alternative explanations and verification still required."/></label>
              <div className="module-modal-actions">{editingFindingId&&<button type="button" className="secondary-button" disabled={findingBusy} onClick={()=>{setEditingFindingId(null);setFindingTitle("");setFindingStatement("");setFindingRationale("");setFindingSourceId("");setFindingSourceArtifactId(undefined);}}>Cancel revision</button>}<button type="button" className="button-primary" disabled={findingBusy||!findingTitle.trim()||!findingStatement.trim()||!findingSourceId||!findingRationale.trim()} onClick={()=>void (editingFindingId?saveFindingRevision():createServerFinding())}>{findingBusy?"Saving…":editingFindingId?"Save revised draft":"Save source-linked finding draft"}</button></div>
            </div>
            {findingError&&<p className="login-error" role="alert">{findingError}</p>}
            {findingNotice&&<p className="report-preview-status" role="status">{findingNotice}</p>}
            {findingRecords.length ? <div className="module-record-list">{findingRecords.map((finding)=><article className="case-record-placeholder" key={finding.finding_id}><span className="module-kicker">{finding.finding_id} · {finding.status.toUpperCase()}</span><strong>{finding.title}</strong><p>{finding.statement}</p><p>Confidence: {finding.confidence} · Sources: {finding.sources.map((source)=>source.evidence_id).join(", ")}</p>{finding.status==="draft"&&(session.profile.role==="investigator"||session.profile.role==="admin")&&<button type="button" className="secondary-button" disabled={findingBusy} onClick={()=>void submitServerFinding(finding.finding_id)}>Submit for reviewer decision</button>}{finding.status==="needs_revision"&&(session.profile.role==="investigator"||session.profile.role==="admin")&&<button type="button" className="secondary-button" disabled={findingBusy} onClick={()=>beginFindingRevision(finding)}>Revise finding</button>}{finding.status==="submitted"&&(session.profile.role==="reviewer"||session.profile.role==="admin")&&<><label className="report-preparation-note">Reviewer rationale (required)<textarea rows={3} maxLength={1200} value={reviewerDecisionNote} onChange={(event)=>setReviewerDecisionNote(event.target.value)} placeholder="Explain the source checks, reasoning, limitations or required corrections."/><span className="module-footnote">{reviewerDecisionNote.trim().length}/1200 characters · minimum 12</span></label><div className="module-modal-actions"><button type="button" className="secondary-button" disabled={findingBusy||reviewerDecisionNote.trim().length<12} onClick={()=>void reviewServerFinding(finding.finding_id,"accepted")}>Accept</button><button type="button" className="secondary-button" disabled={findingBusy||reviewerDecisionNote.trim().length<12} onClick={()=>void reviewServerFinding(finding.finding_id,"needs_revision")}>Needs revision</button><button type="button" className="secondary-button" disabled={findingBusy||reviewerDecisionNote.trim().length<12} onClick={()=>void reviewServerFinding(finding.finding_id,"rejected")}>Reject</button></div></>}</article>)}</div> : <EmptyCaseState title="No persisted findings" detail="Create a source-linked draft above. Accepted findings can be included in generated report snapshots."/>}
            {findingTotal > 25 && <nav className="module-modal-actions" aria-label="Finding result pages"><span className="module-footnote">Showing page {findingPage} of {findingPages} · {findingTotal} findings</span><button type="button" className="secondary-button" disabled={findingPage <= 1} onClick={()=>setFindingPage((page)=>Math.max(1,page-1))}>Previous findings</button><button type="button" className="secondary-button" disabled={findingPage >= findingPages} onClick={()=>setFindingPage((page)=>Math.min(findingPages,page+1))}>Next findings</button></nav>}
          </> : <div className="module-callout"><LockKeyhole size={16}/><div><strong>Demo records are not findings.</strong><span>Sign in to the Flask API to create persisted, source-linked drafts and submit them for reviewer decisions. Demo preparation does not create approvals or audit events.</span></div></div>}
        </section>}
{section === "reports" && <section className="panel case-module-panel">
          <div className="panel-header"><div><div className="panel-kicker">CASE DOCUMENTS <span>08.01</span></div><h2>Investigation reports</h2></div><span className="module-record-count">{session?.mode === "api" ? "SERVER REPORTS" : "DEMO OUTLINE"}</span></div>
          {session?.mode === "api" && session.api ? <>
            <p className="case-module-intro">Generate an immutable report snapshot from persisted case metadata, the evidence register and reviewer-accepted findings. Drafts are unsigned and do not certify forensic conclusions.</p>
            <label className="report-preparation-note">Report title<input value={reportTitle} maxLength={200} onChange={(event)=>setReportTitle(event.target.value)} /></label>
            <div className="module-modal-actions"><button type="button" className="button-primary" disabled={reportBusy || !reportTitle.trim()} onClick={()=>void generateServerReport()}>{reportBusy?"Working…":"Generate server report snapshot"}</button><span className="module-record-count">{serverReports.length} SAVED REPORTS</span></div>
            {reportError&&<p className="login-error" role="alert">{reportError}</p>}
            {reportNotice&&<p className="report-preview-status" role="status">{reportNotice}</p>}
            {serverReports.length ? <div className="module-record-list">{serverReports.map((report)=><article className="case-record-placeholder" key={report.report_id}><span className="module-kicker">{report.report_id} · VERSION {report.version}</span><strong>{report.title}</strong><p>Generated {report.created_at} · Unsigned snapshot</p><div className="module-modal-actions">{(["pdf","docx","md","json"] as const).map((format)=><button type="button" className="secondary-button" key={format} disabled={reportBusy} onClick={()=>void downloadServerReport(report.report_id,format)}>Export {format.toUpperCase()}</button>)}</div></article>)}</div> : <EmptyCaseState title="No server reports yet" detail="Generate a snapshot after reviewing the evidence register and accepted findings."/>}
            {reportTotal > 25 && <nav className="module-modal-actions" aria-label="Report result pages"><span className="module-footnote">Showing page {reportPage} of {reportPages} · {reportTotal} reports</span><button type="button" className="secondary-button" disabled={reportPage <= 1} onClick={()=>setReportPage((page)=>Math.max(1,page-1))}>Previous reports</button><button type="button" className="secondary-button" disabled={reportPage >= reportPages} onClick={()=>setReportPage((page)=>Math.min(reportPages,page+1))}>Next reports</button></nav>}
          </> : <>
            <article className="case-record-placeholder"><span className="module-kicker">LOCAL DEMO · DRAFT OUTLINE</span><strong>Sample report outline</strong><p>No official report has been generated, signed or exported from demo data.</p></article>
            <div className="case-report-builder">
              <span className="module-kicker">REPORT OUTLINE CONTENTS</span>
              <div className="report-section-checks">{["Case scope","Evidence register","Analysis and timeline","Investigator-reviewed findings","Methodology and limitations","Source reference appendix"].map((label)=><label key={label}><input type="checkbox" checked={reportSections.includes(label)} onChange={(event)=>{setReportSections((current)=>event.target.checked?[...current,label]:current.filter((value)=>value!==label));setReportPreviewReady(false);}}/><span>{label}</span></label>)}</div>
              <label className="report-preparation-note">Preparation note<textarea rows={3} maxLength={500} value={reportNote} onChange={(event)=>{setReportNote(event.target.value);setReportPreviewReady(false);}} placeholder="Add a note for the eventual report author."/></label>
              <div className="module-modal-actions"><button type="button" className="button-primary" disabled={!reportSections.length} onClick={()=>setReportPreviewReady(true)}>Build local draft preview</button><button type="button" className="secondary-button" disabled={!reportPreviewReady} onClick={()=>{
                const preview=["TRACE-DF · DRAFT REPORT PREVIEW","Case: "+item.id,"","INCLUDED SECTIONS",...reportSections.map((value,index)=>String(index+1).padStart(2,"0")+" / "+value),"","PREPARATION NOTE",reportNote.trim()||"None supplied.","","DRAFT ONLY — NOT GENERATED FROM CASE EVIDENCE OR AN OFFICIAL FORENSIC REPORT."].join("\\n");
                const blob=new Blob([preview],{type:"text/plain;charset=utf-8"});
                const url=window.URL.createObjectURL(blob);
                const anchor=document.createElement("a");anchor.href=url;anchor.download=item.id.toLowerCase()+"-trace-df-draft-preview.txt";document.body.appendChild(anchor);anchor.click();anchor.remove();window.URL.revokeObjectURL(url);
              }}>Export text preview</button></div>
              {reportPreviewReady&&<p className="report-preview-status" role="status">Local sample outline only. It contains no verified evidence or findings.</p>}
            </div>
          </>}
        </section>}
{section === "custody" && <section className="panel case-module-panel">
          <div className="panel-header"><div><div className="panel-kicker">EVIDENCE PROVENANCE <span>09.01</span></div><h2>Chain of custody</h2></div><ShieldCheck size={18}/></div>
          {session?.mode !== "api" ? <EmptyCaseState title="Demo custody preview only" detail="Synthetic demo records do not create authoritative custody events. Connect to the backend to inspect server-recorded evidence handling."/> :
            <>
              {session.profile.role === "admin" && <div className="module-callout"><ShieldCheck size={16}/><div><strong>{custodyVerificationLoading ? "Verifying append-only custody chain…" : custodyVerification ? custodyVerification.valid ? "Custody hash chain verified" : "Custody hash-chain integrity failure" : "Custody chain verification unavailable"}</strong><span>{custodyVerificationError || (custodyVerification ? (custodyVerification.events_checked + " events checked" + (custodyVerification.valid ? "; no broken link detected." : "; first invalid event ID: " + custodyVerification.first_invalid_event_id + ".")) : "The administrator verification endpoint checks the global custody event chain, not only this case.")}</span></div></div>}
              {custodyLoading ? <div className="module-empty">Loading server-recorded custody history for this case…</div> :
                custodyError ? <p className="login-error" role="alert">{custodyError}</p> :
                custodyEvents.length ? <div className="audit-browser-grid"><div className="audit-list">{custodyEvents.map((event,index) => {
                  const details = event.details && typeof event.details === "object" ? event.details as Record<string,unknown> : {};
                  const eventId = String(event.id ?? index);
                  const timestamp = typeof event.ts === "string" ? event.ts : "Timestamp unavailable";
                  const parsed = new Date(timestamp);
                  const displayTime = Number.isNaN(parsed.getTime()) ? timestamp : parsed.toLocaleString("en-GB",{timeZone:"UTC",timeZoneName:"short"});
                  return <article className="audit-row" key={eventId}>
                    <div className="audit-icon"><ShieldCheck size={16}/></div>
                    <div className="audit-main"><strong>{String(event.action ?? "Unknown action").replace(/_/g," ")}</strong><span>{String(event.evidence_id ?? "Unknown evidence")} · event #{eventId}</span></div>
                    <div className="audit-meta"><span>{String(event.actor ?? "Unknown actor")}</span><time>{displayTime}</time></div>
                    <details className="custody-event-details"><summary>Inspect hashes and event details</summary><dl className="detail-grid-list">
                      <div><dt>Previous hash</dt><dd>{String(event.prev_hash ?? "Not supplied")}</dd></div><div><dt>Event hash</dt><dd>{String(event.event_hash ?? "Not supplied")}</dd></div><div><dt>Details</dt><dd><code>{JSON.stringify(details)}</code></dd></div>
                    </dl></details>
                  </article>;
                })}</div></div> : <EmptyCaseState title="No custody events for this case" detail="The connected API returned no server-recorded custody events for the evidence currently registered in this case."/>}
              <div className="module-callout"><LockKeyhole size={16}/><div><strong>Read-only custody history.</strong><span>Events are retrieved from the backend per evidence item. The administrator integrity check covers the complete global chain; an intact hash chain does not independently prove acquisition accuracy or source authenticity.</span></div></div>
            </>}
        </section>}
        {section === "audit" && <section className="panel case-module-panel">
          <div className="panel-header"><div><div className="panel-kicker">CASE HISTORY <span>10.01</span></div><h2>Case audit log</h2></div><FileClock size={18}/></div>
          {events.length ? <>
            <label className="module-search case-audit-search"><Search size={14}/><input value={auditQuery} onChange={(event)=>setAuditQuery(event.target.value)} placeholder="Search this case's activity" aria-label="Search case audit events"/></label>
            <div className="audit-browser-grid">
              <div className="audit-list">{visibleAuditEvents.map((event)=><button type="button" key={event.id} className={"audit-row audit-row-button "+(selectedAuditEvent?.id===event.id?"audit-row-selected":"")} aria-pressed={selectedAuditEvent?.id===event.id} onClick={()=>setSelectedAuditId(event.id)}><div className="audit-icon"><Clock3 size={16}/></div><div className="audit-main"><strong>{event.title}</strong><span>{event.id} · {event.source}</span></div><div className="audit-meta"><span>{event.actor || (session?.mode === "api" ? "API actor unavailable" : "DEMO ACTOR")}</span><time>{event.date} · {event.time}</time></div></button>)}{!visibleAuditEvents.length&&<div className="module-empty">No case activity matches this search.</div>}</div>
              <aside className="audit-inspector" aria-live="polite">{selectedAuditEvent?<><span className="module-kicker">EVENT DETAIL / {selectedAuditEvent.id}</span><h3>{selectedAuditEvent.title}</h3><dl className="detail-grid-list"><div><dt>Displayed time</dt><dd>{selectedAuditEvent.date} · {selectedAuditEvent.time}</dd></div><div><dt>Source reference</dt><dd>{selectedAuditEvent.source}</dd></div><div><dt>Actor</dt><dd>{selectedAuditEvent.actor || (session?.mode === "api" ? "Not returned by API" : "Demo investigator")}</dd></div><div><dt>Provenance</dt><dd>{session?.mode === "api" ? "Flask case activity" : "Synthetic case event"}</dd></div></dl></>:<div className="module-empty">Choose a case activity record to inspect.</div>}</aside>
            </div>
          </> : <EmptyCaseState title="No case activity recorded" detail="Authoritative audit records will be supplied by the backend. This panel does not create audit events."/>}
          <div className="module-callout"><LockKeyhole size={16}/><div><strong>{session?.mode === "api" ? "Server-recorded case activity." : "This is not an authoritative audit log."}</strong><span>{session?.mode === "api" ? "Activity is read from the authenticated case activity endpoint. It is separate from the evidence custody hash chain and may not include every security event." : "Server-side actor identity, trusted timestamps, request context and append-only history are still required."}</span></div></div>
        </section>}
{showEvidenceForm && <div className="module-modal-backdrop" onMouseDown={(event)=>{if(event.target===event.currentTarget&&!uploadBusy)clearUploadForm();}}>
        <form ref={evidenceDialogRef} tabIndex={-1} className="module-modal evidence-draft-modal" role="dialog" aria-modal="true" aria-labelledby="evidence-draft-title" onSubmit={submitEvidenceDraft}>
          <div className="module-modal-head"><div><span className="module-kicker">{session?.mode==="api"?"EVIDENCE ACQUISITION / CONNECTED API":"EVIDENCE INTAKE / LOCAL PREVIEW"}</span><h2 id="evidence-draft-title">{session?.mode==="api"?"Upload evidence":"Register evidence metadata"}</h2></div><button type="button" className="icon-button" onClick={clearUploadForm} disabled={uploadBusy} aria-label="Close"><span aria-hidden="true">×</span></button></div>
          {session?.mode==="api" ? <>
            <div className="evidence-draft-warning"><ShieldCheck size={16}/><span><strong>Connected server acquisition.</strong> The selected file will be sent to the Flask quarantine endpoint. The server calculates SHA-256 and records acquisition/custody events. Maximum request size in the current backend: 512 MiB.</span></div>
            <label>Evidence classification<select value={evidenceType} onChange={(event)=>setEvidenceType(event.target.value)}><option>Disk image</option><option>Memory image</option><option>Mobile extraction</option><option>Network capture</option><option>Log / structured data</option><option>Document / media</option><option>Other</option></select></label>
            <label className="connected-file-dropzone" htmlFor="evidence-api-file"><Upload size={22}/><strong>{selectedFile?selectedFile.name:"Choose evidence file"}</strong><span>{selectedFile?formatFileSize(selectedFile.size):"Select a file for authenticated server-side acquisition"}</span><input id="evidence-api-file" type="file" onChange={(event)=>setSelectedFile(event.target.files?.[0]??null)}/></label>
            <p className="evidence-file-note">Do not upload real evidence until the backend has passed the agreed security review and you are using an approved environment. This connected route is a development integration.</p>
          </> : <>
            <div className="evidence-draft-warning"><ShieldCheck size={16}/><span><strong>Metadata-only demo draft.</strong> The selected file bytes are not read, copied or sent anywhere. Only its name and size are shown. Do not select real evidence.</span></div>
            <label>Evidence name<input required maxLength={120} value={evidenceName} onChange={(event)=>setEvidenceName(event.target.value)} placeholder="e.g. workstation-memory-image"/></label>
            <label>Evidence type<select value={evidenceType} onChange={(event)=>setEvidenceType(event.target.value)}><option>Disk image</option><option>Memory image</option><option>Mobile extraction</option><option>Network capture</option><option>Log / structured data</option><option>Document / media</option><option>Other</option></select></label>
            <label>Source / acquisition location<input required maxLength={160} value={evidenceSource} onChange={(event)=>setEvidenceSource(event.target.value)} placeholder="e.g. Examiner-provided training sample"/></label>
            <div className="evidence-draft-fields"><label>Collected by<input required maxLength={80} value={collectedBy} onChange={(event)=>setCollectedBy(event.target.value)} placeholder="Investigator"/></label><label>Acquired at<input required type="datetime-local" value={acquiredAt} onChange={(event)=>setAcquiredAt(event.target.value)}/></label></div>
            <label>Optional training file reference<input type="file" onChange={(event)=>setSelectedFile(event.target.files?.[0]??null)}/><small className="evidence-file-note">{selectedFile?selectedFile.name+" · "+formatFileSize(selectedFile.size):"Optional. Only the file name and size will be recorded in this browser."}</small></label>
            <label>Notes<textarea rows={3} maxLength={500} value={evidenceNotes} onChange={(event)=>setEvidenceNotes(event.target.value)} placeholder="Training notes or acquisition context"/></label>
          </>}
          {uploadError&&<p className="login-error" role="alert">{uploadError}</p>}
          <div className="module-modal-actions"><button type="button" className="secondary-button" onClick={clearUploadForm} disabled={uploadBusy}>Cancel</button><button type="submit" className="button-primary" disabled={uploadBusy}>{uploadBusy?<><span className="login-spinner"/> Uploading…</>:<><Upload size={14}/>{session?.mode==="api"?"Upload to Flask":"Save local draft"}</>}</button></div>
        </form>
      </div>}
      </motion.div>
    </motion.div>
  );
}

