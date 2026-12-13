"""Public credential page + QR + health."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Response
from sqlalchemy import text

from ..db import engine
from ..errors import DomainError
from ..ports.authz import require
from ..services import credentials
from .deps import ActorDep, SessionDep

router = APIRouter(prefix="/api/v1", tags=["public"])


@router.get("/health")
def health():
    with engine.connect() as conn:
        version = conn.execute(text("show server_version")).scalar()
    return {"status": "ok", "postgres": version}


@router.get("/credentials/{token}")
def credential(token: str, session: SessionDep):
    return credentials.public_view(session, token)


@router.get("/credentials/{token}/qr.png")
def credential_qr(token: str, session: SessionDep):
    view = credentials.public_view(session, token)
    payload = "/p/" + view["token"]
    return Response(content=credentials.qr_png(payload), media_type="image/png")


@router.post("/credentials/{token}/revoke")
def revoke_credential(token: str, session: SessionDep, actor: ActorDep):
    require("credential.issue", actor)
    return credentials.revoke(session, token)
