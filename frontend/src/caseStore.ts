import { useEffect, useState } from "react";
import type { CaseRecord, CaseStatus } from "./models";

export type { CaseRecord, CaseStatus } from "./models";

export const initialCases: CaseRecord[] = [
  { id: "TRC-2026-001", name: "Northstar / Device Cluster", category: "Endpoint investigation", owner: "Vagisha Goyal", evidence: 24, status: "Active", updatedAt: "10 Dec 2026", source: "demo" },
  { id: "TRC-2026-004", name: "Glasshouse / Identity Trail", category: "Account compromise", owner: "Vaidika Rai", evidence: 18, status: "Review", updatedAt: "09 Dec 2026", source: "demo" },
  { id: "TRC-2026-007", name: "Silent Current / Network", category: "Network forensics", owner: "Vagisha Goyal", evidence: 9, status: "Processing", updatedAt: "08 Dec 2026", source: "demo" },
  { id: "TRC-2026-009", name: "Blue Meridian / Archive", category: "Artifact examination", owner: "Vaidika Rai", evidence: 6, status: "Closed", updatedAt: "07 Dec 2026", source: "demo" },
];

const STORAGE_KEY = "trace-df.demo-cases.session.v3";
const CASE_STATUSES: readonly CaseStatus[] = ["Active", "Review", "Processing", "Closed"];
let apiCaseRecords: CaseRecord[] | null = null;
const CASES_CHANGED = "trace-df:cases-changed";

function isCaseRecord(value: unknown): value is CaseRecord {
  if (!value || typeof value !== "object") return false;
  const item = value as Record<string, unknown>;
  return typeof item.id === "string" && item.id.length <= 80 &&
    typeof item.name === "string" && item.name.trim().length > 0 && item.name.length <= 200 &&
    typeof item.category === "string" && item.category.length <= 200 &&
    typeof item.owner === "string" && item.owner.length <= 120 &&
    typeof item.evidence === "number" && Number.isSafeInteger(item.evidence) &&
    item.evidence >= 0 && item.evidence <= 100000 &&
    typeof item.updatedAt === "string" && item.updatedAt.length <= 80 &&
    CASE_STATUSES.includes(item.status as CaseStatus) &&
    (item.source === "demo" || item.source === "api");
}

function notifyCaseChange(): void {
  if (typeof window !== "undefined") window.dispatchEvent(new CustomEvent(CASES_CHANGED));
}

/** Server cases replace demo fixtures only after a token-authenticated API load. */
export function loadCases(): CaseRecord[] {
  if (apiCaseRecords) return apiCaseRecords.map((item) => ({ ...item }));
  if (typeof window === "undefined") return initialCases.map((item) => ({ ...item }));
  try {
    const stored = window.sessionStorage.getItem(STORAGE_KEY);
    if (!stored) return initialCases.map((item) => ({ ...item }));
    const parsed: unknown = JSON.parse(stored);
    if (!Array.isArray(parsed)) return initialCases.map((item) => ({ ...item }));
    return parsed.filter(isCaseRecord).filter((item) => item.source === "demo").slice(0, 200);
  } catch {
    return initialCases.map((item) => ({ ...item }));
  }
}

export function saveCases(cases: CaseRecord[]): void {
  if (apiCaseRecords || typeof window === "undefined") return;
  try {
    const safeCases = cases.filter(isCaseRecord).map((item) => ({ ...item, source: "demo" as const })).slice(0, 200);
    window.sessionStorage.setItem(STORAGE_KEY, JSON.stringify(safeCases));
    notifyCaseChange();
  } catch {
    // Continue in memory when browser storage is unavailable.
  }
}

export function setApiCases(cases: CaseRecord[]): void {
  apiCaseRecords = cases.map((item) => ({ ...item, source: "api" }));
  notifyCaseChange();
}

export function clearApiCases(): void {
  apiCaseRecords = null;
  notifyCaseChange();
}

export function getCaseSource(): "demo" | "api" {
  return apiCaseRecords ? "api" : "demo";
}

export function subscribeToCaseChanges(listener: () => void): () => void {
  if (typeof window === "undefined") return () => undefined;
  window.addEventListener(CASES_CHANGED, listener);
  return () => window.removeEventListener(CASES_CHANGED, listener);
}

export function useCaseRecords(): CaseRecord[] {
  const [cases, setCases] = useState<CaseRecord[]>(loadCases);
  useEffect(() => {
    const refresh = () => setCases(loadCases());
    return subscribeToCaseChanges(refresh);
  }, []);
  return cases;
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
