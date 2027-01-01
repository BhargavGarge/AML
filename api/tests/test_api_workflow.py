"""The Phase 4 "done" check, as tests: move a case through the whole workflow with
the API, and check the audit log shows every step.

Runs against a separate database (aml_test) in the local Postgres container, so
the real cases are never touched. Skipped if Postgres isn't running.
"""

import psycopg
import pytest
from fastapi.testclient import TestClient

from app import db
from app.config import settings
from app.migrate import migrate

ANALYST, SENIOR = 1, 2  # seeded by infra/schema.sql
TEST_DB = "aml_test"


def _dsn(dbname: str) -> str:
    return settings.postgres_dsn.rsplit("/", 1)[0] + "/" + dbname


@pytest.fixture(scope="module")
def client():
    try:
        with psycopg.connect(_dsn("postgres"), autocommit=True, connect_timeout=3) as conn:
            exists = conn.execute(
                "SELECT 1 FROM pg_database WHERE datname = %s", (TEST_DB,)
            ).fetchone()
            if not exists:
                conn.execute(f"CREATE DATABASE {TEST_DB}")
    except psycopg.OperationalError:
        pytest.skip("Postgres is not running")

    real_dsn = settings.postgres_dsn
    settings.postgres_dsn = _dsn(TEST_DB)
    migrate(settings.postgres_dsn)
    db.close()  # the pool must reconnect to the test database

    from app.main import app

    with TestClient(app) as c:
        yield c

    db.close()
    settings.postgres_dsn = real_dsn


@pytest.fixture
def case_id(client) -> int:
    """A fresh NEW case for each test (audit rows can't be deleted, so never reuse one)."""
    with psycopg.connect(settings.postgres_dsn) as conn:
        return conn.execute(
            """INSERT INTO cases (patterns, score, accounts, reasons, first_seen, last_seen)
               VALUES ('{CYCLE}', 90, '{A,B,C}', '{test}', now(), now()) RETURNING case_id"""
        ).fetchone()[0]


def as_user(user_id: int) -> dict:
    return {"X-User-Id": str(user_id)}


def audit_trail(case_id: int) -> list[tuple]:
    with psycopg.connect(settings.postgres_dsn) as conn:
        return conn.execute(
            """SELECT action, from_value, to_value FROM audit_log
               WHERE case_id = %s ORDER BY audit_id""",
            (case_id,),
        ).fetchall()


def status_of(case_id: int) -> str:
    with psycopg.connect(settings.postgres_dsn) as conn:
        return conn.execute("SELECT status FROM cases WHERE case_id = %s", (case_id,)).fetchone()[0]


def test_whole_workflow_is_audited(client, case_id):
    r = client.post(f"/cases/{case_id}/assign", json={"user_id": ANALYST}, headers=as_user(ANALYST))
    assert r.status_code == 200 and r.json()["status"] == "IN_REVIEW"

    r = client.post(
        f"/cases/{case_id}/transition", json={"action": "escalate"}, headers=as_user(ANALYST)
    )
    assert r.json()["status"] == "ESCALATED"

    # An analyst can't close an escalated case ...
    r = client.post(
        f"/cases/{case_id}/transition",
        json={"action": "report", "note": "looks like a ring"},
        headers=as_user(ANALYST),
    )
    assert r.status_code == 403

    # ... and a senior analyst must say why.
    r = client.post(
        f"/cases/{case_id}/transition", json={"action": "report"}, headers=as_user(SENIOR)
    )
    assert r.status_code == 422

    r = client.post(
        f"/cases/{case_id}/transition",
        json={"action": "report", "note": "12-hop ring, 5 currencies, money came back"},
        headers=as_user(SENIOR),
    )
    assert r.status_code == 200 and r.json()["status"] == "CLOSED_REPORTED"

    trail = audit_trail(case_id)
    assert [a for a, _, _ in trail] == ["assign", "status", "escalate", "note", "report"]
    assert trail[0] == ("assign", None, "Demo Analyst")
    assert trail[1] == ("status", "NEW", "IN_REVIEW")
    assert trail[2] == ("escalate", "IN_REVIEW", "ESCALATED")
    assert trail[4] == ("report", "ESCALATED", "CLOSED_REPORTED")


def test_forbidden_transition_changes_nothing(client, case_id):
    r = client.post(
        f"/cases/{case_id}/transition",
        json={"action": "report", "note": "skip the queue"},
        headers=as_user(SENIOR),
    )
    assert r.status_code == 409
    assert status_of(case_id) == "NEW"
    assert audit_trail(case_id) == []  # not even the note: the transaction rolled back


def test_dismiss_from_review_needs_a_note(client, case_id):
    client.post(f"/cases/{case_id}/assign", json={"user_id": ANALYST}, headers=as_user(ANALYST))
    r = client.post(
        f"/cases/{case_id}/transition",
        json={"action": "dismiss", "note": "   "},
        headers=as_user(ANALYST),
    )
    assert r.status_code == 422
    r = client.post(
        f"/cases/{case_id}/transition",
        json={"action": "dismiss", "note": "payroll run, known employer"},
        headers=as_user(ANALYST),
    )
    assert r.json()["status"] == "CLOSED_NO_ACTION"


def test_notes_are_audited(client, case_id):
    r = client.post(f"/cases/{case_id}/notes", json={"body": "called the bank"}, headers=as_user(1))
    assert r.status_code == 201
    assert audit_trail(case_id) == [("note", None, f"note {r.json()['note_id']}")]


def test_assigning_twice_to_the_same_person_is_rejected(client, case_id):
    client.post(f"/cases/{case_id}/assign", json={"user_id": ANALYST}, headers=as_user(ANALYST))
    r = client.post(f"/cases/{case_id}/assign", json={"user_id": ANALYST}, headers=as_user(ANALYST))
    assert r.status_code == 409


def test_queue_filters_by_assignee(client, case_id):
    client.post(f"/cases/{case_id}/assign", json={"user_id": SENIOR}, headers=as_user(ANALYST))
    mine = client.get("/cases?assignee=me&page_size=200", headers=as_user(SENIOR)).json()
    assert case_id in [c["case_id"] for c in mine["items"]]
    theirs = client.get("/cases?assignee=me&page_size=200", headers=as_user(ANALYST)).json()
    assert case_id not in [c["case_id"] for c in theirs["items"]]


def test_requests_need_a_user(client, case_id):
    assert client.get("/cases").status_code == 401
    assert client.get("/cases", headers=as_user(999)).status_code == 401


def test_audit_log_is_append_only(client, case_id):
    client.post(f"/cases/{case_id}/notes", json={"body": "x"}, headers=as_user(ANALYST))
    with psycopg.connect(settings.postgres_dsn) as conn:
        for sql in (
            "UPDATE audit_log SET to_value = 'changed' WHERE case_id = %s",
            "DELETE FROM audit_log WHERE case_id = %s",
        ):
            with pytest.raises(psycopg.errors.RaiseException, match="append-only"):
                with conn.transaction():
                    conn.execute(sql, (case_id,))
        with pytest.raises(psycopg.errors.RaiseException, match="append-only"):
            with conn.transaction():
                conn.execute("TRUNCATE audit_log CASCADE")
