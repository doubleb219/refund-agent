"""SQLAlchemy 2.0 ORM models: Customer, Order, Trace.

This is the canonical schema. ``Base.metadata.create_all(engine)`` emits DDL
equivalent to the hand-written reference in ``backend/schema.sql`` (same columns,
CHECK constraints, and indexes).

Conventions
-----------
- Booleans are mapped with ``Boolean`` and stored as INTEGER 0/1 on SQLite, with
  a ``CHECK (col IN (0,1))`` belt-and-suspenders constraint.
- Dates are ISO-8601 strings (``YYYY-MM-DD``); SQLite has no native date type and
  string control keeps the seed data and policy comparisons unambiguous.
- ``steps`` / ``tool_calls`` / ``exceptions`` use the generic ``JSON`` type
  (serialized to TEXT on SQLite, queryable via the json1 extension).
"""

from __future__ import annotations

from typing import Any, Optional

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class Customer(Base):
    __tablename__ = "customers"

    # Deterministic seed ids (1..15) -> no autoincrement.
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    name: Mapped[str] = mapped_column(String, nullable=False)
    email: Mapped[str] = mapped_column(String, nullable=False, unique=True)
    # PBKDF2 hash (see app.auth). Nullable so non-login fixtures stay valid.
    password_hash: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    # RULE 7: informational only — the policy engine never reads this field.
    vip: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("0"))
    signup_date: Mapped[str] = mapped_column(String, nullable=False)  # ISO date

    orders: Mapped[list["Order"]] = relationship(
        back_populates="customer", cascade="all, delete-orphan"
    )

    __table_args__ = (CheckConstraint("vip IN (0,1)", name="ck_customers_vip"),)

    def as_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "email": self.email,
            "vip": self.vip,
            "signup_date": self.signup_date,
        }


class Order(Base):
    __tablename__ = "orders"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    customer_id: Mapped[int] = mapped_column(
        ForeignKey("customers.id", ondelete="CASCADE"), nullable=False
    )
    product_name: Mapped[str] = mapped_column(String, nullable=False)
    category: Mapped[str] = mapped_column(String, nullable=False)
    # RULE 2 / precedence step 6: price > threshold -> ESCALATE
    price: Mapped[float] = mapped_column(Float, nullable=False)
    # RULE 1 / step 2: final sale -> DENY
    final_sale: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("0"))
    digital_product: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("0"))
    # RULE 4 / step 3: digital_product AND accessed -> DENY. Meaningful only for digital goods.
    accessed: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("0"))
    order_date: Mapped[str] = mapped_column(String, nullable=False)  # ISO date
    # RULE 3 / step 4: delivered > window days ago -> DENY. NULL = not yet delivered.
    delivery_date: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    # RULE 5 / step 1: 'refunded' -> DENY (duplicate).
    refund_status: Mapped[str] = mapped_column(String, nullable=False, server_default=text("'none'"))
    # RULE 6 / step 5: damaged -> ESCALATE.
    damaged_flag: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("0"))

    customer: Mapped["Customer"] = relationship(back_populates="orders")

    __table_args__ = (
        CheckConstraint("price >= 0", name="ck_orders_price"),
        CheckConstraint("final_sale IN (0,1)", name="ck_orders_final_sale"),
        CheckConstraint("digital_product IN (0,1)", name="ck_orders_digital"),
        CheckConstraint("accessed IN (0,1)", name="ck_orders_accessed"),
        CheckConstraint("damaged_flag IN (0,1)", name="ck_orders_damaged"),
        CheckConstraint(
            "refund_status IN ('none','requested','refunded','denied','escalated')",
            name="ck_orders_refund_status",
        ),
        Index("ix_orders_customer_id", "customer_id"),
        Index("ix_orders_refund_status", "refund_status"),
    )

    def as_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "customer_id": self.customer_id,
            "product_name": self.product_name,
            "category": self.category,
            "price": self.price,
            "final_sale": self.final_sale,
            "digital_product": self.digital_product,
            "accessed": self.accessed,
            "order_date": self.order_date,
            "delivery_date": self.delivery_date,
            "refund_status": self.refund_status,
            "damaged_flag": self.damaged_flag,
        }


class ChatMessage(Base):
    """One persisted line of a customer's refund-agent conversation.

    Stored server-side (not in the browser) so history is tied to the account,
    survives across devices, and is cleared when the database is reseeded.
    """

    __tablename__ = "chat_messages"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    customer_id: Mapped[int] = mapped_column(
        ForeignKey("customers.id", ondelete="CASCADE"), nullable=False
    )
    role: Mapped[str] = mapped_column(String, nullable=False)  # 'user' | 'agent'
    text: Mapped[str] = mapped_column(Text, nullable=False)
    # Agent-reply metadata (null on user turns).
    decision: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    trace_id: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    order_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    created_at: Mapped[str] = mapped_column(String, nullable=False)

    __table_args__ = (
        CheckConstraint("role IN ('user','agent')", name="ck_chat_messages_role"),
        Index("ix_chat_messages_customer_id", "customer_id"),
    )


class PolicyRule(Base):
    """An editable, published policy rule shown on the admin dashboard.

    These are the human-facing rules an admin can add/edit/delete. The actual
    decision precedence stays in code (policy.py) for safety — editing a row
    changes the published policy text/outcome, not the engine's logic.
    """

    __tablename__ = "policy_rules"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    rule: Mapped[str] = mapped_column(String, nullable=False)  # label, e.g. "RULE 1"
    text: Mapped[str] = mapped_column(Text, nullable=False)
    outcome: Mapped[str] = mapped_column(String, nullable=False)  # DENY | ESCALATE | (structural) | ...
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class Trace(Base):
    """One row per agent run — the full structured observability record."""

    __tablename__ = "traces"

    trace_id: Mapped[str] = mapped_column(String, primary_key=True)  # uuid4 string
    created_at: Mapped[str] = mapped_column(
        String,
        nullable=False,
        server_default=text("(strftime('%Y-%m-%dT%H:%M:%fZ','now'))"),
    )
    # Nullable FK: an invalid/injection request may have no resolvable customer.
    customer_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("customers.id", ondelete="SET NULL"), nullable=True
    )
    # Soft reference (deliberately NOT a hard FK): a run may cite a non-existent order.
    order_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    user_message: Mapped[str] = mapped_column(Text, nullable=False)
    decision: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    policy_rule: Mapped[Optional[str]] = mapped_column(String, nullable=True)  # e.g. "RULE 1"
    reply: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    # JSON: ordered node executions (name, input, output, timing).
    steps: Mapped[Optional[list[dict[str, Any]]]] = mapped_column(JSON, nullable=True)
    # JSON: {name, input, output, latency_ms, attempts, error} per tool call.
    tool_calls: Mapped[Optional[list[dict[str, Any]]]] = mapped_column(JSON, nullable=True)
    latency_ms: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    retries: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    exceptions: Mapped[Optional[Any]] = mapped_column(JSON, nullable=True)
    token_estimate: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    cost_estimate: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    # True when token_estimate/cost_estimate are REAL provider-measured numbers
    # (an LLM ran); False when they are the offline char-based estimate.
    tokens_actual: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("0"))
    model: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    status: Mapped[str] = mapped_column(String, nullable=False, server_default=text("'ok'"))

    __table_args__ = (
        CheckConstraint(
            "decision IS NULL OR decision IN ('approved','denied','escalated')",
            name="ck_traces_decision",
        ),
        CheckConstraint("status IN ('ok','error')", name="ck_traces_status"),
        CheckConstraint("tokens_actual IN (0,1)", name="ck_traces_tokens_actual"),
        CheckConstraint("retries >= 0", name="ck_traces_retries"),
        CheckConstraint(
            "latency_ms IS NULL OR latency_ms >= 0", name="ck_traces_latency"
        ),
        Index("ix_traces_created_at", "created_at"),
        Index("ix_traces_customer_id", "customer_id"),
        Index("ix_traces_decision", "decision"),
        Index("ix_traces_status", "status"),
    )
