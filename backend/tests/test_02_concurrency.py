"""AC2: two check-in desks race for the same person; exactly one arrival survives."""
from __future__ import annotations

import threading

from conftest import headers
from app.db import SessionLocal
from app.models import Checkin, Participation


def test_concurrent_desks_create_one_arrival(client, build_event):
    demo = build_event(
        people=[{"label": "one", "name": "并发选手", "identities": ["contestant"], "status": "confirmed"}],
        rules=[],
    )
    base = "/api/v1/events/%s" % demo.event_code
    workers = 6
    barrier = threading.Barrier(workers)
    results: list = []

    def hit(index: int) -> None:
        area = "CT" if index % 2 == 0 else "COMMON"
        barrier.wait()
        response = client.post(
            base + "/checkins",
            json={"token": demo.token("one"), "area": area, "device_id": "desk-%d" % index},
            headers=headers("volunteer", "vol-%d" % index),
        )
        results.append((response.status_code, response.json()))

    threads = [threading.Thread(target=hit, args=(index,)) for index in range(workers)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    statuses = sorted(status for status, _ in results)
    assert statuses.count(201) == 1, statuses
    assert statuses.count(200) == workers - 1, statuses

    firsts = [payload for status, payload in results if status == 200]
    first_ids = {payload["checkin_id"] for payload in firsts}
    assert len(first_ids) == 1
    winner = next(payload for status, payload in results if status == 201)
    assert firsts[0]["checkin_id"] == winner["checkin_id"]
    assert firsts[0]["first_checkin_at"] == winner["first_checkin_at"]
    assert firsts[0]["first_area"]["name"] == winner["area"]["name"]

    with SessionLocal() as session:
        rows = session.query(Checkin).filter(Checkin.participation_id == Participation.id,
                                             Participation.member_no == demo.member_no("one"),
                                             Checkin.valid.is_(True)).count()
    assert rows == 1
    assert client.get(base + "/attendance").json()["attended"] == 1
