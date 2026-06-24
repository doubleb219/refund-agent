"""Pydantic request/response schemas — the HTTP API contract.

Mirrored by ``frontend/src/types/index.ts``. Decision labels are the past-tense
``approved`` / ``denied`` / ``escalated`` everywhere (API + DB + UI).
"""

from __future__ import annotations

from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

DecisionLabel = Literal["approved", "denied", "escalated"]


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str = Field(..., min_length=3, max_length=200)
    password: str = Field(..., min_length=1, max_length=200)


class LoginResponse(BaseModel):
    token: str
    customer: "CustomerOut"


class AdminLoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    username: str = Field(..., min_length=1, max_length=100)
    password: str = Field(..., min_length=1, max_length=200)


class AdminLoginResponse(BaseModel):
    token: str


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # Caller identity is taken from the auth token, NOT the request body, so a
    # customer can never act as someone else (precedence step 0 / authorization).
    message: str = Field(..., min_length=1, max_length=4000)
    order_id: Optional[int] = Field(default=None, ge=1)


class ChatMessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    role: str  # 'user' | 'agent'
    text: str
    decision: Optional[str] = None
    reason: Optional[str] = None
    trace_id: Optional[str] = None
    order_id: Optional[int] = None
    created_at: str


class ChatItemResult(BaseModel):
    """Per-order outcome when a single message refunds multiple items."""

    order_id: Optional[int] = None
    product_name: Optional[str] = None
    decision: Optional[DecisionLabel] = None
    reason: str
    trace_id: str


class ChatResponse(BaseModel):
    # The required contract is { reply, decision, reason, trace_id }.
    # `decision` is null for non-refund / clarification / multi-item replies.
    reply: str
    decision: Optional[DecisionLabel] = None
    reason: str
    trace_id: Optional[str] = None  # null for interim replies (e.g. a confirmation prompt)
    policy_rule: Optional[str] = None
    order_id: Optional[int] = None
    # Present (and decision=null) when the message covered multiple orders.
    results: Optional[list[ChatItemResult]] = None


class CustomerOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    email: str
    vip: bool
    signup_date: str


class OrderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    customer_id: int
    product_name: str
    category: str
    price: float
    final_sale: bool
    digital_product: bool
    accessed: bool
    order_date: str
    delivery_date: Optional[str]
    refund_status: str
    damaged_flag: bool


class PolicyRuleOut(BaseModel):
    """One rule of the published policy (editable on the admin dashboard)."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    rule: str            # e.g. "RULE 1"
    text: str            # human-readable statement
    outcome: str         # "DENY" | "ESCALATE" | "(structural)" | ...


class PolicyRuleIn(BaseModel):
    """Create/update payload for a published policy rule."""

    model_config = ConfigDict(extra="forbid")

    rule: str = Field(..., min_length=1, max_length=60)
    text: str = Field(..., min_length=1, max_length=2000)
    outcome: str = Field(..., min_length=1, max_length=40)


class PolicyDocumentUpdate(BaseModel):
    """Replace the written policy document (edit or import policy.md)."""

    model_config = ConfigDict(extra="forbid")

    content: str = Field(..., max_length=100_000)


class PolicyOut(BaseModel):
    """The refund policy as seen by an admin: the authoritative written rules
    (read-only — they live in code) plus the two live, tunable parameters."""

    review_threshold: float    # RULE 2 high-value escalation threshold (USD)
    window_days: int           # RULE 3 refund window (days)
    rules: list[PolicyRuleOut]
    policy_markdown: str        # the full written policy.md (source of truth)
    editable: list[str] = Field(
        default=["review_threshold", "window_days"],
        description="Fields a dashboard admin may change; rule logic is code-fixed.",
    )


class PolicyUpdate(BaseModel):
    """Admin edit of the tunable policy parameters. Rule structure is not
    editable here — it is authoritative in code (RULE 9) and injection-proof."""

    model_config = ConfigDict(extra="forbid")

    review_threshold: float = Field(..., gt=0, le=1_000_000)
    window_days: int = Field(..., ge=1, le=3650)


class EscalationOut(BaseModel):
    """An order awaiting human review (refund_status == 'escalated')."""

    order_id: int
    customer_id: int
    customer_name: Optional[str] = None
    customer_email: Optional[str] = None
    product_name: str
    category: str
    price: float
    reason: str  # why it escalated (RULE 2 high value / RULE 6 damaged)


class ResolveRequest(BaseModel):
    """Admin decision on an escalated refund."""

    model_config = ConfigDict(extra="forbid")

    action: Literal["approve", "deny"]
    note: Optional[str] = Field(default=None, max_length=500)


class ResolveResponse(BaseModel):
    order_id: int
    decision: str  # 'approved' | 'denied'
    refund_status: str


class TraceSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    trace_id: str
    created_at: str  # ISO-8601 UTC timestamp of the run
    customer_id: Optional[int]
    order_id: Optional[int]
    # Enrichment for the admin view (resolved from the CRM at read time so the
    # dashboard shows *who* requested *which product*, not just raw ids).
    customer_name: Optional[str] = None
    product_name: Optional[str] = None
    category: Optional[str] = None  # product/order type, for admin filtering
    decision: Optional[str]
    reason: Optional[str]
    latency_ms: Optional[int]
    retries: int
    token_estimate: Optional[int]
    cost_estimate: Optional[float]
    tokens_actual: bool = False  # True = real provider usage, False = offline estimate
    status: str


class TraceSearchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str = Field(..., min_length=1, max_length=500)


class TraceFilter(BaseModel):
    """Structured filter parsed from a natural-language admin search."""

    decision: Optional[DecisionLabel] = None
    customer_name: Optional[str] = None
    product: Optional[str] = None
    category: Optional[str] = None
    rule: Optional[str] = None  # "RULE 1".."RULE 6"
    status: Optional[Literal["ok", "error"]] = None
    created_after: Optional[str] = None   # ISO date
    created_before: Optional[str] = None  # ISO date


class TraceSearchResponse(BaseModel):
    interpreted: TraceFilter
    results: list["TraceSummary"]


class TraceDetail(TraceSummary):
    customer_email: Optional[str] = None
    user_message: str
    policy_rule: Optional[str] = None
    reply: Optional[str]
    steps: Optional[list[dict[str, Any]]] = None
    tool_calls: Optional[list[dict[str, Any]]] = None
    exceptions: Optional[Any] = None
    model: Optional[str]


# Resolve forward references to types defined later in the module.
LoginResponse.model_rebuild()
TraceSearchResponse.model_rebuild()
