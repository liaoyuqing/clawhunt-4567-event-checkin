"""Check-in: guard, de-duplicate in the database, and report the first arrival."""
from __future__ import annotations

import hashlib
import uuid
from datetime import datetime, timezone

from sqlalchemy import select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from ..constants import (
    CHECKIN_ONLINE,
    REASON_CREDENTIAL_EXPIRED,
    REASON_CREDENTIAL_NOT_FOUND,
    REASON_NOT_CONFIRMED,
    REASON_TRANSFER_TO_OWNER,
    REASON_WRONG_AREA,
    STATUS_CANCELLED,
    STATUS_CONFIRMED,
    STATUS_PENDING,
    STATUS_REJECTED,
)
from ..errors import DomainError
from ..models import Area, AuditLog, Checkin, CheckinAttempt, Event, Participation, ParticipationCredential
from ..ports.authz import Actor
from .common import (
    attendance_count,
    canonical_participation,
    effective_identity,
    iso,
    person_of,
    status_label,
)


def digest(value: str | None) -> str:
    if not value:
        return ""
    return hashlib.sha256(value.encode("utf-8")).hexdigest()[:32]


def _record_attempt(
    session: Session,
    event: Event,
    participation: Participation | None,
    area: Area | None,
    code: str,
    message: str,
    credential: str | None,
    device_id: str,
    actor: Actor,
) -> None:
    session.add(
        CheckinAttempt(
            event_id=event.id,
            participation_id=participation.id if participation else None,
            area_id=area.id if area else None,
            code=code,
            message=message,
            credential_digest=digest(credential),
            device_id=device_id,
            created_by=actor.label,
        )
    )
    session.commit()


def _reject(
    session: Session,
    event: Event,
    participation: Participation | None,
    area: Area | None,
    status_code: int,
    code: str,
    message: str,
    credential: str | None,
    device_id: str,
    actor: Actor,
) -> None:
    _record_attempt(session, event, participation, area, code, message, credential, device_id, actor)
    raise DomainError(status_code, code, message)


def resolve_by_token(session: Session, event: Event, token: str) -> Participation:
    credential = session.scalar(
        select(ParticipationCredential).where(ParticipationCredential.token == token)
    )
    if credential is None:
        raise DomainError(
            409,
            REASON_CREDENTIAL_NOT_FOUND,
            "凭证无效，请到签到处人工核对或移交负责人",
        )
    now = datetime.now(timezone.utc)
    expires = credential.expires_at
    if expires.tzinfo is None:
        expires = expires.replace(tzinfo=timezone.utc)
    if credential.revoked_at is not None or expires < now:
        raise DomainError(
            409,
            REASON_CREDENTIAL_EXPIRED,
            "凭证已过期或已撤回，请移交负责人处理",
            {"transfer_to_owner": True},
        )
    participation = session.get(Participation, credential.participation_id)
    if participation is None:
        raise DomainError(404, "record_not_found", "参与记录不存在")
    return participation


def _existing_valid(session: Session, participation_id: uuid.UUID) -> Checkin | None:
    return session.scalar(
        select(Checkin).where(
            Checkin.participation_id == participation_id,
            Checkin.valid.is_(True),
            Checkin.deleted_at.is_(None),
        )
    )


def _area_payload(session: Session, area_id: uuid.UUID | None) -> dict | None:
    if area_id is None:
        return None
    area = session.get(Area, area_id)
    if area is None:
        return None
    return {"id": str(area.id), "code": area.code, "name": area.name}


def _payload(
    session: Session,
    event: Event,
    participation: Participation,
    checkin: Checkin,
    duplicate: bool,
) -> dict:
    person = person_of(session, participation)
    decision = effective_identity(session, event.id, participation)
    return {
        "duplicate": duplicate,
        "already_checked_in": duplicate,
        "checkin_id": str(checkin.id),
        "participation_no": participation.member_no,
        "name": person.name if person else "",
        "identity": decision.identity,
        "identity_label": decision.label,
        "area": _area_payload(session, checkin.area_id),
        "first_checkin_at": iso(checkin.checked_in_at),
        "first_area": _area_payload(session, checkin.area_id),
        "source": checkin.source,
        "attendance_count": attendance_count(session, event.id),
        "message": "该参与者已在 %s 于 %s 完成签到" % (
            (session.get(Area, checkin.area_id).name if session.get(Area, checkin.area_id) else "其他签到处"),
            iso(checkin.checked_in_at),
        )
        if duplicate
        else "签到成功",
    }


def perform_checkin(
    session: Session,
    event: Event,
    area_ref: str,
    actor: Actor,
    device_id: str = "",
    member_no: str | None = None,
    token: str | None = None,
    source: str = CHECKIN_ONLINE,
    checked_in_at: datetime | None = None,
    original_checked_in_at: datetime | None = None,
) -> tuple[dict, int]:
    """Guard -> resolve -> insert once -> report first arrival.

    The database partial unique index is the authority; the application never does
    check-then-insert, so two terminals cannot create two valid arrivals.
    """
    area = None
    radius = str(area_ref or "").strip()
    if radius:
        from .common import get_area

        area = get_area(session, event, radius)

    credential_value = token or member_no or ""
    participation: Participation | None = None
    if token:
        participation = resolve_by_token(session, event, token)
    elif member_no:
        from .common import get_participation

        try:
            participation = get_participation(session, event.id, member_no)
        except DomainError:
            _reject(
                session,
                event,
                None,
                area,
                404,
                "record_not_found",
                "名单中没有这条参与记录，请核对编号或移交负责人",
                credential_value,
                device_id,
                actor,
            )
    else:
        raise DomainError(422, "missing_identity", "需要参与记录编号或凭证")

    assert participation is not None
    participation = canonical_participation(session, participation)

    if participation.event_id != event.id:
        _reject(
            session,
            event,
            participation,
            area,
            409,
            REASON_TRANSFER_TO_OWNER,
            "该凭证属于其他场次，请移交负责人处理",
            credential_value,
            device_id,
            actor,
        )
    if participation.status == STATUS_CANCELLED:
        _reject(
            session,
            event,
            participation,
            area,
            409,
            REASON_TRANSFER_TO_OWNER,
            "报名已取消，不能签到，请移交负责人处理",
            credential_value,
            device_id,
            actor,
        )
    if participation.status in (STATUS_PENDING, STATUS_REJECTED):
        _reject(
            session,
            event,
            participation,
            area,
            409,
            REASON_NOT_CONFIRMED,
            "报名状态为%s，不能签到" % status_label(participation.status),
            credential_value,
            device_id,
            actor,
        )
    if participation.status != STATUS_CONFIRMED:
        _reject(
            session,
            event,
            participation,
            area,
            409,
            REASON_NOT_CONFIRMED,
            "报名状态不是已确认，不能签到",
            credential_value,
            device_id,
            actor,
        )

    decision = effective_identity(session, event.id, participation)
    if area is not None and decision.area_id is not None and area.id != decision.area_id:
        target = session.get(Area, decision.area_id)
        _reject(
            session,
            event,
            participation,
            area,
            409,
            REASON_WRONG_AREA,
            "该参与者的有效身份是%s，请到%s签到" % (decision.label, target.name if target else "对应签到处"),
            credential_value,
            device_id,
            actor,
        )

    if area is None:
        if decision.area_id is not None:
            area = session.get(Area, decision.area_id)
        else:
            raise DomainError(422, "area_required", "请指定签到处")

    now = checked_in_at or datetime.now(timezone.utc)
    stmt = (
        pg_insert(Checkin)
        .values(
            event_id=event.id,
            participation_id=participation.id,
            area_id=area.id,
            source=source,
            checked_in_at=now,
            original_checked_in_at=original_checked_in_at,
            operator_id=actor.label,
            device_id=device_id,
            credential_digest=digest(credential_value),
            valid=True,
            created_by=actor.label,
        )
        .on_conflict_do_nothing(
            index_elements=["participation_id"], index_where=text("valid")
        )
        .returning(Checkin.id)
    )
    inserted = session.execute(stmt).scalar_one_or_none()
    session.commit()

    if inserted is not None:
        checkin = session.get(Checkin, inserted)
        assert checkin is not None
        return _payload(session, event, participation, checkin, duplicate=False), 201

    existing = _existing_valid(session, participation.id)
    if existing is None:  # pragma: no cover - defensive: index said conflict but row is gone
        raise DomainError(409, "checkin_conflict", "签到冲突，请重试")
    return _payload(session, event, participation, existing, duplicate=True), 200


def lookup(session: Session, event: Event, query: str, limit: int = 20) -> list[dict]:
    """Mobile lookup: name, member number or phone tail. Never returns contact fields."""
    from sqlalchemy import or_

    from ..models import Person

    pattern = "%" + query.strip() + "%"
    stmt = (
        select(Participation, Person)
        .join(Person, Person.id == Participation.person_id)
        .where(
            Participation.event_id == event.id,
            Participation.deleted_at.is_(None),
            or_(
                Participation.member_no.ilike(pattern),
                Person.name.ilike(pattern),
                Person.phone.ilike(pattern),
            ),
        )
        .order_by(Participation.member_no.asc())
        .limit(limit)
    )
    rows = session.execute(stmt).all()
    out: list[dict] = []
    for participation, person in rows:
        decision = effective_identity(session, event.id, participation)
        existing = _existing_valid(session, participation.id)
        out.append(
            {
                "member_no": participation.member_no,
                "name": person.name,
                "identity": decision.identity,
                "identity_label": decision.label,
                "status": participation.status,
                "status_label": status_label(participation.status),
                "area": decision.area_name,
                "area_code": decision.area_code,
                "checked_in": existing is not None,
                "checked_in_at": iso(existing.checked_in_at) if existing else None,
                "checkin_area": (session.get(Area, existing.area_id).name if existing else None),
            }
        )
    return out


def revoke_checkin(session: Session, event: Event, checkin_ref: str, actor: Actor, reason: str) -> dict:
    checkin = None
    try:
        checkin = session.get(Checkin, uuid.UUID(str(checkin_ref)))
    except (ValueError, AttributeError):
        checkin = None
    if checkin is None or checkin.deleted_at is not None or checkin.event_id != event.id:
        raise DomainError(404, "checkin_not_found", "签到记录不存在")
    if not checkin.valid:
        raise DomainError(409, "already_revoked", "该签到已撤销，无需重复操作")

    checkin.valid = False
    checkin.revoked_at = datetime.now(timezone.utc)
    checkin.revoked_by = actor.label
    checkin.revoke_reason = reason
    session.add(
        AuditLog(
            event_id=event.id,
            actor_id=actor.label,
            action="checkin.revoke",
            target_type="checkin",
            target_id=str(checkin.id),
            detail={
                "reason": reason,
                "participation_id": str(checkin.participation_id),
                "area_id": str(checkin.area_id),
                "checked_in_at": iso(checkin.checked_in_at),
            },
            created_by=actor.label,
        )
    )
    session.commit()

    participation = session.get(Participation, checkin.participation_id)
    area = session.get(Area, checkin.area_id)
    return {
        "checkin_id": str(checkin.id),
        "valid": False,
        "revoked_at": iso(checkin.revoked_at),
        "revoked_by": actor.label,
        "reason": reason,
        "participation_no": participation.member_no if participation else "",
        "area": {"id": str(area.id), "name": area.name} if area else None,
        "attendance_count": attendance_count(session, event.id),
    }
