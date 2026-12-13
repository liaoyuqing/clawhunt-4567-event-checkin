"""AC7: roster export has no contact fields, checks permission first and audits the export."""
from __future__ import annotations

import csv
import io

from conftest import headers
from app.db import SessionLocal
from app.models import ExportRecord


def test_roster_export_is_minimal_and_audited(client, build_event):
    demo = build_event(
        people=[
            {"label": "ct", "name": "导出甲", "identities": ["contestant"], "status": "confirmed", "phone": "13811112222"},
            {"label": "guest", "name": "导出乙", "identities": ["guest"], "status": "confirmed", "phone": "13833334444"},
            {"label": "staff", "name": "工作人员丙", "identities": ["staff"], "status": "confirmed", "staff_excluded": True},
        ],
        rules=[("contestant", "CT", 10), ("guest", "GUEST", 20)],
    )
    base = "/api/v1/events/%s" % demo.event_code
    client.post(base + "/checkins", json={"token": demo.token("ct")}, headers=headers("leader"))

    denied = client.get(base + "/roster", headers=headers("volunteer"))
    assert denied.status_code == 403
    assert denied.json()["action"] == "roster.export"

    exported = client.get(base + "/roster", headers=headers("leader", "leader-3"))
    assert exported.status_code == 200, exported.text
    assert exported.headers["content-type"].startswith("text/csv")
    text = exported.text
    header = next(csv.reader(io.StringIO(text.lstrip("\ufeff"))))
    assert header == ["参与记录编号", "姓名", "身份", "签到处", "状态", "勾选"]
    assert "13811112222" not in text and "13833334444" not in text
    assert "手机号" not in text and "邮箱" not in text
    assert "导出甲" in text
    assert exported.headers["X-Row-Count"] == "3"

    payload = client.get(base + "/roster", params={"format": "json"}, headers=headers("leader")).json()
    assert payload["columns"] == ["参与记录编号", "姓名", "身份", "签到处", "状态", "勾选"]
    assert payload["row_count"] == 3
    assert all("phone" not in str(row).lower() for row in payload["rows"])

    with SessionLocal() as session:
        assert session.query(ExportRecord).filter(ExportRecord.event_id.isnot(None)).count() >= 2

    masked = client.get(base + "/participations", params={"query": "导出甲"}, headers=headers("volunteer")).json()
    assert masked["items"][0]["contact"]["phone"] == "138****22"
    full = client.get(base + "/participations", params={"query": "导出甲"}, headers=headers("owner")).json()
    assert full["items"][0]["contact"]["phone"] == "13811112222"
