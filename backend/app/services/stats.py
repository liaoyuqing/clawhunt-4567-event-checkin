"""Aggregation contract for EVT-01 plus the identity composition (participant portrait)."""
from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..constants import (
    STATUS_CANCELLED,
    STATUS_CONFIRMED,
    STATUS_PENDING,
    STATUS_REJECTED,
)
from ..models import Checkin, Event, Participation
from .common import effective_identity


def summary(session: Session, event: Event) -> dict:
    base = [Participation.event_id == event.id, Participation.deleted_at.is_(None)]

    def count(extra) -> int:
        return int(session.scalar(select(func.count(Participation.id)).where(*base, *extra)) or 0)

    total_records = count([])
    registered = count(
        [Participation.staff_excluded.is_(False), Participation.status != STATUS_CANCELLED]
    )
    confirmed = count([Participation.staff_excluded.is_(False), Participation.status == STATUS_CONFIRMED])
    pending = count([Participation.staff_excluded.is_(False), Participation.status == STATUS_PENDING])
    rejected = count([Participation.staff_excluded.is_(False), Participation.status == STATUS_REJECTED])
    cancelled = count([Participation.status == STATUS_CANCELLED])
    staff_excluded = count([Participation.staff_excluded.is_(True)])

    attended = int(
        session.scalar(
            select(func.count(func.distinct(Checkin.participation_id)))
            .join(Participation, Participation.id == Checkin.participation_id)
            .where(
                Checkin.event_id == event.id,
                Checkin.valid.is_(True),
                Checkin.deleted_at.is_(None),
                Participation.deleted_at.is_(None),
                Participation.staff_excluded.is_(False),
            )
        )
        or 0
    )

    return {
        # EVT-01 agreed field names
        "event_code": event.code,
        "registered": registered,
        "confirmed": confirmed,
        "attended": attended,
        # supporting detail, same numbers
        "event_id": str(event.id),
        "event_name": event.name,
        "timezone": event.timezone,
        "pending": pending,
        "rejected": rejected,
        "cancelled": cancelled,
        "staff_excluded": staff_excluded,
        "total_records": total_records,
        "attended_ratio": round(attended / confirmed, 4) if confirmed else 0.0,
    }


def identity_breakdown(session: Session, event: Event) -> dict:
    rows = session.scalars(
        select(Participation).where(
            Participation.event_id == event.id,
            Participation.deleted_at.is_(None),
            Participation.staff_excluded.is_(False),
            Participation.status != STATUS_CANCELLED,
        )
    ).all()
    buckets: dict[str, dict] = {}
    for participation in rows:
        decision = effective_identity(session, event.id, participation)
        bucket = buckets.setdefault(
            decision.identity, {"identity": decision.identity, "label": decision.label, "count": 0}
        )
        bucket["count"] += 1
    ordered = sorted(buckets.values(), key=lambda item: (-item["count"], item["identity"]))
    return {
        "event_code": event.code,
        "total_people": len(rows),
        "by_identity": ordered,
        "note": "一人多身份按配置优先顺序只计一次，主办方工作人员不计入",
    }
