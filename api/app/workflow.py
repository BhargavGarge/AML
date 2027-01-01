"""The case state machine (Phase 4).

    NEW ──assign──▶ IN_REVIEW ──escalate──▶ ESCALATED ──report──▶ CLOSED_REPORTED
                       │                        │
                       └────────dismiss─────────┴──────────────▶ CLOSED_NO_ACTION

Pure Python on purpose: no database, no web framework. The API asks this
module "may this user do this to a case in this state?" and gets either the
new status or a TransitionError that says why not. Because it is pure, every
rule has a plain unit test (tests/test_workflow.py).

The rules are enforced HERE, in the backend, not only by hiding buttons in
the UI: anyone can send a request with curl.
"""

from enum import StrEnum


class Status(StrEnum):
    NEW = "NEW"
    IN_REVIEW = "IN_REVIEW"
    ESCALATED = "ESCALATED"
    CLOSED_REPORTED = "CLOSED_REPORTED"
    CLOSED_NO_ACTION = "CLOSED_NO_ACTION"


class Role(StrEnum):
    ANALYST = "ANALYST"
    SENIOR_ANALYST = "SENIOR_ANALYST"
    ADMIN = "ADMIN"


class Action(StrEnum):
    ASSIGN = "assign"  # give the case to someone (NEW cases move to IN_REVIEW)
    ESCALATE = "escalate"  # hand it to a senior analyst
    DISMISS = "dismiss"  # close it: no laundering found
    REPORT = "report"  # close it: report it to the authorities


# action -> {status it may start from: status it ends in}
TRANSITIONS: dict[Action, dict[Status, Status]] = {
    Action.ASSIGN: {
        Status.NEW: Status.IN_REVIEW,
        Status.IN_REVIEW: Status.IN_REVIEW,  # reassigning keeps the status
        Status.ESCALATED: Status.ESCALATED,
    },
    Action.ESCALATE: {Status.IN_REVIEW: Status.ESCALATED},
    Action.DISMISS: {
        Status.IN_REVIEW: Status.CLOSED_NO_ACTION,
        Status.ESCALATED: Status.CLOSED_NO_ACTION,
    },
    Action.REPORT: {Status.ESCALATED: Status.CLOSED_REPORTED},
}

CLOSED = {Status.CLOSED_REPORTED, Status.CLOSED_NO_ACTION}

# Closing a case is a decision a regulator may ask about later: it needs a reason.
NOTE_REQUIRED = {Action.DISMISS, Action.REPORT}

SENIOR_ROLES = {Role.SENIOR_ANALYST, Role.ADMIN}


class TransitionError(Exception):
    """A request the rules reject. status_code is the HTTP status to answer with."""

    def __init__(self, message: str, status_code: int):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def check(action: Action, status: Status, role: Role, note: str | None = None) -> Status:
    """Return the case's new status, or raise TransitionError explaining why not."""
    allowed = TRANSITIONS[action]
    if status not in allowed:
        raise TransitionError(f"cannot {action} a case that is {status}", 409)

    # Only a senior analyst can close an escalated case.
    closes = allowed[status] in CLOSED
    if closes and status == Status.ESCALATED and role not in SENIOR_ROLES:
        raise TransitionError("only a senior analyst can close an escalated case", 403)

    if action in NOTE_REQUIRED and not (note and note.strip()):
        raise TransitionError(f"a note explaining the decision is required to {action}", 422)

    return allowed[status]


def allowed_actions(status: Status, role: Role) -> list[Action]:
    """The actions this role may take on a case in this status (for the UI's buttons).

    Note-required actions are listed: the UI asks for the note before sending.
    """
    found = []
    for action in Action:
        try:
            check(action, status, role, note="(checked later)")
        except TransitionError:
            continue
        found.append(action)
    return found
