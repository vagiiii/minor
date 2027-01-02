import { useCallback, useEffect, useRef, useState, type FormEvent } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { AnimatePresence, motion } from 'framer-motion';
import {
  AlertCircle,
  ArrowLeft,
  Bookmark,
  BookmarkCheck,
  CheckCircle2,
  ExternalLink,
  FileAudio,
  FileImage,
  FileText,
  FileVideo,
  Globe,
  HardDrive,
  History,
  Link2,
  Lock,
  MapPin,
  RefreshCw,
  RotateCcw,
  Search,
  ShieldCheck,
  Sparkles,
  Trash2,
  Unlock,
  Upload,
} from 'lucide-react';
import { api, ApiError, formatBytes, formatDate } from '../api';
import { useAuth } from '../context/AuthContext';
import { Layout } from '../components/Layout';
import { Badge, ClassificationBadge, PriorityBadge, StatusBadge } from '../components/Badge';
import { CaseMap } from '../components/CaseMap';
import { CaseClosureModal } from '../components/CaseClosureModal';
import { GpsCoordinateCard } from '../components/GpsCoordinateCard';
import { ProvenanceStamp } from '../components/ProvenanceStamp';
import { Modal } from '../components/Modal';
import type {
  AuditVerifyResult,
  CaseDashboardResponse,
  CaseHistoricalIntelResponse,
  CaseHistoricalMatch,
  EvidenceItem,
  HistoricalCase,
} from '../types';

type TabKey = 'overview' | 'evidence' | 'indicators' | 'correlation' | 'gps' | 'audit' | 'historical' | 'closure';

const TABS: { key: TabKey; label: string }[] = [
  { key: 'overview', label: 'Overview' },
  { key: 'evidence', label: 'Evidence' },
  { key: 'indicators', label: 'AI Indicators' },
  { key: 'correlation', label: 'Correlation' },
  { key: 'gps', label: 'GPS Locations' },
  { key: 'audit', label: 'Audit Log' },
  { key: 'historical', label: 'Related Historical Cases' },
  { key: 'closure', label: 'Case Record' },
];

function CategoryIcon({ category }: { category: string }) {
  if (category === 'image') return <FileImage className="h-4 w-4 text-[#C78761]" />;
  if (category === 'video') return <FileVideo className="h-4 w-4 text-[#9B8196]" />;
  if (category === 'audio') return <FileAudio className="h-4 w-4 text-[#A4B092]" />;
  return <FileText className="h-4 w-4 text-[#B0A4A9]" />;
}

export function CaseDashboardPage() {
  const { caseId } = useParams<{ caseId: string }>();
  const navigate = useNavigate();
  const { user } = useAuth();
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const [tab, setTab] = useState<TabKey>('overview');
  const [data, setData] = useState<CaseDashboardResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [uploading, setUploading] = useState(false);
  const [uploadMsg, setUploadMsg] = useState('');
  const [runningCorr, setRunningCorr] = useState(false);
  const [chainResult, setChainResult] = useState<AuditVerifyResult | null>(null);

  // Closure & reopen state
  const [closureOpen, setClosureOpen] = useState(false);
  const [reopenOpen, setReopenOpen] = useState(false);
  const [reopenReason, setReopenReason] = useState('');
  const [reopening, setReopening] = useState(false);

  // Soft-delete modal state
  const [showDeleted, setShowDeleted] = useState(false);
  const [deleteTarget, setDeleteTarget] = useState<EvidenceItem | null>(null);
  const [deleteReason, setDeleteReason] = useState('');
  const [deleting, setDeleting] = useState(false);

  // Case-specific historical intelligence
  const [histIntel, setHistIntel] = useState<CaseHistoricalIntelResponse | null>(null);
  const [histLoading, setHistLoading] = useState(false);
  const [histQuery, setHistQuery] = useState('');
  const [histDiscovering, setHistDiscovering] = useState(false);
  const [selectedHistCase, setSelectedHistCase] = useState<HistoricalCase | null>(null);

  const canReopen = user?.role === 'admin' || user?.role === 'reviewer';

  const loadDashboard = useCallback(async () => {
    if (!caseId) return;
    try {
      setError('');
      const res = await api.get<CaseDashboardResponse>(`/api/cases/${caseId}`);
      setData(res);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to load case dashboard.');
    } finally {
      setLoading(false);
    }
  }, [caseId]);

  const loadCaseHistorical = useCallback(async () => {
    if (!caseId) return;
    setHistLoading(true);
    try {
      const res = await api.get<CaseHistoricalIntelResponse>(`/api/cases/${caseId}/historical-intelligence`);
      setHistIntel(res);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Failed to load related historical cases.');
    } finally {
      setHistLoading(false);
    }
  }, [caseId]);

  useEffect(() => {
    loadDashboard();
  }, [loadDashboard]);

  useEffect(() => {
    if (tab === 'historical' && !histIntel && !histLoading) {
      loadCaseHistorical();
    }
  }, [tab, histIntel, histLoading, loadCaseHistorical]);

  const handleUpload = async (file: File) => {
    if (!caseId) return;
    setUploading(true);
    setUploadMsg('');
    setError('');
    try {
      const form = new FormData();
      form.append('file', file);
      await api.post(`/api/cases/${caseId}/evidence`, form);
      setUploadMsg(`Uploaded '${file.name}'. SHA-256 computed, metadata extracted, and analysis completed.`);
      await loadDashboard();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Evidence upload failed.');
    } finally {
      setUploading(false);
      if (fileInputRef.current) fileInputRef.current.value = '';
    }
  };

  const handleConfirmDelete = async (e: FormEvent) => {
    e.preventDefault();
    if (!deleteTarget) return;
    setDeleting(true);
    setError('');
    try {
      await api.del(`/api/evidence/${deleteTarget.id}`, { reason: deleteReason.trim() });
      setUploadMsg(`Archived '${deleteTarget.original_filename}'. Hash and audit history remain preserved.`);
      setDeleteTarget(null);
      setDeleteReason('');
      await loadDashboard();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to archive evidence.');
    } finally {
      setDeleting(false);
    }
  };

  const handleRestoreEvidence = async (ev: EvidenceItem) => {
    try {
      await api.post(`/api/evidence/${ev.id}/restore`);
      setUploadMsg(`Restored '${ev.original_filename}' to active case view.`);
      await loadDashboard();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to restore evidence.');
    }
  };

  const handleReopenCase = async (e: FormEvent) => {
    e.preventDefault();
    if (!caseId || reopenReason.trim().length < 5) {
      setError('Provide a documented reason (at least 5 characters) to reopen this case.');
      return;
    }
    setReopening(true);
    setError('');
    try {
      await api.post(`/api/cases/${caseId}/reopen`, { reason: reopenReason.trim() });
      setReopenOpen(false);
      setReopenReason('');
      setUploadMsg('Investigation reopened. Previous closure record remains preserved in history.');
      await loadDashboard();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to reopen case.');
    } finally {
      setReopening(false);
    }
  };

  const handleRunCorrelation = async () => {
    if (!caseId) return;
    setRunningCorr(true);
    try {
      await api.post(`/api/cases/${caseId}/correlations/run`);
      await loadDashboard();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Correlation run failed.');
    } finally {
      setRunningCorr(false);
    }
  };

  const handleVerifyChain = async () => {
    try {
      const res = await api.get<AuditVerifyResult>('/api/audit/verify');
      setChainResult(res);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Failed to verify audit chain.');
    }
  };

  const handleDiscoverHistoricalForCase = async (e: FormEvent) => {
    e.preventDefault();
    if (!caseId) return;
    setHistDiscovering(true);
    setError('');
    try {
      const res = await api.post<CaseHistoricalIntelResponse>(`/api/cases/${caseId}/historical-intelligence/discover`, {
        query: histQuery.trim(),
      });
      setHistIntel(res);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Case historical discovery failed.');
    } finally {
      setHistDiscovering(false);
    }
  };

  const handlePinHistoricalRef = async (match: CaseHistoricalMatch) => {
    if (!caseId) return;
    try {
      await api.post(`/api/cases/${caseId}/historical-intelligence/references`, {
        historical_case_id: match.historical_case.id,
        relevance_explanation: match.relevance_explanation,
        similarities: match.similarities,
        differences: match.differences,
        classification: match.classification,
      });
      await loadCaseHistorical();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to save intelligence reference.');
    }
  };

  const handleRemoveRef = async (refId: string) => {
    if (!caseId) return;
    try {
      await api.del(`/api/cases/${caseId}/historical-intelligence/references/${refId}`);
      await loadCaseHistorical();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to remove intelligence reference.');
    }
  };

  if (loading) {
    return (
      <Layout>
        <div className="py-20 text-center text-sm text-[#B0A4A9]">Loading case dashboard...</div>
      </Layout>
    );
  }

  if (!data) {
    return (
      <Layout>
        <div className="rounded-xl border border-[#B77F7A]/40 bg-[#B77F7A]/15 p-6 text-[#D8A8A3]">
          <p className="font-semibold">{error || 'Case not found.'}</p>
          <Link to="/cases" className="mt-3 inline-flex items-center gap-1.5 text-sm font-medium underline">
            <ArrowLeft className="h-4 w-4" /> Back to My Cases
          </Link>
        </div>
      </Layout>
    );
  }

  const {
    case: c,
    evidence,
    deleted_evidence = [],
    indicators,
    correlations,
    gps_locations,
    audit_logs,
    closure_history = [],
    latest_closure = null,
  } = data;

  const isClosed = c.status === 'CLOSED';
  const highCount = indicators.filter((i) => i.priority === 'HIGH').length;
  const savedIds = new Set((histIntel?.saved_references || []).map((r) => r.historical_case_id));

  return (
    <Layout>
      {/* Header */}
      <div className="mb-6 flex flex-col justify-between gap-4 lg:flex-row lg:items-start">
        <div>
          <Link to="/cases" className="mb-2 inline-flex items-center gap-1.5 text-sm font-medium text-[#B0A4A9] hover:text-[#E7D8C2]">
            <ArrowLeft className="h-4 w-4" /> My Cases
          </Link>
          <div className="flex flex-wrap items-center gap-3">
            <h1 className="text-3xl font-bold tracking-tight text-[#E7D8C2]">{c.name}</h1>
            <StatusBadge status={c.status} />
          </div>
          <div className="mt-2 flex flex-wrap gap-x-5 gap-y-1 text-sm text-[#B0A4A9]">
            <span className="font-mono text-[#C78761]">{c.case_code}</span>
            <span>Victim: <strong className="text-[#E7D8C2]">{c.victim_name}</strong></span>
            <span>Created: {formatDate(c.created_at)}</span>
            {isClosed && c.closed_at && <span>Closed: <strong className="text-[#E7D8C2]">{formatDate(c.closed_at)}</strong></span>}
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {!isClosed ? (
            <>
              <input ref={fileInputRef} type="file" className="hidden" onChange={(e) => { const f = e.target.files?.[0]; if (f) handleUpload(f); }} />
              <button
                onClick={() => fileInputRef.current?.click()}
                disabled={uploading}
                className="inline-flex items-center gap-2 rounded-xl bg-[#C78761] px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-[#D49772] disabled:opacity-60"
              >
                <Upload className={`h-4 w-4 ${uploading ? 'animate-bounce' : ''}`} />
                {uploading ? 'Processing...' : 'Upload Evidence'}
              </button>
              <button
                onClick={() => setClosureOpen(true)}
                className="inline-flex items-center gap-2 rounded-xl border border-[#C78761]/50 bg-[#19161A] px-4 py-2.5 text-sm font-semibold text-[#C78761] transition hover:bg-[#221E24]"
              >
                <Lock className="h-4 w-4" />
                Finalize Investigation
              </button>
            </>
          ) : (
            canReopen && (
              <button
                onClick={() => setReopenOpen(true)}
                className="inline-flex items-center gap-2 rounded-xl border border-[#D4AE75]/50 bg-[#D4AE75]/15 px-4 py-2.5 text-sm font-semibold text-[#D4AE75] transition hover:bg-[#D4AE75]/25"
              >
                <Unlock className="h-4 w-4" />
                Reopen Investigation
              </button>
            )
          )}
        </div>
      </div>

      {/* Closed Banner */}
      {isClosed && latest_closure && (
        <div className="mb-5 space-y-3">
          <ProvenanceStamp
            mode="closure"
            actorId={latest_closure.actor_id}
            closedAt={latest_closure.created_at}
            outcome={latest_closure.case_outcome}
            reportRef={latest_closure.final_report_ref}
            auditEventId={latest_closure.audit_event_id}
          />
          <div className="rounded-xl border border-[#332D35] bg-[#121013] px-4 py-2.5 text-xs text-[#B0A4A9]">
            This case is <strong className="text-[#E7D8C2]">CLOSED (read-only)</strong>. Evidence uploads, edits, deletions, and correlation re-runs are locked. All historical records remain intact.
          </div>
        </div>
      )}

      {error && (
        <div className="mb-4 flex items-center gap-2 rounded-xl border border-[#B77F7A]/40 bg-[#B77F7A]/15 px-4 py-3 text-sm text-[#D8A8A3]">
          <AlertCircle className="h-4 w-4 shrink-0" /> {error}
        </div>
      )}
      {uploadMsg && (
        <div className="mb-4 flex items-center gap-2 rounded-xl border border-[#A4B092]/40 bg-[#A4B092]/15 px-4 py-3 text-sm text-[#A4B092]">
          <CheckCircle2 className="h-4 w-4 shrink-0" /> {uploadMsg}
        </div>
      )}

      {/* Tabs */}
      <div className="mb-6 flex gap-1 overflow-x-auto rounded-xl border border-[#332D35] bg-[#121013] p-1">
        {TABS.map((t) => {
          const active = tab === t.key;
          return (
            <button
              key={t.key}
              onClick={() => setTab(t.key)}
              className={`relative whitespace-nowrap rounded-lg px-3.5 py-2 text-sm font-medium transition ${
                active ? 'text-[#E7D8C2]' : 'text-[#B0A4A9] hover:text-[#E7D8C2]'
              }`}
            >
              {active && (
                <motion.span
                  layoutId="case-tab-pill"
                  transition={{ type: 'spring', stiffness: 420, damping: 32 }}
                  className="absolute inset-0 rounded-lg border border-[#332D35] bg-[#221E24]"
                />
              )}
              <span className="relative z-10">{t.label}</span>
            </button>
          );
        })}
      </div>

      <AnimatePresence mode="wait">
        {tab === 'overview' && (
          <motion.div key="overview" initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -6 }} transition={{ duration: 0.18 }} className="space-y-6">
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <div className="rounded-2xl border border-[#332D35] bg-[#19161A] p-5">
                <div className="flex items-center gap-2 text-xs font-medium uppercase tracking-wider text-[#B0A4A9]"><HardDrive className="h-4 w-4" /> Active Evidence</div>
                <div className="mt-2 text-3xl font-bold text-[#E7D8C2]">{evidence.length}</div>
              </div>
              <div className="rounded-2xl border border-[#332D35] bg-[#19161A] p-5">
                <div className="flex items-center gap-2 text-xs font-medium uppercase tracking-wider text-[#B0A4A9]"><Sparkles className="h-4 w-4" /> High Priority</div>
                <div className="mt-2 text-3xl font-bold text-[#D8A8A3]">{highCount}</div>
              </div>
              <div className="rounded-2xl border border-[#332D35] bg-[#19161A] p-5">
                <div className="flex items-center gap-2 text-xs font-medium uppercase tracking-wider text-[#B0A4A9]"><Link2 className="h-4 w-4" /> Correlations</div>
                <div className="mt-2 text-3xl font-bold text-[#E7D8C2]">{correlations.length}</div>
              </div>
              <div className="rounded-2xl border border-[#332D35] bg-[#19161A] p-5">
                <div className="flex items-center gap-2 text-xs font-medium uppercase tracking-wider text-[#B0A4A9]"><MapPin className="h-4 w-4" /> GPS Points</div>
                <div className="mt-2 text-3xl font-bold text-[#C78761]">{gps_locations.length}</div>
              </div>
            </div>

            <div className="grid gap-6 lg:grid-cols-2">
              <div className="rounded-2xl border border-[#332D35] bg-[#19161A] p-6">
                <div className="mb-4 flex items-center justify-between">
                  <h2 className="text-base font-semibold text-[#E7D8C2]">Priority Indicators</h2>
                  <button onClick={() => setTab('indicators')} className="text-xs font-medium text-[#C78761] hover:underline">View all</button>
                </div>
                {indicators.length === 0 ? (
                  <p className="text-sm text-[#B0A4A9]">No indicators generated yet.</p>
                ) : (
                  <div className="space-y-3">
                    {indicators.slice(0, 4).map((ind) => (
                      <div key={ind.id} className="rounded-xl border border-[#332D35]/80 bg-[#121013] p-3.5">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <span className="text-sm font-semibold text-[#E7D8C2]">{ind.title}</span>
                          <div className="flex gap-1.5">
                            <PriorityBadge priority={ind.priority} />
                            <ClassificationBadge classification={ind.classification} />
                          </div>
                        </div>
                        <p className="mt-1 text-xs text-[#B0A4A9]">{ind.description}</p>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              <div className="rounded-2xl border border-[#332D35] bg-[#19161A] p-6">
                <div className="mb-4 flex items-center justify-between">
                  <h2 className="text-base font-semibold text-[#E7D8C2]">Recent Active Evidence</h2>
                  <button onClick={() => setTab('evidence')} className="text-xs font-medium text-[#C78761] hover:underline">View all</button>
                </div>
                {evidence.length === 0 ? (
                  <p className="text-sm text-[#B0A4A9]">No evidence uploaded yet.</p>
                ) : (
                  <div className="space-y-2.5">
                    {evidence.slice(0, 5).map((ev) => (
                      <button
                        key={ev.id}
                        onClick={() => navigate(`/evidence/${ev.id}`)}
                        className="flex w-full items-center justify-between rounded-xl border border-[#332D35]/80 bg-[#121013] px-3.5 py-2.5 text-left transition hover:border-[#C78761]"
                      >
                        <div className="flex min-w-0 items-center gap-3">
                          <CategoryIcon category={ev.file_category} />
                          <div className="min-w-0">
                            <div className="truncate text-sm font-medium text-[#E7D8C2]">{ev.original_filename}</div>
                            <div className="font-mono text-xs text-[#B0A4A9]">{ev.evidence_code} · {formatBytes(ev.file_size_bytes)}</div>
                          </div>
                        </div>
                        <StatusBadge status={ev.processing_status} />
                      </button>
                    ))}
                  </div>
                )}
              </div>
            </div>
          </motion.div>
        )}

        {tab === 'evidence' && (
          <motion.div key="evidence" initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -6 }} transition={{ duration: 0.18 }} className="space-y-5">
            <div className="overflow-hidden rounded-2xl border border-[#332D35] bg-[#19161A]">
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#332D35] px-6 py-4">
                <h2 className="text-base font-semibold text-[#E7D8C2]">Active Evidence Vault ({evidence.length})</h2>
                <div className="flex items-center gap-2">
                  {deleted_evidence.length > 0 && (
                    <button onClick={() => setShowDeleted((v) => !v)} className="rounded-lg border border-[#332D35] bg-[#221E24] px-3 py-1.5 text-xs text-[#D8CBB8]">
                      {showDeleted ? 'Hide' : 'Show'} Archived ({deleted_evidence.length})
                    </button>
                  )}
                  {!isClosed && (
                    <button onClick={() => fileInputRef.current?.click()} disabled={uploading} className="inline-flex items-center gap-1.5 rounded-lg bg-[#C78761] px-3 py-1.5 text-xs font-semibold text-white hover:bg-[#D49772]">
                      <Upload className="h-3.5 w-3.5" /> Add File
                    </button>
                  )}
                </div>
              </div>
              {evidence.length === 0 ? (
                <div className="px-6 py-14 text-center text-sm text-[#B0A4A9]">No active evidence in this case.</div>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-sm">
                    <thead className="border-b border-[#332D35] bg-[#121013] text-xs uppercase text-[#B0A4A9]">
                      <tr>
                        <th className="px-6 py-3">File</th>
                        <th className="px-4 py-3">Type</th>
                        <th className="px-4 py-3">Size</th>
                        <th className="px-4 py-3">SHA-256</th>
                        <th className="px-4 py-3">Status</th>
                        <th className="px-6 py-3 text-right">Actions</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#332D35]/60">
                      {evidence.map((ev) => (
                        <tr key={ev.id} className="hover:bg-[#221E24]/50">
                          <td className="px-6 py-3.5">
                            <div className="flex items-center gap-2.5">
                              <CategoryIcon category={ev.file_category} />
                              <div>
                                <div className="font-medium text-[#E7D8C2]">{ev.original_filename}</div>
                                <div className="font-mono text-xs text-[#B0A4A9]">{ev.evidence_code}</div>
                              </div>
                            </div>
                          </td>
                          <td className="px-4 py-3.5 capitalize text-[#D8CBB8]">{ev.file_category}</td>
                          <td className="px-4 py-3.5 text-[#D8CBB8]">{formatBytes(ev.file_size_bytes)}</td>
                          <td className="px-4 py-3.5 font-mono text-xs text-[#C78761]">{ev.sha256_hash.slice(0, 14)}…</td>
                          <td className="px-4 py-3.5"><StatusBadge status={ev.processing_status} /></td>
                          <td className="px-6 py-3.5 text-right">
                            <div className="inline-flex items-center gap-1.5">
                              <Link to={`/evidence/${ev.id}`} className="rounded-lg border border-[#332D35] bg-[#221E24] px-3 py-1.5 text-xs text-[#E7D8C2] hover:border-[#C78761]">
                                Inspect
                              </Link>
                              {!isClosed && (
                                <button onClick={() => setDeleteTarget(ev)} className="rounded-lg border border-[#B77F7A]/40 bg-[#B77F7A]/15 px-2.5 py-1.5 text-xs text-[#D8A8A3] hover:bg-[#B77F7A]/25" title="Soft-delete / archive evidence">
                                  <Trash2 className="h-3.5 w-3.5" />
                                </button>
                              )}
                            </div>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>

            {showDeleted && deleted_evidence.length > 0 && (
              <div className="rounded-2xl border border-[#B77F7A]/35 bg-[#B77F7A]/10 p-5">
                <h3 className="mb-3 text-sm font-semibold text-[#D8A8A3]">Archived / Soft-Deleted Evidence ({deleted_evidence.length})</h3>
                <div className="space-y-2">
                  {deleted_evidence.map((ev) => (
                    <div key={ev.id} className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[#332D35] bg-[#19161A] px-4 py-3 text-xs">
                      <div>
                        <Link to={`/evidence/${ev.id}`} className="font-semibold text-[#E7D8C2] hover:underline">{ev.original_filename}</Link>
                        <div className="font-mono text-[#B0A4A9]">
                          {ev.evidence_code} · Archived {formatDate(ev.deleted_at)} by {ev.deleted_by || 'Investigator'}
                          {ev.deletion_reason ? ` · ${ev.deletion_reason}` : ''}
                        </div>
                      </div>
                      {!isClosed && (
                        <button onClick={() => handleRestoreEvidence(ev)} className="inline-flex items-center gap-1.5 rounded-lg border border-[#A4B092]/40 bg-[#A4B092]/15 px-3 py-1.5 font-semibold text-[#A4B092]">
                          <RotateCcw className="h-3.5 w-3.5" /> Restore
                        </button>
                      )}
                    </div>
                  ))}
                </div>
              </div>
            )}
          </motion.div>
        )}

        {tab === 'indicators' && (
          <motion.div key="indicators" initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -6 }} transition={{ duration: 0.18 }} className="space-y-4">
            <div className="rounded-xl border border-[#C78761]/35 bg-[#C78761]/10 px-4 py-3 text-xs text-[#C78761]">
              Indicators distinguish between <strong>Verified Facts</strong>, <strong>AI Interpretations</strong>, and <strong>Investigative Hypotheses</strong>. Automated output does not establish guilt.
            </div>
            {indicators.length === 0 ? (
              <div className="rounded-2xl border border-[#332D35] bg-[#19161A] px-6 py-12 text-center text-sm text-[#B0A4A9]">No AI indicators generated yet.</div>
            ) : (
              indicators.map((ind) => (
                <div key={ind.id} className="rounded-2xl border border-[#332D35] bg-[#19161A] p-5">
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div>
                      <h3 className="text-base font-semibold text-[#E7D8C2]">{ind.title}</h3>
                      {ind.evidence_filename && (
                        <Link to={`/evidence/${ind.evidence_id}`} className="mt-0.5 inline-block text-xs text-[#C78761] hover:underline">
                          Supporting evidence: {ind.evidence_filename} ({ind.evidence_code})
                        </Link>
                      )}
                    </div>
                    <div className="flex flex-wrap gap-1.5">
                      <PriorityBadge priority={ind.priority} />
                      <ClassificationBadge classification={ind.classification} />
                      <Badge variant="slate">{ind.indicator_type}</Badge>
                    </div>
                  </div>
                  <p className="mt-3 text-sm text-[#D8CBB8]">{ind.description}</p>
                  <div className="mt-3 rounded-lg border border-[#332D35]/80 bg-[#121013] px-3.5 py-2.5 text-xs text-[#B0A4A9]">
                    <strong className="text-[#D8CBB8]">Reason for priority:</strong> {ind.reason_for_priority}
                    {ind.confidence !== null && <span className="ml-3 font-mono">Confidence: {Math.round(ind.confidence * 100)}%</span>}
                  </div>
                </div>
              ))
            )}
          </motion.div>
        )}

        {tab === 'correlation' && (
          <motion.div key="correlation" initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -6 }} transition={{ duration: 0.18 }} className="space-y-4">
            <div className="flex items-center justify-between">
              <p className="text-sm text-[#B0A4A9]">Correlations highlight potential relationships and are not confirmed facts by themselves.</p>
              {!isClosed && (
                <button onClick={handleRunCorrelation} disabled={runningCorr || evidence.length < 2} className="inline-flex items-center gap-1.5 rounded-xl bg-[#C78761] px-4 py-2 text-xs font-semibold text-white hover:bg-[#D49772] disabled:opacity-50">
                  <RefreshCw className={`h-3.5 w-3.5 ${runningCorr ? 'animate-spin' : ''}`} /> Re-run Correlation
                </button>
              )}
            </div>
            {correlations.length === 0 ? (
              <div className="rounded-2xl border border-[#332D35] bg-[#19161A] px-6 py-12 text-center text-sm text-[#B0A4A9]">
                {evidence.length < 2 ? 'Upload at least two evidence items to run correlation.' : 'No meaningful correlations detected.'}
              </div>
            ) : (
              <div className="grid gap-4 md:grid-cols-2">
                {correlations.map((corr) => (
                  <div key={corr.id} className="rounded-2xl border border-[#332D35] bg-[#19161A] p-5">
                    <div className="flex items-center justify-between gap-2">
                      <Badge variant="blue">{corr.correlation_type.replace('_', ' ')}</Badge>
                      <span className="font-mono text-xs text-[#B0A4A9]">Strength: {Math.round(corr.strength * 100)}%</span>
                    </div>
                    <div className="mt-3 flex flex-wrap items-center gap-2 text-sm font-semibold text-[#E7D8C2]">
                      <Link to={`/evidence/${corr.evidence_a_id}`} className="hover:text-[#C78761] hover:underline">{corr.evidence_a_filename}</Link>
                      <span className="text-[#7B6F75]">↔</span>
                      <Link to={`/evidence/${corr.evidence_b_id}`} className="hover:text-[#C78761] hover:underline">{corr.evidence_b_filename}</Link>
                    </div>
                    <p className="mt-2 text-sm text-[#B0A4A9]">{corr.explanation}</p>
                  </div>
                ))}
              </div>
            )}
          </motion.div>
        )}

        {tab === 'gps' && (
          <motion.div key="gps" initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -6 }} transition={{ duration: 0.18 }} className="space-y-4">
            <div className="rounded-xl border border-[#D4AE75]/35 bg-[#D4AE75]/10 px-4 py-3 text-xs text-[#D4AE75]">
              Embedded GPS coordinates represent file metadata and do not necessarily establish an incident location. Click any coordinate card to open Google Maps in a new tab.
            </div>
            {gps_locations.length === 0 ? (
              <div className="rounded-2xl border border-[#332D35] bg-[#19161A] px-6 py-12 text-center text-sm text-[#B0A4A9]">
                No valid GPS coordinates extracted from active evidence. Metadata may be unavailable, stripped, or invalid.
              </div>
            ) : (
              <>
                <CaseMap locations={gps_locations} correlations={correlations} onSelectEvidence={(id) => navigate(`/evidence/${id}`)} />
                <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
                  {gps_locations.map((loc) => <GpsCoordinateCard key={loc.id} location={loc} onOpenEvidence={(id) => navigate(`/evidence/${id}`)} />)}
                </div>
              </>
            )}
          </motion.div>
        )}

        {tab === 'audit' && (
          <motion.div key="audit" initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -6 }} transition={{ duration: 0.18 }} className="space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex items-center gap-2 text-sm text-[#B0A4A9]">
                <History className="h-4 w-4" /> SHA-256 hash-chained immutable audit records.
              </div>
              <button onClick={handleVerifyChain} className="inline-flex items-center gap-1.5 rounded-xl border border-[#332D35] bg-[#221E24] px-4 py-2 text-xs font-semibold text-[#E7D8C2] hover:bg-[#2D2730]">
                <ShieldCheck className="h-4 w-4 text-[#A4B092]" /> Verify Audit Chain
              </button>
            </div>
            {chainResult && (
              <div className={`rounded-xl border px-4 py-3 text-sm ${chainResult.valid ? 'border-[#A4B092]/40 bg-[#A4B092]/15 text-[#A4B092]' : 'border-[#B77F7A]/40 bg-[#B77F7A]/15 text-[#D8A8A3]'}`}>
                {chainResult.valid
                  ? `Audit chain verified intact across ${chainResult.records_checked} record(s). Head: ${chainResult.head_hash.slice(0, 20)}…`
                  : `Audit chain verification FAILED at ${chainResult.broken_at_event_id}: ${chainResult.reason}`}
              </div>
            )}
            <div className="overflow-x-auto rounded-2xl border border-[#332D35] bg-[#19161A]">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-[#332D35] bg-[#121013] uppercase text-[#B0A4A9]">
                  <tr>
                    <th className="px-4 py-3">Timestamp</th>
                    <th className="px-4 py-3">Event</th>
                    <th className="px-4 py-3">Investigator</th>
                    <th className="px-4 py-3">Evidence</th>
                    <th className="px-4 py-3">Record Hash</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#332D35]/60">
                  {audit_logs.map((a) => (
                    <tr key={a.event_id} className="hover:bg-[#221E24]/50">
                      <td className="whitespace-nowrap px-4 py-3 text-[#B0A4A9]">{formatDate(a.timestamp)}</td>
                      <td className="px-4 py-3">
                        <Badge variant={a.event_type === 'EVIDENCE_DELETED' ? 'rose' : a.event_type === 'CASE_FINALIZED' ? 'blue' : a.event_type === 'CASE_REOPENED' ? 'amber' : 'slate'}>
                          {a.event_type}
                        </Badge>
                      </td>
                      <td className="px-4 py-3 font-mono text-[#D8CBB8]">{a.investigator_id}</td>
                      <td className="px-4 py-3 font-mono text-[#B0A4A9]">{a.evidence_code || '—'}</td>
                      <td className="px-4 py-3 font-mono text-[#7B6F75]">{a.current_hash.slice(0, 16)}…</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </motion.div>
        )}

        {tab === 'historical' && (
          <motion.div key="historical" initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -6 }} transition={{ duration: 0.18 }} className="space-y-6">
            <div className="rounded-xl border border-[#C78761]/35 bg-[#C78761]/10 px-4 py-3 text-xs text-[#C78761]">
              {histIntel?.caveat || 'Historical cases are kept strictly separate from active evidence. Suggested similarities are AI-assisted observations.'}
            </div>

            <form onSubmit={handleDiscoverHistoricalForCase} className="flex flex-col gap-3 rounded-2xl border border-[#332D35] bg-[#19161A] p-4 sm:flex-row">
              <div className="relative flex-1">
                <Search className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-[#B0A4A9]" />
                <input
                  type="text"
                  value={histQuery}
                  onChange={(e) => setHistQuery(e.target.value)}
                  placeholder={`Search India & worldwide cases (defaults to "${c.name} investigation")...`}
                  className="w-full rounded-xl border border-[#332D35] bg-[#121013] py-2.5 pl-10 pr-4 text-sm text-[#E7D8C2] placeholder-[#7B6F75] outline-none focus:border-[#C78761]"
                />
              </div>
              <button type="submit" disabled={histDiscovering} className="inline-flex items-center justify-center gap-2 rounded-xl bg-[#C78761] px-5 py-2.5 text-sm font-semibold text-white hover:bg-[#D49772] disabled:opacity-60">
                <Sparkles className={`h-4 w-4 ${histDiscovering ? 'animate-pulse' : ''}`} />
                {histDiscovering ? 'Discovering...' : 'Discover Related'}
              </button>
              <Link to="/historical" className="inline-flex items-center justify-center gap-1.5 rounded-xl border border-[#332D35] bg-[#221E24] px-4 py-2.5 text-sm text-[#D8CBB8]">
                <Globe className="h-4 w-4" /> Full Portal
              </Link>
            </form>

            {histIntel?.saved_references && histIntel.saved_references.length > 0 && (
              <div className="rounded-2xl border border-[#A4B092]/40 bg-[#A4B092]/10 p-5">
                <h2 className="mb-3 flex items-center gap-2 text-base font-semibold text-[#E7D8C2]">
                  <BookmarkCheck className="h-4 w-4 text-[#A4B092]" /> Saved Intelligence References ({histIntel.saved_references.length})
                </h2>
                <div className="space-y-3">
                  {histIntel.saved_references.map((ref) => {
                    const hc = ref.historical_case;
                    if (!hc) return null;
                    return (
                      <div key={ref.id} className="rounded-xl border border-[#332D35] bg-[#19161A] p-4 text-sm">
                        <div className="flex flex-wrap items-start justify-between gap-2">
                          <div>
                            <button onClick={() => setSelectedHistCase(hc)} className="text-left font-semibold text-[#E7D8C2] hover:text-[#C78761] hover:underline">{hc.title}</button>
                            <div className="text-xs text-[#B0A4A9]">{hc.country}{hc.event_date ? ` · ${hc.event_date}` : ''}</div>
                          </div>
                          {!isClosed && (
                            <button onClick={() => handleRemoveRef(ref.id)} className="rounded-lg border border-[#332D35] px-2.5 py-1 text-xs text-[#B0A4A9] hover:text-[#D8A8A3]">Remove</button>
                          )}
                        </div>
                        {hc.sources?.[0] && (
                          <div className="mt-2.5">
                            <ProvenanceStamp mode="intelligence" sourceName={hc.sources[0].title} sourceUrl={hc.sources[0].url} publicationDate={hc.publication_date} retrievedAt={hc.retrieved_at} informationType={hc.information_type} classification={ref.classification} compact />
                          </div>
                        )}
                      </div>
                    );
                  })}
                </div>
              </div>
            )}

            <div>
              <h2 className="mb-3 text-base font-semibold text-[#E7D8C2]">Suggested Related Historical Cases ({histIntel?.related_cases?.length || 0})</h2>
              {histLoading ? (
                <div className="py-10 text-center text-sm text-[#B0A4A9]">Analyzing historical intelligence...</div>
              ) : !histIntel || histIntel.related_cases.length === 0 ? (
                <div className="rounded-2xl border border-dashed border-[#332D35] bg-[#19161A] px-6 py-12 text-center text-sm text-[#B0A4A9]">
                  No strong multi-factor matches yet. Use <strong>Discover Related</strong> above.
                </div>
              ) : (
                <div className="grid gap-4 md:grid-cols-2">
                  {histIntel.related_cases.map((m) => {
                    const hc = m.historical_case;
                    const isPinned = savedIds.has(hc.id);
                    return (
                      <div key={hc.id} className="flex flex-col justify-between rounded-2xl border border-[#332D35] bg-[#19161A] p-5">
                        <div className="space-y-3">
                          <div className="flex flex-wrap items-start justify-between gap-2">
                            <div>
                              <h3 className="text-base font-semibold text-[#E7D8C2]">{hc.title}</h3>
                              <div className="text-xs text-[#B0A4A9]">{hc.country} · {hc.continent}{hc.event_date ? ` · ${hc.event_date}` : ''}</div>
                            </div>
                            <Badge variant="indigo">Match {Math.round(m.relevance_score * 100)}%</Badge>
                          </div>
                          <p className="text-sm text-[#D8CBB8]">{hc.short_description}</p>
                          {m.similarities.length > 0 && (
                            <div className="rounded-lg border border-[#A4B092]/30 bg-[#A4B092]/10 p-2.5 text-xs text-[#A4B092]"><strong>Similarities:</strong> {m.similarities.join(' ')}</div>
                          )}
                          {m.differences.length > 0 && (
                            <div className="rounded-lg border border-[#332D35] bg-[#121013] p-2.5 text-xs text-[#B0A4A9]"><strong>Differences:</strong> {m.differences.join(' ')}</div>
                          )}
                          {hc.sources?.[0] && (
                            <ProvenanceStamp mode="intelligence" sourceName={hc.sources[0].title} sourceUrl={hc.sources[0].url} publicationDate={hc.publication_date} retrievedAt={hc.retrieved_at} informationType={hc.information_type} classification={m.classification} compact />
                          )}
                        </div>
                        <div className="mt-4 flex flex-wrap items-center justify-between gap-2 border-t border-[#332D35]/80 pt-3">
                          <button onClick={() => setSelectedHistCase(hc)} className="text-xs font-semibold text-[#C78761] hover:underline">Open Full Profile →</button>
                          <button onClick={() => handlePinHistoricalRef(m)} disabled={isPinned} className="inline-flex items-center gap-1.5 rounded-lg border border-[#332D35] bg-[#221E24] px-3 py-1.5 text-xs text-[#D8CBB8] disabled:text-[#A4B092]">
                            {isPinned ? <BookmarkCheck className="h-3.5 w-3.5" /> : <Bookmark className="h-3.5 w-3.5" />}
                            {isPinned ? 'Saved' : 'Save Reference'}
                          </button>
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          </motion.div>
        )}

        {tab === 'closure' && (
          <motion.div key="closure" initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -6 }} transition={{ duration: 0.18 }} className="space-y-4">
            {closure_history.length === 0 ? (
              <div className="rounded-2xl border border-dashed border-[#332D35] bg-[#19161A] px-6 py-14 text-center text-sm text-[#B0A4A9]">
                This investigation has not been finalized yet. Use <strong>Finalize Investigation</strong> when ready to record outcomes and judicial details.
              </div>
            ) : (
              closure_history.map((rec) => (
                <div key={rec.id} className="rounded-2xl border border-[#332D35] bg-[#19161A] p-6 space-y-4 text-sm">
                  <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#332D35] pb-3">
                    <div className="flex items-center gap-2">
                      <Badge variant={rec.record_type === 'CLOSURE' ? 'blue' : 'amber'}>
                        {rec.record_type === 'CLOSURE' ? 'CASE CLOSURE RECORD' : 'CASE REOPEN RECORD'}
                      </Badge>
                      <span className="font-mono text-xs text-[#B0A4A9]">{rec.actor_id} · {formatDate(rec.created_at)}</span>
                    </div>
                    {rec.audit_event_id && <span className="font-mono text-[11px] text-[#7B6F75]">Audit: {rec.audit_event_id.slice(0, 14)}…</span>}
                  </div>

                  {rec.record_type === 'REOPEN' ? (
                    <p className="text-[#D8CBB8]"><strong className="text-[#D4AE75]">Reopening Reason:</strong> {rec.reopen_reason}</p>
                  ) : (
                    <div className="grid gap-4 sm:grid-cols-2">
                      <div>
                        <div className="text-xs uppercase text-[#B0A4A9]">Suspect Status</div>
                        <div className="mt-1 font-medium capitalize text-[#E7D8C2]">{(rec.suspect_status || 'unknown').replace('_', ' ')}</div>
                        {rec.suspects.length > 0 && (
                          <ul className="mt-1 space-y-0.5 text-xs text-[#D8CBB8]">
                            {rec.suspects.map((s, idx) => <li key={idx}>• {s.name}{s.details ? ` — ${s.details}` : ''}</li>)}
                          </ul>
                        )}
                      </div>
                      <div>
                        <div className="text-xs uppercase text-[#B0A4A9]">Conclusion &amp; Outcome</div>
                        <div className="mt-1 font-medium text-[#E7D8C2]">{rec.investigative_conclusion}</div>
                        <div className="mt-0.5 text-xs text-[#C78761]">{rec.case_outcome}</div>
                      </div>
                      <div className="sm:col-span-2">
                        <div className="text-xs uppercase text-[#B0A4A9]">Final Investigation Summary</div>
                        <p className="mt-1 whitespace-pre-line text-[#D8CBB8]">{rec.investigation_summary}</p>
                      </div>
                      {rec.judgment_issued && (
                        <div className="sm:col-span-2 rounded-xl border border-[#C78761]/35 bg-[#121013] p-4 text-xs">
                          <div className="font-semibold uppercase tracking-wider text-[#C78761]">Court Judgment (Separate from Investigative Assessment)</div>
                          <div className="mt-2 grid gap-2 sm:grid-cols-2 text-[#D8CBB8]">
                            <div><strong>Court:</strong> {rec.court_name}</div>
                            <div><strong>Outcome:</strong> {rec.judicial_outcome}</div>
                            {rec.judgment_reference && <div><strong>Reference:</strong> {rec.judgment_reference}</div>}
                            {rec.judgment_date && <div><strong>Date:</strong> {rec.judgment_date}</div>}
                          </div>
                          {rec.judgment_summary && <p className="mt-2 text-[#B0A4A9]">{rec.judgment_summary}</p>}
                          {rec.judgment_link && (
                            <a href={rec.judgment_link} target="_blank" rel="noopener noreferrer" className="mt-2 inline-flex items-center gap-1 text-[#C78761] hover:underline">
                              View Judgment Document <ExternalLink className="h-3 w-3" />
                            </a>
                          )}
                        </div>
                      )}
                    </div>
                  )}
                </div>
              ))
            )}
          </motion.div>
        )}
      </AnimatePresence>

      {/* Finalize Investigation Modal */}
      <CaseClosureModal
        open={closureOpen}
        caseId={c.id}
        caseCode={c.case_code}
        caseName={c.name}
        evidenceList={evidence}
        onClose={() => setClosureOpen(false)}
        onFinalized={async () => {
          setClosureOpen(false);
          setTab('closure');
          setUploadMsg('Investigation formally finalized and locked (CLOSED).');
          await loadDashboard();
        }}
      />

      {/* Reopen Case Modal */}
      <Modal open={reopenOpen} title="Reopen Closed Investigation" onClose={() => setReopenOpen(false)}>
        <form onSubmit={handleReopenCase} className="space-y-4">
          <div className="rounded-xl border border-[#D4AE75]/40 bg-[#D4AE75]/10 p-3.5 text-xs text-[#D4AE75]">
            Reopening restores authorized investigation operations. The previous closure record and final report remain preserved forever and a new audit-chain event will be logged.
          </div>
          <textarea
            rows={4}
            required
            value={reopenReason}
            onChange={(e) => setReopenReason(e.target.value)}
            placeholder="Document the authorized reason for reopening this case..."
            className="w-full rounded-xl border border-[#332D35] bg-[#121013] px-3 py-2 text-sm text-[#E7D8C2] outline-none focus:border-[#C78761]"
          />
          <div className="flex justify-end gap-2">
            <button type="button" onClick={() => setReopenOpen(false)} className="rounded-xl border border-[#332D35] bg-[#221E24] px-4 py-2 text-sm text-[#D8CBB8]">Cancel</button>
            <button type="submit" disabled={reopening} className="rounded-xl bg-[#D4AE75] px-5 py-2 text-sm font-semibold text-[#121013] disabled:opacity-60">
              {reopening ? 'Reopening...' : 'Confirm Reopen'}
            </button>
          </div>
        </form>
      </Modal>

      {/* Soft Delete Modal */}
      <Modal open={Boolean(deleteTarget)} title="Archive / Delete Evidence" onClose={() => setDeleteTarget(null)}>
        {deleteTarget && (
          <form onSubmit={handleConfirmDelete} className="space-y-4">
            <div className="rounded-xl border border-[#D4AE75]/40 bg-[#D4AE75]/10 p-3.5 text-xs text-[#D4AE75]">
              Soft-deleting archives this evidence out of active views. Original file, SHA-256 hash, and audit history remain preserved.
            </div>
            <div className="rounded-xl border border-[#332D35] bg-[#121013] p-3 text-xs">
              <div className="font-semibold text-[#E7D8C2]">{deleteTarget.original_filename}</div>
              <div className="font-mono text-[#B0A4A9]">{deleteTarget.evidence_code}</div>
            </div>
            <textarea rows={3} value={deleteReason} onChange={(e) => setDeleteReason(e.target.value)} placeholder="Reason (recorded in audit log)" className="w-full rounded-xl border border-[#332D35] bg-[#121013] px-3 py-2 text-sm text-[#E7D8C2] outline-none focus:border-[#C78761]" />
            <div className="flex justify-end gap-2">
              <button type="button" onClick={() => setDeleteTarget(null)} className="rounded-xl border border-[#332D35] bg-[#221E24] px-4 py-2 text-sm text-[#D8CBB8]">Cancel</button>
              <button type="submit" disabled={deleting} className="rounded-xl bg-[#B77F7A] px-5 py-2 text-sm font-semibold text-white disabled:opacity-60">
                {deleting ? 'Archiving...' : 'Confirm Soft-Delete'}
              </button>
            </div>
          </form>
        )}
      </Modal>

      {/* Historical Profile Modal */}
      <Modal open={Boolean(selectedHistCase)} title={selectedHistCase?.title || 'Historical Case'} onClose={() => setSelectedHistCase(null)} maxWidth="max-w-3xl">
        {selectedHistCase && (
          <div className="max-h-[72vh] space-y-4 overflow-y-auto pr-1 text-sm">
            {selectedHistCase.sources?.[0] && (
              <ProvenanceStamp mode="intelligence" sourceName={selectedHistCase.sources[0].title} sourceUrl={selectedHistCase.sources[0].url} publicationDate={selectedHistCase.publication_date} retrievedAt={selectedHistCase.retrieved_at} informationType={selectedHistCase.information_type} />
            )}
            <p className="whitespace-pre-line text-[#D8CBB8]">{selectedHistCase.background || selectedHistCase.short_description}</p>
            {selectedHistCase.outcome && (
              <div className="rounded-xl border border-[#332D35] bg-[#121013] p-3 text-xs text-[#D8CBB8]">
                <strong>Documented outcome:</strong> {selectedHistCase.outcome}
              </div>
            )}
          </div>
        )}
      </Modal>
    </Layout>
  );
}
