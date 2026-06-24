"""Pytest fixtures: an isolated, seeded in-memory database per test."""

from __future__ import annotations

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app import seed as seed_module
from app.config import get_settings
from app.models import Base


@pytest.fixture(autouse=True)
def _offline_llm():
    """Force the deterministic offline reply fallback during tests so they never
    call a real LLM provider (fast, free, deterministic) regardless of .env."""
    s = get_settings()
    saved = (s.llm_provider, s.anthropic_api_key, s.openrouter_api_key)
    s.llm_provider, s.anthropic_api_key, s.openrouter_api_key = "anthropic", None, None
    yield
    s.llm_provider, s.anthropic_api_key, s.openrouter_api_key = saved


@pytest.fixture
def seeded_session() -> Session:
    """A fresh in-memory SQLite DB seeded with the synthetic CRM data."""
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,  # one shared in-memory connection for the test
    )

    @event.listens_for(engine, "connect")
    def _fk_on(dbapi_conn, _):  # enforce FKs in SQLite
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    session = factory()
    seed_module.seed(session)
    try:
        yield session
    finally:
        session.close()
        engine.dispose()
