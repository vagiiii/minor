import { useEffect, useState } from "react";
import type { InvestigationEvent } from "./models";
import { demoInvestigationEvents } from "./demoData";
import { useInvestigatorSession } from "./sessionStore";
import { useCaseRecords } from "./caseStore";

export interface InvestigationActivityState {
  events: InvestigationEvent[];
  loading: boolean;
  error: string;
}

function mapActivity(caseId: string, payload: unknown[]): InvestigationEvent[] {
  return payload.map((raw, index) => {
    const row = raw && typeof raw === "object" ? raw as Record<string, unknown> : {};
    const timestamp = typeof row.ts === "string" ? row.ts : "";
    const parsed = timestamp ? new Date(timestamp) : null;
    const action = typeof row.action === "string" ? row.action : "case_activity";
    const kind = action === "acquired" || action === "quarantined" ? "Evidence"
      : action.startsWith("integrity_") ? "Integrity"
      : action.startsWith("case_") ? "Case"
      : action.includes("review") ? "Review" : "Activity";
    const details = row.details && typeof row.details === "object" ? row.details as Record<string, unknown> : {};
    const evidenceId = typeof row.evidence_id === "string" ? row.evidence_id : "";
    const reference = evidenceId || (typeof details.title === "string" ? details.title : "Case activity record");
    return {
      id: caseId + "/" + (typeof row.id === "number" || typeof row.id === "string" ? String(row.id) : "API-ACT-" + (index + 1)),
      date: parsed && !Number.isNaN(parsed.getTime()) ? parsed.toLocaleDateString("en-GB") : "Date unavailable",
      time: parsed && !Number.isNaN(parsed.getTime()) ? parsed.toLocaleTimeString("en-GB") : "Time unavailable",
      title: action.replace(/_/g, " "),
      source: reference,
      caseId,
      kind,
      actor: typeof row.actor === "string" ? row.actor : undefined,
    };
  });
}

/** Uses the same authenticated case-activity source for the global and case-scoped views. */
export function useInvestigationActivity(caseId?: string, refreshKey = 0): InvestigationActivityState {
  const session = useInvestigatorSession();
  const cases = useCaseRecords();
  const [events, setEvents] = useState<InvestigationEvent[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (session?.mode !== "api" || !session.api) {
      setEvents(demoInvestigationEvents.filter((event) => !caseId || event.caseId === caseId));
      setLoading(false);
      setError("");
      return;
    }
    const caseIds = caseId ? [caseId] : cases.map((item) => item.id);
    if (!caseIds.length) {
      setEvents([]);
      setLoading(false);
      return;
    }
    let active = true;
    setLoading(true);
    setError("");
    Promise.all(caseIds.map(async (id) => ({ id, payload: await session.api!.getCaseActivity(id) })))
      .then((results) => {
        if (!active) return;
        setEvents(results.flatMap((result) => mapActivity(result.id, result.payload)));
        setError("");
      })
      .catch((cause: unknown) => {
        if (!active) return;
        setEvents([]);
        setError(cause instanceof Error ? cause.message : "Could not load investigation activity.");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => { active = false; };
  }, [caseId, cases, session, refreshKey]);

  return { events, loading, error };
}
