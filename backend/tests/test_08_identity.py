"""AC7: identity dispatch by rule, fallback order, and one-person-one-count statistics."""
from __future__ import annotations

from conftest import headers


def test_identity_dispatch_and_stats(client, build_event):
    demo = build_event(
        people=[
            {"label": "dual", "name": "双身份甲", "identities": ["contestant", "guest"], "status": "confirmed"},
            {"label": "audience", "name": "观众乙", "identities": ["audience"], "status": "confirmed"},
            {"label": "staff", "name": "员工丙", "identities": ["staff"], "status": "confirmed", "staff_excluded": True},
            {"label": "pending", "name": "待审丁", "identities": ["contestant"], "status": "pending"},
        ],
        rules=[("guest", "GUEST", 10), ("contestant", "CT", 20), ("audience", "COMMON", 30)],
    )
    base = "/api/v1/events/%s" % demo.event_code

    detail = client.get(base).json()
    assert [(rule["identity"], rule["area"]) for rule in detail["rules"]] == [
        ("guest", "嘉宾签到处"),
        ("contestant", "选手签到处"),
        ("audience", "综合签到处"),
    ]

    wrong = client.post(base + "/checkins", json={"token": demo.token("dual"), "area": "CT"}, headers=headers("volunteer"))
    assert wrong.status_code == 409
    assert wrong.json()["code"] == "wrong_area"
    assert "嘉宾签到处" in wrong.json()["message"]

    right = client.post(base + "/checkins", json={"token": demo.token("dual"), "area": "GUEST"}, headers=headers("volunteer"))
    assert right.status_code == 201
    assert right.json()["identity"] == "guest"
    assert right.json()["identity_label"] == "嘉宾"

    identities = client.get(base + "/stats/identities").json()
    # staff_excluded is filtered out; pending is still a record and counts once under its fallback identity.
    assert identities["total_people"] == 3
    buckets = {item["identity"]: item["count"] for item in identities["by_identity"]}
    assert buckets.get("guest") == 1
    assert buckets.get("contestant") == 1
    assert buckets.get("audience") == 1
    assert "staff" not in buckets

    summary = client.get(base + "/stats/summary").json()
    # registered counts every non-staff, non-cancelled record (pending included); confirmed is the subset
    assert summary["registered"] == 3
    assert summary["confirmed"] == 2
    assert summary["staff_excluded"] == 1
    assert summary["attended"] == 1
    assert summary["attended_ratio"] == 0.5

    staff_checkin = client.post(base + "/checkins", json={"token": demo.token("staff"), "area": "COMMON"}, headers=headers("volunteer"))
    assert staff_checkin.status_code == 201
    assert client.get(base + "/stats/summary").json()["attended"] == 1  # staff never counts as attendance


def test_fallback_order_and_area_required(client, build_event):
    demo = build_event(
        people=[{"label": "one", "name": "无规则戊", "identities": ["contestant", "audience"], "status": "confirmed"}],
        rules=[],
    )
    base = "/api/v1/events/%s" % demo.event_code
    payload = client.get(base + "/participations").json()["items"][0]
    assert payload["identity_source"] == "fallback"

    no_area = client.post(base + "/checkins", json={"token": demo.token("one")}, headers=headers("volunteer"))
    assert no_area.status_code == 422
    assert no_area.json()["code"] == "area_required"

    with_area = client.post(base + "/checkins", json={"token": demo.token("one"), "area": "COMMON"}, headers=headers("volunteer"))
    assert with_area.status_code == 201
