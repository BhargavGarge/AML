"""One test per allowed transition, and the forbidden ones around them."""

import pytest

from app.workflow import Action, Role, Status, TransitionError, allowed_actions, check

A, S = Role.ANALYST, Role.SENIOR_ANALYST
NOTE = "checked the counterparties, see attached"


# ---- allowed ---------------------------------------------------------------


@pytest.mark.parametrize(
    "action, start, role, note, end",
    [
        (Action.ASSIGN, Status.NEW, A, None, Status.IN_REVIEW),
        (Action.ASSIGN, Status.IN_REVIEW, A, None, Status.IN_REVIEW),
        (Action.ASSIGN, Status.ESCALATED, S, None, Status.ESCALATED),
        (Action.ESCALATE, Status.IN_REVIEW, A, None, Status.ESCALATED),
        (Action.DISMISS, Status.IN_REVIEW, A, NOTE, Status.CLOSED_NO_ACTION),
        (Action.DISMISS, Status.ESCALATED, S, NOTE, Status.CLOSED_NO_ACTION),
        (Action.REPORT, Status.ESCALATED, S, NOTE, Status.CLOSED_REPORTED),
        (Action.REPORT, Status.ESCALATED, Role.ADMIN, NOTE, Status.CLOSED_REPORTED),
    ],
)
def test_allowed_transition(action, start, role, note, end):
    assert check(action, start, role, note) == end


# ---- forbidden: wrong starting status (409) ---------------------------------


@pytest.mark.parametrize(
    "action, start",
    [
        (Action.REPORT, Status.NEW),  # the guide's example: NEW -> CLOSED_REPORTED
        (Action.ESCALATE, Status.NEW),  # nobody has looked at it yet
        (Action.DISMISS, Status.NEW),
        (Action.REPORT, Status.IN_REVIEW),  # must be escalated first
        (Action.ESCALATE, Status.ESCALATED),
        *[(a, s) for a in Action for s in (Status.CLOSED_REPORTED, Status.CLOSED_NO_ACTION)],
    ],
)
def test_forbidden_transition(action, start):
    with pytest.raises(TransitionError) as err:
        check(action, start, S, NOTE)
    assert err.value.status_code == 409


# ---- forbidden: role (403) and missing note (422) ----------------------------


@pytest.mark.parametrize("action", [Action.REPORT, Action.DISMISS])
def test_analyst_cannot_close_escalated_case(action):
    with pytest.raises(TransitionError) as err:
        check(action, Status.ESCALATED, A, NOTE)
    assert err.value.status_code == 403


@pytest.mark.parametrize(
    "action, start", [(Action.DISMISS, Status.IN_REVIEW), (Action.REPORT, Status.ESCALATED)]
)
@pytest.mark.parametrize("note", [None, "", "   "])
def test_closing_requires_a_note(action, start, note):
    with pytest.raises(TransitionError) as err:
        check(action, start, S, note)
    assert err.value.status_code == 422


def test_escalating_needs_no_note():
    assert check(Action.ESCALATE, Status.IN_REVIEW, A) == Status.ESCALATED


# ---- buttons the UI shows ---------------------------------------------------


def test_allowed_actions_per_role():
    assert allowed_actions(Status.NEW, A) == [Action.ASSIGN]
    assert allowed_actions(Status.IN_REVIEW, A) == [
        Action.ASSIGN,
        Action.ESCALATE,
        Action.DISMISS,
    ]
    assert allowed_actions(Status.ESCALATED, A) == [Action.ASSIGN]
    assert allowed_actions(Status.ESCALATED, S) == [Action.ASSIGN, Action.DISMISS, Action.REPORT]
    assert allowed_actions(Status.CLOSED_REPORTED, S) == []
