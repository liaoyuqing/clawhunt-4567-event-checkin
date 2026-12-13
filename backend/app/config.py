"""Runtime configuration. Every secret and connection string comes from the environment."""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path

_SCHEMA_RE = re.compile(r"^[a-z_][a-z0-9_]{0,62}$")
_ENV_FILE = Path(__file__).resolve().parents[1] / ".env"


def load_env_file(path: Path = _ENV_FILE) -> None:
    """Load KEY=VALUE lines from backend/.env without overwriting real environment variables."""
    if not path.is_file():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def _schema() -> str:
    raw = os.environ.get("DB_SCHEMA", "evt4567").strip().lower()
    if not _SCHEMA_RE.match(raw):
        raise RuntimeError("DB_SCHEMA must match ^[a-z_][a-z0-9_]{0,62}$")
    return raw


@dataclass(frozen=True)
class Settings:
    """Immutable view of the process environment."""

    database_url: str
    db_schema: str
    evt09_mode: str = "stub"
    evt09_deny: tuple[str, ...] = field(default_factory=tuple)
    link_secret: str = ""
    default_event_tz: str = "Asia/Shanghai"
    serve_static: bool = True


def load_settings() -> Settings:
    load_env_file()
    url = os.environ.get("DATABASE_URL", "").strip()
    if not url:
        raise RuntimeError(
            "DATABASE_URL is required, e.g. postgresql+psycopg2://<user>:<password>@<host>:<port>/<db>"
        )
    deny = tuple(x.strip() for x in os.environ.get("EVT09_DENY", "").split(",") if x.strip())
    return Settings(
        database_url=url,
        db_schema=_schema(),
        evt09_mode=os.environ.get("EVT09_MODE", "stub").strip() or "stub",
        evt09_deny=deny,
        link_secret=os.environ.get("EVT09_LINK_SECRET", ""),
        default_event_tz=os.environ.get("DEFAULT_EVENT_TZ", "Asia/Shanghai"),
        serve_static=os.environ.get("SERVE_STATIC", "1") != "0",
    )


settings = load_settings()
