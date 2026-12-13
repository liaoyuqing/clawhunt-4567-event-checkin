"""Participation review, listing and the manual duplicate queue."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..constants import (
    STATUS_CANCELLED,
    STATUS_CONFIRMED,
    STATUS_PENDING,
    STATUS_REJECTED,
    status_label,
)
from ..errors import DomainError
from ..models import Area, AuditLog, DuplicateCandidate, Event, Participation, Person
from ..ports.authz import Actor, allowed
from .common import effective_identity, identity_labels, iso, merged_sources


def mask_contact(value: str) -> str:
    if not value:
        return ""
    if "@" in value:
        name, _, domain = value.partition("@")
        head = name[:2]
        return head + "***@" + domain
    digits = value.strip()
    if len(digits) >= 7:
        return digits[:3] + "****" + digits[-2:]
    return "***"


def participation_payload(
    session: Session, event: Event, participation: Participation, actor: Actor
) -> dict:
    person = session.get(Person, participation.person_id)
    decision = effective_identity(session, event.id, participation)
    body = {
        "id": str(participation.id),
        "member_no": participation.member_no,
        "status": participation.status,
        "status_label": status_label(participation.status),
        "identities": participation.identities,
        "identities_labels": identity_labels(participation.identities),
        "effective_identity": decision.identity,
        "effective_identity_label": decision.label,
        "identity_source": "rule" if decision.configured else ("fallback" if decision.fallback else "default"),
        "area": decision.area_name,
        "staff_excluded": participation.staff_excluded,
        "source": participation.source,
        "name": person.name if person else "",
        "merged_from": merged_sources(session, participation),
    }
    if allowed("contact.view", actor) and person is not None:
        body["contact"] = {"phone": person.phone, "email": person.email}
    elif person is not None:
        body["contact"] = {"phone": mask_contact(person.phone), "email": mask_contact(person.email)}
    return body


def list_participations(
    session: Session,
    event: Event,
    actor: Actor,
    query: str = "",
    status: str = "",
    identity: str = "",
    area_code: str = "",
    limit: int = 50,
    offset: int = 0,
) -> dict:
    stmt = (
        select(Participation, Person)
        .join(Person, Person.id == Participation.person_id)
        .where(Participation.event_id == event.id, Participation.deleted_at.is_(None))
        .order_by(Participation.member_no.asc())
    )
    if status:
        stmt = stmt.where(Participation.status == status)
    if identity:
        stmt = stmt.where(Participation.identities.contains([identity]))
    if query:
        pattern = "%" + query.strip() + "%"
        stmt = stmt.where(
            or_(
                Participation.member_no.ilike(pattern),
                Person.name.ilike(pattern),
                Person.phone.ilike(pattern),
            )
        )
    total = session.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = session.execute(stmt.limit(min(limit, 500)).offset(offset)).all()
    items = [participation_payload(session, event, participation, actor) for participation, _ in rows]
    if area_code:
        area = session.scalar(
            select(Area).where(Area.event_id == event.id, Area.code == area_code)
        )
        if area is not None:
            items = [item for item in items if item["area"] == area.name]
    return {"total": total, "shown": len(items), "items": items}


def review_participation(
    session: Session, event: Event, participation: Participation, decision: str, actor: Actor, note: str = ""
) -> dict:
    if decision not in ("approve", "reject"):
        raise DomainError(422, "invalid_decision", "decision 只接受 approve 或 reject")
    if participation.status == STATUS_CANCELLED:
        raise DomainError(409, "invalid_state", "已取消的报名不能审核")
    target = STATUS_CONFIRMED if decision == "approve" else STATUS_REJECTED
    if participation.status == target:
        return {"member_no": participation.member_no, "status": target, "status_label": status_label(target), "changed": False}
    participation.status = target
    participation.updated_at = datetime.now(timezone.utc)
    session.add(
        AuditLog(
            event_id=event.id,
            actor_id=actor.label,
            action="participation.review" if decision == "approve" else "participation.reject",
            target_type="participation",
            target_id=str(participation.id),
            detail={"from": participation.status, "to": target, "note": note},
            created_by=actor.label,
        )
    )
    session.commit()
    return {
        "member_no": participation.member_no,
        "status": target,
        "status_label": status_label(target),
        "changed": True,
    }


def bulk_review(
    session: Session, event: Event, ids: list[str], decision: str, actor: Actor, note: str = ""
) -> dict:
    results = []
    for raw in ids:
        try:
            participation = session.get(Participation, uuid.UUID(str(raw)))
        except ValueError:
            results.append({"id": raw, "ok": False, "error": "invalid_id"})
            continue
        if participation is None or participation.event_id != event.id or participation.deleted_at is not None:
            results.append({"id": raw, "ok": False, "error": "not_found"})
            continue
        try:
            results.append({"id": raw, "ok": True, **review_participation(session, event, participation, decision, actor, note)})
        except DomainError as exc:
            results.append({"id": raw, "ok": False, "error": exc.code})
    return {"decision": decision, "count": len(results), "results": results}


def open_duplicates(session: Session, event: Event, actor: Actor) -> list[dict]:
    rows = session.scalars(
        select(DuplicateCandidate)
        .where(
            DuplicateCandidate.event_id == event.id,
            DuplicateCandidate.status == "open",
            DuplicateCandidate.deleted_at.is_(None),
        )
        .order_by(DuplicateCandidate.created_at.asc())
    ).all()
    out = []
    for row in rows:
        left = session.get(Participation, row.left_participation_id)
        right = session.get(Participation, row.right_participation_id)
        if left is None or right is None:
            continue
        out.append(
            {
                "candidate_id": str(row.id),
                "reason": row.reason,
                "left": participation_payload(session, event, left, actor),
                "right": participation_payload(session, event, right, actor),
            }
        )
    return out


def register_duplicate_candidate(
    session: Session, event: Event, left_no: str, right_no: str, reason: str
) -> dict:
    from .common import get_participation

    left = get_participation(session, event.id, left_no)
    right = get_participation(session, event.id, right_no)
    candidate = DuplicateCandidate(
        event_id=event.id,
        left_participation_id=left.id,
        right_participation_id=right.id,
        reason=reason or "same_name_phone_tail",
        created_by="evt10-stub",
    )
    session.add(candidate)
    session.commit()
    return {"candidate_id": str(candidate.id), "left": left.member_no, "right": right.member_no}
