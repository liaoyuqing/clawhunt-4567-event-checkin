"""Offline back-fill: idempotent CSV import that never double counts an arrival."""
from __future__ import annotations

import csv
import hashlib
import io
import uuid
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..constants import CHECKIN_OFFLINE, STATUS_CONFIRMED
from ..errors import DomainError
from ..models import (
    Area,
    AuditLog,
    Checkin,
    Event,
    OfflineBatch,
    OfflineBatchRow,
    Participation,
)
from ..ports.authz import Actor
from .common import attendance_count, canonical_participation, get_participation, iso
from .checkin import digest

HEADER_ALIASES: dict[str, tuple[str, ...]] = {
    "member_no": ("记录编号", "参与记录编号", "编号", "member_no", "record_no"),
    "checked": ("勾选", "checked", "check", "是否到场"),
    "original": ("原始到场时间", "到场时间", "original_checked_in_at", "original_time"),
}
TRUE_VALUES = {"1", "true", "yes", "y", "是", "已勾选", "√", "✓"}


def _normalize(name: str) -> str:
    return (name or "").replace("\ufeff", "").strip()


def _column_map(headers: list[str]) -> dict[str, str]:
    mapping: dict[str, str] = {}
    normalized = {_normalize(h): h for h in headers}
    for key, aliases in HEADER_ALIASES.items():
        for alias in aliases:
            if alias in normalized:
                mapping[key] = normalized[alias]
                break
    return mapping


def _decode(content: bytes) -> str:
    for encoding in ("utf-8-sig", "gb18030", "latin-1"):
        try:
            return content.decode(encoding)
        except UnicodeDecodeError:
            continue
    return content.decode("utf-8", errors="replace")


def _parse_time(raw: str, tz_name: str) -> datetime | None:
    value = (raw or "").strip()
    if not value:
        return None
    value = value.replace("/", "-")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
            try:
                parsed = datetime.strptime(value, fmt)
                break
            except ValueError:
                parsed = None
        if parsed is None:
            return None
    if parsed.tzinfo is None:
        try:
            zone = ZoneInfo(tz_name)
        except Exception:  # Windows without the tzdata wheel: fall back to UTC+8
            zone = timezone(timedelta(hours=8))
        parsed = parsed.replace(tzinfo=zone)
    return parsed.astimezone(timezone.utc)


def _row_payload(row: OfflineBatchRow) -> dict:
    return {
        "line_no": row.line_no,
        "member_no": row.member_no,
        "checked": row.checked,
        "original_time": row.original_time,
        "result": row.result,
        "detail": row.detail,
    }


def _summary(batch: OfflineBatch, rows: list[OfflineBatchRow], replayed: bool, event: Event, session: Session) -> dict:
    counts: dict[str, int] = {}
    for row in rows:
        counts[row.result] = counts.get(row.result, 0) + 1
    conflicts = [row for row in rows if row.result == "conflict"]
    return {
        "batch_id": str(batch.id),
        "replayed": replayed,
        "file_name": batch.file_name,
        "file_sha256": batch.file_sha256,
        "operator_id": batch.operator_id,
        "row_count": batch.row_count,
        "added": counts.get("added", 0),
        "conflict": len(conflicts),
        "not_found": counts.get("not_found", 0),
        "status_mismatch": counts.get("status_mismatch", 0),
        "invalid_time": counts.get("invalid_time", 0),
        "unchecked": counts.get("unchecked", 0),
        "total_rows": len(rows),
        "attendance_count": attendance_count(session, event.id),
        "conflict_rows": [_row_payload(row) for row in conflicts],
        "rows": [_row_payload(row) for row in rows],
    }


def import_offline_batch(
    session: Session,
    event: Event,
    area: Area,
    actor: Actor,
    file_name: str,
    content: bytes,
) -> tuple[dict, int]:
    sha = hashlib.sha256(content).hexdigest()
    existing = session.scalar(
        select(OfflineBatch).where(
            OfflineBatch.event_id == event.id,
            OfflineBatch.area_id == area.id,
            OfflineBatch.file_sha256 == sha,
            OfflineBatch.deleted_at.is_(None),
        )
    )
    if existing is not None:
        rows = list(
            session.scalars(
                select(OfflineBatchRow)
                .where(OfflineBatchRow.batch_id == existing.id)
                .order_by(OfflineBatchRow.line_no.asc())
            ).all()
        )
        summary = _summary(existing, rows, True, event, session)
        # A replay adds nobody this round: keep the original count for the audit view.
        summary["original_added"] = summary["added"]
        summary["added"] = 0
        return summary, 200

    text = _decode(content)
    reader = csv.reader(io.StringIO(text))
    table = [row for row in reader if any((cell or "").strip() for cell in row)]
    if not table:
        raise DomainError(422, "empty_file", "补录表没有数据行")
    mapping = _column_map(table[0])
    if "member_no" not in mapping:
        raise DomainError(422, "missing_column", "补录表缺少「记录编号」列")

    indexes = {key: table[0].index(value) for key, value in mapping.items()}

    batch = OfflineBatch(
        event_id=event.id,
        area_id=area.id,
        file_sha256=sha,
        file_name=file_name[:160],
        operator_id=actor.label,
        row_count=len(table) - 1,
        added_count=0,
        summary={},
        created_by=actor.label,
    )
    session.add(batch)
    session.flush()

    rows: list[OfflineBatchRow] = []
    added = 0
    for offset, raw in enumerate(table[1:], start=2):
        def cell(key: str) -> str:
            index = indexes.get(key)
            if index is None or index >= len(raw):
                return ""
            return (raw[index] or "").strip()

        member_no = cell("member_no")
        checked = cell("checked").lower() in TRUE_VALUES
        original_raw = cell("original")
        row = OfflineBatchRow(
            batch_id=batch.id,
            line_no=offset,
            member_no=member_no,
            checked=checked,
            original_time=original_raw,
            result="unchecked",
            detail={},
            created_by=actor.label,
        )
        if not checked:
            rows.append(row)
            session.add(row)
            continue
        if not member_no:
            row.result = "not_found"
            row.detail = {"reason": "empty_member_no"}
            rows.append(row)
            session.add(row)
            continue
        try:
            participation = canonical_participation(session, get_participation(session, event.id, member_no))
        except DomainError:
            row.result = "not_found"
            row.detail = {"reason": "record_missing"}
            rows.append(row)
            session.add(row)
            continue
        if participation.status != STATUS_CONFIRMED:
            row.result = "status_mismatch"
            row.detail = {"status": participation.status}
            rows.append(row)
            session.add(row)
            continue
        original_at = _parse_time(original_raw, event.timezone)
        if original_at is None:
            row.result = "invalid_time"
            row.detail = {"raw": original_raw}
            rows.append(row)
            session.add(row)
            continue
        live = session.scalar(
            select(Checkin).where(Checkin.participation_id == participation.id, Checkin.valid.is_(True))
        )
        if live is not None:
            live_area = session.get(Area, live.area_id)
            row.result = "conflict"
            row.detail = {
                "first_checkin_at": iso(live.checked_in_at),
                "first_area": live_area.name if live_area else None,
                "first_source": live.source,
            }
            rows.append(row)
            session.add(row)
            continue
        session.add(
            Checkin(
                event_id=event.id,
                participation_id=participation.id,
                area_id=area.id,
                source=CHECKIN_OFFLINE,
                checked_in_at=original_at,
                original_checked_in_at=original_at,
                recorded_at=datetime.now(timezone.utc),
                operator_id=actor.label,
                device_id="offline-import",
                credential_digest=digest(member_no),
                valid=True,
                created_by=actor.label,
            )
        )
        session.flush()
        row.result = "added"
        row.detail = {"checked_in_at": iso(original_at), "participation_no": participation.member_no}
        rows.append(row)
        session.add(row)
        added += 1

    batch.added_count = added
    batch.summary = {
        "added": added,
        "conflict": sum(1 for row in rows if row.result == "conflict"),
        "not_found": sum(1 for row in rows if row.result == "not_found"),
        "status_mismatch": sum(1 for row in rows if row.result == "status_mismatch"),
        "invalid_time": sum(1 for row in rows if row.result == "invalid_time"),
        "unchecked": sum(1 for row in rows if row.result == "unchecked"),
        "row_count": len(rows),
    }
    session.add(
        AuditLog(
            event_id=event.id,
            actor_id=actor.label,
            action="offline.import",
            target_type="offline_batch",
            target_id=str(batch.id),
            detail=dict(batch.summary, file_sha256=sha, area=area.name),
            created_by=actor.label,
        )
    )
    session.commit()

    for row in rows:
        session.refresh(row)
    return _summary(batch, rows, False, event, session), 201


def list_batches(session: Session, event: Event) -> list[dict]:
    batches = session.scalars(
        select(OfflineBatch)
        .where(OfflineBatch.event_id == event.id, OfflineBatch.deleted_at.is_(None))
        .order_by(OfflineBatch.created_at.desc())
    ).all()
    out = []
    for batch in batches:
        area = session.get(Area, batch.area_id)
        out.append(
            {
                "batch_id": str(batch.id),
                "file_name": batch.file_name,
                "file_sha256": batch.file_sha256,
                "operator_id": batch.operator_id,
                "area": area.name if area else "",
                "row_count": batch.row_count,
                "added_count": batch.added_count,
                "summary": batch.summary,
                "created_at": iso(batch.created_at),
            }
        )
    return out
