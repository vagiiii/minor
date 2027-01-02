import { useCallback, useEffect, useState, type FormEvent } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import {
  AlertCircle,
  ArrowLeft,
  CheckCircle2,
  Download,
  Lock,
  RefreshCw,
  RotateCcw,
  ShieldCheck,
  ShieldX,
  Trash2,
} from 'lucide-react';
import { api, ApiError, formatBytes, formatDate } from '../api';
import { Layout } from '../components/Layout';
import { Badge, ClassificationBadge, PriorityBadge, StatusBadge } from '../components/Badge';
import { GpsCoordinateCard } from '../components/GpsCoordinateCard';
import { ProvenanceStamp } from '../components/ProvenanceStamp';
import { Modal } from '../components/Modal';
import type { EvidenceItem, VerificationRecord } from '../types';

export function EvidenceDetailPage() {
  const { evidenceId } = useParams<{ evidenceId: string }>();
  const navigate = useNavigate();
  const [item, setItem] = useState<EvidenceItem | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [reprocessing, setReprocessing] = useState(false);

  const [verifyOpen, setVerifyOpen] = useState(false);
  const [refFile, setRefFile] = useState<File | null>(null);
  const [refNotes, setRefNotes] = useState('');
  const [verifying, setVerifying] = useState(false);
  const [verifyOutcome, setVerifyOutcome] = useState<{
    verification: VerificationRecord;
    interpretation: string;
    size_difference_bytes: number;
  } | null>(null);

  const [deleteOpen, setDeleteOpen] = useState(false);
  const [deleteReason, setDeleteReason] = useState('');
  const [deleting, setDeleting] = useState(false);

  const loadDetail = useCallback(async () => {
    if (!evidenceId) return;
    try {
      setError('');
      const res = await api.get<{ evidence: EvidenceItem }>(`/api/evidence/${evidenceId}`);
      setItem(res.evidence);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to load evidence details.');
    } finally {
      setLoading(false);
    }
  }, [evidenceId]);

  useEffect(() => {
    loadDetail();
  }, [loadDetail]);

  const handleReprocess = async () => {
    if (!evidenceId) return;
    setReprocessing(true);
    setNotice('');
    try {
      await api.post(`/api/evidence/${evidenceId}/reprocess`);
      setNotice('Metadata extraction and AI analysis refreshed.');
      await loadDetail();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Reprocessing failed.');
    } finally {
      setReprocessing(false);
    }
  };

  const handleVerify = async (e: FormEvent) => {
    e.preventDefault();
    if (!evidenceId || !refFile) return;
    setVerifying(true);
    setVerifyOutcome(null);
    try {
      const form = new FormData();
      form.append('file', refFile);
      form.append('notes', refNotes);
      const res = await api.post<{
        verification: VerificationRecord;
        interpretation: string;
        size_difference_bytes: number;
      }>(`/api/evidence/${evidenceId}/verify`, form);
      setVerifyOutcome(res);
      await loadDetail();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Verification failed.');
    } finally {
      setVerifying(false);
    }
  };

  const handleDelete = async (e: FormEvent) => {
    e.preventDefault();
    if (!item) return;
    setDeleting(true);
    setError('');
    try {
      await api.del(`/api/evidence/${item.id}`, { reason: deleteReason.trim() });
      setDeleteOpen(false);
      navigate(`/cases/${item.case_id}`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to archive evidence.');
    } finally {
      setDeleting(false);
    }
  };

  const handleRestore = async () => {
    if (!item) return;
    try {
      await api.post(`/api/evidence/${item.id}/restore`);
      setNotice('Evidence restored to active investigation views.');
      await loadDetail();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to restore evidence.');
    }
  };

  if (loading) {
    return (
      <Layout>
        <div className="py-20 text-center text-sm text-[#B0A4A9]">Loading evidence record...</div>
      </Layout>
    );
  }

  if (!item) {
    return (
      <Layout>
        <div className="rounded-xl border border-[#B77F7A]/40 bg-[#B77F7A]/15 p-6 text-[#D8A8A3]">{error || 'Evidence not found.'}</div>
      </Layout>
    );
  }

  const caseClosed = item.case?.status === 'CLOSED';
  const metadata = item.metadata || [];
  const gps = item.gps_locations || [];
  const indicators = item.indicators || [];
  const verifications = item.verifications || [];

  return (
    <Layout>
      <div className="mb-6 flex flex-col justify-between gap-4 sm:flex-row sm:items-start">
        <div>
          <Link to={`/cases/${item.case_id}`} className="mb-2 inline-flex items-center gap-1.5 text-sm font-medium text-[#B0A4A9] hover:text-[#E7D8C2]">
            <ArrowLeft className="h-4 w-4" /> Back to Case Dashboard
          </Link>
          <div className="flex flex-wrap items-center gap-3">
            <h1 className="text-2xl font-bold tracking-tight text-[#E7D8C2]">{item.original_filename}</h1>
            <StatusBadge status={item.processing_status} />
            {item.is_deleted && <Badge variant="rose">Archived / Soft-Deleted</Badge>}
            {caseClosed && <Badge variant="blue"><Lock className="h-3 w-3" /> Case Closed</Badge>}
          </div>
          <div className="mt-1.5 flex flex-wrap gap-x-4 gap-y-1 text-sm text-[#B0A4A9]">
            <span className="font-mono text-[#C78761]">{item.evidence_code}</span>
            <span className="capitalize">{item.file_category}</span>
            <span>{formatBytes(item.file_size_bytes)}</span>
            <span>Uploaded {formatDate(item.uploaded_at)} by {item.uploaded_by || 'Unknown'}</span>
          </div>
        </div>

        <div className="flex flex-wrap gap-2">
          <button
            onClick={() => { setVerifyOutcome(null); setRefFile(null); setRefNotes(''); setVerifyOpen(true); }}
            className="inline-flex items-center gap-2 rounded-xl bg-[#C78761] px-4 py-2 text-sm font-semibold text-white hover:bg-[#D49772]"
          >
            <ShieldCheck className="h-4 w-4" /> Verify Evidence
          </button>
          {!caseClosed && !item.is_deleted && (
            <>
              <button onClick={handleReprocess} disabled={reprocessing} className="inline-flex items-center gap-1.5 rounded-xl border border-[#332D35] bg-[#221E24] px-3.5 py-2 text-sm text-[#D8CBB8] hover:bg-[#2D2730]">
                <RefreshCw className={`h-4 w-4 ${reprocessing ? 'animate-spin' : ''}`} /> Re-analyze
              </button>
              <button onClick={() => setDeleteOpen(true)} className="inline-flex items-center gap-1.5 rounded-xl border border-[#B77F7A]/40 bg-[#B77F7A]/15 px-3.5 py-2 text-sm text-[#D8A8A3] hover:bg-[#B77F7A]/25">
                <Trash2 className="h-4 w-4" /> Delete
              </button>
            </>
          )}
          {!caseClosed && item.is_deleted && (
            <button onClick={handleRestore} className="inline-flex items-center gap-1.5 rounded-xl border border-[#A4B092]/40 bg-[#A4B092]/15 px-3.5 py-2 text-sm font-semibold text-[#A4B092] hover:bg-[#A4B092]/25">
              <RotateCcw className="h-4 w-4" /> Restore
            </button>
          )}
          <a href={`/api/evidence/${item.id}/download`} className="inline-flex items-center gap-1.5 rounded-xl border border-[#332D35] bg-[#221E24] px-3.5 py-2 text-sm text-[#D8CBB8] hover:bg-[#2D2730]">
            <Download className="h-4 w-4" /> Original
          </a>
        </div>
      </div>

      {error && (
        <div className="mb-4 flex items-center gap-2 rounded-xl border border-[#B77F7A]/40 bg-[#B77F7A]/15 px-4 py-3 text-sm text-[#D8A8A3]">
          <AlertCircle className="h-4 w-4 shrink-0" /> {error}
        </div>
      )}
      {notice && (
        <div className="mb-4 flex items-center gap-2 rounded-xl border border-[#A4B092]/40 bg-[#A4B092]/15 px-4 py-3 text-sm text-[#A4B092]">
          <CheckCircle2 className="h-4 w-4 shrink-0" /> {notice}
        </div>
      )}
      {item.is_deleted && (
        <div className="mb-5 rounded-xl border border-[#B77F7A]/40 bg-[#B77F7A]/12 px-4 py-3 text-xs text-[#D8A8A3]">
          <strong>Archived (Soft-Deleted)</strong> on {formatDate(item.deleted_at)} by {item.deleted_by || 'Investigator'}.
          {item.deletion_reason ? ` Reason: ${item.deletion_reason}.` : ''} Original file, SHA-256 hash, and audit history remain preserved.
        </div>
      )}

      <div className="mb-6">
        <ProvenanceStamp
          mode="evidence"
          evidenceCode={item.evidence_code}
          caseCode={item.case?.case_code}
          filename={item.original_filename}
          sha256={item.sha256_hash}
          uploadedBy={item.uploaded_by}
          uploadedAt={item.uploaded_at}
          sourceInfo={item.source_info}
          processingStatus={item.processing_status}
          verificationCount={verifications.length}
          exactMatch={verifications[0]?.exact_match ?? null}
          isDeleted={item.is_deleted}
        />
      </div>

      <div className="grid gap-6 lg:grid-cols-3">
        <div className="space-y-6 lg:col-span-2">
          {item.file_category === 'image' && (
            <div className="rounded-2xl border border-[#332D35] bg-[#19161A] p-6">
              <h2 className="mb-3 text-xs font-semibold uppercase tracking-wider text-[#B0A4A9]">Original Evidence Preview</h2>
              <img src={`/api/evidence/${item.id}/download?inline=1`} alt={item.original_filename} className="max-h-96 rounded-xl border border-[#332D35] bg-[#121013] object-contain" />
            </div>
          )}

          <div className="rounded-2xl border border-[#332D35] bg-[#19161A] p-6">
            <h2 className="mb-4 text-base font-semibold text-[#E7D8C2]">Extracted Metadata &amp; EXIF</h2>
            {metadata.length === 0 ? (
              <div className="rounded-xl border border-dashed border-[#332D35] bg-[#121013] p-5 text-sm text-[#B0A4A9]">
                <p className="font-semibold text-[#E7D8C2]">No metadata found.</p>
                <p className="mt-1 text-xs">Metadata may have been stripped by messaging apps, social platforms, screenshots, or export tools.</p>
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-sm">
                  <thead className="border-b border-[#332D35] text-xs uppercase text-[#B0A4A9]">
                    <tr>
                      <th className="pb-2 pr-4">Category</th>
                      <th className="pb-2 pr-4">Field</th>
                      <th className="pb-2">Value</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#332D35]/60">
                    {metadata.map((m) => (
                      <tr key={m.id}>
                        <td className="py-2 pr-4"><Badge variant="slate">{m.category}</Badge></td>
                        <td className="py-2 pr-4 font-mono text-xs text-[#C78761]">{m.field_key}</td>
                        <td className="break-all py-2 text-xs text-[#E7D8C2]">{m.field_value || '—'}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>

          {item.transcript && (
            <div className="rounded-2xl border border-[#332D35] bg-[#19161A] p-6">
              <h2 className="mb-2 text-base font-semibold text-[#E7D8C2]">Audio Transcription</h2>
              {item.transcript.message && <p className="text-sm text-[#B0A4A9]">{item.transcript.message}</p>}
              {item.transcript.text && <p className="mt-2 whitespace-pre-wrap text-sm text-[#D8CBB8]">{item.transcript.text}</p>}
              {item.transcript.segments && item.transcript.segments.length > 0 && (
                <div className="mt-3 space-y-1.5">
                  {item.transcript.segments.map((s, i) => (
                    <div key={i} className="text-xs text-[#D8CBB8]">
                      <span className="mr-2 font-mono text-[#C78761]">[{s.start.toFixed(1)}s – {s.end.toFixed(1)}s]</span>
                      {s.text}
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}

          {item.extracted_text_preview && (
            <div className="rounded-2xl border border-[#332D35] bg-[#19161A] p-6">
              <h2 className="mb-2 text-base font-semibold text-[#E7D8C2]">Extracted Text Preview</h2>
              <pre className="max-h-72 overflow-auto whitespace-pre-wrap rounded-xl border border-[#332D35] bg-[#121013] p-4 font-mono text-xs text-[#D8CBB8]">
                {item.extracted_text_preview}
              </pre>
            </div>
          )}
        </div>

        <div className="space-y-6">
          <div className="rounded-2xl border border-[#332D35] bg-[#19161A] p-6">
            <h2 className="text-base font-semibold text-[#E7D8C2]">AI Forensic Analysis</h2>
            {item.ai_summary ? (
              <div className="mt-2 space-y-2 text-sm text-[#D8CBB8]">
                <Badge variant="indigo">{item.ai_summary.analysis_mode}</Badge>
                <p>{item.ai_summary.summary_text}</p>
                <p className="text-xs text-[#B0A4A9]">{item.ai_summary.caveat}</p>
              </div>
            ) : (
              <p className="mt-2 text-sm text-[#B0A4A9]">Analysis summary unavailable.</p>
            )}
          </div>

          <div className="rounded-2xl border border-[#332D35] bg-[#19161A] p-6">
            <h2 className="mb-3 text-base font-semibold text-[#E7D8C2]">Indicators ({indicators.length})</h2>
            <div className="space-y-3">
              {indicators.map((ind) => (
                <div key={ind.id} className="rounded-xl border border-[#332D35]/80 bg-[#121013] p-3">
                  <div className="flex flex-wrap gap-1.5">
                    <PriorityBadge priority={ind.priority} />
                    <ClassificationBadge classification={ind.classification} />
                  </div>
                  <div className="mt-2 text-sm font-semibold text-[#E7D8C2]">{ind.title}</div>
                  <p className="mt-1 text-xs text-[#B0A4A9]">{ind.description}</p>
                </div>
              ))}
            </div>
          </div>

          <div className="rounded-2xl border border-[#332D35] bg-[#19161A] p-6">
            <h2 className="mb-3 text-base font-semibold text-[#E7D8C2]">GPS Information</h2>
            {gps.length === 0 ? (
              <p className="text-xs text-[#B0A4A9]">No valid GPS coordinates found. Metadata may be unavailable, stripped, or invalid.</p>
            ) : (
              <div className="space-y-3">{gps.map((g) => <GpsCoordinateCard key={g.id} location={g} />)}</div>
            )}
          </div>

          <div className="rounded-2xl border border-[#332D35] bg-[#19161A] p-6">
            <h2 className="mb-3 text-base font-semibold text-[#E7D8C2]">Verification History ({verifications.length})</h2>
            {verifications.length === 0 ? (
              <p className="text-sm text-[#B0A4A9]">No verification comparisons recorded yet.</p>
            ) : (
              <div className="space-y-2.5">
                {verifications.map((v) => (
                  <div key={v.id} className="rounded-xl border border-[#332D35]/80 bg-[#121013] p-3 text-xs">
                    <div className="flex items-center justify-between font-semibold">
                      <span className={v.exact_match ? 'text-[#A4B092]' : 'text-[#D8A8A3]'}>{v.result_label}</span>
                      <span className="text-[#7B6F75]">{formatDate(v.verified_at)}</span>
                    </div>
                    <div className="mt-1 truncate text-[#D8CBB8]">Ref: {v.reference_filename}</div>
                    <div className="mt-0.5 font-mono text-[11px] text-[#B0A4A9]">{v.reference_sha256.slice(0, 20)}…</div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>

      <Modal open={verifyOpen} title="Verify Evidence Integrity (SHA-256)" onClose={() => setVerifyOpen(false)}>
        <form onSubmit={handleVerify} className="space-y-4">
          <p className="text-sm text-[#B0A4A9]">Upload a reference copy to compare its SHA-256 hash against the preserved original evidence.</p>
          <input type="file" required onChange={(e) => setRefFile(e.target.files?.[0] || null)} className="w-full rounded-xl border border-[#332D35] bg-[#121013] px-3 py-2 text-sm text-[#E7D8C2]" />
          <input type="text" value={refNotes} onChange={(e) => setRefNotes(e.target.value)} placeholder="Notes (optional)" className="w-full rounded-xl border border-[#332D35] bg-[#121013] px-3 py-2 text-sm text-[#E7D8C2] outline-none focus:border-[#C78761]" />
          {verifyOutcome && (
            <div className={`rounded-xl border p-4 text-sm ${verifyOutcome.verification.exact_match ? 'border-[#A4B092]/40 bg-[#A4B092]/15 text-[#A4B092]' : 'border-[#B77F7A]/40 bg-[#B77F7A]/15 text-[#D8A8A3]'}`}>
              <div className="flex items-center gap-2 font-semibold">
                {verifyOutcome.verification.exact_match ? <CheckCircle2 className="h-5 w-5" /> : <ShieldX className="h-5 w-5" />}
                {verifyOutcome.verification.result_label}
              </div>
              <p className="mt-1.5 text-xs text-[#D8CBB8]">{verifyOutcome.interpretation}</p>
              <div className="mt-2 space-y-1 font-mono text-[11px] opacity-90">
                <div className="break-all">Original:  {verifyOutcome.verification.original_sha256}</div>
                <div className="break-all">Reference: {verifyOutcome.verification.reference_sha256}</div>
              </div>
            </div>
          )}
          <div className="flex justify-end gap-2 pt-2">
            <button type="button" onClick={() => setVerifyOpen(false)} className="rounded-xl border border-[#332D35] bg-[#221E24] px-4 py-2 text-sm text-[#D8CBB8]">Close</button>
            <button type="submit" disabled={verifying || !refFile} className="rounded-xl bg-[#C78761] px-5 py-2 text-sm font-semibold text-white hover:bg-[#D49772] disabled:opacity-60">
              {verifying ? 'Comparing...' : 'Compare SHA-256'}
            </button>
          </div>
        </form>
      </Modal>

      <Modal open={deleteOpen} title="Archive / Delete Evidence" onClose={() => setDeleteOpen(false)}>
        <form onSubmit={handleDelete} className="space-y-4">
          <div className="rounded-xl border border-[#D4AE75]/40 bg-[#D4AE75]/10 p-3.5 text-xs text-[#D4AE75]">
            Performs a <strong>forensic soft-delete (tombstone)</strong>. Original file, SHA-256 digest, and audit history remain preserved.
          </div>
          <div className="rounded-xl border border-[#332D35] bg-[#121013] p-3 text-xs">
            <div className="font-semibold text-[#E7D8C2]">{item.original_filename}</div>
            <div className="font-mono text-[#B0A4A9]">{item.evidence_code}</div>
          </div>
          <textarea rows={3} value={deleteReason} onChange={(e) => setDeleteReason(e.target.value)} placeholder="Reason for removal (recorded in audit log)" className="w-full rounded-xl border border-[#332D35] bg-[#121013] px-3 py-2 text-sm text-[#E7D8C2] outline-none focus:border-[#C78761]" />
          <div className="flex justify-end gap-2 pt-2">
            <button type="button" onClick={() => setDeleteOpen(false)} className="rounded-xl border border-[#332D35] bg-[#221E24] px-4 py-2 text-sm text-[#D8CBB8]">Cancel</button>
            <button type="submit" disabled={deleting} className="rounded-xl bg-[#B77F7A] px-5 py-2 text-sm font-semibold text-white hover:bg-[#C48D88] disabled:opacity-60">
              {deleting ? 'Archiving...' : 'Confirm Soft-Delete'}
            </button>
          </div>
        </form>
      </Modal>
    </Layout>
  );
}
