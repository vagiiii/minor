export type CaseStatus = "Active" | "Review" | "Processing" | "Closed";

export interface CaseRecord {
  id: string;
  name: string;
  category: string;
  owner: string;
  evidence: number;
  status: CaseStatus;
  updatedAt: string;
}

export const initialCases: CaseRecord[] = [
  { id: "TRC-2026-001", name: "Northstar / Device Cluster", category: "Endpoint investigation", owner: "Vagisha Goyal", evidence: 24, status: "Active", updatedAt: "10 Dec 2026" },
  { id: "TRC-2026-004", name: "Glasshouse / Identity Trail", category: "Account compromise", owner: "Vaidika Rai", evidence: 18, status: "Review", updatedAt: "09 Dec 2026" },
  { id: "TRC-2026-007", name: "Silent Current / Network", category: "Network forensics", owner: "Vagisha Goyal", evidence: 9, status: "Processing", updatedAt: "08 Dec 2026" },
  { id: "TRC-2026-009", name: "Blue Meridian / Archive", category: "Artifact examination", owner: "Vaidika Rai", evidence: 6, status: "Closed", updatedAt: "07 Dec 2026" },
];

const STORAGE_KEY = "trace-df.demo-cases.session.v2";
const CASE_STATUSES: readonly CaseStatus[] = ["Active", "Review", "Processing", "Closed"];

function isCaseRecord(value: unknown): value is CaseRecord {
  if (!value || typeof value !== "object") return false;
  const item = value as Record<string, unknown>;
  return typeof item.id === "string" && item.id.length <= 80 &&
    typeof item.name === "string" && item.name.trim().length > 0 && item.name.length <= 120 &&
    typeof item.category === "string" && item.category.length <= 100 &&
    typeof item.owner === "string" && item.owner.length <= 100 &&
    typeof item.evidence === "number" && Number.isSafeInteger(item.evidence) &&
    item.evidence >= 0 && item.evidence <= 100000 &&
    typeof item.updatedAt === "string" && item.updatedAt.length <= 80 &&
    CASE_STATUSES.includes(item.status as CaseStatus);
}

/** Synthetic demo records only. Session storage is not a secure store and holds no credentials or evidence bytes. */
export function loadCases(): CaseRecord[] {
  if (typeof window === "undefined") return initialCases;
  try {
    const stored = window.sessionStorage.getItem(STORAGE_KEY);
    if (!stored) return initialCases;
    const parsed: unknown = JSON.parse(stored);
    if (!Array.isArray(parsed)) return initialCases;
    return parsed.filter(isCaseRecord).slice(0, 200);
  } catch {
    return initialCases;
  }
}

export function saveCases(cases: CaseRecord[]): void {
  if (typeof window === "undefined") return;
  try {
    const safeCases = cases.filter(isCaseRecord).slice(0, 200);
    window.sessionStorage.setItem(STORAGE_KEY, JSON.stringify(safeCases));
  } catch {
    // The UI remains usable as an in-memory demo when browser storage is unavailable.
  }
}

export function nextDemoCaseId(cases: CaseRecord[]): string {
  const used = new Set(cases.map((item) => item.id));
  let sequence = 1;
  while (used.has("TRC-LOCAL-" + String(sequence).padStart(3, "0"))) sequence += 1;
  return "TRC-LOCAL-" + String(sequence).padStart(3, "0");
}

export function findCase(caseId: string | undefined): CaseRecord | undefined {
  if (!caseId) return undefined;
  return loadCases().find((item) => item.id === caseId);
}
