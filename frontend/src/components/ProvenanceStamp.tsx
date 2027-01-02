import { CheckCircle2, Clock, ExternalLink, FileCheck2, Lock, ShieldAlert, Sparkles } from 'lucide-react';
import { formatDate } from '../api';
import { Badge } from './Badge';

interface EvidenceProvenanceProps {
  mode: 'evidence';
  evidenceCode: string;
  caseCode?: string;
  filename: string;
  sha256: string;
  uploadedBy?: string | null;
  uploadedAt: string;
  sourceInfo?: string | null;
  processingStatus: string;
  verificationCount: number;
  exactMatch?: boolean | null;
  isDeleted?: boolean;
}

interface IntelligenceProvenanceProps {
  mode: 'intelligence';
  sourceName: string;
  sourceUrl?: string;
  publicationDate?: string;
  retrievedAt?: string | null;
  informationType?: string;
  classification?: string;
  compact?: boolean;
}

interface ClosureProvenanceProps {
  mode: 'closure';
  actorId?: string | null;
  closedAt: string;
  outcome: string;
  reportRef?: string;
  auditEventId?: string | null;
}

export type ProvenanceStampProps =
  | EvidenceProvenanceProps
  | IntelligenceProvenanceProps
  | ClosureProvenanceProps;

export function ProvenanceStamp(props: ProvenanceStampProps) {
  if (props.mode === 'closure') {
    return (
      <div className="rounded-xl border border-[#729D94]/45 bg-[#19161A] p-4 text-xs">
        <div className="mb-2.5 flex flex-wrap items-center justify-between gap-2 border-b border-[#332D35] pb-2">
          <span className="inline-flex items-center gap-1.5 font-semibold uppercase tracking-wider text-[#729D94]">
            <Lock className="h-3.5 w-3.5" />
            Case Finalization Provenance Stamp
          </span>
          <Badge variant="blue">CLOSED · RECORDED</Badge>
        </div>
        <div className="grid gap-x-6 gap-y-2 sm:grid-cols-2 lg:grid-cols-4">
          <div>
            <span className="text-[10px] uppercase tracking-wider text-[#B0A4A9]">Finalizing Investigator</span>
            <div className="font-mono font-semibold text-[#E7D8C2]">{props.actorId || 'Unknown'}</div>
          </div>
          <div>
            <span className="text-[10px] uppercase tracking-wider text-[#B0A4A9]">Finalization Timestamp</span>
            <div className="text-[#E7D8C2]">{formatDate(props.closedAt)}</div>
          </div>
          <div>
            <span className="text-[10px] uppercase tracking-wider text-[#B0A4A9]">Case Outcome</span>
            <div className="font-medium text-[#D4AE75]">{props.outcome}</div>
          </div>
          <div>
            <span className="text-[10px] uppercase tracking-wider text-[#B0A4A9]">Audit Event ID</span>
            <div className="truncate font-mono text-[#B0A4A9]" title={props.auditEventId || ''}>
              {props.auditEventId ? `${props.auditEventId.slice(0, 18)}…` : 'Recorded'}
            </div>
          </div>
          {props.reportRef && (
            <div className="sm:col-span-2 lg:col-span-4">
              <span className="text-[10px] uppercase tracking-wider text-[#B0A4A9]">Final Report Reference</span>
              <div className="font-mono text-[#E7D8C2]">{props.reportRef}</div>
            </div>
          )}
        </div>
      </div>
    );
  }

  if (props.mode === 'evidence') {
    const verified = props.verificationCount > 0 && props.exactMatch === true;
    const mismatch = props.verificationCount > 0 && props.exactMatch === false;

    return (
      <div className="rounded-xl border border-[#332D35] bg-[#19161A] p-4 text-xs">
        <div className="mb-2.5 flex flex-wrap items-center justify-between gap-2 border-b border-[#332D35] pb-2">
          <span className="inline-flex items-center gap-1.5 font-semibold uppercase tracking-wider text-[#D4AE75]">
            <FileCheck2 className="h-3.5 w-3.5 text-[#C78761]" />
            Forensic Evidence Provenance Stamp
          </span>
          <div className="flex flex-wrap gap-1.5">
            {props.isDeleted && <Badge variant="rose">Archived / Soft-Deleted</Badge>}
            {verified && <Badge variant="emerald">Verified Match</Badge>}
            {mismatch && <Badge variant="amber">Hash Mismatch</Badge>}
            {!verified && !mismatch && <Badge variant="slate">Unverified Copy</Badge>}
          </div>
        </div>
        <div className="grid gap-x-6 gap-y-2.5 sm:grid-cols-2 lg:grid-cols-3">
          <div>
            <span className="text-[10px] uppercase tracking-wider text-[#B0A4A9]">Evidence ID</span>
            <div className="font-mono font-semibold text-[#C78761]">{props.evidenceCode}</div>
          </div>
          {props.caseCode && (
            <div>
              <span className="text-[10px] uppercase tracking-wider text-[#B0A4A9]">Case ID</span>
              <div className="font-mono font-semibold text-[#E7D8C2]">{props.caseCode}</div>
            </div>
          )}
          <div>
            <span className="text-[10px] uppercase tracking-wider text-[#B0A4A9]">Original File</span>
            <div className="truncate font-medium text-[#E7D8C2]" title={props.filename}>{props.filename}</div>
          </div>
          <div>
            <span className="text-[10px] uppercase tracking-wider text-[#B0A4A9]">Uploaded By</span>
            <div className="font-mono text-[#E7D8C2]">{props.uploadedBy || 'Unknown'}</div>
          </div>
          <div>
            <span className="text-[10px] uppercase tracking-wider text-[#B0A4A9]">Upload Timestamp</span>
            <div className="text-[#E7D8C2]">{formatDate(props.uploadedAt)}</div>
          </div>
          <div>
            <span className="text-[10px] uppercase tracking-wider text-[#B0A4A9]">Acquisition / Source</span>
            <div className="truncate text-[#E7D8C2]">{props.sourceInfo || 'Direct investigator upload'}</div>
          </div>
          <div className="sm:col-span-2 lg:col-span-3">
            <span className="text-[10px] uppercase tracking-wider text-[#B0A4A9]">SHA-256 Digest</span>
            <div className="mt-1 break-all rounded-lg border border-[#332D35] bg-[#121013] px-3 py-1.5 font-mono text-[11px] text-[#729D94]">
              {props.sha256}
            </div>
          </div>
        </div>
      </div>
    );
  }

  const isAi =
    (props.classification || '').toUpperCase().includes('AI') ||
    (props.informationType || '').toUpperCase().includes('AI');
  const isClaim = (props.informationType || '').toUpperCase() === 'REPORTED_CLAIM';

  return (
    <div
      className={`rounded-xl border border-[#332D35] bg-[#121013] ${
        props.compact ? 'px-3 py-2 text-[11px]' : 'px-4 py-3 text-xs'
      }`}
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <span className="inline-flex items-center gap-1 font-semibold uppercase tracking-wider text-[#B0A4A9]">
            {isAi ? (
              <Sparkles className="h-3.5 w-3.5 text-[#C78761]" />
            ) : isClaim ? (
              <ShieldAlert className="h-3.5 w-3.5 text-[#D4AE75]" />
            ) : (
              <CheckCircle2 className="h-3.5 w-3.5 text-[#A4B092]" />
            )}
            Source:
          </span>
          {props.sourceUrl ? (
            <a
              href={props.sourceUrl}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center gap-1 font-medium text-[#729D94] hover:text-[#9BC4BC] hover:underline"
            >
              {props.sourceName}
              <ExternalLink className="h-3 w-3" />
            </a>
          ) : (
            <span className="font-medium text-[#E7D8C2]">{props.sourceName}</span>
          )}
        </div>
        <div className="flex flex-wrap items-center gap-1.5">
          {isAi ? (
            <Badge variant="indigo">AI Assessment</Badge>
          ) : isClaim ? (
            <Badge variant="amber">Reported Claim</Badge>
          ) : (
            <Badge variant="emerald">Public Record</Badge>
          )}
        </div>
      </div>
      <div className="mt-1.5 flex flex-wrap gap-x-4 gap-y-1 text-[11px] text-[#B0A4A9]">
        {props.publicationDate && (
          <span>Published/Updated: <strong className="text-[#E7D8C2]">{props.publicationDate}</strong></span>
        )}
        {props.retrievedAt && (
          <span className="inline-flex items-center gap-1">
            <Clock className="h-3 w-3" /> Retrieved: <strong className="text-[#E7D8C2]">{formatDate(props.retrievedAt)}</strong>
          </span>
        )}
      </div>
    </div>
  );
}
