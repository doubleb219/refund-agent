// Shared types for the customer storefront, mirroring the backend API
// (backend/app/schemas.py). Admin/trace/policy types live in the separate
// admin app.

export type Decision = 'approved' | 'denied' | 'escalated';

export type RefundStatus = 'none' | 'requested' | 'refunded' | 'denied' | 'escalated';

export interface Customer {
  id: number;
  name: string;
  email: string;
  vip: boolean;
  signup_date: string; // ISO date
}

export interface Order {
  id: number;
  customer_id: number;
  product_name: string;
  category: string;
  price: number;
  final_sale: boolean;
  digital_product: boolean;
  accessed: boolean;
  order_date: string; // ISO date
  delivery_date: string | null; // ISO date, null if undelivered
  refund_status: RefundStatus;
  damaged_flag: boolean;
}

// POST /auth/login
export interface LoginResponse {
  token: string;
  customer: Customer;
}

// POST /chat — identity comes from the auth token, not the body.
export interface ChatRequest {
  message: string;
  order_id?: number | null;
}

export interface ChatItemResult {
  order_id?: number | null;
  product_name?: string | null;
  decision?: Decision | null;
  reason: string;
  trace_id: string;
}

export interface ChatResponse {
  reply: string;
  decision: Decision | null;
  reason: string;
  trace_id: string | null; // null for interim replies (e.g. a confirmation prompt)
  policy_rule?: string | null;
  order_id?: number | null;
  results?: ChatItemResult[] | null; // present for multi-item refunds
}

// GET /my/chat — persisted chat history (server-side).
export interface ChatMessageOut {
  id: number;
  role: 'user' | 'agent';
  text: string;
  decision?: Decision | null;
  reason?: string | null;
  trace_id?: string | null;
  order_id?: number | null;
  created_at: string;
}
