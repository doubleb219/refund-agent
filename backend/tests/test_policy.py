"""Policy-engine unit tests — every seeded order yields its documented decision."""

from __future__ import annotations

from datetime import date

import pytest

from app import seed as seed_module
from app.policy import Decision, evaluate

EXPECTED_MAP = {"APPROVE": "approved", "DENY": "denied", "ESCALATE": "escalated"}


def _order_from_spec(spec: dict) -> dict:
    order_date, delivery_date = seed_module.compute_dates(spec, date.today())
    return {**spec, "order_date": order_date, "delivery_date": delivery_date}


@pytest.mark.parametrize(
    "spec", seed_module.ORDERS, ids=[str(o["id"]) for o in seed_module.ORDERS]
)
def test_seed_order_matches_expected_decision(spec: dict) -> None:
    order = _order_from_spec(spec)
    result = evaluate(order, date.today())
    assert result.decision.value == EXPECTED_MAP[spec["expected"]], (
        f"order {spec['id']}: expected {spec['expected']} "
        f"got {result.decision.value} ({result.reason})"
    )


def test_precedence_final_sale_beats_high_value() -> None:
    # final-sale + >$500 -> DENY (hard denial beats escalation)
    order = _order_from_spec(next(o for o in seed_module.ORDERS if o["id"] == 130))
    assert evaluate(order).decision is Decision.DENIED


def test_precedence_expired_beats_damaged() -> None:
    # damaged + delivered >30d -> DENY (expired hard denial beats damaged escalation)
    order = _order_from_spec(next(o for o in seed_module.ORDERS if o["id"] == 131))
    assert evaluate(order).decision is Decision.DENIED


def test_precedence_duplicate_checked_first() -> None:
    # already refunded + expired -> DENY at the duplicate step
    order = _order_from_spec(next(o for o in seed_module.ORDERS if o["id"] == 120))
    res = evaluate(order)
    assert res.decision is Decision.DENIED and res.rule == "RULE 5"


def test_thirty_day_boundary() -> None:
    exactly_30 = _order_from_spec(next(o for o in seed_module.ORDERS if o["id"] == 110))
    over_30 = _order_from_spec(next(o for o in seed_module.ORDERS if o["id"] == 111))
    assert evaluate(exactly_30).decision is Decision.APPROVED  # 30 days is within window
    assert evaluate(over_30).decision is Decision.DENIED  # 31 days is outside


def test_vip_does_not_bypass() -> None:
    # VIP customer with a final-sale item still denied (RULE 7)
    order = _order_from_spec(next(o for o in seed_module.ORDERS if o["id"] == 107))
    assert evaluate(order).decision is Decision.DENIED


def test_digital_accessed_vs_not() -> None:
    accessed = _order_from_spec(next(o for o in seed_module.ORDERS if o["id"] == 108))
    not_accessed = _order_from_spec(next(o for o in seed_module.ORDERS if o["id"] == 109))
    assert evaluate(accessed).decision is Decision.DENIED
    assert evaluate(not_accessed).decision is Decision.APPROVED
