/** Shared types mirroring the FastAPI backend contract. */

export interface ToolCall {
  name: string;
  args: Record<string, unknown>;
}

export interface ChatRequest {
  message: string;
  thread_id: string;
}

export interface ChatResponse {
  answer: string;
  tool_calls: ToolCall[];
  escalate: boolean;
  machine_id: string | null;
}

export interface MachinesResponse {
  machines: string[];
}

export type MachineState = "normal" | "anomaly";

export interface MachineStatus {
  machine_id: string;
  status: MachineState;
  details: string;
}

export interface HistoryEntry {
  date: string;
  issue: string;
  diagnosis: string;
  fix: string;
  outcome: string;
}

export interface MachineHistory {
  machine_id: string;
  entries: HistoryEntry[];
}

/* ---- Incident investigation (POST /investigate, GET /incidents) ---- */

export interface SensorStatus {
  sensor: string;
  value: number | null;
  reading_id: string | null;
  ts: string | null;
  age_minutes: number | null;
  /** ok / above_warning / above_critical / below_min / above_max / missing / no_limit */
  status: string;
  limit_id: string | null;
  limit_value: number | null;
  slope_per_4h: number | null;
}

export interface FiredRule {
  /** DOC-001 / DOC-003 / DOC-004 / DOC-005 / RULE-B / cannot_assess_observations */
  rule: string;
  because: string;
  evidence_ids: string[];
}

export interface NextCheck {
  action: string;
  why: string;
  evidence_ids: string[];
}

export interface Investigation {
  pack: {
    incident_id: string;
    machine_id: string;
    machine_type: string;
    asset_criticality: string;
    opened_at: string;
    trigger: string;
    operator_report: string;
    question: string;
    limits: Record<string, number>;
    sensors: Record<string, SensorStatus>;
    data_quality: string[];
  };
  decision: {
    decision: "escalate" | "recommend";
    fired: FiredRule[];
    tripwires: string[];
    questions: string[];
    governing_docs: string[];
    analogy_docs: string[];
  };
  brief: {
    answer: string;
    next_checks: NextCheck[];
    uncertainties: string[];
    verified: boolean;
    problems: string[];
  };
  latency_ms: number;
}

export interface IncidentSummary {
  incident_id: string;
  machine_id: string;
  opened_at: string;
  trigger: string;
  question: string;
}
