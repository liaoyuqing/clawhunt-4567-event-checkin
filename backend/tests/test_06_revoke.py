"""AC6: revocation needs a reason, keeps the original row and updates the count."""
from __future__ import annotations

import uuid

from conftest import headers
from app.db import SessionLocal
from app.models import AuditLog, Checkin


def test_revoke_requires_reason_and_keeps_history(client, build_event):
    demo = build_event(
        people=[{"label": "one", "name": "撤销庚", "identities": ["contestant"], "status": "confirmed"}],
        rules=[("contestant", "CT", 10)],
    )
    base = "/api/v1/events/%s" % demo.event_code
    checked = client.post(base + "/checkins", json={"token": demo.token("one")}, headers=headers("leader", "leader-1"))
    assert checked.status_code == 201
    checkin_id = checked.json()["checkin_id"]
    assert checked.json()["attendance_count"] == 1

    blank = client.post(base + "/checkins/%s/revoke" % checkin_id, json={"reason": "   "}, headers=headers("leader"))
    assert blank.status_code == 422

    denied = client.post(base + "/checkins/%s/revoke" % checkin_id, json={"reason": "本人要求"}, headers=headers("volunteer"))
    assert denied.status_code == 403

    revoked = client.post(
        base + "/checkins/%s/revoke" % checkin_id,
        json={"reason": "身份核验不通过"},
        headers=headers("leader", "leader-2"),
    )
    assert revoked.status_code == 200, revoked.text
    body = revoked.json()
    assert body["valid"] is False
    assert body["reason"] == "身份核验不通过"
    assert body["revoked_by"] == "leader:leader-2"
    assert body["attendance_count"] == 0

    with SessionLocal() as session:
        row = session.get(Checkin, uuid.UUID(checkin_id))
        assert row is not None and row.valid is False
        assert row.revoke_reason == "身份核验不通过"
        assert session.query(AuditLog).filter(AuditLog.action == "checkin.revoke").count() >= 1

    second = client.post(base + "/checkins", json={"token": demo.token("one")}, headers=headers("leader"))
    assert second.status_code == 201
    assert second.json()["checkin_id"] != checkin_id
    assert client.get(base + "/attendance").json()["attended"] == 1
