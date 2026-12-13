"""Seed the demo event and the 500 person load-test event.

Run:  .venv/Scripts/python.exe scripts/seed.py [--load-count 500]
Writes docs/checks/seed.json so the tests, the screenshots and locust all read the same tokens.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from sqlalchemy import delete, select, text  # noqa: E402

from app.config import settings  # noqa: E402
from app.constants import (  # noqa: E402
    CHECKIN_ONLINE,
    IDENTITY_AUDIENCE,
    IDENTITY_CONTESTANT,
    IDENTITY_GUEST,
    IDENTITY_STAFF,
    IDENTITY_VOLUNTEER,
    STATUS_CANCELLED,
    STATUS_CONFIRMED,
    STATUS_PENDING,
    STATUS_REJECTED,
)
from app.db import SessionLocal, engine  # noqa: E402
from app.models import (  # noqa: E402
    Area,
    AuditLog,
    Checkin,
    CheckinAreaRule,
    CheckinAttempt,
    DuplicateCandidate,
    Event,
    ExportRecord,
    MergeLog,
    OfflineBatch,
    OfflineBatchRow,
    Participation,
    ParticipationCredential,
    Person,
)
from app.ports import links  # noqa: E402
from app.ports.authz import Actor  # noqa: E402

DEMO_CODE = "EVT-2026-DEMO"
LOAD_CODE = "EVT-2026-LOAD"
ACTOR = Actor(actor_id="seed", role="admin")
OUT = ROOT.parent / "docs" / "checks" / "seed.json"


def purge(session, event_ids: list):
    if not event_ids:
        return
    batches = [row[0] for row in session.execute(select(OfflineBatch.id).where(OfflineBatch.event_id.in_(event_ids)))]
    if batches:
        session.execute(delete(OfflineBatchRow).where(OfflineBatchRow.batch_id.in_(batches)))
    parts = [row[0] for row in session.execute(select(Participation.id).where(Participation.event_id.in_(event_ids)))]
    if parts:
        session.execute(delete(ParticipationCredential).where(ParticipationCredential.participation_id.in_(parts)))
        session.execute(delete(Checkin).where(Checkin.participation_id.in_(parts)))
        session.execute(delete(CheckinAttempt).where(CheckinAttempt.participation_id.in_(parts)))
        session.execute(delete(DuplicateCandidate).where(DuplicateCandidate.event_id.in_(event_ids)))
        session.execute(delete(MergeLog).where(MergeLog.event_id.in_(event_ids)))
        session.execute(delete(Participation).where(Participation.id.in_(parts)))
    session.execute(delete(CheckinAttempt).where(CheckinAttempt.event_id.in_(event_ids)))
    session.execute(delete(OfflineBatch).where(OfflineBatch.event_id.in_(event_ids)))
    session.execute(delete(ExportRecord).where(ExportRecord.event_id.in_(event_ids)))
    session.execute(delete(CheckinAreaRule).where(CheckinAreaRule.event_id.in_(event_ids)))
    session.execute(delete(Area).where(Area.event_id.in_(event_ids)))
    session.execute(delete(AuditLog).where(AuditLog.event_id.in_(event_ids)))
    session.execute(delete(Participation).where(Participation.event_id.in_(event_ids)))
    session.execute(delete(Event).where(Event.id.in_(event_ids)))


def make_person(session, name: str, phone: str, email: str = "", alias=None) -> Person:
    person = Person(name=name, phone=phone, email=email, alias_of=alias, created_by=ACTOR.label)
    session.add(person)
    session.flush()
    return person


def make_participation(session, event, person, identities, status, source="import", staff_excluded=False, note=""):
    row = Participation(
        event_id=event.id,
        person_id=person.id,
        status=status,
        identities=list(identities),
        source=source,
        staff_excluded=staff_excluded,
        note=note,
        created_by=ACTOR.label,
    )
    session.add(row)
    session.flush()
    session.refresh(row)
    return row


def token_for(session, event, participation) -> str:
    """Create the credential row without committing: one commit for the whole seed keeps it fast."""
    token = links.new_token()
    session.add(
        ParticipationCredential(
            participation_id=participation.id,
            token=token,
            expires_at=links.default_expiry(72),
            created_by=ACTOR.label,
        )
    )
    return token


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--load-count", type=int, default=500)
    args = parser.parse_args()

    with SessionLocal() as session:
        session.execute(text('SET search_path TO "%s"' % settings.db_schema))
        existing = list(session.scalars(select(Event).where(Event.code.in_([DEMO_CODE, LOAD_CODE]))))
        purge(session, [e.id for e in existing])
        session.execute(delete(Person).where(Person.phone.like("1390000%") | Person.phone.like("1380000%")))
        session.commit()

        demo = Event(code=DEMO_CODE, name="2026 城市电竞嘉年华 · 现场签到", timezone="Asia/Shanghai",
                     venue="滨江会展中心 B 馆", starts_at=datetime(2026, 12, 20, 9, 0, tzinfo=timezone.utc),
                     created_by=ACTOR.label)
        load = Event(code=LOAD_CODE, name="压测活动 · 500 人分流签到", timezone="Asia/Shanghai",
                     venue="压测环境", starts_at=datetime(2026, 12, 21, 1, 0, tzinfo=timezone.utc),
                     created_by=ACTOR.label)
        session.add_all([demo, load])
        session.flush()

        areas = {}
        for code, name in [
            ("CONTESTANT", "选手签到处"),
            ("GUEST", "嘉宾签到处"),
            ("COMMON", "综合签到处"),
        ]:
            area = Area(event_id=demo.id, code=code, name=name, created_by=ACTOR.label)
            session.add(area)
            areas[code] = area
        load_area = Area(event_id=load.id, code="LOAD", name="压测签到处", created_by=ACTOR.label)
        session.add(load_area)
        session.flush()

        session.add_all([
            CheckinAreaRule(event_id=demo.id, identity=IDENTITY_CONTESTANT, area_id=areas["CONTESTANT"].id, priority=10, created_by=ACTOR.label),
            CheckinAreaRule(event_id=demo.id, identity=IDENTITY_GUEST, area_id=areas["GUEST"].id, priority=20, created_by=ACTOR.label),
            CheckinAreaRule(event_id=demo.id, identity=IDENTITY_AUDIENCE, area_id=areas["COMMON"].id, priority=30, created_by=ACTOR.label),
            CheckinAreaRule(event_id=demo.id, identity=IDENTITY_VOLUNTEER, area_id=areas["COMMON"].id, priority=40, created_by=ACTOR.label),
        ])

        people = [
            ("张伟", "13900000001", [IDENTITY_CONTESTANT, IDENTITY_GUEST], STATUS_CONFIRMED, False),
            ("李娜", "13900000002", [IDENTITY_CONTESTANT], STATUS_CONFIRMED, False),
            ("王芳", "13900000003", [IDENTITY_GUEST], STATUS_CONFIRMED, False),
            ("刘洋", "13900000004", [IDENTITY_AUDIENCE], STATUS_PENDING, False),
            ("陈静", "13900000005", [IDENTITY_CONTESTANT], STATUS_PENDING, False),
            ("赵磊", "13900000006", [IDENTITY_CONTESTANT], STATUS_REJECTED, False),
            ("孙悦", "13900000007", [IDENTITY_GUEST], STATUS_CANCELLED, False),
            ("周杰", "13900000008", [IDENTITY_STAFF], STATUS_CONFIRMED, True),
            ("吴敏", "13900000009", [IDENTITY_CONTESTANT], STATUS_CONFIRMED, False),
            ("郑爽", "13900000010", [IDENTITY_GUEST], STATUS_CONFIRMED, False),
            ("冯伟", "13900000011", [IDENTITY_CONTESTANT], STATUS_CONFIRMED, False),
            ("何丽", "13900000012", [IDENTITY_AUDIENCE], STATUS_CONFIRMED, False),
            ("许强", "13900000013", [IDENTITY_VOLUNTEER], STATUS_CONFIRMED, False),
            ("邓超", "13900000014", [IDENTITY_CONTESTANT], STATUS_CONFIRMED, False),
            ("曾毅", "13900000015", [IDENTITY_GUEST], STATUS_CONFIRMED, False),
            ("彭飞", "13900000016", [IDENTITY_CONTESTANT, IDENTITY_VOLUNTEER], STATUS_CONFIRMED, False),
            ("苏晴", "13900000017", [IDENTITY_AUDIENCE], STATUS_CONFIRMED, False),
            ("韩雪", "13900000018", [IDENTITY_CONTESTANT], STATUS_CONFIRMED, False),
        ]
        samples = []
        for name, phone, identities, status, excluded in people:
            person = make_person(session, name, phone)
            part = make_participation(session, demo, person, identities, status, staff_excluded=excluded)
            token = token_for(session, demo, part)
            samples.append({
                "name": name, "phone": phone, "member_no": part.member_no, "token": token,
                "identities": identities, "status": status, "staff_excluded": excluded,
            })
        session.flush()

        # 吴敏 already checked in on the contestant desk, so the duplicate path can be shown live.
        wu = next(s for s in samples if s["name"] == "吴敏")
        wu_part = session.scalar(select(Participation).where(Participation.member_no == wu["member_no"]))
        session.add(Checkin(event_id=demo.id, participation_id=wu_part.id, area_id=areas["CONTESTANT"].id,
                            source=CHECKIN_ONLINE, checked_in_at=datetime(2026, 12, 20, 1, 12, tzinfo=timezone.utc),
                            recorded_at=datetime(2026, 12, 20, 1, 12, tzinfo=timezone.utc),
                            operator_id="volunteer-01", device_id="desk-A-01", valid=True, created_by=ACTOR.label))

        # A suspected duplicate for 张伟 (same name, different phone) kept on purpose for the merge workflow.
        dup_person = make_person(session, "张伟", "13900000099")
        dup_part = make_participation(session, demo, dup_person, [IDENTITY_CONTESTANT], STATUS_PENDING)
        zhang = next(s for s in samples if s["name"] == "张伟")
        zhang_part = session.scalar(select(Participation).where(Participation.member_no == zhang["member_no"]))
        session.add(DuplicateCandidate(event_id=demo.id, left_participation_id=zhang_part.id,
                                       right_participation_id=dup_part.id, reason="same_name_phone_tail",
                                       status="open", created_by=ACTOR.label))

        # Expired credential and a credential belonging to another event, for the negative paths.
        expired_token = token_for(session, demo, wu_part)
        session.flush()
        expired = session.scalar(select(ParticipationCredential).where(ParticipationCredential.token == expired_token))
        expired.expires_at = datetime.now(timezone.utc) - timedelta(hours=2)

        # Bulk path: three round trips for the whole load event instead of four per person.
        load_people = []
        for index in range(1, args.load_count + 1):
            load_people.append(
                Person(name="压测选手%03d" % index, phone="1380000%04d" % index, created_by=ACTOR.label)
            )
        session.add_all(load_people)
        session.flush()
        load_parts = []
        for index, person in enumerate(load_people, start=1):
            load_parts.append(
                Participation(
                    event_id=load.id,
                    person_id=person.id,
                    member_no="L%06d" % index,
                    status=STATUS_CONFIRMED,
                    identities=[IDENTITY_CONTESTANT],
                    source="import",
                    created_by=ACTOR.label,
                )
            )
        session.add_all(load_parts)
        session.flush()
        load_samples = []
        for index, part in enumerate(load_parts, start=1):
            token = links.new_token()
            session.add(
                ParticipationCredential(
                    participation_id=part.id,
                    token=token,
                    expires_at=links.default_expiry(72),
                    created_by=ACTOR.label,
                )
            )
            load_samples.append({"name": "压测选手%03d" % index, "member_no": part.member_no, "token": token})

        session.commit()

        manifest = {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "demo": {
                "event_code": DEMO_CODE,
                "event_name": demo.name,
                "areas": {code: area.code for code, area in areas.items()},
                "samples": samples,
                "already_checked_in": wu["name"],
                "expired_token": expired_token,
                "duplicate_pair": [zhang["member_no"], dup_part.member_no],
            },
            "load": {
                "event_code": LOAD_CODE,
                "area_code": load_area.code,
                "count": len(load_samples),
                "tokens": load_samples,
                "other_event_token": load_samples[0]["token"],
            },
        }
        OUT.parent.mkdir(parents=True, exist_ok=True)
        OUT.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        print("SEED OK demo=%s load=%s people=%d -> %s" % (DEMO_CODE, LOAD_CODE, len(samples) + 1, OUT))


if __name__ == "__main__":
    main()
