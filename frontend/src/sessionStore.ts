import { useSyncExternalStore } from "react";
import type { InvestigatorProfile } from "./models";
import { investigatorProfiles } from "./demoData";
import { TraceDfApi } from "./apiClient";
import { setApiCases, clearApiCases } from "./caseStore";
import { setApiEvidence, clearApiEvidence } from "./evidenceStore";

export type SessionMode = "demo" | "api";

export interface InvestigatorSession {
  mode: SessionMode;
  profile: InvestigatorProfile;
  connectedAt: string;
  api: TraceDfApi | null;
}

let currentSession: InvestigatorSession | null = null;
const listeners = new Set<() => void>();

function notify(): void {
  listeners.forEach((listener) => listener());
}

export function subscribeToSession(listener: () => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

export function getSessionSnapshot(): InvestigatorSession | null {
  return currentSession;
}

export function useInvestigatorSession(): InvestigatorSession | null {
  return useSyncExternalStore(subscribeToSession, getSessionSnapshot, () => null);
}

export function signInDemo(profileId: string): InvestigatorSession {
  const profile = investigatorProfiles.find((item) => item.id === profileId);
  if (!profile) throw new Error("Choose a valid demo investigator profile.");
  clearApiCases();
  clearApiEvidence();
  currentSession = { mode: "demo", profile, connectedAt: new Date().toISOString(), api: null };
  notify();
  return currentSession;
}

export async function signInWithApi(
  api: TraceDfApi,
  displayName: string,
  roleLabel = "Authenticated investigator",
): Promise<InvestigatorSession> {
  // The current Flask contract has no /me or password-login endpoint. A successful
  // authenticated case-list request verifies the bearer token; name/role are display-only.
  const [cases, evidence] = await Promise.all([api.listCases(), api.listEvidence()]);
  const cleanName = displayName.trim().slice(0, 100) || "API investigator";
  const initials = cleanName.split(/\s+/).filter(Boolean).slice(0, 2).map((part) => part[0]?.toUpperCase() ?? "").join("") || "IN";
  const profile: InvestigatorProfile = {
    id: "api-investigator",
    displayName: cleanName,
    initials,
    department: "TRACE-DF · Connected workspace",
    roleLabel,
    description: "Display name supplied at sign-in; the current API does not expose an identity profile.",
  };
  const evidenceCounts = new Map<string, number>();
  evidence.forEach((record) => evidenceCounts.set(record.caseId, (evidenceCounts.get(record.caseId) ?? 0) + 1));
  setApiCases(cases.map((record) => ({ ...record, evidence: evidenceCounts.get(record.id) ?? 0 })));
  setApiEvidence(evidence);
  currentSession = { mode: "api", profile, connectedAt: new Date().toISOString(), api };
  notify();
  return currentSession;
}

export async function refreshSessionData(): Promise<void> {
  const active = currentSession;
  if (!active || active.mode !== "api" || !active.api) return;
  const [cases, evidence] = await Promise.all([active.api.listCases(), active.api.listEvidence()]);
  if (currentSession !== active) return;
  const evidenceCounts = new Map<string, number>();
  evidence.forEach((record) => evidenceCounts.set(record.caseId, (evidenceCounts.get(record.caseId) ?? 0) + 1));
  setApiCases(cases.map((record) => ({ ...record, evidence: evidenceCounts.get(record.id) ?? 0 })));
  setApiEvidence(evidence);
}

export function signOut(): void {
  currentSession = null;
  clearApiCases();
  clearApiEvidence();
  notify();
}
