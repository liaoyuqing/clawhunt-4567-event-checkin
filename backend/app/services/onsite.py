"""On-site arrival: approved by the event owner, recorded with source 现场新增."""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..constants import CHECKIN_ON_SITE, SOURCE_ON_SITE, STATUS_CONFIRMED
from ..errors import PermissionDenied
from ..models import AuditLog, Checkin, Event, Participation, Person
from ..ports.authz import Actor, allowed
from ..schemas import OnsiteRequest
from .checkin import _existing_valid, _payload
from .common import effective_identity, iso, status_label


def create_onsite_participation(
    session: Session, event: Event, body: OnsiteRequest, actor: Actor
) -> tuple[dict, int]:
    if not allowed("onsite.approve", actor):
        raise PermissionDenied("onsite.approve", actor.actor_id, actor.role, "临时到场需要负责人核准")

    person = None
    if body.phone.strip():
        person = session.scalar(
            select(Person)
            .join(Participation, Participation.person_id == Person.id)
            .where(
                Participation.event_id == event.id,
                Participation.deleted_at.is_(None),
                Person.phone == body.phone.strip(),
            )
            .limit(1)
        )
    participation = None
    if person is not None:
        participation = session.scalar(
            select(Participation).where(
                Participation.event_id == event.id,
                Participation.person_id == person.id,
                Participation.deleted_at.is_(None),
            )
        )
    if participation is not None:
        existing = _existing_valid(session, participation.id)
        if existing is not None:
            return _payload(session, event, participation, existing, duplicate=True) | {
                "already_exists": True
            }, 200

    if person is None:
        person = Person(
            name=body.name.strip(),
            phone=body.phone.strip(),
            created_by=actor.label,
        )
        session.add(person)
        session.flush()

    if participation is None:
        participation = Participation(
            event_id=event.id,
            person_id=person.id,
            status=STATUS_CONFIRMED,
            identities=[item for item in body.identities],
            source=SOURCE_ON_SITE,
            created_by=actor.label,
            note=body.note,
        )
        session.add(participation)
        session.flush()
        session.refresh(participation)

    decision = effective_identity(session, event.id, participation)
    area = None
    if body.area.strip():
        from .common import get_area

        area = get_area(session, event, body.area)
    elif decision.area_id is not None:
        from ..models import Area

        area = session.get(Area, decision.area_id)
    if area is None:
        from ..models import Area

        area = session.scalar(
            select(Area).where(Area.event_id == event.id, Area.deleted_at.is_(None)).order_by(Area.code)
        )
    if area is None:
        from ..errors import DomainError

        raise DomainError(422, "area_required", "活动还没有配置签到处")

    now = datetime.now(timezone.utc)
    checkin = Checkin(
        event_id=event.id,
        participation_id=participation.id,
        area_id=area.id,
        source=CHECKIN_ON_SITE,
        checked_in_at=now,
        recorded_at=now,
        operator_id=actor.label,
        device_id="onsite-desk",
        valid=True,
        created_by=actor.label,
    )
    session.add(checkin)
    session.flush()
    session.add(
        AuditLog(
            event_id=event.id,
            actor_id=actor.label,
            action="onsite.create",
            target_type="participation",
            target_id=str(participation.id),
            detail={
                "member_no": participation.member_no,
                "identity": decision.identity,
                "name": person.name,
                "approved_by": actor.label,
            },
            created_by=actor.label,
        )
    )
    session.commit()
    session.refresh(checkin)

    return {
        "participation_no": participation.member_no,
        "member_no": participation.member_no,
        "name": person.name,
        "identities": participation.identities,
        "source": participation.source,
        "source_label": "现场新增",
        "status": participation.status,
        "status_label": status_label(participation.status),
        "identity": decision.identity,
        "identity_label": decision.label,
        "area": area.name,
        "checkin_id": str(checkin.id),
        "checked_in_at": iso(checkin.checked_in_at),
        "approved_by": actor.label,
        "already_exists": False,
    }, 201
