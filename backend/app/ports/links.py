"""EVT-09 定向链接桩：本人凭证链接的签发、有效期与撤回。

真实实现（EVT-09）负责签名密钥托管与集中撤回；此处用进程内 HMAC 桩保证：
1) 链接带过期时间，过期即失效；
2) 链接可被单独撤回（数据库 revoked_at）；
3) 对外只暴露 token，不暴露参与记录主键。
"""
from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

from ..config import settings

_secret_fallback = secrets.token_bytes(32)


def _secret() -> bytes:
    if settings.link_secret:
        return settings.link_secret.encode("utf-8")
    return _secret_fallback


def sign(payload: str) -> str:
    return hmac.new(_secret(), payload.encode("utf-8"), hashlib.sha256).hexdigest()[:24]


def new_token() -> str:
    return secrets.token_urlsafe(24)


def default_expiry(hours: int = 72) -> datetime:
    return datetime.now(timezone.utc) + timedelta(hours=hours)
