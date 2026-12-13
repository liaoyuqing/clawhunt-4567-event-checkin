"""Domain vocabulary shared by services, tests and the UI."""
from __future__ import annotations

STATUS_PENDING = "pending"
STATUS_CONFIRMED = "confirmed"
STATUS_REJECTED = "rejected"
STATUS_CANCELLED = "cancelled"
STATUSES = (STATUS_PENDING, STATUS_CONFIRMED, STATUS_REJECTED, STATUS_CANCELLED)
STATUS_LABELS = {
    STATUS_PENDING: "待审",
    STATUS_CONFIRMED: "已确认",
    STATUS_REJECTED: "未通过",
    STATUS_CANCELLED: "已取消",
}

def status_label(status: str) -> str:
    return STATUS_LABELS.get(status, status)


IDENTITY_CONTESTANT = "contestant"
IDENTITY_GUEST = "guest"
IDENTITY_AUDIENCE = "audience"
IDENTITY_VOLUNTEER = "volunteer"
IDENTITY_STAFF = "staff"
IDENTITIES = (
    IDENTITY_CONTESTANT,
    IDENTITY_GUEST,
    IDENTITY_AUDIENCE,
    IDENTITY_VOLUNTEER,
    IDENTITY_STAFF,
)
IDENTITY_LABELS = {
    IDENTITY_CONTESTANT: "选手",
    IDENTITY_GUEST: "嘉宾",
    IDENTITY_AUDIENCE: "观众",
    IDENTITY_VOLUNTEER: "志愿者",
    IDENTITY_STAFF: "工作人员",
}
# Fallback priority used when no area rule is configured for the event.
DEFAULT_IDENTITY_ORDER = (IDENTITY_GUEST, IDENTITY_CONTESTANT, IDENTITY_AUDIENCE, IDENTITY_VOLUNTEER)


def identity_label(identity: str) -> str:
    return IDENTITY_LABELS.get(identity, identity)

SOURCE_IMPORT = "import"
SOURCE_ON_SITE = "on_site"
SOURCE_MANUAL = "manual"
PARTICIPATION_SOURCES = (SOURCE_IMPORT, SOURCE_ON_SITE, SOURCE_MANUAL)
SOURCE_LABELS = {SOURCE_IMPORT: "名单导入", SOURCE_ON_SITE: "现场新增", SOURCE_MANUAL: "手工录入"}

CHECKIN_ONLINE = "online"
CHECKIN_OFFLINE = "offline"
CHECKIN_ON_SITE = "on_site"

ROLE_OPERATOR = "operator"
ROLE_VOLUNTEER = "volunteer"
ROLE_LEADER = "leader"
ROLE_OWNER = "owner"
ROLE_ADMIN = "admin"
ROLES = (ROLE_OPERATOR, ROLE_VOLUNTEER, ROLE_LEADER, ROLE_OWNER, ROLE_ADMIN)

REASON_NOT_CONFIRMED = "not_confirmed"
REASON_TRANSFER_TO_OWNER = "transfer_to_owner"
REASON_CREDENTIAL_NOT_FOUND = "credential_not_found"
REASON_WRONG_AREA = "wrong_area"
REASON_CREDENTIAL_EXPIRED = "credential_expired"
