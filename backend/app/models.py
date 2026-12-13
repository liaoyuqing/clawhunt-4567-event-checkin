"""ORM model for the participation / check-in bounded context.

Every business table carries id, created_at, created_by, updated_at, deleted_at and
an event_id where the entity is event scoped, per the EVT-10 baseline convention.
"""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


def new_uuid() -> uuid.UUID:
    return uuid.uuid4()


class TimestampMixin:
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=new_uuid)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    created_by: Mapped[str] = mapped_column(String(64), nullable=False, default="system")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Event(TimestampMixin, Base):
    __tablename__ = "event"
    __table_args__ = (UniqueConstraint("code", name="uq_event_code"),)

    code: Mapped[str] = mapped_column(String(32), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    timezone: Mapped[str] = mapped_column(String(64), nullable=False, server_default="Asia/Shanghai")
    venue: Mapped[str] = mapped_column(String(160), nullable=False, server_default="")
    starts_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Area(TimestampMixin, Base):
    __tablename__ = "area"
    __table_args__ = (
        UniqueConstraint("event_id", "code", name="uq_area_event_code"),
        Index("ix_area_event", "event_id"),
    )

    event_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("event.id"), nullable=False)
    code: Mapped[str] = mapped_column(String(32), nullable=False)
    name: Mapped[str] = mapped_column(String(96), nullable=False)
    kind: Mapped[str] = mapped_column(String(32), nullable=False, server_default="checkin")


class Person(TimestampMixin, Base):
    __tablename__ = "person"

    name: Mapped[str] = mapped_column(String(96), nullable=False)
    phone: Mapped[str] = mapped_column(String(32), nullable=False, server_default="")
    email: Mapped[str] = mapped_column(String(160), nullable=False, server_default="")
    alias_of: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("person.id"), nullable=True
    )


class Participation(TimestampMixin, Base):
    """One row per (event, person); identity tags may overlap freely."""

    __tablename__ = "participation"
    __table_args__ = (
        UniqueConstraint("event_id", "person_id", name="uq_participation_event_person"),
        UniqueConstraint("event_id", "member_no", name="uq_participation_event_member_no"),
        Index("ix_participation_event_status", "event_id", "status"),
    )

    event_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("event.id"), nullable=False)
    person_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("person.id"), nullable=False)
    member_no: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        server_default=text("'P' || lpad(nextval('participation_no_seq')::text, 6, '0')"),
    )
    status: Mapped[str] = mapped_column(String(16), nullable=False, server_default="pending")
    identities: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, default=list, server_default=text("'[]'::jsonb")
    )
    source: Mapped[str] = mapped_column(String(16), nullable=False, server_default="import")
    staff_excluded: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    note: Mapped[str] = mapped_column(Text, nullable=False, server_default="")
    merged_into_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("participation.id"), nullable=True
    )


class ParticipationCredential(TimestampMixin, Base):
    __tablename__ = "participation_credential"
    __table_args__ = (UniqueConstraint("token", name="uq_credential_token"),)

    participation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("participation.id"), nullable=False
    )
    token: Mapped[str] = mapped_column(String(96), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class MergeLog(TimestampMixin, Base):
    __tablename__ = "merge_log"

    event_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("event.id"), nullable=False)
    canonical_participation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("participation.id"), nullable=False
    )
    merged_ids: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    identities_after: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    confirmed_by: Mapped[str] = mapped_column(String(64), nullable=False)
    note: Mapped[str] = mapped_column(Text, nullable=False, server_default="")


class DuplicateCandidate(TimestampMixin, Base):
    __tablename__ = "duplicate_candidate"
    __table_args__ = (Index("ix_duplicate_event_status", "event_id", "status"),)

    event_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("event.id"), nullable=False)
    left_participation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("participation.id"), nullable=False
    )
    right_participation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("participation.id"), nullable=False
    )
    reason: Mapped[str] = mapped_column(String(64), nullable=False, server_default="same_name_phone_tail")
    status: Mapped[str] = mapped_column(String(16), nullable=False, server_default="open")


class CheckinAreaRule(TimestampMixin, Base):
    __tablename__ = "checkin_area_rule"
    __table_args__ = (UniqueConstraint("event_id", "identity", name="uq_rule_event_identity"),)

    event_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("event.id"), nullable=False)
    identity: Mapped[str] = mapped_column(String(32), nullable=False)
    area_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("area.id"), nullable=False)
    priority: Mapped[int] = mapped_column(Integer, nullable=False, server_default="100")


class Checkin(TimestampMixin, Base):
    __tablename__ = "checkin"
    __table_args__ = (
        Index(
            "uq_checkin_valid_participation",
            "participation_id",
            unique=True,
            postgresql_where=text("valid"),
        ),
        Index("ix_checkin_event_valid", "event_id", "valid"),
    )

    event_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("event.id"), nullable=False)
    participation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("participation.id"), nullable=False
    )
    area_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("area.id"), nullable=False)
    source: Mapped[str] = mapped_column(String(16), nullable=False, server_default="online")
    checked_in_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    original_checked_in_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    operator_id: Mapped[str] = mapped_column(String(64), nullable=False, server_default="")
    device_id: Mapped[str] = mapped_column(String(64), nullable=False, server_default="")
    credential_digest: Mapped[str] = mapped_column(String(64), nullable=False, server_default="")
    valid: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    revoke_reason: Mapped[str | None] = mapped_column(Text, nullable=True)


class CheckinAttempt(TimestampMixin, Base):
    __tablename__ = "checkin_attempt"
    __table_args__ = (Index("ix_attempt_event_created", "event_id", "created_at"),)

    event_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("event.id"), nullable=False)
    participation_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("participation.id"), nullable=True
    )
    area_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("area.id"), nullable=True)
    code: Mapped[str] = mapped_column(String(40), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False, server_default="")
    credential_digest: Mapped[str] = mapped_column(String(64), nullable=False, server_default="")
    device_id: Mapped[str] = mapped_column(String(64), nullable=False, server_default="")


class OfflineBatch(TimestampMixin, Base):
    __tablename__ = "offline_batch"
    __table_args__ = (
        UniqueConstraint("event_id", "area_id", "file_sha256", name="uq_offline_batch_file"),
    )

    event_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("event.id"), nullable=False)
    area_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("area.id"), nullable=False)
    file_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    file_name: Mapped[str] = mapped_column(String(160), nullable=False, server_default="")
    operator_id: Mapped[str] = mapped_column(String(64), nullable=False)
    row_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    added_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    summary: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb"))


class OfflineBatchRow(TimestampMixin, Base):
    __tablename__ = "offline_batch_row"

    batch_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("offline_batch.id"), nullable=False
    )
    line_no: Mapped[int] = mapped_column(Integer, nullable=False)
    member_no: Mapped[str] = mapped_column(String(32), nullable=False, server_default="")
    checked: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    original_time: Mapped[str] = mapped_column(String(64), nullable=False, server_default="")
    result: Mapped[str] = mapped_column(String(32), nullable=False)
    detail: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb"))


class ExportRecord(TimestampMixin, Base):
    __tablename__ = "export_record"

    event_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("event.id"), nullable=False)
    area_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("area.id"), nullable=True)
    operator_id: Mapped[str] = mapped_column(String(64), nullable=False)
    row_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    export_format: Mapped[str] = mapped_column(String(16), nullable=False, server_default="csv")


class AuditLog(TimestampMixin, Base):
    __tablename__ = "audit_log"

    event_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("event.id"), nullable=True
    )
    actor_id: Mapped[str] = mapped_column(String(64), nullable=False)
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    target_type: Mapped[str] = mapped_column(String(32), nullable=False)
    target_id: Mapped[str] = mapped_column(String(64), nullable=False, server_default="")
    detail: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb"))