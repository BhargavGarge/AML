// Shapes returned by the FastAPI backend (api/app/cases.py, api/app/meta.py).

export type Status = "NEW" | "IN_REVIEW" | "ESCALATED" | "CLOSED_REPORTED" | "CLOSED_NO_ACTION";
export type Role = "ANALYST" | "SENIOR_ANALYST" | "ADMIN";
export type Pattern = "FAN-IN" | "FAN-OUT" | "SCATTER-GATHER" | "CYCLE";
export type Action = "assign" | "escalate" | "dismiss" | "report";
export type AccountRole = "source" | "middle" | "target" | "start" | "ring";

export interface User {
  user_id: number;
  name: string;
  role: Role;
}

export interface CaseSummary {
  case_id: number;
  patterns: Pattern[];
  score: number;
  amount_usd: number | null;
  status: Status;
  first_seen: string;
  last_seen: string;
  created_at: string;
  updated_at: string;
  account_count: number;
  tx_count: number;
  assignee: User | null;
}

export interface CaseList {
  items: CaseSummary[];
  total: number;
  page: number;
  page_size: number;
  counts: Partial<Record<Status, number>>;
}

export interface Payment {
  tx_id: number;
  from_account: string;
  from_bank: string;
  to_account: string;
  to_bank: string;
  timestamp: string;
  amount_paid: number;
  payment_currency: string;
  amount_received: number;
  receiving_currency: string;
  format: string;
  amount_usd: number;
}

export interface Note {
  note_id: number;
  body: string;
  created_at: string;
  author: string;
}

export interface AuditEntry {
  audit_id: number;
  action: string;
  from_value: string | null;
  to_value: string | null;
  created_at: string;
  actor: string;
}

export interface CaseDetail extends CaseSummary {
  accounts: string[];
  reasons: string[];
  detection_run_id: number | null;
  explanation: string[];
  timeline: Payment[];
  roles: Record<string, AccountRole>;
  allowed_actions: Action[];
  notes: Note[];
  audit: AuditEntry[];
}

export interface GraphNode {
  id: string;
  bank: string;
  role: AccountRole;
}

export interface GraphEdge {
  tx_id: number;
  source: string;
  target: string;
  timestamp: string;
  amount_usd: number;
  amount_paid: number;
  payment_currency: string;
}

export interface CaseGraph {
  nodes: GraphNode[];
  edges: GraphEdge[];
}

export interface EvalRow {
  threshold: number;
  alerts: number;
  alerts_per_day: number;
  precision: number;
  recall_targeted: number;
  recall_all: number;
  payment_recall: number;
  by_pattern: Record<string, [number, number]>;
}

export interface Metrics {
  evaluation: {
    generated_at: string;
    threshold: number;
    alert_budget: number;
    periods: Record<"tuning" | "test", [string, string]>;
    targeted_patterns: string[];
    tuning: EvalRow;
    test: EvalRow;
    test_by_threshold: EvalRow[];
    known_limits: string[];
  };
  detection_run: {
    run_id: number;
    started_at: string;
    finished_at: string | null;
    parameters: Record<string, unknown>;
    case_count: number | null;
  } | null;
  cases_by_status: { status: Status; n: number }[];
  cases_by_pattern: { pattern: Pattern; cases: number; alerts: number }[];
}
