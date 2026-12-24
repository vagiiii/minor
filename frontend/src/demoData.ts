import type { EvidenceRecord, InvestigationEvent, InvestigatorProfile } from "./models";

export const investigatorProfiles: InvestigatorProfile[] = [
  { id: "vagisha-goyal", displayName: "Vagisha Goyal", initials: "VG", department: "CSIT · Digital Forensics Unit", roleLabel: "Investigator", description: "Frontend project investigator profile · demo only" },
  { id: "vaidika-rai", displayName: "Vaidika Rai", initials: "VR", department: "CSIT · Digital Forensics Unit", roleLabel: "Investigator", description: "Backend project investigator profile · demo only" },
  { id: "department-reviewer", displayName: "Department Reviewer", initials: "DR", department: "CSIT · Review Desk", roleLabel: "Reviewer", description: "Review workspace preview · demo only" },
];

export const demoEvidenceRecords: EvidenceRecord[] = [
  { id: "TRC-EV-0024", name: "endpoint-memory.raw", type: "Memory image", size: "2.4 GB", caseId: "TRC-2026-001", status: "Registered · sample", source: "Synthetic training fixture", collectedBy: "—", acquiredAt: "—", notes: "Fictional register item.", fileName: "", sha256: null, origin: "fixture" },
  { id: "TRC-EV-0023", name: "browser-history.json", type: "Structured artifact", size: "842 KB", caseId: "TRC-2026-001", status: "Registered · sample", source: "Synthetic training fixture", collectedBy: "—", acquiredAt: "—", notes: "Fictional register item.", fileName: "", sha256: null, origin: "fixture" },
  { id: "TRC-EV-0018", name: "network-session.pcap", type: "Network capture", size: "118 MB", caseId: "TRC-2026-004", status: "Registered · sample", source: "Synthetic training fixture", collectedBy: "—", acquiredAt: "—", notes: "Fictional register item.", fileName: "", sha256: null, origin: "fixture" },
  { id: "TRC-EV-0012", name: "system-events.csv", type: "Event log", size: "5.1 MB", caseId: "TRC-2026-007", status: "Registered · sample", source: "Synthetic training fixture", collectedBy: "—", acquiredAt: "—", notes: "Fictional register item.", fileName: "", sha256: null, origin: "fixture" },
];

export const demoInvestigationEvents: InvestigationEvent[] = [
  { id: "EVT-041", date: "09 Dec 2026", time: "09:42:18", title: "Evidence registration recorded", source: "TRC-EV-0024 · endpoint-memory.raw", caseId: "TRC-2026-001", kind: "Evidence" },
  { id: "EVT-040", date: "09 Dec 2026", time: "09:36:04", title: "Integrity record created", source: "Synthetic digest fixture", caseId: "TRC-2026-001", kind: "Integrity" },
  { id: "EVT-039", date: "09 Dec 2026", time: "09:21:51", title: "Case workspace opened", source: "Demo session", caseId: "TRC-2026-001", kind: "Case" },
  { id: "EVT-038", date: "08 Dec 2026", time: "16:31:22", title: "Network capture registered", source: "TRC-EV-0018 · network-session.pcap", caseId: "TRC-2026-004", kind: "Evidence" },
  { id: "EVT-037", date: "08 Dec 2026", time: "14:08:09", title: "Investigator review requested", source: "Sample workflow", caseId: "TRC-2026-004", kind: "Review" },
];
