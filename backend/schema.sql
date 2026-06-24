-- AI Refund Agent — SQLite reference schema.
--
-- NOTE: the CANONICAL schema is the SQLAlchemy models in app/models.py;
-- `Base.metadata.create_all(engine)` (called by app/database.py:init_db) emits
-- equivalent DDL including these CHECK constraints and indexes. This file is a
-- human-readable reference and a convenience for `sqlite3 refund_agent.db < schema.sql`.
--
-- Booleans are stored as INTEGER 0/1; dates/timestamps as ISO-8601 TEXT
-- (SQLite has no native date type).

PRAGMA foreign_keys = ON;

-- ---------------------------------------------------------------------------
-- customers
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS customers (
    id            INTEGER PRIMARY KEY,          -- deterministic seed ids (1..15), no AUTOINCREMENT
    name          TEXT    NOT NULL,
    email         TEXT    NOT NULL UNIQUE,
    password_hash TEXT,                          -- PBKDF2 (see app/auth.py); NULL if no login
    vip           INTEGER NOT NULL DEFAULT 0 CHECK (vip IN (0, 1)), -- RULE 7: informational only
    signup_date   TEXT    NOT NULL                                  -- ISO-8601 date YYYY-MM-DD
);

CREATE UNIQUE INDEX IF NOT EXISTS ux_customers_email ON customers(email);

-- ---------------------------------------------------------------------------
-- orders
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS orders (
    id              INTEGER PRIMARY KEY,
    customer_id     INTEGER NOT NULL
                        REFERENCES customers(id) ON DELETE CASCADE,             -- step 0 ownership check
    product_name    TEXT    NOT NULL,
    category        TEXT    NOT NULL,
    price           REAL    NOT NULL CHECK (price >= 0),                        -- RULE 2: > 500 -> ESCALATE
    final_sale      INTEGER NOT NULL DEFAULT 0 CHECK (final_sale IN (0, 1)),    -- RULE 1 -> DENY
    digital_product INTEGER NOT NULL DEFAULT 0 CHECK (digital_product IN (0, 1)),
    accessed        INTEGER NOT NULL DEFAULT 0 CHECK (accessed IN (0, 1)),      -- RULE 4 (only if digital)
    order_date      TEXT    NOT NULL,                                           -- ISO-8601 date
    delivery_date   TEXT,                                                       -- ISO-8601 date or NULL (undelivered); RULE 3
    refund_status   TEXT    NOT NULL DEFAULT 'none'
                        CHECK (refund_status IN ('none','requested','refunded','denied','escalated')),  -- RULE 5
    damaged_flag    INTEGER NOT NULL DEFAULT 0 CHECK (damaged_flag IN (0, 1))   -- RULE 6 -> ESCALATE
);

CREATE INDEX IF NOT EXISTS ix_orders_customer_id   ON orders(customer_id);
CREATE INDEX IF NOT EXISTS ix_orders_refund_status ON orders(refund_status);

-- ---------------------------------------------------------------------------
-- chat_messages  (persisted refund-chat history; one row per turn)
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS chat_messages (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    customer_id INTEGER NOT NULL REFERENCES customers(id) ON DELETE CASCADE,
    role        TEXT    NOT NULL CHECK (role IN ('user','agent')),
    text        TEXT    NOT NULL,
    decision    TEXT,                                                            -- agent-turn metadata (NULL on user turns)
    reason      TEXT,
    trace_id    TEXT,
    order_id    INTEGER,
    created_at  TEXT    NOT NULL
);

CREATE INDEX IF NOT EXISTS ix_chat_messages_customer_id ON chat_messages(customer_id);

-- ---------------------------------------------------------------------------
-- traces  (one row per agent run; denormalized scalars + JSON columns)
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS traces (
    trace_id       TEXT PRIMARY KEY,                                            -- UUID string
    created_at     TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
    customer_id    INTEGER REFERENCES customers(id) ON DELETE SET NULL,         -- nullable FK
    order_id       INTEGER,                                                     -- soft ref (may not exist -> step 0 DENY)
    user_message   TEXT NOT NULL,                                              -- raw inbound (may contain injection; RULE 8)
    decision       TEXT CHECK (decision IS NULL OR decision IN ('approved','denied','escalated')),
    reason         TEXT,
    policy_rule    TEXT,                                                        -- e.g. 'RULE 1'
    reply          TEXT,
    steps          TEXT,                                                        -- JSON array: ordered node executions
    tool_calls     TEXT,                                                        -- JSON array: {name,input,output,latency_ms,attempts,error}
    latency_ms     INTEGER CHECK (latency_ms IS NULL OR latency_ms >= 0),
    retries        INTEGER NOT NULL DEFAULT 0 CHECK (retries >= 0),
    exceptions     TEXT,                                                        -- JSON or text; NULL when none
    token_estimate INTEGER CHECK (token_estimate IS NULL OR token_estimate >= 0),
    cost_estimate  REAL    CHECK (cost_estimate IS NULL OR cost_estimate >= 0), -- USD
    tokens_actual  INTEGER NOT NULL DEFAULT 0 CHECK (tokens_actual IN (0,1)),   -- 1 = real provider usage, 0 = offline estimate
    model          TEXT,
    status         TEXT NOT NULL DEFAULT 'ok' CHECK (status IN ('ok','error'))
);

CREATE INDEX IF NOT EXISTS ix_traces_created_at  ON traces(created_at);
CREATE INDEX IF NOT EXISTS ix_traces_customer_id ON traces(customer_id);
CREATE INDEX IF NOT EXISTS ix_traces_decision    ON traces(decision);
CREATE INDEX IF NOT EXISTS ix_traces_status      ON traces(status);
