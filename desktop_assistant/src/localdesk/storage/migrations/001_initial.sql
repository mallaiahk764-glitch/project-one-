-- 001_initial.sql — LocalDesk Assistant core SQLite schema (WAL mode)

CREATE TABLE IF NOT EXISTS schema_migrations (
    version     TEXT PRIMARY KEY,
    applied_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS settings (
    key             TEXT PRIMARY KEY,
    value_json      TEXT NOT NULL,
    schema_version  INTEGER NOT NULL DEFAULT 1,
    updated_at      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS tasks (
    task_id         TEXT PRIMARY KEY,
    goal            TEXT NOT NULL,
    status          TEXT NOT NULL CHECK (status IN (
                        'PENDING','UNDERSTANDING','OBSERVING','PLANNING',
                        'AUTHORIZING','AWAITING_APPROVAL','EXECUTING',
                        'VERIFYING','RECOVERING','PAUSED','COMPLETED',
                        'FAILED','CANCELLED','STOPPED_BY_USER'
                    )),
    summary         TEXT NOT NULL DEFAULT '',
    created_at      TEXT NOT NULL,
    updated_at      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS task_steps (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id         TEXT NOT NULL REFERENCES tasks(task_id) ON DELETE CASCADE,
    step_index      INTEGER NOT NULL,
    action_type     TEXT NOT NULL,
    target          TEXT NOT NULL DEFAULT '',
    params_json     TEXT NOT NULL DEFAULT '{}',
    permission_tier TEXT NOT NULL CHECK (permission_tier IN ('AUTO','ASK','BLOCK')),
    status          TEXT NOT NULL,
    verified        INTEGER NOT NULL DEFAULT 0,
    evidence        TEXT NOT NULL DEFAULT '',
    error           TEXT,
    created_at      TEXT NOT NULL,
    updated_at      TEXT NOT NULL,
    UNIQUE(task_id, step_index)
);

CREATE TABLE IF NOT EXISTS approvals (
    approval_id     TEXT PRIMARY KEY,
    task_id         TEXT REFERENCES tasks(task_id) ON DELETE SET NULL,
    step_index      INTEGER,
    nonce           TEXT NOT NULL UNIQUE,
    action_hash     TEXT NOT NULL,
    decision        TEXT NOT NULL CHECK (decision IN ('PENDING','APPROVED','DENIED','EXPIRED','CONSUMED')),
    reason          TEXT NOT NULL DEFAULT '',
    expires_at      TEXT NOT NULL,
    decided_at      TEXT,
    created_at      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS action_ledger (
    idempotency_key TEXT PRIMARY KEY,
    task_id         TEXT NOT NULL REFERENCES tasks(task_id) ON DELETE CASCADE,
    step_index      INTEGER NOT NULL,
    action_type     TEXT NOT NULL,
    status          TEXT NOT NULL CHECK (status IN ('DISPATCHED','EXECUTED','VERIFIED','FAILED','VERIFIED_AFTER_CRASH')),
    updated_at      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS task_checkpoints (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id         TEXT NOT NULL REFERENCES tasks(task_id) ON DELETE CASCADE,
    state_json      TEXT NOT NULL,
    created_at      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_events (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    ts_utc          TEXT NOT NULL,
    event_type      TEXT NOT NULL,
    actor           TEXT NOT NULL,
    payload_json    TEXT NOT NULL,
    prev_hash       TEXT NOT NULL,
    row_hash        TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_audit_ts ON audit_events(id DESC);
CREATE INDEX IF NOT EXISTS idx_tasks_updated ON tasks(updated_at DESC);

CREATE TABLE IF NOT EXISTS messages (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id         TEXT REFERENCES tasks(task_id) ON DELETE SET NULL,
    role            TEXT NOT NULL CHECK (role IN ('user','assistant','system')),
    content         TEXT NOT NULL,
    created_at      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS preferences (
    key             TEXT PRIMARY KEY,
    value_json      TEXT NOT NULL,
    source          TEXT NOT NULL CHECK (source = 'user_approved'),
    updated_at      TEXT NOT NULL
);
