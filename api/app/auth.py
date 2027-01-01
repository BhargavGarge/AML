"""Demo login: the web app sends the chosen demo user's id in the X-User-Id header.

There are no passwords on purpose (see the build guide, Phase 6: "log in as demo
analyst"). The role checks in workflow.py still apply to whoever is picked.
"""

from typing import Annotated

import psycopg
from fastapi import Depends, Header, HTTPException
from pydantic import BaseModel

from app.db import get_conn
from app.workflow import Role


class User(BaseModel):
    user_id: int
    name: str
    role: Role


def current_user(
    conn: Annotated[psycopg.Connection, Depends(get_conn)],
    x_user_id: Annotated[int | None, Header()] = None,
) -> User:
    if x_user_id is None:
        raise HTTPException(401, "pick a demo user: send the X-User-Id header")
    row = conn.execute(
        "SELECT user_id, name, role FROM users WHERE user_id = %s", (x_user_id,)
    ).fetchone()
    if row is None:
        raise HTTPException(401, f"no user with id {x_user_id}")
    return User(**row)


CurrentUser = Annotated[User, Depends(current_user)]
Conn = Annotated[psycopg.Connection, Depends(get_conn)]
