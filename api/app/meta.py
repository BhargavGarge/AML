"""Small read-only endpoints: demo users and the evaluation results."""

import json

from fastapi import APIRouter, HTTPException

from app.auth import Conn
from app.config import settings

router = APIRouter(tags=["meta"])


@router.get("/users")
def list_users(conn: Conn):
    return conn.execute("SELECT user_id, name, role FROM users ORDER BY user_id").fetchall()


@router.get("/metrics")
def metrics(conn: Conn):
    """Phase 3's evaluation (written by worker/evaluate.py) plus live case counts."""
    if not settings.evaluation_file.exists():
        raise HTTPException(404, "no evaluation yet: run `uv run python -m worker.evaluate`")
    evaluation = json.loads(settings.evaluation_file.read_text(encoding="utf-8"))
    run = conn.execute(
        """SELECT run_id, started_at, finished_at, parameters, case_count
           FROM detection_runs ORDER BY run_id DESC LIMIT 1"""
    ).fetchone()
    by_status = conn.execute(
        "SELECT status, count(*) AS n FROM cases GROUP BY status ORDER BY status"
    ).fetchall()
    by_pattern = conn.execute(
        """SELECT p AS pattern, count(*) AS cases,
                  count(*) FILTER (WHERE score >= %s) AS alerts
           FROM cases, unnest(patterns) AS p GROUP BY p ORDER BY p""",
        (evaluation["threshold"],),
    ).fetchall()
    return {
        "evaluation": evaluation,
        "detection_run": run,
        "cases_by_status": by_status,
        "cases_by_pattern": by_pattern,
    }
