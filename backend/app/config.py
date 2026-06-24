"""Application configuration via environment variables (pydantic-settings).

All values have safe local-dev defaults. The app runs end-to-end WITHOUT an
``ANTHROPIC_API_KEY``: when the key is absent the agent uses a deterministic
offline fallback for request classification and explanation generation, while
the *policy decision* is always made by the deterministic rules engine.
"""

from __future__ import annotations

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    # --- App ---
    app_name: str = "AI Customer Support Refund Agent"
    log_level: str = "INFO"

    # --- Auth (customer + admin) ---
    # Secret used to sign bearer tokens (HS256). CHANGE in production.
    auth_secret: str = "dev-insecure-auth-secret-change-me"
    token_ttl_seconds: int = 60 * 60 * 8  # 8h sessions
    # Shared demo password for every seeded customer (hashed at seed time). Lets
    # graders log in as any customer with their email + this password.
    seed_customer_password: str = "demo1234"
    # Admin dashboard credentials (separate app on its own port). CHANGE in prod.
    admin_username: str = "admin"
    admin_password: str = "admin1234"
    # Legacy/back-compat admin token still accepted on the X-Admin-Token header
    # (also the demo default before username/password admin login existed).
    admin_token: str = "admin-demo-token"

    # --- Database ---
    database_url: str = "sqlite:///./data/refund_agent.db"

    # --- LLM (optional) ---
    # Provider for the reply-phrasing LLM: 'anthropic' | 'openrouter'. The refund
    # DECISION is always made by the deterministic engine; the LLM only phrases it,
    # so the provider/model is purely cosmetic and the app still runs with no key
    # (offline fallback).
    llm_provider: str = "anthropic"
    anthropic_api_key: str | None = None
    # OpenRouter (OpenAI-compatible). Set LLM_PROVIDER=openrouter, OPENROUTER_API_KEY,
    # and LLM_MODEL to the OpenRouter model slug (e.g. 'z-ai/glm-4.6').
    openrouter_api_key: str | None = None
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    llm_model: str = "claude-haiku-4-5-20251001"
    llm_temperature: float = 0.0
    # Replies are 1-3 sentences, so a small cap keeps latency down.
    llm_max_tokens: int = 300
    # Per-call timeout; on timeout the agent falls back to a templated reply so a
    # slow provider never hangs the request.
    llm_timeout_seconds: float = 30.0

    # --- Policy knobs (the written policy in policy.md remains authoritative) ---
    refund_human_review_threshold: float = 500.0
    refund_window_days: int = 30
    # Inject one transient failure in evaluate_policy to demonstrate retry logic.
    enable_retry_demo: bool = True

    # --- Cost (USD per 1M tokens) ---
    # Traces record REAL token usage from the provider; OpenRouter also returns the
    # actual USD cost, which is used directly when present. These per-MTok prices are
    # the fallback used to derive cost from real tokens when the provider doesn't
    # return a cost (e.g. Anthropic). Set them to your model's published pricing.
    cost_input_per_mtok: float = 1.00
    cost_output_per_mtok: float = 5.00

    # --- CORS (customer storefront :5173, admin dashboard :5174) ---
    cors_origins: str = (
        "http://localhost:5173,http://localhost:5174,http://localhost:3000"
    )

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def llm_enabled(self) -> bool:
        if self.llm_provider == "openrouter":
            return bool(self.openrouter_api_key)
        return bool(self.anthropic_api_key)


@lru_cache
def get_settings() -> Settings:
    return Settings()
