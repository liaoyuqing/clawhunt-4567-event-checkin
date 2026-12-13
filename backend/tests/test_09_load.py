"""AC8: 500 confirmed people, 5 concurrent desks, P95 under 2s and zero duplicate arrivals."""
from __future__ import annotations

import statistics
import threading
import time
import uuid

import pytest

from conftest import headers
from app.db import SessionLocal
from app.models import Area, Event, Participation, ParticipationCredential, Person
from app.ports import links
from scripts.seed import purge

PEOPLE = 500
DESKS = 5
PER_DESK = 40


@pytest.mark.slow
def test_500_people_5_desks_p95(client):
    code = "LOAD-" + uuid.uuid4().hex[:8].upper()
    with SessionLocal() as session:
        event = Event(code=code, name="压测活动", timezone="Asia/Shanghai", venue="压测", created_by="pytest")
        session.add(event)
        session.flush()
        session.add_all(
            [
                Area(event_id=event.id, code="CT", name="选手签到处", created_by="pytest"),
                Area(event_id=event.id, code="COMMON", name="综合签到处", created_by="pytest"),
            ]
        )
        session.flush()
        people = [Person(name="压测%03d" % i, phone="135%08d" % i, created_by="pytest") for i in range(1, PEOPLE + 1)]
        session.add_all(people)
        session.flush()
        parts = [
            Participation(
                event_id=event.id,
                person_id=person.id,
                member_no="L%06d" % index,
                status="confirmed",
                identities=["contestant"],
                source="import",
                created_by="pytest",
            )
            for index, person in enumerate(people, start=1)
        ]
        session.add_all(parts)
        session.flush()
        tokens = []
        for part in parts:
            token = links.new_token()
            tokens.append(token)
            session.add(
                ParticipationCredential(
                    participation_id=part.id,
                    token=token,
                    expires_at=links.default_expiry(72),
                    created_by="pytest",
                )
            )
        session.commit()
        event_id = event.id

    base = "/api/v1/events/%s" % code
    latencies: list = []
    errors: list = []
    lock = threading.Lock()

    def desk(index: int) -> None:
        chunk = tokens[index * PER_DESK : (index + 1) * PER_DESK]
        for token in chunk:
            started = time.perf_counter()
            response = client.post(
                base + "/checkins",
                json={"token": token, "area": "CT" if index % 2 == 0 else "COMMON", "device_id": "desk-%d" % index},
                headers=headers("volunteer", "load-%d" % index),
            )
            elapsed = time.perf_counter() - started
            with lock:
                latencies.append(elapsed)
                if response.status_code != 201:
                    errors.append((response.status_code, response.text[:120]))

    threads = [threading.Thread(target=desk, args=(index,)) for index in range(DESKS)]
    started_at = time.perf_counter()
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    wall = time.perf_counter() - started_at

    ordered = sorted(latencies)
    p95 = ordered[int(len(ordered) * 0.95) - 1]
    print("LOAD people=%d desks=%d requests=%d wall=%.2fs p50=%.3fs p95=%.3fs max=%.3fs errors=%d"
          % (PEOPLE, DESKS, len(ordered), wall, statistics.median(ordered), p95, ordered[-1], len(errors)))

    assert len(ordered) == DESKS * PER_DESK
    assert not errors, errors[:3]
    assert p95 < 2.0

    with SessionLocal() as session:
        from sqlalchemy import func

        from app.models import Checkin

        valid = session.query(func.count(Checkin.id)).filter(Checkin.event_id == event_id, Checkin.valid.is_(True)).scalar()
        distinct = session.query(func.count(func.distinct(Checkin.participation_id))).filter(
            Checkin.event_id == event_id, Checkin.valid.is_(True)
        ).scalar()
        assert valid == distinct == DESKS * PER_DESK
        purge(session, [event_id])
        session.commit()
