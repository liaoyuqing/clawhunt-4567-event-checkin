"""Shared helpers: event/participation lookup, labels, effective identity."""
from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..constants import (
    DEFAULT_IDENTITY_ORDER,
    IDENTITY_LABELS,
    STATUS_LABELS,
)
from ..errors import DomainError
from ..models import Area, CheckinAreaRule, Event, Participation, Person


def iso(value: datetime | None) -> str | None:
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat()


def status_label(status: str) -> str:
    return STATUS_LABELS.get(status, status)


def identity_labels(identities: list[str]) -> list[str]:
    return [IDENTITY_LABELS.get(item, item) for item in identities]


def get_event(session: Session, ref: str) -> Event:
    event = None
    try:
        event_id = uuid.UUID(str(ref))
        event = session.get(Event, event_id)
    except (ValueError, AttributeError):
        event = None
    if event is None:
        event = session.scalar(select(Event).where(Event.code == str(ref), Event.deleted_at.is_(None)))
    if event is None or event.deleted_at is not None:
        raise DomainError(404, "event_not_found", "活动不存在：%s" % ref)
    return event


def get_area(session: Session, event: Event, ref: str) -> Area:
    area = None
    try:
        area = session.get(Area, uuid.UUID(str(ref)))
    except (ValueError, AttributeError):
        area = None
    if area is None:
        area = session.scalar(
            select(Area).where(
                Area.event_id == event.id, Area.code == str(ref), Area.deleted_at.is_(None)
            )
        )
    if area is None or area.event_id != event.id or area.deleted_at is not None:
        raise DomainError(404, "area_not_found", "签到处不存在：%s" % ref)
    return area


def get_participation(session: Session, event_id: uuid.UUID, ref: str) -> Participation:
    """Look a participation up by member number (P000123) or by UUID."""
    row = None
    try:
        row = session.get(Participation, uuid.UUID(str(ref)))
    except (ValueError, AttributeError):
        row = None
    if row is None or row.event_id != event_id:
        row = session.scalar(
            select(Participation).where(
                Participation.event_id == event_id, Participation.member_no == str(ref)
            )
        )
    if row is None:
        raise DomainError(404, "record_not_found", "参与记录不存在：%s" % ref)
    return row


def canonical_participation(session: Session, participation: Participation) -> Participation:
    """Merged records keep their number but resolve to the surviving participation."""
    seen = 0
    current = participation
    while current.merged_into_id is not None and seen < 8:
        parent = session.get(Participation, current.merged_into_id)
        if parent is None:
            break
        current = parent
        seen += 1
    return current


def merged_sources(session: Session, participation: Participation) -> list[dict]:
    rows = session.scalars(
        select(Participation).where(
            Participation.merged_into_id == participation.id, Participation.deleted_at.is_not(None)
        )
    ).all()
    return [
        {
            "member_no": row.member_no,
            "identities": row.identities,
            "identities_labels": identity_labels(row.identities),
        }
        for row in rows
    ]


@dataclass(frozen=True)
class IdentityDecision:
    identity: str
    label: str
    configured: bool
    fallback: bool
    area_id: uuid.UUID | None
    area_code: str | None
    area_name: str | None


def area_rules(session: Session, event_id: uuid.UUID) -> list[CheckinAreaRule]:
    return list(
        session.scalars(
            select(CheckinAreaRule)
            .where(CheckinAreaRule.event_id == event_id, CheckinAreaRule.deleted_at.is_(None))
            .order_by(CheckinAreaRule.priority.asc())
        ).all()
    )


def effective_identity(
    session: Session, event_id: uuid.UUID, participation: Participation
) -> IdentityDecision:
    """Resolve the identity that decides which desk serves this person.

    Rules configured for the event win (priority ascending); without rules the
    documented default order applies and the decision is marked as a fallback.
    """
    identities = [item for item in (participation.identities or []) if item]
    rules = area_rules(session, event_id)
    by_identity = {rule.identity: rule for rule in rules}
    chosen: str | None = None
    rule = None
    configured = False
    # The rule table is the priority order: the earliest rule that matches any of
    # this person's identities wins, so a guest+contestant person is served at the
    # guest desk when the guest rule is configured above the contestant rule.
    for candidate in rules:
        if candidate.identity in identities:
            chosen = candidate.identity
            rule = candidate
            configured = True
            break
    fallback = False
    if chosen is None:
        fallback = True
        for candidate in DEFAULT_IDENTITY_ORDER:
            if candidate in identities:
                chosen = candidate
                rule = by_identity.get(candidate)
                break
    if chosen is None and identities:
        chosen = identities[0]
    if chosen is None:
        chosen = "audience"
    area = session.get(Area, rule.area_id) if rule is not None else None
    return IdentityDecision(
        identity=chosen,
        label=IDENTITY_LABELS.get(chosen, chosen),
        configured=configured,
        fallback=fallback,
        area_id=area.id if area else None,
        area_code=area.code if area else None,
        area_name=area.name if area else None,
    )


def attendance_count(session: Session, event_id: uuid.UUID) -> int:
    from sqlalchemy import func

    from ..models import Checkin

    return int(
        session.scalar(
            select(func.count(Checkin.id)).where(
                Checkin.event_id == event_id, Checkin.valid.is_(True), Checkin.deleted_at.is_(None)
            )
        )
        or 0
    )


def person_of(session: Session, participation: Participation) -> Person:
    return session.get(Person, participation.person_id)
