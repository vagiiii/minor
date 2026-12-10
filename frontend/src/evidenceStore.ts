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

const STORAGE_KEY = "trace-df.local-evidence-drafts.v1";

function loadAll(): LocalEvidenceDraft[] {
  if (typeof window === "undefined") return [];
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    if (!raw) return [];
    const value: unknown = JSON.parse(raw);
    if (!Array.isArray(value)) return [];
    return value.filter((item): item is LocalEvidenceDraft =>
      !!item && typeof item.id === "string" && typeof item.caseId === "string" &&
      typeof item.name === "string" && typeof item.type === "string" &&
      typeof item.size === "string" && typeof item.source === "string" &&
      typeof item.collectedBy === "string" && typeof item.acquiredAt === "string" &&
      typeof item.notes === "string" && typeof item.fileName === "string" &&
      item.status === "Local draft — not uploaded" && typeof item.createdAt === "string",
    );
  } catch {
    return [];
  }
}

export function loadCaseEvidenceDrafts(caseId: string): LocalEvidenceDraft[] {
  return loadAll().filter((item) => item.caseId === caseId);
}

export function saveCaseEvidenceDraft(draft: LocalEvidenceDraft): void {
  if (typeof window === "undefined") return;
  try {
    const current = loadAll().filter((item) => item.id !== draft.id);
    window.localStorage.setItem(STORAGE_KEY, JSON.stringify([draft, ...current]));
  } catch {
    // The metadata form remains a local preview when browser storage is unavailable.
  }
}

export function nextEvidenceDraftId(caseId: string): string {
  const count = loadAll().filter((item) => item.caseId === caseId).length + 1;
  return "TRC-LOCAL-EV-" + String(count).padStart(3, "0");
}
