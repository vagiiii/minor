export type CaseStatus = "Active" | "Review" | "Processing" | "Closed";

export interface CaseRecord {
  id: string;
  name: string;
  category: string;
  owner: string;
  evidence: number;
  status: CaseStatus;
  updatedAt: string;
  source: "demo" | "api";
}

export interface EvidenceRecord {
  id: string;
  caseId: string;
  name: string;
  type: string;
  size: string;
  status: string;
  source: string;
  collectedBy: string;
  acquiredAt: string;
  notes: string;
  fileName: string;
  sha256: string | null;
  sha1?: string | null;
  md5?: string | null;
  processing_job?: { job_id: string; status: "queued"; profile: "full" };
  origin: "fixture" | "local-draft" | "api";
}

export interface InvestigationEvent {
  id: string;
  date: string;
  time: string;
  title: string;
  source: string;
  caseId: string;
  kind: string;
  actor?: string;
}

export interface InvestigatorProfile {
  id: string;
  displayName: string;
  initials: string;
  department: string;
  roleLabel: string;
  role?: "admin" | "investigator" | "reviewer";
  description: string;
}
