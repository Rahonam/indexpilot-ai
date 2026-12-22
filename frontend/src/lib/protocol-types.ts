export const A2UI_MIME_TYPE = "application/a2ui+json";

export type JsonPatchOp =
  | { op: "add"; path: string; value: unknown }
  | { op: "replace"; path: string; value: unknown }
  | { op: "remove"; path: string };

export interface AGUIBaseEvent {
  eventId: string;
  type: string;
  timestamp: number;
  threadId: string;
  runId: string;
}

export interface AGUIStateSnapshotEvent extends AGUIBaseEvent {
  type: "STATE_SNAPSHOT";
  snapshot: Record<string, unknown>;
}

export interface AGUIStateDeltaEvent extends AGUIBaseEvent {
  type: "STATE_DELTA";
  delta: JsonPatchOp[];
}

export interface AGUIToolCallStartEvent extends AGUIBaseEvent {
  type: "TOOL_CALL_START";
  toolCallId: string;
  toolCallName: string;
}

export interface AGUIToolCallArgsEvent extends AGUIBaseEvent {
  type: "TOOL_CALL_ARGS";
  toolCallId: string;
  delta: string;
}

export interface AGUIToolCallEndEvent extends AGUIBaseEvent {
  type: "TOOL_CALL_END";
  toolCallId: string;
}

export interface AGUIToolCallResultEvent extends AGUIBaseEvent {
  type: "TOOL_CALL_RESULT";
  toolCallId: string;
  toolCallName: string;
  content: unknown;
}

export interface AGUICustomEvent extends AGUIBaseEvent {
  type: "CUSTOM";
  name: string;
  value: A2UIMessage;
}

export interface AGUIRunStartedEvent extends AGUIBaseEvent {
  type: "RUN_STARTED";
  input: Record<string, unknown>;
}

export interface AGUIRunFinishedEvent extends AGUIBaseEvent {
  type: "RUN_FINISHED";
  result: Record<string, unknown>;
}

export interface AGUIRunErrorEvent extends AGUIBaseEvent {
  type: "RUN_ERROR";
  message: string;
  code?: string;
}

export type AGUIEvent =
  | AGUIRunStartedEvent
  | AGUIRunFinishedEvent
  | AGUIRunErrorEvent
  | AGUIToolCallStartEvent
  | AGUIToolCallArgsEvent
  | AGUIToolCallEndEvent
  | AGUIToolCallResultEvent
  | AGUIStateSnapshotEvent
  | AGUIStateDeltaEvent
  | AGUICustomEvent;

// --- A2UI v1.0 Types ---

export interface PathBinding {
  "@path": string;
}

export interface A2UIComponentNode {
  id: string;
  component: string;
  "@catalogId"?: string;
  children?: string[];
  props?: Record<string, unknown>;
}

export interface A2UIDataModelUpdate {
  path: string;
  /** Explicit null deletes the key per A2UI v1.0 semantics. */
  value: unknown;
}

export type A2UIMessage =
  | {
      version: "1.0";
      type: "createSurface";
      surfaceId: string;
      catalogId: string;
      rootComponentId?: string;
      components?: A2UIComponentNode[];
      dataModel?: Record<string, unknown>;
    }
  | {
      version: "1.0";
      type: "updateComponents";
      surfaceId: string;
      components: A2UIComponentNode[];
    }
  | {
      version: "1.0";
      type: "updateDataModel";
      surfaceId: string;
      updates: A2UIDataModelUpdate[];
    }
  | {
      version: "1.0";
      type: "deleteSurface";
      surfaceId: string;
    };

export interface A2UISurfaceState {
  surfaceId: string;
  catalogId: string;
  rootComponentId: string;
  components: Record<string, A2UIComponentNode>;
  dataModel: Record<string, unknown>;
}

export type AgentActionName =
  | "auto_trim_to_cap"
  | "simulate_rebalance"
  | "preview_corporate_action"
  | "apply_corporate_action"
  | "submit_approval_decision"
  | "generate_commentary"
  | "run_prompt"
  | "reset_session";

export type ActionDispatchFn = (
  fnName: AgentActionName,
  args?: Record<string, unknown>
) => void;

// --- Domain payload shapes ---

export interface MethodologyPayload {
  name: string;
  max_stock_weight: number;
  max_sector_weight: number;
  min_market_cap_cr: number;
  rebalance_frequency: string;
  add_buffer_pct: number;
}

export interface IndexSummaryItem {
  id: string;
  name: string;
  description: string;
  currency: string;
  as_of_date: string;
  index_level: number;
  divisor: number;
  constituent_count: number;
  methodology: MethodologyPayload;
}

export interface StepItem {
  id: string;
  label: string;
  status: "pending" | "running" | "done" | "error";
}

export interface MetricItem {
  label: string;
  value: string;
  sublabel?: string;
  tone?: "neutral" | "pass" | "warn" | "breach";
}

export interface ComplianceCheckItem {
  id: string;
  category: string;
  subject: string;
  status: "pass" | "warn" | "breach";
  actual_value: number;
  limit_value: number;
  unit: string;
  message: string;
  remediation_action?: string | null;
}

export interface ComplianceAuditPayload {
  index_id: string;
  methodology_name: string;
  overall_status: "pass" | "warn" | "breach";
  breach_count: number;
  warn_count: number;
  pass_count: number;
  total_weight_pct: number;
  checks: ComplianceCheckItem[];
}

export interface SectorWeightItem {
  sector: string;
  weight_pct: number;
  constituent_count: number;
}

export interface TopConstituentItem {
  ticker: string;
  sector: string;
  weight: number;
}

export interface RebalanceDiffRowItem {
  ticker: string;
  name: string;
  sector: string;
  status: "ADD" | "DROP" | "INCREASE" | "DECREASE" | "UNCHANGED";
  current_weight: number;
  proposed_weight: number;
  weight_delta_pct: number;
  weight_delta_bps: number;
  market_cap_cr: number;
}

export interface RebalanceDiffPayload {
  index_id: string;
  additions_count: number;
  deletions_count: number;
  modified_count: number;
  unchanged_count: number;
  one_way_turnover_pct: number;
  current_constituent_count: number;
  proposed_constituent_count: number;
  excluded_sectors: string[];
  min_market_cap_cr: number;
  rows: RebalanceDiffRowItem[];
}

export interface CorporateActionItem {
  id: string;
  index_id: string;
  type: "stock_split" | "bonus_issue" | "special_dividend" | "merger";
  title: string;
  description: string;
  effective_date: string;
  ticker: string;
  ratio_new?: number | null;
  ratio_old?: number | null;
  dividend_per_share?: number | null;
  target_ticker?: string | null;
  replacement_share_ratio?: number | null;
}

export interface ConstituentAdjustmentItem {
  ticker: string;
  action: "adjusted" | "removed" | "unchanged";
  price_before: number;
  price_after: number | null;
  float_shares_mn_before: number;
  float_shares_mn_after: number | null;
  ff_mcap_cr_before: number;
  ff_mcap_cr_after: number;
  weight_before_pct: number;
  weight_after_pct: number;
}

export interface DivisorAdjustmentPayload {
  action_id: string;
  index_id: string;
  action_type: string;
  title: string;
  index_level_before: number;
  index_level_after: number;
  continuity_delta: number;
  total_ff_mcap_before_cr: number;
  total_ff_mcap_after_cr: number;
  mcap_change_cr: number;
  divisor_before: number;
  divisor_after: number;
  divisor_change_pct: number;
  summary: string;
  affected_constituents: ConstituentAdjustmentItem[];
}

export interface ApprovalLogEntryItem {
  id: string;
  timestamp: string;
  decision: string;
  action_type: string;
  summary: string;
  reviewer_note: string;
  before_hash: string;
  after_hash: string;
}

export interface PendingApprovalItem {
  id: string;
  action_type: string;
  title: string;
  summary: string;
  before_hash: string;
  after_hash: string;
  created_at: string;
}

export interface ExecutiveCommentaryItem {
  text: string;
  source_label: string;
  is_ai_drafted: boolean;
  generated_at: string;
}

export interface ApprovalStatePayload {
  threadId: string;
  indexName: string;
  currentHash: string;
  pending: PendingApprovalItem | null;
  log: ApprovalLogEntryItem[];
  executiveCommentary?: ExecutiveCommentaryItem | null;
}

export type AIProviderType =
  | "offline"
  | "ollama"
  | "openai_compatible"
  | "gemini"
  | "anthropic";

export interface AIProviderPreset {
  id: AIProviderType;
  label: string;
  description: string;
  default_base_url: string;
  default_model: string;
  requires_api_key: boolean;
  supports_custom_url: boolean;
  is_local: boolean;
}

export interface AIConfigPublic {
  provider: AIProviderType;
  base_url: string;
  model: string;
  has_api_key: boolean;
  source: "session" | "env" | "offline";
  display_label: string;
}

export interface AITestResult {
  ok: boolean;
  provider: AIProviderType;
  model: string;
  latency_ms: number | null;
  models: string[];
  message: string;
}
