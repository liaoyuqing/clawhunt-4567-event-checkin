"""AC5: on-site arrivals need owner approval and are tagged as on_site."""
from __future__ import annotations

from conftest import headers


def test_onsite_arrival_requires_owner(client, build_event):
    demo = build_event(
        people=[{"label": "seed", "name": "已报名己", "identities": ["contestant"], "status": "confirmed"}],
        rules=[("contestant", "CT", 10), ("guest", "GUEST", 20)],
    )
    base = "/api/v1/events/%s" % demo.event_code
    payload = {"name": "现场王五", "phone": "13612345678", "identities": ["guest"], "note": "未提前报名"}

    denied = client.post(base + "/onsite-participations", json=payload, headers=headers("volunteer"))
    assert denied.status_code == 403
    assert denied.json()["code"] == "permission_denied"

    created = client.post(base + "/onsite-participations", json=payload, headers=headers("owner", "owner-9"))
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["source"] == "on_site"
    assert body["source_label"] == "现场新增"
    assert body["approved_by"] == "owner:owner-9"
    assert body["area"] == "嘉宾签到处"
    assert body["already_exists"] is False

    again = client.post(base + "/onsite-participations", json=payload, headers=headers("owner", "owner-9"))
    assert again.status_code == 200
    assert again.json()["already_exists"] is True
    assert again.json()["participation_no"] == body["participation_no"]

    found = client.get(base + "/checkins/lookup", params={"q": "45678"}, headers=headers("volunteer")).json()
    assert any(item["name"] == "现场王五" and item["checked_in"] for item in found["items"])
    assert client.get(base + "/attendance").json()["attended"] == 1

    stats = client.get(base + "/stats/summary").json()
    assert stats["registered"] == 2
    assert stats["confirmed"] == 2
