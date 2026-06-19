export type Intent = "analysis" | "knowledge" | "unsafe" | "unsupported";

export interface MeaningReference {
  iri: string;
  name: string;
  node_type: string;
  version?: string | null;
  matched_term: string;
}

export interface PolicyDecision {
  policy_id: string;
  stage: "input" | "retrieval" | "planning" | "output";
  outcome: "allow" | "block" | "warn";
  reason: string;
}

export interface SemanticQuery {
  metrics: string[];
  dimensions: string[];
  filters: Array<Record<string, unknown>>;
  time_range?: Record<string, unknown> | null;
  order_by?: Array<Record<string, unknown>>;
  limit: number;
}

export interface PlanStep {
  id: string;
  action: string;
  depends_on: string[];
}

export interface AgentPlan {
  objective: string;
  intent: Intent;
  steps: PlanStep[];
  semantic_query?: SemanticQuery | null;
  diagnostic_type?: string | null;
  knowledge_iri?: string | null;
  chart_requested: boolean;
  chart_mark?: "bar" | "line" | string;
  disclosures: string[];
  refusal_reason?: string | null;
  policy_decisions: PolicyDecision[];
  execution_hints: Record<string, Record<string, unknown>>;
  execution_timeout_ms: number;
}

export interface AgentResponse {
  trace_id?: string | null;
  answer: string;
  intent: Intent;
  meaning: MeaningReference[];
  plan: AgentPlan;
  rows: Array<Record<string, unknown>>;
  chart?: { specification?: Record<string, unknown> } | Record<string, unknown> | null;
  sql?: string | null;
  disclosures: string[];
  technical_flow?: TechnicalFlow | null;
}

export interface TechnicalFlowStage {
  id: string;
  title: string;
  component: string;
  status: "completed" | "skipped" | "blocked" | string;
  summary: string;
  evidence: string[];
}

export interface TechnicalFlow {
  context_snapshot: Record<string, unknown>;
  stages: TechnicalFlowStage[];
}

export interface AuditRecord {
  trace_id: string;
  session_id?: string | null;
  request_message: string;
  status: "succeeded" | "failed";
  intent?: string | null;
  plan?: AgentPlan | null;
  technical_flow?: TechnicalFlow | null;
  sql_statement?: string | null;
  row_count?: number | null;
  duration_ms: number;
  error_type?: string | null;
  error_message?: string | null;
  created_at?: string | null;
}

export interface SessionContext {
  session_id: string;
  last_semantic_query?: SemanticQuery | null;
  last_diagnostic_type?: string | null;
  last_objective: string;
  presentation: Record<string, unknown>;
  created_at: string;
  updated_at: string;
  expires_at: string;
}

export interface SafetyView {
  trace_id: string;
  decisions: PolicyDecision[];
}

export interface HealthResponse {
  status: string;
  services?: Array<{ name: string; state: string; detail?: string | null }>;
}

export interface RuntimeMetric {
  iri: string;
  name: string;
  description?: string | null;
  aliases: string[];
  grain: string;
  result_type: string;
  expression_id: string;
  default_time_field: string;
  supports_dimensionless: boolean;
  required_tables: string[];
  required_columns: string[];
  related_dimensions: string[];
}

export interface RuntimeEntity {
  iri: string;
  name: string;
  description?: string | null;
  node_type: string;
  aliases: string[];
  grain: string;
  field: string;
  required_tables: string[];
  joins: string[];
}

export interface OntologyVocabularyTerm {
  iri: string;
  name: string;
  node_type: string;
  description?: string | null;
  aliases: string[];
  relationships: Record<string, string[]>;
}

export interface OntologyClass {
  iri: string;
  name: string;
}

export interface OntologyProperty {
  iri: string;
  name: string;
}

export interface OntologyRule {
  iri: string;
  name: string;
  rule_type: string;
  description?: string | null;
}

export interface OntologyShape {
  name: string;
  target_classes: string[];
  constraints: string[];
}

export interface OntologySummary {
  vocabulary: OntologyVocabularyTerm[];
  classes: OntologyClass[];
  properties: OntologyProperty[];
  relationships: Record<string, string[]>;
  reasoning_rules: OntologyRule[];
  shapes: OntologyShape[];
}

export interface ApiError {
  detail?: string;
  error?: {
    code: string;
    message: string;
    trace_id?: string | null;
    retryable: boolean;
  };
}
