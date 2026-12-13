"""Domain errors mapped to stable HTTP payloads."""
from __future__ import annotations

from typing import Any


class DomainError(Exception):
    """Business rejection: carries an HTTP status, a stable code and a user-facing message."""

    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        extra: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.extra = extra or {}

    def payload(self) -> dict[str, Any]:
        body: dict[str, Any] = {"code": self.code, "message": self.message}
        body.update(self.extra)
        return body


class PermissionDenied(Exception):
    def __init__(self, action: str, actor_id: str, role: str, reason: str = "") -> None:
        super().__init__("permission denied for action %s" % action)
        self.action = action
        self.actor_id = actor_id
        self.role = role
        self.reason = reason or "当前角色无权执行该操作"
