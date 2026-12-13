"""Events, participations, review, duplicate candidates, merge and dispatch configuration."""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Query
from sqlalchemy import delete, select

from ..constants import IDENTITIES, STATUSES
from ..errors import DomainError
from ..models import Area, CheckinAreaRule, Event, Participation
from ..ports.authz import allowed, require
from ..schemas import AreaCreate, BulkReviewRequest, DuplicateRequest, MergeRequest, ReviewRequest, RulesUpsert
from ..services import credentials, merge, review, stats
from ..services.common import get_area, get_event, iso, merged_sources, status_label
from .deps import ActorDep, SessionDep

router = APIRouter(prefix="/api/v1", tags=["events"])


@router.get("/events")
def list_events(session: SessionDep):
    rows = session.scalars(select(Event).where(Event.deleted_at.is_(None)).order_by(Event.code)).all()
    return {
        "items": [
            {
                "id": str(event.id),
                "code": event.code,
                "name": event.name,
                "timezone": event.timezone,
                "venue": event.venue,
            }
            for event in rows
        ]
    }


@router.get("/events/{event_ref}")
def event_detail(event_ref: str, session: SessionDep, actor: ActorDep):
    event = get_event(session, event_ref)
    areas = session.scalars(
        select(Area).where(Area.event_id == event.id, Area.deleted_at.is_(None)).order_by(Area.code)
    ).all()
    rules = session.scalars(
        select(CheckinAreaRule)
        .where(CheckinAreaRule.event_id == event.id, CheckinAreaRule.deleted_at.is_(None))
        .order_by(CheckinAreaRule.priority)
    ).all()
    area_names = {area.id: area.name for area in areas}
    return {
        "id": str(event.id),
        "code": event.code,
        "name": event.name,
        "timezone": event.timezone,
        "venue": event.venue,
        "starts_at": iso(event.starts_at),
        "areas": [
            {"id": str(area.id), "code": area.code, "name": area.name, "kind": area.kind} for area in areas
        ],
        "rules": [
            {
                "identity": rule.identity,
                "area_id": str(rule.area_id),
                "area": area_names.get(rule.area_id, ""),
                "priority": rule.priority,
            }
            for rule in rules
        ],
        "stats": stats.summary(session, event),
    }


@router.post("/events/{event_ref}/areas")
def create_area(event_ref: str, body: AreaCreate, session: SessionDep, actor: ActorDep):
    require("participation.review", actor)
    event = get_event(session, event_ref)
    area = Area(
        event_id=event.id,
        code=body.code.strip(),
        name=body.name.strip(),
        kind="checkin",
        created_by=actor.label,
    )
    session.add(area)
    session.commit()
    return {"id": str(area.id), "code": area.code, "name": area.name}


@router.put("/events/{event_ref}/area-rules")
def upsert_rules(event_ref: str, body: RulesUpsert, session: SessionDep, actor: ActorDep):
    require("participation.review", actor)
    event = get_event(session, event_ref)
    # Replace the dispatch configuration atomically: hard delete keeps uq_rule_event_identity usable.
    session.execute(delete(CheckinAreaRule).where(CheckinAreaRule.event_id == event.id))
    saved = []
    for item in body.rules:
        area = get_area(session, event, item.area)
        rule = CheckinAreaRule(
            event_id=event.id,
            identity=item.identity.strip(),
            area_id=area.id,
            priority=item.priority,
            created_by=actor.label,
        )
        session.add(rule)
        saved.append(
            {"identity": rule.identity, "area": area.name, "area_id": str(area.id), "priority": rule.priority}
        )
    session.commit()
    return {"event_code": event.code, "rules": saved}


@router.get("/events/{event_ref}/participations")
def list_participations(
    event_ref: str,
    session: SessionDep,
    actor: ActorDep,
    q: str = "",
    status: str = "",
    identity: str = "",
    area: str = "",
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
):
    if status and status not in STATUSES:
        raise DomainError(422, "invalid_status", "未知报名状态：%s" % status)
    if identity and identity not in IDENTITIES:
        raise DomainError(422, "invalid_identity", "未知参与身份：%s" % identity)
    event = get_event(session, event_ref)
    return review.list_participations(
        session, event, actor, query=q, status=status, identity=identity, area_code=area, limit=limit, offset=offset
    )


@router.get("/events/{event_ref}/participations/{record_ref}")
def participation_detail(event_ref: str, record_ref: str, session: SessionDep, actor: ActorDep):
    from ..services.common import canonical_participation, get_participation

    event = get_event(session, event_ref)
    raw = get_participation(session, event.id, record_ref)
    canonical = canonical_participation(session, raw)
    payload = review.participation_payload(session, event, canonical, actor)
    payload["merged_from"] = merged_sources(session, canonical)
    payload["requested_member_no"] = raw.member_no
    payload["redirected"] = raw.id != canonical.id
    return payload


@router.post("/events/{event_ref}/participations/{record_ref}/review")
def review_one(event_ref: str, record_ref: str, body: ReviewRequest, session: SessionDep, actor: ActorDep):
    require("participation.review", actor)
    from ..services.common import get_participation

    event = get_event(session, event_ref)
    participation = get_participation(session, event.id, record_ref)
    return review.review_participation(session, event, participation, body.decision, actor, body.note)


@router.post("/events/{event_ref}/participations/bulk-review")
def review_bulk(event_ref: str, body: BulkReviewRequest, session: SessionDep, actor: ActorDep):
    require("participation.review", actor)
    event = get_event(session, event_ref)
    return review.bulk_review(session, event, body.ids, body.decision, actor, body.note)


@router.get("/events/{event_ref}/duplicates")
def duplicates(event_ref: str, session: SessionDep, actor: ActorDep):
    require("participation.review", actor)
    event = get_event(session, event_ref)
    return {"event_code": event.code, "items": review.open_duplicates(session, event, actor)}


@router.post("/events/{event_ref}/duplicates")
def create_duplicate(event_ref: str, body: DuplicateRequest, session: SessionDep, actor: ActorDep):
    """EVT-10 桩入口：名单导入后把疑似重复的两条记录交过来。"""
    require("participation.review", actor)
    event = get_event(session, event_ref)
    return review.register_duplicate_candidate(session, event, body.left, body.right, body.reason)


@router.post("/events/{event_ref}/merges")
def merge_records(event_ref: str, body: MergeRequest, session: SessionDep, actor: ActorDep):
    require("participation.review", actor)
    event = get_event(session, event_ref)
    return merge.merge_participations(session, event, body.canonical, body.merged, actor, body.note)


@router.get("/events/{event_ref}/records/{member_no}")
def record_by_number(event_ref: str, member_no: str, session: SessionDep, actor: ActorDep):
    from ..services.common import canonical_participation, get_participation

    event = get_event(session, event_ref)
    raw = get_participation(session, event.id, member_no)
    canonical = canonical_participation(session, raw)
    return {
        "requested_member_no": raw.member_no,
        "redirected": raw.id != canonical.id,
        "participation": review.participation_payload(session, event, canonical, actor),
        "merged_from": merged_sources(session, canonical),
    }


@router.post("/events/{event_ref}/participations/{record_ref}/credential")
def issue_credential(event_ref: str, record_ref: str, session: SessionDep, actor: ActorDep, hours: int = 72):
    require("credential.issue", actor)
    from ..services.common import get_participation

    event = get_event(session, event_ref)
    participation = get_participation(session, event.id, record_ref)
    return credentials.issue(session, event, participation, actor, hours=hours)


@router.get("/events/{event_ref}/attendance")
def attendance(event_ref: str, session: SessionDep):
    from ..services.common import attendance_count

    event = get_event(session, event_ref)
    return {"event_code": event.code, "attended": attendance_count(session, event.id)}


@router.get("/events/{event_ref}/stats/summary")
def stats_summary(event_ref: str, session: SessionDep):
    event = get_event(session, event_ref)
    return stats.summary(session, event)


@router.get("/events/{event_ref}/stats/identities")
def stats_identities(event_ref: str, session: SessionDep):
    event = get_event(session, event_ref)
    return stats.identity_breakdown(session, event)


@router.get("/events/{event_ref}/next-session")
def next_session(event_ref: str, session: SessionDep, member_no: str = "", area: str = ""):
    """EVT-04 执行表跳转桩。"""
    from ..ports.evt04 import build_next_session_url

    event = get_event(session, event_ref)
    return {
        "event_code": event.code,
        "url": build_next_session_url(event.code, area, member_no),
        "target": "EVT-04 执行表（桩）",
    }
