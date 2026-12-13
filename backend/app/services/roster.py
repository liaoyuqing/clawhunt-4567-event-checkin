"""Dispatch roster export: minimum fields, permission first, audit always."""
from __future__ import annotations

import csv
import io
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..constants import STATUS_CONFIRMED
from ..errors import PermissionDenied
from ..models import Area, AuditLog, Event, ExportRecord, Participation, Person
from ..ports.authz import Actor, allowed
from .common import effective_identity, identity_labels, status_label

COLUMNS = ("参与记录编号", "姓名", "身份", "签到处", "状态", "勾选")


def _rows(session: Session, event: Event, area: Area | None) -> list[list[str]]:
    stmt = (
        select(Participation)
        .where(
            Participation.event_id == event.id,
            Participation.deleted_at.is_(None),
            Participation.status == STATUS_CONFIRMED,
        )
        .order_by(Participation.member_no.asc())
    )
    out: list[list[str]] = []
    for participation in session.scalars(stmt).all():
        decision = effective_identity(session, event.id, participation)
        if area is not None:
            if decision.area_id is not None and decision.area_id != area.id:
                continue
            if decision.area_id is None and area.code not in ("", None):
                # No rule for this identity: fall through only when the event has no rules at all.
                if decision.configured or decision.area_id is not None:
                    continue
        person = session.get(Person, participation.person_id)
        out.append(
            [
                participation.member_no,
                person.name if person else "",
                "/".join(identity_labels(participation.identities)),
                decision.area_name or (area.name if area else ""),
                status_label(participation.status),
                "",
            ]
        )
    return out


def export_roster(
    session: Session, event: Event, actor: Actor, area_ref: str | None = None, export_format: str = "csv"
) -> dict:
    area = None
    if area_ref:
        from .common import get_area

        area = get_area(session, event, area_ref)

    if not allowed("roster.export", actor):
        session.add(
            AuditLog(
                event_id=event.id,
                actor_id=actor.label,
                action="roster.export.denied",
                target_type="event",
                target_id=str(event.id),
                detail={"area": area.name if area else None, "role": actor.role},
                created_by=actor.label,
            )
        )
        session.commit()
        raise PermissionDenied("roster.export", actor.actor_id, actor.role, "没有导出分流名单的权限")

    rows = _rows(session, event, area)
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(COLUMNS)
    writer.writerows(rows)
    text = "\ufeff" + buffer.getvalue()

    record = ExportRecord(
        event_id=event.id,
        area_id=area.id if area else None,
        operator_id=actor.label,
        row_count=len(rows),
        export_format=export_format,
        created_by=actor.label,
    )
    session.add(record)
    session.flush()
    session.add(
        AuditLog(
            event_id=event.id,
            actor_id=actor.label,
            action="roster.export",
            target_type="export_record",
            target_id=str(record.id),
            detail={"row_count": len(rows), "area": area.name if area else None, "columns": list(COLUMNS)},
            created_by=actor.label,
        )
    )
    session.commit()
    return {
        "text": text,
        "rows": rows,
        "columns": list(COLUMNS),
        "row_count": len(rows),
        "export_id": str(record.id),
        "area": {"id": str(area.id), "name": area.name} if area else None,
        "file_name": "roster-%s-%s.csv" % (event.code, area.code if area else "all"),
    }
