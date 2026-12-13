"""AC1: one person with two identities, merged into one record that keeps both."""
from __future__ import annotations

from conftest import headers


def test_merge_keeps_both_identities_and_one_arrival(client, build_event):
    demo = build_event(
        people=[
            {"label": "dual", "name": "张伟", "identities": ["contestant", "guest"], "status": "confirmed"},
            {"label": "dup", "name": "张伟", "identities": ["contestant"], "status": "pending"},
        ],
        rules=[("guest", "GUEST", 10), ("contestant", "CT", 20)],
    )
    base = "/api/v1/events/%s" % demo.event_code

    first = client.post(base + "/checkins", json={"token": demo.token("dual"), "device_id": "desk-G"}, headers=headers("owner"))
    assert first.status_code == 201, first.text
    assert first.json()["area"]["code"] == "GUEST"  # guest outranks contestant in the rule table

    merged = client.post(
        base + "/merges",
        json={"canonical": demo.member_no("dual"), "merged": [demo.member_no("dup")], "note": "同人双身份"},
        headers=headers("owner"),
    )
    assert merged.status_code == 200, merged.text
    body = merged.json()
    assert body["canonical"]["identities"] == ["contestant", "guest"]
    assert body["canonical"]["identities_labels"] == ["选手", "嘉宾"]
    assert body["still_checked_in"] is True
    assert body["single_participation_for_event"] is True

    redirect = client.get(base + "/records/" + demo.member_no("dup")).json()
    assert redirect["redirected"] is True
    assert redirect["participation"]["member_no"] == demo.member_no("dual")

    summary = client.get(base + "/stats/summary").json()
    assert summary["attended"] == 1
    assert summary["total_records"] == 1  # the merged row is soft deleted
    assert summary["registered"] == 1
