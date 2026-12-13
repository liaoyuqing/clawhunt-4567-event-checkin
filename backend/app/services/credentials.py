"""Personal credential page: token issue, public view and QR image."""
from __future__ import annotations

import io
import uuid
from datetime import datetime, timezone

import qrcode
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..errors import DomainError
from ..models import Area, Checkin, Event, Participation, ParticipationCredential, Person
from ..ports import links
from ..ports.authz import Actor
from .common import identity_labels, iso, status_label


def _expired(credential: ParticipationCredential) -> bool:
    expires = credential.expires_at
    if expires.tzinfo is None:
        expires = expires.replace(tzinfo=timezone.utc)
    return expires < datetime.now(timezone.utc)


def issue(session: Session, event: Event, participation: Participation, actor: Actor, hours: int = 72) -> dict:
    existing = session.scalar(
        select(ParticipationCredential)
        .where(
            ParticipationCredential.participation_id == participation.id,
            ParticipationCredential.revoked_at.is_(None),
        )
        .order_by(ParticipationCredential.created_at.desc())
    )
    if existing is not None and not _expired(existing):
        credential = existing
    else:
        credential = ParticipationCredential(
            participation_id=participation.id,
            token=links.new_token(),
            expires_at=links.default_expiry(hours),
            created_by=actor.label,
        )
        session.add(credential)
        session.commit()
    return {
        "participation_no": participation.member_no,
        "token": credential.token,
        "url": "/p/" + credential.token,
        "expires_at": iso(credential.expires_at),
    }


def public_view(session: Session, token: str) -> dict:
    credential = session.scalar(
        select(ParticipationCredential).where(ParticipationCredential.token == token)
    )
    if credential is None:
        raise DomainError(404, "credential_not_found", "凭证不存在")
    participation = session.get(Participation, credential.participation_id)
    if participation is None or participation.deleted_at is not None:
        raise DomainError(404, "record_not_found", "参与记录不存在")
    event = session.get(Event, participation.event_id)
    person = session.get(Person, participation.person_id)
    revoked = credential.revoked_at is not None
    expired = _expired(credential)
    existing = session.scalar(
        select(Checkin).where(Checkin.participation_id == participation.id, Checkin.valid.is_(True))
    )
    area = session.get(Area, existing.area_id) if existing else None
    return {
        "token": token,
        "event": {"code": event.code, "name": event.name, "timezone": event.timezone},
        "name": person.name if person else "",
        "identities": participation.identities,
        "identities_labels": identity_labels(participation.identities),
        "status": participation.status,
        "status_label": status_label(participation.status),
        "valid": participation.status == "confirmed" and not revoked and not expired,
        "revoked": revoked,
        "expired": expired,
        "expires_at": iso(credential.expires_at),
        "checked_in": existing is not None,
        "checked_in_at": iso(existing.checked_in_at) if existing else None,
        "checkin_area": area.name if area else None,
        "qr_url": "/api/v1/credentials/%s/qr.png" % token,
    }


def revoke(session: Session, token: str) -> dict:
    credential = session.scalar(
        select(ParticipationCredential).where(ParticipationCredential.token == token)
    )
    if credential is None:
        raise DomainError(404, "credential_not_found", "凭证不存在")
    credential.revoked_at = datetime.now(timezone.utc)
    session.commit()
    return {"token": token, "revoked": True, "revoked_at": iso(credential.revoked_at)}


def qr_png(payload: str) -> bytes:
    image = qrcode.make(payload, box_size=8, border=2)
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()
