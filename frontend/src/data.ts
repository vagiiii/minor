export type ActivityStatus = "verified" | "processing" | "review";

export interface ActivityItem {
  id: string;
  title: string;
  detail: string;
  time: string;
  status: ActivityStatus;
}

export interface NavigationItem {
  label: string;
  icon: string;
}

export const navigation: NavigationItem[] = [
  { label: "Overview", icon: "grid" },
  { label: "Investigations", icon: "folder-search" },
  { label: "Evidence lab", icon: "scan-search" },
  { label: "Intelligence graph", icon: "network" },
  { label: "Timeline", icon: "clock-3" },
  { label: "AI agents", icon: "workflow" },
  { label: "Reports", icon: "file-chart-column" },
  { label: "Findings", icon: "file-check" },
  { label: "Audit trail", icon: "file-clock" },
  { label: "Settings", icon: "settings-2" },
];

export const activity: ActivityItem[] = [
  {
    id: "ACT-041",
    title: "Evidence integrity check",
    detail: "Sample disk image · SHA-256 verification",
    time: "09:42:18",
    status: "verified",
  },
  {
    id: "ACT-040",
    title: "Metadata extraction",
    detail: "Sample mobile extraction · awaiting worker",
    time: "09:38:04",
    status: "processing",
  },
  {
    id: "ACT-039",
    title: "Relationship review",
    detail: "Sample entity cluster · investigator review",
    time: "09:21:51",
    status: "review",
  },
];

export const graphNodes = [
  { id: "case", label: "CASE", x: 50, y: 48, size: 18, kind: "core" },
  { id: "device", label: "DEVICE", x: 24, y: 27, size: 11, kind: "entity" },
  { id: "account", label: "ACCOUNT", x: 78, y: 24, size: 10, kind: "entity" },
  { id: "file", label: "FILE", x: 20, y: 76, size: 9, kind: "evidence" },
  { id: "event", label: "EVENT", x: 78, y: 72, size: 10, kind: "event" },
  { id: "hash", label: "HASH", x: 50, y: 89, size: 8, kind: "verified" },
] as const;

export const graphEdges = [
  ["case", "device"],
  ["case", "account"],
  ["case", "file"],
  ["case", "event"],
  ["file", "hash"],
  ["device", "event"],
] as const;
