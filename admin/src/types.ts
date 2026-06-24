// Types for the admin dashboard, mirroring backend/app/schemas.py (trace + policy).

export type Decision = 'approved' | 'denied' | 'escalated';

export interface ToolCall {
  name: string;
  input: unknown;
  output: unknown;
  latency_ms: number;
  attempts: number;
  error?: string | null;
}

export interface AgentStep {
  node: string;
  input?: unknown;
  output?: unknown;
  latency_ms?: number;
}

export interface TraceSummary {
  trace_id: string;
  created_at: string; // ISO-8601 UTC
  customer_id: number | null;
  order_id: number | null;
  customer_name: string | null;
  product_name: string | null;
  category: string | null;
  decision: Decision | null;
  reason: string | null;
  latency_ms: number | null;
  retries: number;
  token_estimate: number | null;
  cost_estimate: number | null;
  tokens_actual: boolean; // true = real provider usage, false = offline estimate
  status: 'ok' | 'error';
}

export interface TraceDetail extends TraceSummary {
  customer_email: string | null;
  user_message: string;
  policy_rule: string | null;
  reply: string | null;
  steps: AgentStep[] | null;
  tool_calls: ToolCall[] | null;
  exceptions: unknown;
  model: string | null;
}

export interface PolicyRule {
  id: number;
  rule: string;
  text: string;
  outcome: string; // "DENY" | "ESCALATE" | "(structural)" | ...
}

export interface PolicyRuleIn {
  rule: string;
  text: string;
  outcome: string;
}

export interface Policy {
  review_threshold: number;
  window_days: number;
  rules: PolicyRule[];
  policy_markdown: string;
  editable: string[];
}

export interface PolicyUpdate {
  review_threshold: number;
  window_days: number;
}

export interface TraceFilter {
  decision?: Decision | null;
  customer_name?: string | null;
  product?: string | null;
  category?: string | null;
  rule?: string | null;
  status?: 'ok' | 'error' | null;
  created_after?: string | null;
  created_before?: string | null;
}

export interface TraceSearchResponse {
  interpreted: TraceFilter;
  results: TraceSummary[];
}

export interface Escalation {
  order_id: number;
  customer_id: number;
  customer_name: string | null;
  customer_email: string | null;
  product_name: string;
  category: string;
  price: number;
  reason: string;
}

export interface ResolveResponse {
  order_id: number;
  decision: string;
  refund_status: string;
}
