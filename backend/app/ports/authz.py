"""EVT-09 鉴权组件桩：角色 -> 动作。

真实 EVT-09 交付后，把本模块换成 HTTP 客户端即可；调用方只依赖 require() 的签名，
以及 PermissionDenied 的语义。EVT09_DENY 环境变量可强制某个动作被拒绝，用来演练
"负责人未核准 / 没有导出权限" 的分支。
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from ..config import settings
from ..errors import PermissionDenied

ROLE_PERMISSIONS: dict[str, frozenset[str]] = {
    "operator": frozenset(
        {
            "participation.review",
            "checkin.perform",
            "roster.export",
            "contact.view",
            "stats.read",
            "offline.import",
        }
    ),
    "volunteer": frozenset({"checkin.perform", "lookup.read"}),
    "leader": frozenset(
        {
            "participation.review",
            "checkin.perform",
            "checkin.revoke",
            "roster.export",
            "lookup.read",
            "stats.read",
            "offline.import",
        }
    ),
    "owner": frozenset(
        {
            "participation.review",
            "checkin.perform",
            "checkin.revoke",
            "onsite.approve",
            "roster.export",
            "contact.view",
            "lookup.read",
            "stats.read",
            "credential.issue",
            "offline.import",
        }
    ),
    "admin": frozenset(
        {
            "participation.review",
            "checkin.perform",
            "checkin.revoke",
            "onsite.approve",
            "roster.export",
            "contact.view",
            "lookup.read",
            "stats.read",
            "credential.issue",
            "offline.import",
        }
    ),
}


@dataclass(frozen=True)
class Actor:
    actor_id: str
    role: str

    @property
    def label(self) -> str:
        return "%s:%s" % (self.role, self.actor_id)


def permissions_for(role: str) -> Iterable[str]:
    return ROLE_PERMISSIONS.get(role, frozenset())


def allowed(action: str, actor: Actor) -> bool:
    if action in settings.evt09_deny:
        return False
    return action in ROLE_PERMISSIONS.get(actor.role, frozenset())


def require(action: str, actor: Actor) -> None:
    if not allowed(action, actor):
        raise PermissionDenied(action, actor.actor_id, actor.role)
