"""Agent tools — typed DB accessors and refund actions.

Each tool validates inputs, handles errors, and logs with timing (the ``@logged``
decorator). The agent nodes additionally record per-call telemetry into the trace.

Security note: ``get_order`` enforces ownership — it returns ``None`` if the order
does not exist *or* is not owned by the requesting customer (the two cases are
indistinguishable, so the endpoint can't be used to enumerate order IDs).
"""

from __future__ import annotations

import functools
import logging
import time
from datetime import date
from typing import Callable

from sqlalchemy.orm import Session

from .models import Customer, Order
from .policy import PolicyResult, evaluate

logger = logging.getLogger("refund_agent.tools")


class ToolValidationError(ValueError):
    """Raised when a tool receives invalid input."""


class TransientPolicyError(RuntimeError):
    """Simulated transient failure used to demonstrate the retry path."""


def logged(fn: Callable) -> Callable:
    """Log a tool's outcome and wall-clock duration."""

    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        t0 = time.perf_counter()
        try:
            result = fn(*args, **kwargs)
            logger.info("tool.%s ok in %.2fms", fn.__name__, (time.perf_counter() - t0) * 1000)
            return result
        except Exception as exc:  # noqa: BLE001 — log then re-raise
            logger.warning(
                "tool.%s failed in %.2fms: %s", fn.__name__, (time.perf_counter() - t0) * 1000, exc
            )
            raise

    return wrapper


def _require_positive_int(value: object, name: str) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
        raise ToolValidationError(f"{name} must be a positive integer, got {value!r}")
    return value


# --- read tools --------------------------------------------------------------
@logged
def get_customer(session: Session, customer_id: int) -> dict | None:
    _require_positive_int(customer_id, "customer_id")
    customer = session.get(Customer, customer_id)
    return customer.as_dict() if customer else None


@logged
def get_customer_orders(session: Session, customer_id: int) -> list[dict]:
    _require_positive_int(customer_id, "customer_id")
    orders = (
        session.query(Order).filter(Order.customer_id == customer_id).order_by(Order.id).all()
    )
    return [o.as_dict() for o in orders]


@logged
def get_order(session: Session, order_id: int, customer_id: int) -> dict | None:
    _require_positive_int(order_id, "order_id")
    _require_positive_int(customer_id, "customer_id")
    order = session.get(Order, order_id)
    # Ownership check: collapse "not found" and "not yours" into one safe outcome.
    if order is None or order.customer_id != customer_id:
        return None
    return order.as_dict()


# --- policy tool (pure; with intentional transient failure for the retry demo) --
@logged
def evaluate_refund_policy(
    order: dict,
    today: date | None = None,
    *,
    force_transient: bool = False,
    attempt: int = 1,
) -> PolicyResult:
    if not isinstance(order, dict) or "refund_status" not in order:
        raise ToolValidationError("evaluate_refund_policy requires a full order record")
    # One intentional transient failure on the first attempt (retry demonstration).
    if force_transient and attempt == 1:
        raise TransientPolicyError("policy service temporarily unavailable (simulated)")
    return evaluate(order, today)


# --- action tools (idempotent; mutate orders.refund_status) -------------------
@logged
def approve_refund(session: Session, order_id: int) -> dict:
    order = session.get(Order, order_id)
    if order is None:
        raise ToolValidationError(f"order {order_id} not found")
    if order.refund_status != "refunded":
        order.refund_status = "refunded"
        session.commit()
    return {"order_id": order_id, "action": "approved", "refund_status": order.refund_status}


@logged
def deny_refund(session: Session, order_id: int, reason: str) -> dict:
    if not reason:
        raise ToolValidationError("deny_refund requires a reason")
    order = session.get(Order, order_id)
    if order is None:
        raise ToolValidationError(f"order {order_id} not found")
    # Don't overwrite a terminal state (e.g. an already 'refunded' duplicate).
    if order.refund_status in ("none", "requested"):
        order.refund_status = "denied"
        session.commit()
    return {
        "order_id": order_id,
        "action": "denied",
        "reason": reason,
        "refund_status": order.refund_status,
    }


@logged
def escalate_refund(session: Session, order_id: int, reason: str) -> dict:
    if not reason:
        raise ToolValidationError("escalate_refund requires a reason")
    order = session.get(Order, order_id)
    if order is None:
        raise ToolValidationError(f"order {order_id} not found")
    if order.refund_status != "refunded":
        order.refund_status = "escalated"
        session.commit()
    return {
        "order_id": order_id,
        "action": "escalated",
        "reason": reason,
        "refund_status": order.refund_status,
    }
