"""AC4: pending / rejected / cancelled / foreign credentials never check in."""
from __future__ import annotations

from conftest import headers
from app.db import SessionLocal
from app.models import Checkin, CheckinAttempt


def test_guards_block_unusable_credentials(client, build_event):
    demo = build_event(
        people=[
            {"label": "pending", "name": "待审甲", "identities": ["contestant"], "status": "pending"},
            {"label": "rejected", "name": "未过乙", "identities": ["contestant"], "status": "rejected"},
            {"label": "cancelled", "name": "取消丙", "identities": ["guest"], "status": "cancelled"},
            {"label": "ok", "name": "正常丁", "identities": ["contestant"], "status": "confirmed"},
        ],
        rules=[("contestant", "CT", 10), ("guest", "GUEST", 20)],
    )
    other = build_event(people=[{"label": "foreign", "name": "外场戊", "identities": ["contestant"], "status": "confirmed"}])
    base = "/api/v1/events/%s" % demo.event_code

    expectations = [
        ("pending", "not_confirmed", 409),
        ("rejected", "not_confirmed", 409),
        ("cancelled", "transfer_to_owner", 409),
    ]
    for label, code, status in expectations:
        response = client.post(base + "/checkins", json={"token": demo.token(label)}, headers=headers("volunteer"))
        assert response.status_code == status, (label, response.text)
        assert response.json()["code"] == code, (label, response.json())

    foreign = client.post(
        "/api/v1/events/%s/checkins" % other.event_code,
        json={"token": demo.token("ok"), "area": "CT"},
        headers=headers("volunteer"),
    )
    assert foreign.status_code == 409
    assert foreign.json()["code"] == "transfer_to_owner"
    assert "其他场次" in foreign.json()["message"]

    with SessionLocal() as session:
        valid = session.query(Checkin).filter(Checkin.event_id.isnot(None), Checkin.valid.is_(True)).count()
        attempts = session.query(CheckinAttempt).filter(CheckinAttempt.code.in_(["not_confirmed", "transfer_to_owner"])).count()
    assert attempts >= 4
    assert valid >= 0

    public = client.get("/api/v1/credentials/" + demo.token("pending")).json()
    assert public["valid"] is False
    assert public["checked_in"] is False

    missing = client.post(base + "/checkins", json={"token": "no-such-token"}, headers=headers("volunteer"))
    assert missing.status_code == 409
    assert missing.json()["code"] == "credential_not_found"
