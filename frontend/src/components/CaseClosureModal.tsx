import { useState, type FormEvent } from 'react';
import { motion } from 'framer-motion';
import { AlertCircle, CheckCircle2, Plus, Trash2 } from 'lucide-react';
import { Modal } from './Modal';
import { api, ApiError } from '../api';
import type { EvidenceItem } from '../types';

const SUSPECT_OPTIONS = [
  { value: 'identified', label: 'Primary suspect identified' },
  { value: 'multiple', label: 'Multiple suspects identified' },
  { value: 'unknown', label: 'Unknown / unidentified suspect' },
  { value: 'none_identified', label: 'No suspect identified' },
];

const CONCLUSION_OPTIONS = [
  'Identified individual',
  'Multiple identified individuals',
  'Unknown perpetrator',
  'No perpetrator established',
  'Evidence insufficient to establish responsibility',
  'Investigation inconclusive',
];

const OUTCOME_OPTIONS = [
  'Suspect identified; investigation completed',
  'Referred for prosecution',
  'Conviction recorded',
  'Acquittal recorded',
  'No further action',
  'Insufficient evidence',
  'Inconclusive investigation',
  'Unresolved investigation',
  'Other documented outcome',
];

interface CaseClosureModalProps {
  open: boolean;
  caseId: string;
  caseCode: string;
  caseName: string;
  evidenceList: EvidenceItem[];
  onClose: () => void;
  onFinalized: () => void;
}

export function CaseClosureModal({
  open,
  caseId,
  caseCode,
  caseName,
  evidenceList,
  onClose,
  onFinalized,
}: CaseClosureModalProps) {
  const [step, setStep] = useState<'form' | 'review'>('form');
  const [error, setError] = useState('');
  const [submitting, setSubmitting] = useState(false);

  // A. Primary suspect
  const [suspectStatus, setSuspectStatus] = useState('unknown');
  const [suspects, setSuspects] = useState<{ name: string; details: string }[]>([{ name: '', details: '' }]);
  const [suspectNotes, setSuspectNotes] = useState('');

  // B. Investigative conclusion
  const [conclusion, setConclusion] = useState(CONCLUSION_OPTIONS[2]);

  // C. Case outcome
  const [outcome, setOutcome] = useState(OUTCOME_OPTIONS[7]);
  const [outcomeDetails, setOutcomeDetails] = useState('');

  // D. Judicial info
  const [judgmentIssued, setJudgmentIssued] = useState(false);
  const [courtName, setCourtName] = useState('');
  const [judgmentRef, setJudgmentRef] = useState('');
  const [judgmentDate, setJudgmentDate] = useState('');
  const [judgmentSummary, setJudgmentSummary] = useState('');
  const [judicialOutcome, setJudicialOutcome] = useState('');
  const [judgmentLink, setJudgmentLink] = useState('');

  // E. Final summary
  const [summary, setSummary] = useState('');
  const [mainFindings, setMainFindings] = useState('');
  const [supportingEvidence, setSupportingEvidence] = useState<string[]>([]);
  const [limitations, setLimitations] = useState('');
  const [finalRemarks, setFinalRemarks] = useState('');
  const [finalReportRef, setFinalReportRef] = useState('');

  const inputCls =
    'mt-1 w-full rounded-xl border border-[#332D35] bg-[#121013] px-3 py-2 text-sm text-[#E7D8C2] placeholder-[#7B6F75] outline-none focus:border-[#C78761]';

  const resetAndClose = () => {
    setStep('form');
    setError('');
    onClose();
  };

  const handleGoReview = (e: FormEvent) => {
    e.preventDefault();
    setError('');
    const validSuspects = suspects.filter((s) => s.name.trim());
    if ((suspectStatus === 'identified' || suspectStatus === 'multiple') && validSuspects.length === 0) {
      setError('Enter at least one suspect name or select Unknown / No suspect identified.');
      return;
    }
    if (outcome === 'Other documented outcome' && !outcomeDetails.trim()) {
      setError('Provide an explanation for "Other documented outcome".');
      return;
    }
    if (judgmentIssued && (!courtName.trim() || !judicialOutcome.trim())) {
      setError('When a court judgment was issued, provide the court name and final judicial outcome.');
      return;
    }
    if (!summary.trim()) {
      setError('Provide a final investigation summary before proceeding to review.');
      return;
    }
    setStep('review');
  };

  const handleSubmitFinal = async () => {
    setSubmitting(true);
    setError('');
    try {
      await api.post(`/api/cases/${caseId}/finalize`, {
        suspect_status: suspectStatus,
        suspects: suspects.filter((s) => s.name.trim()),
        suspect_notes: suspectNotes.trim(),
        investigative_conclusion: conclusion,
        case_outcome: outcome,
        outcome_details: outcomeDetails.trim(),
        judgment_issued: judgmentIssued,
        court_name: courtName.trim(),
        judgment_reference: judgmentRef.trim(),
        judgment_date: judgmentDate.trim(),
        judgment_summary: judgmentSummary.trim(),
        judicial_outcome: judicialOutcome.trim(),
        judgment_link: judgmentLink.trim(),
        investigation_summary: summary.trim(),
        main_findings: mainFindings.trim(),
        supporting_evidence: supportingEvidence,
        limitations: limitations.trim(),
        final_remarks: finalRemarks.trim(),
        final_report_ref: finalReportRef.trim(),
      });
      setStep('form');
      onFinalized();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to finalize investigation.');
      setStep('form');
    } finally {
      setSubmitting(false);
    }
  };

  const toggleEv = (code: string) => {
    setSupportingEvidence((prev) =>
      prev.includes(code) ? prev.filter((x) => x !== code) : [...prev, code],
    );
  };

  return (
    <Modal
      open={open}
      title={step === 'form' ? 'Finalize Investigation' : 'Review & Confirm Case Closure'}
      onClose={resetAndClose}
      maxWidth="max-w-3xl"
    >
      <div className="max-h-[75vh] overflow-y-auto pr-1">
        {error && (
          <div className="mb-4 flex items-start gap-2 rounded-xl border border-[#B77F7A]/40 bg-[#B77F7A]/15 px-3.5 py-2.5 text-xs text-[#D8A8A3]">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
            <span>{error}</span>
          </div>
        )}

        {step === 'form' ? (
          <form onSubmit={handleGoReview} className="space-y-6 text-sm">
            <div className="rounded-xl border border-[#332D35] bg-[#121013] px-4 py-3 text-xs text-[#B0A4A9]">
              Finalizing <strong className="text-[#E7D8C2]">{caseName}</strong>{' '}
              (<span className="font-mono text-[#C78761]">{caseCode}</span>) transitions the case to{' '}
              <strong className="text-[#E7D8C2]">CLOSED</strong> (read-only) while preserving all evidence,
              metadata, intelligence, and hash-chained audit logs.
            </div>

            {/* A. Suspect */}
            <section className="space-y-3 rounded-xl border border-[#332D35] bg-[#121013]/60 p-4">
              <h4 className="text-xs font-semibold uppercase tracking-wider text-[#C78761]">A. Primary Suspect Information</h4>
              <select value={suspectStatus} onChange={(e) => setSuspectStatus(e.target.value)} className={inputCls}>
                {SUSPECT_OPTIONS.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
              </select>

              {(suspectStatus === 'identified' || suspectStatus === 'multiple') && (
                <div className="space-y-2">
                  {suspects.map((s, idx) => (
                    <div key={idx} className="flex flex-col gap-2 sm:flex-row">
                      <input
                        placeholder="Full name or documented identity"
                        value={s.name}
                        onChange={(e) => {
                          const next = [...suspects];
                          next[idx].name = e.target.value;
                          setSuspects(next);
                        }}
                        className={inputCls}
                      />
                      <input
                        placeholder="Identifying notes (optional)"
                        value={s.details}
                        onChange={(e) => {
                          const next = [...suspects];
                          next[idx].details = e.target.value;
                          setSuspects(next);
                        }}
                        className={inputCls}
                      />
                      {suspects.length > 1 && (
                        <button
                          type="button"
                          onClick={() => setSuspects(suspects.filter((_, i) => i !== idx))}
                          className="mt-1 rounded-xl border border-[#B77F7A]/40 px-2.5 text-[#D8A8A3] hover:bg-[#B77F7A]/15"
                        >
                          <Trash2 className="h-4 w-4" />
                        </button>
                      )}
                    </div>
                  ))}
                  {suspectStatus === 'multiple' && (
                    <button
                      type="button"
                      onClick={() => setSuspects([...suspects, { name: '', details: '' }])}
                      className="inline-flex items-center gap-1 text-xs font-medium text-[#C78761] hover:underline"
                    >
                      <Plus className="h-3.5 w-3.5" /> Add another suspect
                    </button>
                  )}
                </div>
              )}

              <textarea
                rows={2}
                value={suspectNotes}
                onChange={(e) => setSuspectNotes(e.target.value)}
                placeholder="Additional investigative notes regarding suspect identification (optional)"
                className={inputCls}
              />
            </section>

            {/* B. Investigative conclusion & C. Case outcome */}
            <section className="grid gap-4 rounded-xl border border-[#332D35] bg-[#121013]/60 p-4 sm:grid-cols-2">
              <div>
                <h4 className="mb-1 text-xs font-semibold uppercase tracking-wider text-[#C78761]">B. Investigative Conclusion</h4>
                <select value={conclusion} onChange={(e) => setConclusion(e.target.value)} className={inputCls}>
                  {CONCLUSION_OPTIONS.map((o) => <option key={o} value={o}>{o}</option>)}
                </select>
              </div>
              <div>
                <h4 className="mb-1 text-xs font-semibold uppercase tracking-wider text-[#C78761]">C. Case Outcome</h4>
                <select value={outcome} onChange={(e) => setOutcome(e.target.value)} className={inputCls}>
                  {OUTCOME_OPTIONS.map((o) => <option key={o} value={o}>{o}</option>)}
                </select>
              </div>
              <div className="sm:col-span-2">
                <textarea
                  rows={2}
                  value={outcomeDetails}
                  onChange={(e) => setOutcomeDetails(e.target.value)}
                  placeholder="Additional explanation of the investigative outcome (required for 'Other documented outcome')"
                  className={inputCls}
                />
              </div>
            </section>

            {/* D. Judicial Information */}
            <section className="space-y-3 rounded-xl border border-[#332D35] bg-[#121013]/60 p-4">
              <div className="flex items-center justify-between">
                <h4 className="text-xs font-semibold uppercase tracking-wider text-[#C78761]">D. Judicial Information</h4>
                <label className="flex cursor-pointer items-center gap-2 text-xs text-[#D8CBB8]">
                  <input
                    type="checkbox"
                    checked={judgmentIssued}
                    onChange={(e) => setJudgmentIssued(e.target.checked)}
                    className="rounded border-[#332D35] bg-[#19161A]"
                  />
                  Court judgment issued
                </label>
              </div>
              <p className="text-[11px] text-[#B0A4A9]">
                Judicial findings are recorded separately from the investigator’s assessment. Leave unchecked if no court judgment exists.
              </p>

              {judgmentIssued && (
                <div className="grid gap-3 sm:grid-cols-2">
                  <input placeholder="Court name *" value={courtName} onChange={(e) => setCourtName(e.target.value)} className={inputCls} />
                  <input placeholder="Case / judgment reference" value={judgmentRef} onChange={(e) => setJudgmentRef(e.target.value)} className={inputCls} />
                  <input type="date" value={judgmentDate} onChange={(e) => setJudgmentDate(e.target.value)} className={inputCls} />
                  <input placeholder="Final judicial outcome *" value={judicialOutcome} onChange={(e) => setJudicialOutcome(e.target.value)} className={inputCls} />
                  <input placeholder="Judgment link (https://...)" value={judgmentLink} onChange={(e) => setJudgmentLink(e.target.value)} className={`${inputCls} sm:col-span-2`} />
                  <textarea rows={2} placeholder="Judgment summary" value={judgmentSummary} onChange={(e) => setJudgmentSummary(e.target.value)} className={`${inputCls} sm:col-span-2`} />
                </div>
              )}
            </section>

            {/* E. Final Summary */}
            <section className="space-y-3 rounded-xl border border-[#332D35] bg-[#121013]/60 p-4">
              <h4 className="text-xs font-semibold uppercase tracking-wider text-[#C78761]">E. Final Investigation Summary</h4>
              <textarea
                rows={3}
                required
                value={summary}
                onChange={(e) => setSummary(e.target.value)}
                placeholder="Brief description of the investigation and core rationale *"
                className={inputCls}
              />
              <textarea
                rows={2}
                value={mainFindings}
                onChange={(e) => setMainFindings(e.target.value)}
                placeholder="Main findings"
                className={inputCls}
              />
              {evidenceList.length > 0 && (
                <div>
                  <span className="text-xs text-[#B0A4A9]">Supporting evidence items:</span>
                  <div className="mt-1.5 flex max-h-28 flex-wrap gap-1.5 overflow-y-auto">
                    {evidenceList.map((ev) => {
                      const active = supportingEvidence.includes(ev.evidence_code);
                      return (
                        <button
                          key={ev.id}
                          type="button"
                          onClick={() => toggleEv(ev.evidence_code)}
                          className={`rounded-lg border px-2.5 py-1 font-mono text-[11px] transition ${
                            active
                              ? 'border-[#C78761] bg-[#C78761]/20 text-[#C78761]'
                              : 'border-[#332D35] bg-[#19161A] text-[#B0A4A9] hover:text-[#E7D8C2]'
                          }`}
                        >
                          {ev.evidence_code} · {ev.original_filename.slice(0, 18)}
                        </button>
                      );
                    })}
                  </div>
                </div>
              )}
              <textarea
                rows={2}
                value={limitations}
                onChange={(e) => setLimitations(e.target.value)}
                placeholder="Outstanding uncertainties or limitations"
                className={inputCls}
              />
              <div className="grid gap-3 sm:grid-cols-2">
                <input placeholder="Final report reference / ID" value={finalReportRef} onChange={(e) => setFinalReportRef(e.target.value)} className={inputCls} />
                <input placeholder="Final remarks" value={finalRemarks} onChange={(e) => setFinalRemarks(e.target.value)} className={inputCls} />
              </div>
            </section>

            <div className="flex justify-end gap-2 pt-2">
              <button type="button" onClick={resetAndClose} className="rounded-xl border border-[#332D35] bg-[#221E24] px-4 py-2 text-sm text-[#D8CBB8] hover:bg-[#2D2730]">
                Cancel
              </button>
              <button type="submit" className="rounded-xl bg-[#C78761] px-5 py-2 text-sm font-semibold text-white hover:bg-[#D49772]">
                Review Closure →
              </button>
            </div>
          </form>
        ) : (
          <motion.div initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} className="space-y-4 text-sm">
            <div className="rounded-xl border border-[#D4AE75]/40 bg-[#D4AE75]/10 p-3.5 text-xs text-[#D4AE75]">
              Please verify all details carefully. Confirming closure will mark this case <strong>CLOSED</strong> (read-only) and append a permanent event to the hash-chained audit log.
            </div>
            <div className="space-y-2.5 rounded-xl border border-[#332D35] bg-[#121013] p-4 text-xs">
              <div><span className="text-[#B0A4A9]">Case:</span> <strong className="text-[#E7D8C2]">{caseName} ({caseCode})</strong></div>
              <div><span className="text-[#B0A4A9]">Suspect Status:</span> <strong className="text-[#E7D8C2] capitalize">{suspectStatus.replace('_', ' ')}</strong></div>
              {suspects.filter((s) => s.name.trim()).length > 0 && (
                <div><span className="text-[#B0A4A9]">Suspect(s):</span> <strong className="text-[#E7D8C2]">{suspects.filter((s) => s.name.trim()).map((s) => s.name).join(', ')}</strong></div>
              )}
              <div><span className="text-[#B0A4A9]">Investigative Conclusion:</span> <strong className="text-[#E7D8C2]">{conclusion}</strong></div>
              <div><span className="text-[#B0A4A9]">Case Outcome:</span> <strong className="text-[#C78761]">{outcome}</strong></div>
              <div><span className="text-[#B0A4A9]">Court Judgment Issued:</span> <strong className="text-[#E7D8C2]">{judgmentIssued ? `Yes (${courtName} — ${judicialOutcome})` : 'No'}</strong></div>
              <div><span className="text-[#B0A4A9]">Summary:</span> <p className="mt-1 text-[#D8CBB8]">{summary}</p></div>
              {finalReportRef && <div><span className="text-[#B0A4A9]">Report Ref:</span> <span className="font-mono text-[#E7D8C2]">{finalReportRef}</span></div>}
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <button type="button" onClick={() => setStep('form')} className="rounded-xl border border-[#332D35] bg-[#221E24] px-4 py-2 text-sm text-[#D8CBB8]">
                ← Back to Edit
              </button>
              <button
                type="button"
                disabled={submitting}
                onClick={handleSubmitFinal}
                className="inline-flex items-center gap-2 rounded-xl bg-[#C78761] px-5 py-2 text-sm font-semibold text-white hover:bg-[#D49772] disabled:opacity-60"
              >
                <CheckCircle2 className="h-4 w-4" />
                {submitting ? 'Finalizing...' : 'Confirm & Close Case'}
              </button>
            </div>
          </motion.div>
        )}
      </div>
    </Modal>
  );
}
