"""Check-in, revocation, on-site arrivals, roster export and offline back-fill."""
from __future__ import annotations

from fastapi import APIRouter, File, Form, Query, Response, UploadFile
from sqlalchemy import select

from ..constants import STATUS_LABELS
from ..errors import DomainError
from ..models import Area, Checkin, Event, Participation, Person
from ..ports.authz import allowed, require
from ..schemas import CheckinRequest, OnsiteRequest, RevokeRequest
from ..services import checkin as checkin_service
from ..services import offline, onsite, roster
from ..services.common import get_area, get_event, iso
from .deps import ActorDep, SessionDep

router = APIRouter(prefix="/api/v1", tags=["checkin"])


@router.post("/events/{event_ref}/checkins")
def perform_checkin(
    event_ref: str,
    body: CheckinRequest,
    session: SessionDep,
    actor: ActorDep,
    response: Response = None,  # type: ignore[assignment]
):
    require("checkin.perform", actor)
    event = get_event(session, event_ref)
    payload, status_code = checkin_service.perform_checkin(
        session,
        event,
        body.area or "",
        actor,
        device_id=body.device_id,
        member_no=body.member_no,
        token=body.token,
        source=body.source,
    )
    response.status_code = status_code
    return payload


@router.get("/events/{event_ref}/checkins/lookup")
def lookup(event_ref: str, session: SessionDep, actor: ActorDep, q: str = "", limit: int = Query(default=20, le=50)):
    if not q.strip():
        return {"items": [], "query": q}
    event = get_event(session, event_ref)
    items = checkin_service.lookup(session, event, q, limit=limit)
    return {"query": q, "count": len(items), "items": items}


@router.get("/events/{event_ref}/checkins")
def recent_checkins(event_ref: str, session: SessionDep, actor: ActorDep, limit: int = Query(default=20, le=100)):
    event = get_event(session, event_ref)
    rows = session.execute(
        select(Checkin, Participation, Person, Area)
        .join(Participation, Participation.id == Checkin.participation_id)
        .join(Person, Person.id == Participation.person_id)
        .join(Area, Area.id == Checkin.area_id)
        .where(Checkin.event_id == event.id, Checkin.valid.is_(True))
        .order_by(Checkin.checked_in_at.desc())
        .limit(limit)
    ).all()
    return {
        "items": [
            {
                "checkin_id": str(row[0].id),
                "member_no": row[1].member_no,
                "name": row[2].name,
                "area": row[3].name,
                "checked_in_at": iso(row[0].checked_in_at),
                "source": row[0].source,
            }
            for row in rows
        ]
    }


@router.post("/events/{event_ref}/checkins/{checkin_ref}/revoke")
def revoke(event_ref: str, checkin_ref: str, body: RevokeRequest, session: SessionDep, actor: ActorDep):
    require("checkin.revoke", actor)
    event = get_event(session, event_ref)
    return checkin_service.revoke_checkin(session, event, checkin_ref, actor, body.reason)


@router.post("/events/{event_ref}/onsite-participations")
def onsite_arrival(event_ref: str, body: OnsiteRequest, session: SessionDep, actor: ActorDep, response: Response = None):  # type: ignore[assignment]
    event = get_event(session, event_ref)
    payload, status_code = onsite.create_onsite_participation(session, event, body, actor)
    response.status_code = status_code
    return payload


@router.get("/events/{event_ref}/roster")
def export_roster(
    event_ref: str,
    session: SessionDep,
    actor: ActorDep,
    area: str = "",
    format: str = "csv",
):
    event = get_event(session, event_ref)
    result = roster.export_roster(session, event, actor, area_ref=area or None, export_format=format)
    if format == "json":
        return {
            "columns": result["columns"],
            "rows": result["rows"],
            "row_count": result["row_count"],
            "export_id": result["export_id"],
            "area": result["area"],
        }
    return Response(
        content=result["text"],
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="%s"' % result["file_name"],
            "X-Export-Id": result["export_id"],
            "X-Row-Count": str(result["row_count"]),
        },
    )


@router.post("/events/{event_ref}/offline-batches")
async def upload_offline_batch(
    event_ref: str,
    session: SessionDep,
    actor: ActorDep,
    response: Response,
    file: UploadFile = File(...),
    area: str = Form(...),
):
    require("offline.import", actor)
    event = get_event(session, event_ref)
    target = get_area(session, event, area)
    content = await file.read()
    if not content:
        raise DomainError(422, "empty_file", "补录表为空")
    payload, status_code = offline.import_offline_batch(
        session, event, target, actor, file.filename or "batch.csv", content
    )
    response.status_code = status_code
    return payload


@router.get("/events/{event_ref}/offline-batches")
def list_offline_batches(event_ref: str, session: SessionDep, actor: ActorDep):
    require("offline.import", actor)
    event = get_event(session, event_ref)
    return {"event_code": event.code, "items": offline.list_batches(session, event)}
