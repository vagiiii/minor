import { useEffect, useState } from "react";
import type { EvidenceRecord } from "./models";
import { demoEvidenceRecords } from "./demoData";

export interface LocalEvidenceDraft extends Omit<EvidenceRecord, "origin" | "sha256"> {
  status: "Local draft — not uploaded";
  createdAt: string;
}

const draftRecords: LocalEvidenceDraft[] = [];
const MAX_DRAFT_RECORDS = 250;
let apiEvidenceRecords: EvidenceRecord[] | null = null;
const EVIDENCE_CHANGED = "trace-df:evidence-changed";

function isLocalEvidenceDraft(value: unknown): value is LocalEvidenceDraft {
  if (!value || typeof value !== "object") return false;
  const item = value as Record<string, unknown>;
  return typeof item.id === "string" && item.id.length <= 80 &&
    typeof item.caseId === "string" && item.caseId.length <= 80 &&
    typeof item.name === "string" && item.name.trim().length > 0 && item.name.length <= 120 &&
    typeof item.type === "string" && item.type.length <= 80 &&
    typeof item.size === "string" && item.size.length <= 40 &&
    typeof item.source === "string" && item.source.length <= 160 &&
    typeof item.collectedBy === "string" && item.collectedBy.length <= 120 &&
    typeof item.acquiredAt === "string" && item.acquiredAt.length <= 80 &&
    typeof item.notes === "string" && item.notes.length <= 500 &&
    typeof item.fileName === "string" && item.fileName.length <= 255 &&
    typeof item.status === "string" && item.status.length <= 60 &&
    typeof item.createdAt === "string" && item.createdAt.length <= 80;
}

function notifyEvidenceChange(): void {
  if (typeof window !== "undefined") window.dispatchEvent(new CustomEvent(EVIDENCE_CHANGED));
}

export function loadCaseEvidenceDrafts(caseId: string): LocalEvidenceDraft[] {
  return draftRecords.filter((item) => item.caseId === caseId).map((item) => ({ ...item }));
}

export function loadEvidenceRecords(caseId?: string): EvidenceRecord[] {
  const base = apiEvidenceRecords ?? demoEvidenceRecords;
  const selected = caseId ? base.filter((item) => item.caseId === caseId) : base;
  const drafts = draftRecords.filter((item) => !caseId || item.caseId === caseId).map((item) => ({
    ...item, sha256: null, origin: "local-draft" as const,
  }));
  return [...drafts, ...selected].map((item) => ({ ...item }));
}

export function saveCaseEvidenceDraft(draft: LocalEvidenceDraft): void {
  if (!isLocalEvidenceDraft(draft)) return;
  const next = draftRecords.filter((item) => item.id !== draft.id);
  next.unshift({ ...draft, sha256: null, origin: "local-draft" } as LocalEvidenceDraft);
  draftRecords.splice(0, draftRecords.length, ...next.slice(0, MAX_DRAFT_RECORDS));
  notifyEvidenceChange();
}

export function setApiEvidence(records: EvidenceRecord[]): void {
  apiEvidenceRecords = records.map((item) => ({ ...item, origin: "api" }));
  notifyEvidenceChange();
}

export function clearApiEvidence(): void {
  apiEvidenceRecords = null;
  notifyEvidenceChange();
}

export function getEvidenceSource(): "demo" | "api" {
  return apiEvidenceRecords ? "api" : "demo";
}

export function subscribeToEvidenceChanges(listener: () => void): () => void {
  if (typeof window === "undefined") return () => undefined;
  window.addEventListener(EVIDENCE_CHANGED, listener);
  return () => window.removeEventListener(EVIDENCE_CHANGED, listener);
}

export function useEvidenceRecords(caseId?: string): EvidenceRecord[] {
  const [records, setRecords] = useState<EvidenceRecord[]>(() => loadEvidenceRecords(caseId));
  useEffect(() => {
    const refresh = () => setRecords(loadEvidenceRecords(caseId));
    refresh();
    return subscribeToEvidenceChanges(refresh);
  }, [caseId]);
  return records;
}

export function nextEvidenceDraftId(caseId: string): string {
  const count = draftRecords.filter((item) => item.caseId === caseId).length + 1;
  return "TRC-LOCAL-EV-" + String(count).padStart(3, "0");
}
