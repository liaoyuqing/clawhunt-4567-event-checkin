"""Locust load profile for the check-in API (AC8 companion to pytest test_09).

Run against a seeded database:
  locust -f scripts/locustfile.py --headless -u 10 -r 5 -t 30s --host "$API_BASE"
"""
import json, os, pathlib, random

from locust import HttpUser, between, task

ROOT = pathlib.Path(__file__).resolve().parents[2]
MANIFEST = pathlib.Path(os.environ.get("SEED_MANIFEST", ROOT / "docs/checks/seed.json"))
data = json.loads(MANIFEST.read_text(encoding="utf-8"))
EVENT = data["load"]["event_code"]
TOKENS = [item["token"] for item in data["load"]["tokens"]]
HEADERS = {"X-Actor-Id": "locust", "X-Actor-Role": "volunteer"}


class CheckinUser(HttpUser):
    wait_time = between(0.05, 0.2)

    @task(4)
    def checkin(self):
        self.client.post(
            "/api/v1/events/%s/checkins" % EVENT,
            json={"token": random.choice(TOKENS), "area": data["load"]["area_code"], "device_id": "locust"},
            headers=HEADERS,
            name="POST /checkins",
        )

    @task(1)
    def lookup(self):
        self.client.get(
            "/api/v1/events/%s/checkins/lookup?q=L0000" % EVENT,
            headers=HEADERS,
            name="GET /checkins/lookup",
        )