export interface LocalEvidenceDraft {
  id: string;
  caseId: string;
  name: string;
  type: string;
  size: string;
  source: string;
  collectedBy: string;
  acquiredAt: string;
  notes: string;
  fileName: string;
  status: "Local draft — not uploaded";
  createdAt: string;
}

const draftRecords: LocalEvidenceDraft[] = [];
const MAX_DRAFT_RECORDS = 250;

function isLocalEvidenceDraft(value: unknown): value is LocalEvidenceDraft {
  if (!value || typeof value !== "object") return false;
  const item = value as Record<string, unknown>;
  return typeof item.id === "string" && item.id.length <= 80 &&
    typeof item.caseId === "string" && item.caseId.length <= 80 &&
    typeof item.name === "string" && item.name.trim().length > 0 && item.name.length <= 120 &&
    typeof item.type === "string" && item.type.length <= 80 &&
    typeof item.size === "string" && item.size.length <= 40 &&
    typeof item.source === "string" && item.source.length <= 160 &&
    typeof item.collectedBy === "string" && item.collectedBy.length <= 80 &&
    typeof item.acquiredAt === "string" && item.acquiredAt.length <= 80 &&
    typeof item.notes === "string" && item.notes.length <= 500 &&
    typeof item.fileName === "string" && item.fileName.length <= 255 &&
    item.status === "Local draft — not uploaded" &&
    typeof item.createdAt === "string" && item.createdAt.length <= 80;
}

/** Volatile UI preview only. Drafts are not persisted and are cleared on a full page reload. */
export function loadCaseEvidenceDrafts(caseId: string): LocalEvidenceDraft[] {
  return draftRecords.filter((item) => item.caseId === caseId).map((item) => ({ ...item }));
}

export function saveCaseEvidenceDraft(draft: LocalEvidenceDraft): void {
  if (!isLocalEvidenceDraft(draft)) return;
  const next = draftRecords.filter((item) => item.id !== draft.id);
  next.unshift({ ...draft });
  draftRecords.splice(0, draftRecords.length, ...next.slice(0, MAX_DRAFT_RECORDS));
}

export function nextEvidenceDraftId(caseId: string): string {
  const count = draftRecords.filter((item) => item.caseId === caseId).length + 1;
  return "TRC-LOCAL-EV-" + String(count).padStart(3, "0");
}
