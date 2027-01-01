-- Postgres schema for the case workflow (Phase 4).
-- Safe to run again and again: every statement is "create if missing".
-- Run by the detection worker (worker/worker/run_detection.py) and the API
-- (api/app/migrate.py), so both always agree on the tables.
--
-- Neo4j holds the money (accounts, payments). Postgres holds the work on it:
-- cases, who is on them, what they decided and why.

-- Demo users. No passwords: the demo picks a user, like "log in as demo analyst".
CREATE TABLE IF NOT EXISTS users (
    user_id SERIAL PRIMARY KEY,
    name    TEXT NOT NULL UNIQUE,
    role    TEXT NOT NULL CHECK (role IN ('ANALYST', 'SENIOR_ANALYST', 'ADMIN'))
);

INSERT INTO users (name, role) VALUES
    ('Demo Analyst', 'ANALYST'),
    ('Demo Senior Analyst', 'SENIOR_ANALYST'),
    ('Demo Admin', 'ADMIN')
ON CONFLICT (name) DO NOTHING;

-- One row per run of the detection worker.
CREATE TABLE IF NOT EXISTS detection_runs (
    run_id      SERIAL PRIMARY KEY,
    started_at  TIMESTAMPTZ NOT NULL,
    finished_at TIMESTAMPTZ,
    parameters  JSONB       NOT NULL DEFAULT '{}',
    case_count  INTEGER
);

CREATE TABLE IF NOT EXISTS cases (
    case_id     SERIAL PRIMARY KEY,
    patterns    TEXT[]      NOT NULL,
    score       INTEGER     NOT NULL CHECK (score BETWEEN 0 AND 100),
    accounts    TEXT[]      NOT NULL,
    reasons     TEXT[]      NOT NULL,
    first_seen  TIMESTAMPTZ NOT NULL,
    last_seen   TIMESTAMPTZ NOT NULL,
    status      TEXT        NOT NULL DEFAULT 'NEW',
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
-- Columns added in Phase 4 (the table already existed from Phase 2).
ALTER TABLE cases ADD COLUMN IF NOT EXISTS amount_usd       NUMERIC(18, 2);
ALTER TABLE cases ADD COLUMN IF NOT EXISTS members          JSONB NOT NULL DEFAULT '[]';
ALTER TABLE cases ADD COLUMN IF NOT EXISTS detection_run_id INTEGER REFERENCES detection_runs;
ALTER TABLE cases ADD COLUMN IF NOT EXISTS assignee_id      INTEGER REFERENCES users;
ALTER TABLE cases ADD COLUMN IF NOT EXISTS updated_at       TIMESTAMPTZ NOT NULL DEFAULT now();

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'cases_status_check') THEN
        ALTER TABLE cases ADD CONSTRAINT cases_status_check CHECK (status IN
            ('NEW', 'IN_REVIEW', 'ESCALATED', 'CLOSED_REPORTED', 'CLOSED_NO_ACTION'));
    END IF;
END $$;

CREATE INDEX IF NOT EXISTS cases_status_score ON cases (status, score DESC);

CREATE TABLE IF NOT EXISTS case_transactions (
    case_id INTEGER NOT NULL REFERENCES cases (case_id) ON DELETE CASCADE,
    tx_id   BIGINT  NOT NULL,
    PRIMARY KEY (case_id, tx_id)
);
CREATE INDEX IF NOT EXISTS case_transactions_tx ON case_transactions (tx_id);

CREATE TABLE IF NOT EXISTS notes (
    note_id    SERIAL PRIMARY KEY,
    case_id    INTEGER     NOT NULL REFERENCES cases,
    author_id  INTEGER     NOT NULL REFERENCES users,
    body       TEXT        NOT NULL CHECK (length(trim(body)) > 0),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS notes_case ON notes (case_id);

-- Every change to a case. Insert-only: the triggers below reject any UPDATE,
-- DELETE or TRUNCATE, so nobody (not even the app) can rewrite history.
CREATE TABLE IF NOT EXISTS audit_log (
    audit_id   BIGSERIAL PRIMARY KEY,
    case_id    INTEGER     NOT NULL REFERENCES cases,
    actor_id   INTEGER     NOT NULL REFERENCES users,
    action     TEXT        NOT NULL,
    from_value TEXT,
    to_value   TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS audit_log_case ON audit_log (case_id);

CREATE OR REPLACE FUNCTION audit_log_is_append_only() RETURNS trigger AS $$
BEGIN
    RAISE EXCEPTION 'audit_log is append-only: % is not allowed', TG_OP;
END;
$$ LANGUAGE plpgsql;

CREATE OR REPLACE TRIGGER audit_log_no_change
    BEFORE UPDATE OR DELETE ON audit_log
    FOR EACH ROW EXECUTE FUNCTION audit_log_is_append_only();

CREATE OR REPLACE TRIGGER audit_log_no_truncate
    BEFORE TRUNCATE ON audit_log
    FOR EACH STATEMENT EXECUTE FUNCTION audit_log_is_append_only();
