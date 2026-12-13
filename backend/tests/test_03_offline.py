"""AC3: offline back-fill is idempotent, keeps the original time, and reports conflicts."""
from __future__ import annotations

from datetime import datetime, timezone

from conftest import headers
from app.db import SessionLocal
from app.models import Checkin, OfflineBatch, Person


CSV_HEADER = "记录编号,勾选,原始到场时间\n"


def test_offline_import_is_idempotent(client, build_event):
    demo = build_event(
        people=[
            {"label": "offline", "name": "补录甲", "identities": ["contestant"], "status": "confirmed"},
            {"label": "online", "name": "在线乙", "identities": ["contestant"], "status": "confirmed"},
            {"label": "pending", "name": "待审丙", "identities": ["contestant"], "status": "pending"},
        ],
        rules=[("contestant", "CT", 10)],
    )
    base = "/api/v1/events/%s" % demo.event_code
    online = client.post(base + "/checkins", json={"token": demo.token("online"), "device_id": "desk-1"}, headers=headers("owner"))
    assert online.status_code == 201

    rows = [
        demo.member_no("offline") + ",1,2026-12-20 09:30",
        demo.member_no("online") + ",1,2026-12-20 09:40",
        demo.member_no("pending") + ",1,2026-12-20 09:50",
        "P999999,1,2026-12-20 09:55",
        demo.member_no("offline") + ",0,2026-12-20 10:00",
    ]
    content = (CSV_HEADER + "\n".join(rows) + "\n").encode("utf-8-sig")

    with SessionLocal() as session:
        people_before = session.query(Person).count()

    first = client.post(
        base + "/offline-batches",
        files={"file": ("backfill.csv", content, "text/csv")},
        data={"area": "CT"},
        headers=headers("leader", "leader-1"),
    )
    assert first.status_code == 201, first.text
    summary = first.json()
    assert summary["added"] == 1
    assert summary["conflict"] == 1
    assert summary["status_mismatch"] == 1
    assert summary["not_found"] == 1
    assert summary["unchecked"] == 1
    assert summary["operator_id"] == "leader:leader-1"
    conflict = summary["conflict_rows"][0]
    assert conflict["member_no"] == demo.member_no("online")
    assert conflict["detail"]["first_area"] == "选手签到处"

    second = client.post(
        base + "/offline-batches",
        files={"file": ("backfill.csv", content, "text/csv")},
        data={"area": "CT"},
        headers=headers("leader", "leader-1"),
    )
    assert second.status_code == 200, second.text
    assert second.json()["replayed"] is True
    assert second.json()["added"] == 0

    with SessionLocal() as session:
        assert session.query(Person).count() == people_before
        assert session.query(OfflineBatch).filter(OfflineBatch.event_id.isnot(None)).count() >= 1
        checkin = (
            session.query(Checkin)
            .filter(Checkin.valid.is_(True), Checkin.source == "offline")
            .order_by(Checkin.created_at.desc())
            .first()
        )
        assert checkin is not None
        assert checkin.operator_id == "leader:leader-1"
        assert checkin.original_checked_in_at is not None
        original = checkin.original_checked_in_at
        if original.tzinfo is None:
            original = original.replace(tzinfo=timezone.utc)
        assert original == datetime(2026, 12, 20, 1, 30, tzinfo=timezone.utc)

    assert client.get(base + "/attendance").json()["attended"] == 2
    batches = client.get(base + "/offline-batches", headers=headers("leader")).json()
    assert len(batches["items"]) == 1
