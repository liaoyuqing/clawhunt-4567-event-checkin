"""Shared fixtures: every test gets its own event, areas, rules and people."""
from __future__ import annotations

import random
import sys
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.db import SessionLocal  # noqa: E402
from app.main import app  # noqa: E402
from app.models import (  # noqa: E402
    Area,
    CheckinAreaRule,
    Event,
    Participation,
    ParticipationCredential,
    Person,
)
from app.ports import links  # noqa: E402
from scripts.seed import purge  # noqa: E402

DEFAULT_AREAS = (
    ("CT", "选手签到处"),
    ("GUEST", "嘉宾签到处"),
    ("COMMON", "综合签到处"),
)


def headers(role: str = "owner", actor: str = "pytest") -> dict:
    return {"X-Actor-Id": actor, "X-Actor-Role": role}


class Demo:
    """Handle for one throw-away event."""

    def __init__(self, event_code: str, areas: dict, people: dict):
        self.event_code = event_code
        self.areas = areas
        self.people = people

    def token(self, label: str) -> str:
        return self.people[label]["token"]

    def member_no(self, label: str) -> str:
        return self.people[label]["member_no"]

    def part_id(self, label: str) -> str:
        return str(self.people[label]["id"])

    def area(self, code: str) -> str:
        return code


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def build_event():
    created: list = []

    def _build(
        people=None,
        rules=None,
        areas=DEFAULT_AREAS,
        code: str | None = None,
        rng: random.Random | None = None,
    ):
        people = people or [{"label": "one", "name": "测试选手", "identities": ["contestant"], "status": "confirmed"}]
        rng = rng or random.Random()
        event_code = code or "T-" + uuid.uuid4().hex[:10].upper()
        with SessionLocal() as session:
            event = Event(
                code=event_code,
                name="测试活动 " + event_code,
                timezone="Asia/Shanghai",
                venue="测试场馆",
                created_by="pytest",
            )
            session.add(event)
            session.flush()
            area_rows = {}
            for area_code, area_name in areas:
                area = Area(event_id=event.id, code=area_code, name=area_name, created_by="pytest")
                session.add(area)
                area_rows[area_code] = area
            session.flush()
            for rule in rules or []:
                identity, area_code, priority = rule
                session.add(
                    CheckinAreaRule(
                        event_id=event.id,
                        identity=identity,
                        area_id=area_rows[area_code].id,
                        priority=priority,
                        created_by="pytest",
                    )
                )
            built = {}
            for index, spec in enumerate(people):
                phone = spec.get("phone") or ("137%08d" % rng.randint(0, 99999999))
                person = Person(name=spec["name"], phone=phone, email=spec.get("email", ""), created_by="pytest")
                session.add(person)
                session.flush()
                participation = Participation(
                    event_id=event.id,
                    person_id=person.id,
                    status=spec.get("status", "confirmed"),
                    identities=list(spec.get("identities", ["contestant"])),
                    source=spec.get("source", "import"),
                    staff_excluded=bool(spec.get("staff_excluded", False)),
                    created_by="pytest",
                )
                session.add(participation)
                session.flush()
                session.refresh(participation)
                token = links.new_token()
                session.add(
                    ParticipationCredential(
                        participation_id=participation.id,
                        token=token,
                        expires_at=links.default_expiry(72),
                        created_by="pytest",
                    )
                )
                built[spec["label"]] = {
                    "id": participation.id,
                    "member_no": participation.member_no,
                    "token": token,
                    "person_id": person.id,
                    "name": spec["name"],
                    "phone": phone,
                    "status": participation.status,
                    "identities": list(participation.identities),
                }
            session.commit()
            created.append(event.id)
            demo = Demo(event_code, {key: value.code for key, value in area_rows.items()}, built)
            demo.area_ids = {key: str(value.id) for key, value in area_rows.items()}
        return demo

    yield _build

    with SessionLocal() as session:
        purge(session, created)
        session.commit()
