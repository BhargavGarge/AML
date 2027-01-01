import type { Action, Pattern, Role, Status } from "./types";

export function usd(x: number | null | undefined, digits = 0): string {
  if (x == null) return "—";
  return x.toLocaleString("en-US", {
    style: "currency",
    currency: "USD",
    maximumFractionDigits: digits,
    minimumFractionDigits: digits,
  });
}

export function compactUsd(x: number | null | undefined): string {
  if (x == null) return "—";
  return x.toLocaleString("en-US", {
    style: "currency",
    currency: "USD",
    notation: "compact",
    maximumFractionDigits: 1,
  });
}

export function money(amount: number, currency: string): string {
  return `${amount.toLocaleString("en-US", { maximumFractionDigits: 2 })} ${currency}`;
}

// The dataset's payments are in UTC; show them in UTC so everyone sees the same time.
export function dateTime(iso: string): string {
  const d = new Date(iso);
  return d.toLocaleString("en-GB", {
    day: "numeric",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
    timeZone: "UTC",
  });
}

export function day(iso: string): string {
  return new Date(iso).toLocaleDateString("en-GB", { day: "numeric", month: "short", timeZone: "UTC" });
}

export function dayRange(a: string, b: string): string {
  const x = day(a);
  const y = day(b);
  return x === y ? x : `${x} – ${y}`;
}

export function ago(iso: string, now = Date.now()): string {
  const s = Math.max(0, (now - new Date(iso).getTime()) / 1000);
  if (s < 60) return "just now";
  if (s < 3600) return `${Math.floor(s / 60)}m`;
  if (s < 86400) return `${Math.floor(s / 3600)}h`;
  return `${Math.floor(s / 86400)}d`;
}

export function pct(x: number): string {
  return `${Math.round(x * 100)}%`;
}

export const STATUS_LABEL: Record<Status, string> = {
  NEW: "New",
  IN_REVIEW: "In review",
  ESCALATED: "Escalated",
  CLOSED_REPORTED: "Reported",
  CLOSED_NO_ACTION: "Closed",
};

export const PATTERN_LABEL: Record<Pattern, string> = {
  "FAN-IN": "Fan-in",
  "FAN-OUT": "Fan-out",
  "SCATTER-GATHER": "Scatter-gather",
  CYCLE: "Cycle",
};

export const ROLE_LABEL: Record<Role, string> = {
  ANALYST: "Analyst",
  SENIOR_ANALYST: "Senior analyst",
  ADMIN: "Admin",
};

export const ACTION_LABEL: Record<Action, string> = {
  assign: "Assign",
  escalate: "Escalate",
  dismiss: "Dismiss",
  report: "Report",
};

export function initials(name: string): string {
  return name
    .replace(/^Demo /, "")
    .split(" ")
    .map((w) => w[0])
    .join("")
    .slice(0, 2)
    .toUpperCase();
}
