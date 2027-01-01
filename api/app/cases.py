"""Case endpoints: the queue, one case, its graph, and the workflow actions.

Every write follows the same recipe, inside ONE database transaction:
  1. lock the case row (SELECT ... FOR UPDATE), so two people can't change it at once
  2. ask workflow.check() whether the change is allowed
  3. change the case
  4. write the audit_log row
If anything fails, nothing is saved: a status never changes without its audit row.
"""

from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from app import graph
from app.auth import Conn, CurrentUser
from app.explain import explain, roles
from app.workflow import Action, Role, Status, TransitionError, allowed_actions, check

router = APIRouter(prefix="/cases", tags=["cases"])

SORTS = {
    "score": "c.score DESC, c.case_id",
    "amount": "c.amount_usd DESC NULLS LAST, c.case_id",
    "newest": "c.first_seen DESC, c.case_id",
    "oldest": "c.first_seen, c.case_id",
    "updated": "c.updated_at DESC, c.case_id",
}

CASE_COLUMNS = """
    c.case_id, c.patterns, c.score, c.amount_usd, c.status, c.first_seen, c.last_seen,
    c.created_at, c.updated_at, cardinality(c.accounts) AS account_count,
    (SELECT count(*) FROM case_transactions ct WHERE ct.case_id = c.case_id) AS tx_count,
    CASE WHEN u.user_id IS NULL THEN NULL
         ELSE json_build_object('user_id', u.user_id, 'name', u.name, 'role', u.role) END
         AS assignee
"""


@router.get("")
def list_cases(
    conn: Conn,
    user: CurrentUser,
    status: Annotated[list[Status] | None, Query()] = None,
    pattern: str | None = None,
    assignee: Annotated[str | None, Query(description="'me', 'none' or a user id")] = None,
    min_score: Annotated[int, Query(ge=0, le=100)] = 0,
    q: Annotated[str | None, Query(description="case id, or part of an account id")] = None,
    sort: Literal["score", "amount", "newest", "oldest", "updated"] = "score",
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=200)] = 50,
):
    where, params = ["c.score >= %s"], [min_score]
    if pattern:
        where.append("%s = ANY(c.patterns)")
        params.append(pattern)
    if assignee == "me":
        where.append("c.assignee_id = %s")
        params.append(user.user_id)
    elif assignee == "none":
        where.append("c.assignee_id IS NULL")
    elif assignee:
        if not assignee.isdigit():
            raise HTTPException(422, "assignee must be 'me', 'none' or a user id")
        where.append("c.assignee_id = %s")
        params.append(int(assignee))
    if q:
        q = q.strip().lstrip("#")
        if q.isdigit():
            where.append("(c.case_id = %s OR array_to_string(c.accounts, ' ') ILIKE %s)")
            params += [int(q), f"%{q}%"]
        else:
            where.append("array_to_string(c.accounts, ' ') ILIKE %s")
            params.append(f"%{q}%")

    # Counts per status use every filter except the status one, for the filter tabs.
    counts = {
        r["status"]: r["n"]
        for r in conn.execute(
            f"SELECT c.status, count(*) AS n FROM cases c WHERE {' AND '.join(where)} "
            "GROUP BY c.status",
            params,
        )
    }
    if status:
        where.append("c.status = ANY(%s)")
        params.append([s.value for s in status])

    sql_where = " AND ".join(where)
    total = conn.execute(f"SELECT count(*) AS n FROM cases c WHERE {sql_where}", params).fetchone()
    items = conn.execute(
        f"""SELECT {CASE_COLUMNS}
            FROM cases c LEFT JOIN users u ON u.user_id = c.assignee_id
            WHERE {sql_where}
            ORDER BY {SORTS[sort]}
            LIMIT %s OFFSET %s""",
        [*params, page_size, (page - 1) * page_size],
    ).fetchall()
    return {
        "items": items,
        "total": total["n"],
        "page": page,
        "page_size": page_size,
        "counts": counts,
    }


def _case_row(conn, case_id: int) -> dict:
    row = conn.execute(
        f"""SELECT {CASE_COLUMNS}, c.accounts, c.reasons, c.members, c.detection_run_id
            FROM cases c LEFT JOIN users u ON u.user_id = c.assignee_id
            WHERE c.case_id = %s""",
        (case_id,),
    ).fetchone()
    if row is None:
        raise HTTPException(404, f"case {case_id} not found")
    return row


def _tx_ids(conn, case_id: int) -> list[int]:
    return [
        r["tx_id"]
        for r in conn.execute(
            "SELECT tx_id FROM case_transactions WHERE case_id = %s ORDER BY tx_id", (case_id,)
        )
    ]


@router.get("/{case_id}")
def get_case(case_id: int, conn: Conn, user: CurrentUser):
    case = _case_row(conn, case_id)
    txs = graph.transactions(_tx_ids(conn, case_id))
    members = case.pop("members")
    case["explanation"] = explain(case["patterns"], members, txs)
    case["timeline"] = graph.timeline(txs)
    case["roles"] = roles(members)
    case["allowed_actions"] = allowed_actions(Status(case["status"]), user.role)
    case["notes"] = conn.execute(
        """SELECT n.note_id, n.body, n.created_at, u.name AS author
           FROM notes n JOIN users u ON u.user_id = n.author_id
           WHERE n.case_id = %s ORDER BY n.created_at, n.note_id""",
        (case_id,),
    ).fetchall()
    case["audit"] = conn.execute(
        """SELECT a.audit_id, a.action, a.from_value, a.to_value, a.created_at,
                  u.name AS actor
           FROM audit_log a JOIN users u ON u.user_id = a.actor_id
           WHERE a.case_id = %s ORDER BY a.audit_id""",
        (case_id,),
    ).fetchall()
    return case


@router.get("/{case_id}/graph")
def get_case_graph(case_id: int, conn: Conn, user: CurrentUser):
    row = conn.execute("SELECT members FROM cases WHERE case_id = %s", (case_id,)).fetchone()
    if row is None:
        raise HTTPException(404, f"case {case_id} not found")
    txs = graph.transactions(_tx_ids(conn, case_id))
    return graph.subgraph(row["members"], txs)


# ---- workflow -----------------------------------------------------------------


class TransitionIn(BaseModel):
    action: Literal[Action.ESCALATE, Action.DISMISS, Action.REPORT]
    note: str | None = Field(None, max_length=5000)


class AssignIn(BaseModel):
    user_id: int


class NoteIn(BaseModel):
    body: str = Field(min_length=1, max_length=5000)


def _lock(conn, case_id: int) -> dict:
    row = conn.execute(
        """SELECT c.status, c.assignee_id, u.name AS assignee_name
           FROM cases c LEFT JOIN users u ON u.user_id = c.assignee_id
           WHERE c.case_id = %s FOR UPDATE OF c""",
        (case_id,),
    ).fetchone()
    if row is None:
        raise HTTPException(404, f"case {case_id} not found")
    return row


def _audit(conn, case_id, actor_id, action, from_value=None, to_value=None) -> None:
    conn.execute(
        """INSERT INTO audit_log (case_id, actor_id, action, from_value, to_value)
           VALUES (%s, %s, %s, %s, %s)""",
        (case_id, actor_id, action, from_value, to_value),
    )


def _add_note(conn, case_id: int, user_id: int, body: str) -> int:
    note_id = conn.execute(
        "INSERT INTO notes (case_id, author_id, body) VALUES (%s, %s, %s) RETURNING note_id",
        (case_id, user_id, body.strip()),
    ).fetchone()["note_id"]
    _audit(conn, case_id, user_id, "note", None, f"note {note_id}")
    return note_id


def _check(action: Action, status: str, role: Role, note: str | None = None) -> Status:
    try:
        return check(action, Status(status), role, note)
    except TransitionError as e:
        raise HTTPException(e.status_code, e.message) from e


def _result(conn, case_id: int) -> dict:
    return conn.execute(
        f"""SELECT {CASE_COLUMNS} FROM cases c LEFT JOIN users u ON u.user_id = c.assignee_id
            WHERE c.case_id = %s""",
        (case_id,),
    ).fetchone()


@router.post("/{case_id}/transition")
def transition(case_id: int, body: TransitionIn, conn: Conn, user: CurrentUser):
    with conn.transaction():
        case = _lock(conn, case_id)
        new = _check(body.action, case["status"], user.role, body.note)
        if body.note and body.note.strip():
            _add_note(conn, case_id, user.user_id, body.note)
        conn.execute(
            "UPDATE cases SET status = %s, updated_at = now() WHERE case_id = %s",
            (new, case_id),
        )
        _audit(conn, case_id, user.user_id, body.action, case["status"], new)
    return _result(conn, case_id)


@router.post("/{case_id}/assign")
def assign(case_id: int, body: AssignIn, conn: Conn, user: CurrentUser):
    with conn.transaction():
        case = _lock(conn, case_id)
        new = _check(Action.ASSIGN, case["status"], user.role)
        target = conn.execute(
            "SELECT user_id, name FROM users WHERE user_id = %s", (body.user_id,)
        ).fetchone()
        if target is None:
            raise HTTPException(404, f"no user with id {body.user_id}")
        if case["assignee_id"] == target["user_id"]:
            raise HTTPException(409, f"case is already assigned to {target['name']}")
        conn.execute(
            "UPDATE cases SET assignee_id = %s, status = %s, updated_at = now() WHERE case_id = %s",
            (target["user_id"], new, case_id),
        )
        _audit(conn, case_id, user.user_id, "assign", case["assignee_name"], target["name"])
        if new != case["status"]:
            _audit(conn, case_id, user.user_id, "status", case["status"], new)
    return _result(conn, case_id)


@router.post("/{case_id}/notes", status_code=201)
def add_note(case_id: int, body: NoteIn, conn: Conn, user: CurrentUser):
    if not body.body.strip():
        raise HTTPException(422, "a note can't be empty")
    with conn.transaction():
        _lock(conn, case_id)
        note_id = _add_note(conn, case_id, user.user_id, body.body)
        conn.execute("UPDATE cases SET updated_at = now() WHERE case_id = %s", (case_id,))
    return {"note_id": note_id}
