"""FastAPI application entrypoint and HTTP routes."""

from __future__ import annotations

import logging
import re
import secrets
import uuid
from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta, timezone

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from . import seed as seed_module
from .agent import (
    extract_order_ids,
    is_affirmation,
    is_refund_all,
    references_prior_orders,
    run_agent,
)
from .auth import (
    bearer_token,
    create_token,
    verify_password,
    verify_token,
)
from .config import get_settings
from .database import SessionLocal, get_session, init_db
from .models import ChatMessage, Customer, Order, PolicyRule, Trace
from .policy import load_policy_text, write_policy_text
from .schemas import (
    AdminLoginRequest,
    AdminLoginResponse,
    ChatItemResult,
    ChatMessageOut,
    ChatRequest,
    ChatResponse,
    CustomerOut,
    EscalationOut,
    LoginRequest,
    LoginResponse,
    OrderOut,
    PolicyDocumentUpdate,
    PolicyOut,
    PolicyRuleIn,
    PolicyRuleOut,
    PolicyUpdate,
    ResolveRequest,
    ResolveResponse,
    TraceDetail,
    TraceFilter,
    TraceSearchRequest,
    TraceSearchResponse,
    TraceSummary,
)
from .search import parse_query

settings = get_settings()
logging.basicConfig(
    level=getattr(logging, settings.log_level.upper(), logging.INFO),
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger("refund_agent.main")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    # Auto-seed on first boot so the demo works out of the box.
    with SessionLocal() as session:
        if (session.scalar(select(func.count()).select_from(Customer)) or 0) == 0:
            n_c, n_o = seed_module.seed(session)
            logger.info("auto-seeded %d customers and %d orders", n_c, n_o)
    yield


app = FastAPI(title=settings.app_name, version="0.2.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def get_current_customer(
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_session),
) -> Customer:
    """Resolve the authenticated customer from the ``Authorization: Bearer``
    token. This is the ONLY source of caller identity — never a request body —
    which is what makes precedence step 0 (ownership) a real authorization check.
    """
    claims = verify_token(bearer_token(authorization), secret=settings.auth_secret)
    if not claims or claims.get("role") != "customer":
        raise HTTPException(
            status_code=401,
            detail="authentication required",
            headers={"WWW-Authenticate": "Bearer"},
        )
    customer = db.get(Customer, claims.get("sub"))
    if customer is None:
        raise HTTPException(status_code=401, detail="unknown customer")
    return customer


def require_admin(
    authorization: str | None = Header(default=None),
    x_admin_token: str | None = Header(default=None),
) -> None:
    """Gate admin-only endpoints. Accepts either an admin **bearer token**
    (issued by ``/auth/admin/login``) or the legacy ``X-Admin-Token`` header.

    This is the server-side authorization boundary: hiding the UI is not enough,
    so every trace read and policy change is verified here. (Production replaces
    this with OIDC/JWT + RBAC — see ARCHITECTURE.md.)
    """
    claims = verify_token(bearer_token(authorization), secret=settings.auth_secret)
    if claims and claims.get("role") == "admin":
        return
    if x_admin_token and secrets.compare_digest(x_admin_token, settings.admin_token):
        return
    raise HTTPException(
        status_code=401,
        detail="admin authentication required",
        headers={"WWW-Authenticate": "Bearer"},
    )


# --- auth endpoints ---------------------------------------------------------
@app.post("/auth/login", response_model=LoginResponse)
def login(req: LoginRequest, db: Session = Depends(get_session)) -> LoginResponse:
    """Authenticate a customer by email + password, returning a bearer token."""
    email = req.email.strip().lower()
    customer = db.scalar(select(Customer).where(func.lower(Customer.email) == email))
    if customer is None or not verify_password(req.password, customer.password_hash):
        raise HTTPException(status_code=401, detail="invalid email or password")
    token = create_token(
        {"sub": customer.id, "role": "customer"},
        secret=settings.auth_secret,
        ttl_seconds=settings.token_ttl_seconds,
    )
    return LoginResponse(token=token, customer=CustomerOut.model_validate(customer))


@app.post("/auth/admin/login", response_model=AdminLoginResponse)
def admin_login(req: AdminLoginRequest) -> AdminLoginResponse:
    """Authenticate the admin by username + password (separate dashboard app)."""
    ok_user = secrets.compare_digest(req.username, settings.admin_username)
    ok_pass = secrets.compare_digest(req.password, settings.admin_password)
    if not (ok_user and ok_pass):
        raise HTTPException(status_code=401, detail="invalid admin credentials")
    token = create_token(
        {"sub": req.username, "role": "admin"},
        secret=settings.auth_secret,
        ttl_seconds=settings.token_ttl_seconds,
    )
    return AdminLoginResponse(token=token)


@app.get("/me", response_model=CustomerOut)
def me(customer: Customer = Depends(get_current_customer)) -> Customer:
    return customer


@app.get("/healthz")
def healthz() -> dict:
    return {"status": "ok", "llm": "enabled" if settings.llm_enabled else "offline-fallback"}


@app.get("/customers", response_model=list[CustomerOut])
def list_customers(
    db: Session = Depends(get_session), _: None = Depends(require_admin)
) -> list[Customer]:
    # Admin-only: this returns PII (names + emails) for the whole customer base.
    return list(db.scalars(select(Customer).order_by(Customer.id)).all())


@app.get("/my/orders", response_model=list[OrderOut])
def my_orders(
    customer: Customer = Depends(get_current_customer),
    db: Session = Depends(get_session),
) -> list[Order]:
    """The authenticated customer's own orders (never another customer's)."""
    return list(
        db.scalars(
            select(Order).where(Order.customer_id == customer.id).order_by(Order.id)
        ).all()
    )


_DENY_REASON: dict[str, str] = {
    "RULE 1": "final-sale item",
    "RULE 3": "outside the 30-day refund window",
    "RULE 4": "digital item already accessed",
    "RULE 5": "already refunded",
}


def _multi_summary(runs: list[dict]) -> str:
    """A per-product summary for a multi-item refund (one line per order)."""
    lines = ["Here's the status of your refund requests:"]
    approved = denied = review = 0
    for r in runs:
        order = r.get("order") or {}
        oid = r.get("order_id")
        name = order.get("product_name")
        label = f"{name} (order {oid})" if name else (f"order {oid}" if oid else "order")
        decision, rule, reason = r.get("decision"), r.get("policy_rule"), r.get("reason", "")
        if reason == "invalid_or_unauthorized":
            lines.append(f"• {label} — 🔍 Not found on your account")
            denied += 1
        elif decision == "approved":
            lines.append(f"• {label} — ✅ Approved")
            approved += 1
        elif decision == "escalated":
            why = "over $500" if rule == "RULE 2" else ("reported damaged" if rule == "RULE 6" else "needs review")
            lines.append(f"• {label} — ⏳ Sent for review ({why})")
            review += 1
        elif decision == "denied":
            lines.append(f"• {label} — ❌ Denied ({_DENY_REASON.get(rule or '', 'does not meet our refund policy')})")
            denied += 1
        else:
            lines.append(f"• {label} — ❌ Couldn't process")
            denied += 1
    lines.append(f"\nSummary: {approved} approved, {review} sent for review, {denied} not approved.")
    return "\n".join(lines)


# Orders still open to a refund request — exclude already refunded / denied /
# under-review (escalated) items, which a "refund all" must not re-offer.
_ACTIONABLE_STATUSES = ("none", "requested")


def _actionable_order_ids(db: Session, customer_id: int) -> list[int]:
    return [
        o.id
        for o in db.scalars(
            select(Order)
            .where(Order.customer_id == customer_id, Order.refund_status.in_(_ACTIONABLE_STATUSES))
            .order_by(Order.id)
        )
    ]


def _ask_confirm_refund_all(db: Session, customer: Customer, now: str) -> ChatResponse:
    """Reply asking the customer to confirm a refund of all their REFUNDABLE orders."""
    orders = list(
        db.scalars(
            select(Order)
            .where(Order.customer_id == customer.id, Order.refund_status.in_(_ACTIONABLE_STATUSES))
            .order_by(Order.id)
        )
    )
    if not orders:
        reply = (
            "It looks like all of your orders have already been refunded, denied, or are "
            "already under review — there's nothing left for me to submit."
        )
        reason = "no_orders"
    else:
        bullets = "\n".join(f"• {o.product_name} (order {o.id})" for o in orders)
        reply = (
            f"Just to confirm — you'd like me to request refunds on these {len(orders)} order(s):\n"
            f"{bullets}\n\n"
            'Reply "yes" to confirm, or tell me specific order numbers instead.'
        )
        reason = "confirm_refund_all"
    db.add(
        ChatMessage(
            customer_id=customer.id, role="agent", text=reply,
            decision=None, reason=reason, trace_id=None, order_id=None, created_at=now,
        )
    )
    db.commit()
    return ChatResponse(reply=reply, decision=None, reason=reason, trace_id=None)


@app.post("/chat", response_model=ChatResponse)
def chat(
    req: ChatRequest,
    customer: Customer = Depends(get_current_customer),
    db: Session = Depends(get_session),
) -> ChatResponse:
    # Identity comes from the token, not the body — a customer can only act as self.
    # Recent history (oldest first) gives the agent conversational memory.
    recent = list(
        db.scalars(
            select(ChatMessage)
            .where(ChatMessage.customer_id == customer.id)
            .order_by(ChatMessage.id.desc())
            .limit(10)
        )
    )
    history = [
        {"role": m.role, "text": m.text, "order_id": m.order_id, "reason": m.reason}
        for m in reversed(recent)
    ]
    last_agent = next((h for h in reversed(history) if h.get("role") == "agent"), None)
    awaiting_confirm = bool(last_agent and last_agent.get("reason") == "confirm_refund_all")

    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    db.add(
        ChatMessage(
            customer_id=customer.id, role="user", text=req.message,
            order_id=req.order_id, created_at=now,
        )
    )

    # Multiple orders in one message? (Only when the caller didn't pin a specific
    # order, e.g. via the per-card "Refund with assistant" button.)
    order_ids = (
        extract_order_ids(db, customer.id, req.message) if req.order_id is None else []
    )
    # "refund all of them / those" with no numbers -> reuse the orders the customer
    # named in their most recent previous message.
    if not order_ids and req.order_id is None and references_prior_orders(req.message):
        for h in reversed(history):
            if h.get("role") == "user":
                prev = extract_order_ids(db, customer.id, h.get("text", ""))
                if prev:
                    order_ids = prev
                    break

    if req.order_id is None and not order_ids:
        # "Refund all my products" -> confirm before doing anything.
        if is_refund_all(req.message) and not awaiting_confirm:
            return _ask_confirm_refund_all(db, customer, now)
        # Customer confirmed the pending refund-all -> process every refundable order.
        if awaiting_confirm and is_affirmation(req.message):
            order_ids = _actionable_order_ids(db, customer.id)

    if len(order_ids) > 1:
        # Evaluate each item independently — one audit trace per item, fast
        # deterministic phrasing — then summarize per product.
        runs = [
            run_agent(db, customer.id, req.message, oid, history=history, phrase=False, assume_refund=True)
            for oid in order_ids
        ]
        combined = _multi_summary(runs)
        items = [
            ChatItemResult(
                order_id=r.get("order_id"),
                product_name=(r.get("order") or {}).get("product_name"),
                decision=r.get("decision"),
                reason=r.get("reason", ""),
                trace_id=r["trace_id"],
            )
            for r in runs
        ]
        db.add(
            ChatMessage(
                customer_id=customer.id, role="agent", text=combined,
                decision=None, reason="multi_item", trace_id=runs[0]["trace_id"],
                order_id=None, created_at=now,
            )
        )
        db.commit()
        return ChatResponse(
            reply=combined, decision=None, reason="multi_item",
            trace_id=runs[0]["trace_id"], order_id=None, results=items,
        )

    # Single item (or a clarification when no order is referenced).
    target = order_ids[0] if order_ids else req.order_id
    result = run_agent(db, customer.id, req.message, target, history=history)
    db.add(
        ChatMessage(
            customer_id=customer.id, role="agent", text=result.get("reply", ""),
            decision=result.get("decision"), reason=result.get("reason", ""),
            trace_id=result.get("trace_id"), order_id=result.get("order_id"),
            created_at=now,
        )
    )
    db.commit()
    return ChatResponse(
        reply=result.get("reply", ""),
        decision=result.get("decision"),
        reason=result.get("reason", ""),
        trace_id=result["trace_id"],
        policy_rule=result.get("policy_rule"),
        order_id=result.get("order_id"),
    )


@app.get("/my/chat", response_model=list[ChatMessageOut])
def my_chat(
    customer: Customer = Depends(get_current_customer),
    db: Session = Depends(get_session),
) -> list[ChatMessage]:
    """The authenticated customer's persisted refund-chat history (oldest first)."""
    return list(
        db.scalars(
            select(ChatMessage)
            .where(ChatMessage.customer_id == customer.id)
            .order_by(ChatMessage.id)
        )
    )


@app.delete("/my/chat", status_code=204)
def clear_my_chat(
    customer: Customer = Depends(get_current_customer),
    db: Session = Depends(get_session),
) -> None:
    """Clear the authenticated customer's chat history."""
    db.execute(delete(ChatMessage).where(ChatMessage.customer_id == customer.id))
    db.commit()


def _enrich_traces(db: Session, traces: list[Trace]) -> None:
    """Attach customer name/email and product name to traces for the admin view.

    Resolved at read time from the CRM (batched, no N+1) so the dashboard shows
    *who* requested a refund on *which product*, not just numeric ids. Left as
    None when a run cites an unknown/cross-customer id (e.g. injection attempts).
    """
    cust_ids = {t.customer_id for t in traces if t.customer_id is not None}
    order_ids = {t.order_id for t in traces if t.order_id is not None}
    customers = (
        {c.id: c for c in db.scalars(select(Customer).where(Customer.id.in_(cust_ids)))}
        if cust_ids
        else {}
    )
    orders = (
        {o.id: o for o in db.scalars(select(Order).where(Order.id.in_(order_ids)))}
        if order_ids
        else {}
    )
    for t in traces:
        customer = customers.get(t.customer_id)
        order = orders.get(t.order_id)
        # Non-mapped attributes read by the Pydantic response models.
        t.customer_name = customer.name if customer else None
        t.customer_email = customer.email if customer else None
        t.product_name = order.product_name if order else None
        t.category = order.category if order else None


@app.get("/traces", response_model=list[TraceSummary])
def list_traces(
    limit: int = 100,
    db: Session = Depends(get_session),
    _: None = Depends(require_admin),
) -> list[Trace]:
    limit = max(1, min(limit, 500))
    traces = list(
        db.scalars(select(Trace).order_by(Trace.created_at.desc()).limit(limit)).all()
    )
    _enrich_traces(db, traces)
    return traces


@app.get("/traces/{trace_id}", response_model=TraceDetail)
def get_trace(
    trace_id: str,
    db: Session = Depends(get_session),
    _: None = Depends(require_admin),
) -> Trace:
    trace = db.get(Trace, trace_id)
    if trace is None:
        raise HTTPException(status_code=404, detail="trace not found")
    _enrich_traces(db, [trace])
    return trace


def _match_customer_name(db: Session, query: str) -> str | None:
    """Best-effort match of a customer's name mentioned in a free-text query."""
    low = query.lower()
    tokens = set(re.findall(r"[a-z]+", low))
    for c in db.scalars(select(Customer)):
        nl = c.name.lower()
        if nl in low or any(len(p) >= 3 and p in tokens for p in nl.split()):
            return c.name
    return None


@app.post("/traces/search", response_model=TraceSearchResponse)
def search_traces(
    req: TraceSearchRequest,
    db: Session = Depends(get_session),
    _: None = Depends(require_admin),
) -> TraceSearchResponse:
    """AI search: parse a natural-language query into a filter, then query traces."""
    parsed = parse_query(req.query, date.today())
    if not parsed.get("customer_name"):
        name = _match_customer_name(db, req.query)
        if name:
            parsed["customer_name"] = name
    filt = TraceFilter(**{k: v for k, v in parsed.items() if v})

    q = select(Trace)
    if filt.customer_name:
        q = q.join(Customer, Trace.customer_id == Customer.id).where(
            Customer.name.ilike(f"%{filt.customer_name}%")
        )
    if filt.category or filt.product:
        q = q.join(Order, Trace.order_id == Order.id)
        if filt.category:
            q = q.where(Order.category == filt.category)
        if filt.product:
            q = q.where(Order.product_name.ilike(f"%{filt.product}%"))
    if filt.decision:
        q = q.where(Trace.decision == filt.decision)
    if filt.rule:
        q = q.where(Trace.policy_rule == filt.rule)
    if filt.status:
        q = q.where(Trace.status == filt.status)
    if filt.created_after:
        q = q.where(Trace.created_at >= filt.created_after)
    if filt.created_before:
        next_day = (date.fromisoformat(filt.created_before) + timedelta(days=1)).isoformat()
        q = q.where(Trace.created_at < next_day)

    traces = list(db.scalars(q.order_by(Trace.created_at.desc()).limit(200)))
    _enrich_traces(db, traces)
    return TraceSearchResponse(
        interpreted=filt,
        results=[TraceSummary.model_validate(t) for t in traces],
    )


def _policy_view(db: Session) -> PolicyOut:
    rules = list(db.scalars(select(PolicyRule).order_by(PolicyRule.position, PolicyRule.id)))
    return PolicyOut(
        review_threshold=settings.refund_human_review_threshold,
        window_days=settings.refund_window_days,
        rules=[PolicyRuleOut.model_validate(r) for r in rules],
        policy_markdown=load_policy_text(),
    )


@app.get("/policy", response_model=PolicyOut)
def get_policy(
    db: Session = Depends(get_session), _: None = Depends(require_admin)
) -> PolicyOut:
    """Admin view of the refund policy: the published rules, the written document,
    and the two live, tunable parameters (review threshold and refund window)."""
    return _policy_view(db)


@app.post("/policy/rules", response_model=PolicyOut, status_code=201)
def add_policy_rule(
    rule: PolicyRuleIn,
    db: Session = Depends(get_session),
    _: None = Depends(require_admin),
) -> PolicyOut:
    """Add a published policy rule."""
    max_pos = db.scalar(select(func.max(PolicyRule.position))) or 0
    db.add(PolicyRule(rule=rule.rule, text=rule.text, outcome=rule.outcome, position=max_pos + 1))
    db.commit()
    return _policy_view(db)


@app.put("/policy/rules/{rule_id}", response_model=PolicyOut)
def update_policy_rule(
    rule_id: int,
    rule: PolicyRuleIn,
    db: Session = Depends(get_session),
    _: None = Depends(require_admin),
) -> PolicyOut:
    """Edit a published policy rule."""
    row = db.get(PolicyRule, rule_id)
    if row is None:
        raise HTTPException(status_code=404, detail="rule not found")
    row.rule, row.text, row.outcome = rule.rule, rule.text, rule.outcome
    db.commit()
    return _policy_view(db)


@app.delete("/policy/rules/{rule_id}", response_model=PolicyOut)
def delete_policy_rule(
    rule_id: int,
    db: Session = Depends(get_session),
    _: None = Depends(require_admin),
) -> PolicyOut:
    """Delete a published policy rule."""
    row = db.get(PolicyRule, rule_id)
    if row is None:
        raise HTTPException(status_code=404, detail="rule not found")
    db.delete(row)
    db.commit()
    return _policy_view(db)


@app.put("/policy/document", response_model=PolicyOut)
def update_policy_document(
    body: PolicyDocumentUpdate,
    db: Session = Depends(get_session),
    _: None = Depends(require_admin),
) -> PolicyOut:
    """Edit or import the written policy document (policy.md). The deterministic
    engine remains authoritative; this updates the human-readable policy text."""
    write_policy_text(body.content)
    logger.info("admin updated policy document (%d chars)", len(body.content))
    return _policy_view(db)


@app.put("/policy", response_model=PolicyOut)
def update_policy(
    update: PolicyUpdate,
    db: Session = Depends(get_session),
    _: None = Depends(require_admin),
) -> PolicyOut:
    """Update the tunable policy parameters. Only the review threshold and the
    refund window are editable; the rule *structure* (precedence, which rule
    denies vs escalates) is authoritative in code (RULE 9) and is never changed
    from the dashboard — that is what keeps decisions injection-proof (RULE 8).

    Changes take effect immediately for subsequent decisions (the policy engine
    reads these values per evaluation). They are in-process only and reset to the
    .env defaults on restart — production would persist a versioned policy row.
    """
    settings.refund_human_review_threshold = update.review_threshold
    settings.refund_window_days = update.window_days
    logger.info(
        "admin updated policy params: review_threshold=%.2f window_days=%d",
        update.review_threshold,
        update.window_days,
    )
    return _policy_view(db)


def _escalation_reason(order: Order) -> str:
    """Why this order escalated (RULE 6 damaged is checked before RULE 2 value)."""
    if order.damaged_flag:
        return "RULE 6 damaged"
    thr = settings.refund_human_review_threshold
    if order.price > thr:
        return f"RULE 2 high value (${order.price:.0f} > ${thr:.0f})"
    return "escalated for review"


@app.get("/admin/escalations", response_model=list[EscalationOut])
def list_escalations(
    db: Session = Depends(get_session), _: None = Depends(require_admin)
) -> list[EscalationOut]:
    """Refunds awaiting human review (the escalation queue)."""
    orders = list(
        db.scalars(
            select(Order).where(Order.refund_status == "escalated").order_by(Order.id)
        )
    )
    cust_ids = {o.customer_id for o in orders}
    customers = (
        {c.id: c for c in db.scalars(select(Customer).where(Customer.id.in_(cust_ids)))}
        if cust_ids
        else {}
    )
    out: list[EscalationOut] = []
    for o in orders:
        c = customers.get(o.customer_id)
        out.append(
            EscalationOut(
                order_id=o.id,
                customer_id=o.customer_id,
                customer_name=c.name if c else None,
                customer_email=c.email if c else None,
                product_name=o.product_name,
                category=o.category,
                price=o.price,
                reason=_escalation_reason(o),
            )
        )
    return out


@app.post("/admin/escalations/{order_id}/resolve", response_model=ResolveResponse)
def resolve_escalation(
    order_id: int,
    req: ResolveRequest,
    db: Session = Depends(get_session),
    _: None = Depends(require_admin),
) -> ResolveResponse:
    """Approve or deny an escalated refund (human-in-the-loop review).

    Only orders currently awaiting review (``refund_status == 'escalated'``) can be
    resolved — an admin can act on what the engine flagged for review (RULE 2/6) but
    cannot override a hard denial (final sale, duplicate, etc.), which never reaches
    this state. The resolution is recorded as an audit trace.
    """
    order = db.get(Order, order_id)
    if order is None:
        raise HTTPException(status_code=404, detail="order not found")
    if order.refund_status != "escalated":
        raise HTTPException(status_code=409, detail="order is not awaiting review")

    decision = "approved" if req.action == "approve" else "denied"
    order.refund_status = "refunded" if req.action == "approve" else "denied"

    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    note = f" — {req.note}" if req.note else ""
    db.add(
        Trace(
            trace_id=str(uuid.uuid4()),
            created_at=now,
            customer_id=order.customer_id,
            order_id=order.id,
            user_message=f"[admin] resolved escalation for order {order.id}: {req.action}{note}",
            decision=decision,
            reason="admin_resolved_escalation",
            reply=f"Escalation for order {order.id} was {decision} by an admin.",
            steps=[{"node": "admin_resolve", "output": {"action": req.action, "note": req.note}}],
            tool_calls=[],
            latency_ms=0,
            retries=0,
            status="ok",
            model="admin",
        )
    )
    db.commit()
    logger.info("admin resolved escalation order=%d action=%s", order.id, req.action)
    return ResolveResponse(order_id=order.id, decision=decision, refund_status=order.refund_status)
