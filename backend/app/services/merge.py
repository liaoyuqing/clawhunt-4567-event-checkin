"""Manual merge of two candidate participations into one record that keeps every identity."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..constants import STATUS_CONFIRMED
from ..errors import DomainError
from ..models import AuditLog, Checkin, DuplicateCandidate, Event, MergeLog, Participation, Person
from ..ports.authz import Actor
from .common import identity_labels, iso


def merge_participations(
    session: Session,
    event: Event,
    canonical_ref: str,
    merged_refs: list[str],
    actor: Actor,
    note: str = "",
) -> dict:
    from .common import canonical_participation, get_participation

    canonical = canonical_participation(session, get_participation(session, event.id, canonical_ref))
    if not merged_refs:
        raise DomainError(422, "missing_merged_ids", "需要至少一条被合并的记录")
    merged: list[Participation] = []
    for ref in merged_refs:
        row = get_participation(session, event.id, ref)
        row = canonical_participation(session, row)
        if row.id == canonical.id:
            raise DomainError(422, "same_record", "不能把记录合并到它自己")
        if row.deleted_at is not None:
            continue
        merged.append(row)
    if not merged:
        raise DomainError(409, "nothing_to_merge", "没有可合并的记录")

    identities = list(canonical.identities or [])
    for row in merged:
        for identity in row.identities or []:
            if identity not in identities:
                identities.append(identity)
    canonical.identities = identities
    canonical.updated_at = datetime.now(timezone.utc)

    canonical_valid = session.scalar(
        select(Checkin).where(Checkin.participation_id == canonical.id, Checkin.valid.is_(True))
    )
    for row in merged:
        source_valid = session.scalar(
            select(Checkin).where(Checkin.participation_id == row.id, Checkin.valid.is_(True))
        )
        if source_valid is not None:
            if canonical_valid is None:
                source_valid.participation_id = canonical.id
                canonical_valid = source_valid
            else:
                source_valid.valid = False
                source_valid.revoked_at = datetime.now(timezone.utc)
                source_valid.revoked_by = actor.label
                source_valid.revoke_reason = "合并去重"
        person = session.get(Person, row.person_id)
        if person is not None and person.id != canonical.person_id and person.alias_of is None:
            person.alias_of = canonical.person_id
        row.deleted_at = datetime.now(timezone.utc)
        row.merged_into_id = canonical.id

    session.add(
        MergeLog(
            event_id=event.id,
            canonical_participation_id=canonical.id,
            merged_ids=[str(row.id) for row in merged],
            identities_after=identities,
            confirmed_by=actor.label,
            note=note,
            created_by=actor.label,
        )
    )

    candidate_ids = {canonical.id, *[row.id for row in merged]}
    for candidate in session.scalars(
        select(DuplicateCandidate).where(
            DuplicateCandidate.event_id == event.id, DuplicateCandidate.status == "open"
        )
    ).all():
        if {
            candidate.left_participation_id,
            candidate.right_participation_id,
        }.issubset(candidate_ids):
            candidate.status = "merged"

    session.add(
        AuditLog(
            event_id=event.id,
            actor_id=actor.label,
            action="participation.merge",
            target_type="participation",
            target_id=str(canonical.id),
            detail={"merged": [row.member_no for row in merged], "identities": identities, "note": note},
            created_by=actor.label,
        )
    )
    session.commit()

    return {
        "canonical": {
            "id": str(canonical.id),
            "member_no": canonical.member_no,
            "identities": canonical.identities,
            "identities_labels": identity_labels(canonical.identities),
            "status": canonical.status,
        },
        "merged": [
            {"id": str(row.id), "member_no": row.member_no, "identities": row.identities}
            for row in merged
        ],
        "merged_at": iso(datetime.now(timezone.utc)),
        "confirmed_by": actor.label,
        "single_participation_for_event": True,
        "still_checked_in": STATUS_CONFIRMED == canonical.status and canonical_valid is not None,
    }
