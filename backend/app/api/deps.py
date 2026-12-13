"""Shared FastAPI dependencies: database session and the acting user."""
from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Header
from sqlalchemy.orm import Session

from ..constants import ROLES
from ..db import get_session
from ..ports.authz import Actor


def actor_dependency(
    x_actor_id: Annotated[str | None, Header(alias="X-Actor-Id")] = None,
    x_actor_role: Annotated[str | None, Header(alias="X-Actor-Role")] = None,
    x_actor_name: Annotated[str | None, Header(alias="X-Actor-Name")] = None,
) -> Actor:
    role = (x_actor_role or "volunteer").strip().lower()
    if role not in ROLES:
        role = "volunteer"
    actor_id = (x_actor_id or "anonymous").strip()[:64] or "anonymous"
    return Actor(actor_id=actor_id, role=role)


SessionDep = Annotated[Session, Depends(get_session)]
ActorDep = Annotated[Actor, Depends(actor_dependency)]
