"""Natural-language ("AI") search over refund traces.

An admin types a query like "denied electronics refunds for Liam last week"; we
parse it into a structured filter with the configured LLM (GLM/Anthropic), falling
back to a deterministic heuristic parser when no LLM is configured (offline) so the
feature still works and is testable. The filter is then applied to the DB.
"""

from __future__ import annotations

import json
import re
from datetime import date, timedelta
from typing import Any

from .agent import _get_llm

CATEGORIES = ["Electronics", "Clothing", "Home", "Software/Digital", "Books", "Beauty", "Toys"]
_CATEGORY_SYNONYMS = {
    "electronics": "Electronics", "electronic": "Electronics", "tech": "Electronics",
    "clothing": "Clothing", "clothes": "Clothing", "apparel": "Clothing",
    "home": "Home", "kitchen": "Home",
    "software": "Software/Digital", "digital": "Software/Digital",
    "books": "Books", "book": "Books",
    "beauty": "Beauty", "cosmetics": "Beauty",
    "toys": "Toys", "toy": "Toys",
}
_DECISIONS = {"approved", "denied", "escalated"}

_SEARCH_SYSTEM = (
    "You translate a support admin's natural-language search over refund decision logs "
    "into a JSON filter. Output ONLY a JSON object — no prose, no code fences. Include "
    "ONLY the fields the query implies; omit all others. Allowed fields:\n"
    '- "decision": "approved" | "denied" | "escalated"\n'
    '- "customer_name": a person name or partial name\n'
    '- "product": a product name/keyword\n'
    '- "category": one of Electronics, Clothing, Home, Software/Digital, Books, Beauty, Toys\n'
    '- "rule": like "RULE 3" (1-6)\n'
    '- "status": "ok" | "error"\n'
    '- "created_after": ISO date YYYY-MM-DD\n'
    '- "created_before": ISO date YYYY-MM-DD\n'
    "Resolve relative dates (today, yesterday, last week, last 30 days) using the current "
    'date given. Example: with today 2026-06-22, "denied electronics last 7 days" -> '
    '{"decision":"denied","category":"Electronics","created_after":"2026-06-15"}.'
)


def _extract_json(text: str) -> dict[str, Any] | None:
    m = re.search(r"\{.*\}", text, re.DOTALL)
    if not m:
        return None
    try:
        data = json.loads(m.group(0))
        return data if isinstance(data, dict) else None
    except json.JSONDecodeError:
        return None


def _normalize(data: dict[str, Any], today: date) -> dict[str, Any]:
    out: dict[str, Any] = {}
    dec = str(data.get("decision", "")).strip().lower()
    if dec in _DECISIONS:
        out["decision"] = dec
    cat = str(data.get("category", "")).strip()
    if cat:
        out["category"] = _CATEGORY_SYNONYMS.get(cat.lower(), cat if cat in CATEGORIES else None)
        if out["category"] is None:
            out.pop("category")
    rule = str(data.get("rule", "")).strip().upper()
    if re.fullmatch(r"RULE\s*[1-6]", rule):
        out["rule"] = "RULE " + rule[-1]
    status = str(data.get("status", "")).strip().lower()
    if status in {"ok", "error"}:
        out["status"] = status
    for k in ("customer_name", "product"):
        v = str(data.get(k, "")).strip()
        if v:
            out[k] = v
    for k in ("created_after", "created_before"):
        v = str(data.get(k, "")).strip()
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}([T ].*)?", v):
            out[k] = v[:10]
    return out


def _heuristic(query: str, today: date) -> dict[str, Any]:
    low = query.lower()
    out: dict[str, Any] = {}

    if re.search(r"den|reject|declin", low):
        out["decision"] = "denied"
    elif re.search(r"approv|accept", low):
        out["decision"] = "approved"
    elif re.search(r"escalat|under review|pending review", low):
        out["decision"] = "escalated"

    for word, cat in _CATEGORY_SYNONYMS.items():
        if re.search(rf"\b{re.escape(word)}\b", low):
            out["category"] = cat
            break

    m = re.search(r"rule\s*([1-6])", low)
    if m:
        out["rule"] = f"RULE {m.group(1)}"

    if re.search(r"\berror|failed|failure\b", low):
        out["status"] = "error"

    if "today" in low:
        out["created_after"] = today.isoformat()
    elif "yesterday" in low:
        out["created_after"] = (today - timedelta(days=1)).isoformat()
        out["created_before"] = today.isoformat()
    elif re.search(r"last week|past week|this week|last 7 days|past 7 days", low):
        out["created_after"] = (today - timedelta(days=7)).isoformat()
    elif re.search(r"last month|last 30 days|past 30 days|this month", low):
        out["created_after"] = (today - timedelta(days=30)).isoformat()
    return out


def parse_query(query: str, today: date) -> dict[str, Any]:
    """Parse a natural-language query into a filter dict (LLM first, heuristic fallback)."""
    llm = _get_llm()
    if llm is not None:
        try:
            resp = llm.invoke(
                [("system", _SEARCH_SYSTEM), ("human", f"Current date: {today.isoformat()}\nQuery: <<<{query}>>>")]
            )
            text = resp.content if isinstance(resp.content, str) else str(resp.content)
            data = _extract_json(text)
            if data is not None:
                return _normalize(data, today)
        except Exception:  # noqa: BLE001 — fall back to heuristic on any LLM error
            pass
    return _heuristic(query, today)
