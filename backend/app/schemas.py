"""Request/response schemas for the HTTP layer."""
from __future__ import annotations

from pydantic import BaseModel, Field, field_validator

from .constants import IDENTITIES


class ReviewRequest(BaseModel):
    decision: str = Field(pattern="^(approve|reject)$")
    note: str = ""


class BulkReviewRequest(BaseModel):
    ids: list[str]
    decision: str = Field(pattern="^(approve|reject)$")
    note: str = ""


class MergeRequest(BaseModel):
    canonical: str
    merged: list[str]
    note: str = ""


class DuplicateRequest(BaseModel):
    left: str
    right: str
    reason: str = "same_name_phone_tail"


class CheckinRequest(BaseModel):
    member_no: str | None = None
    token: str | None = None
    area: str | None = None
    device_id: str = ""
    source: str = "online"

    @field_validator("member_no", "token", "area")
    @classmethod
    def strip(cls, value: str | None) -> str | None:
        return value.strip() if isinstance(value, str) else value


class RevokeRequest(BaseModel):
    reason: str

    @field_validator("reason")
    @classmethod
    def not_blank(cls, value: str) -> str:
        value = (value or "").strip()
        if not value:
            raise ValueError("撤销原因不能为空")
        if len(value) > 500:
            raise ValueError("撤销原因过长")
        return value


class OnsiteRequest(BaseModel):
    name: str = Field(min_length=1, max_length=96)
    phone: str = Field(default="", max_length=32)
    identities: list[str] = Field(default_factory=lambda: ["guest"])
    area: str = ""
    note: str = ""

    @field_validator("identities")
    @classmethod
    def known_identities(cls, value: list[str]) -> list[str]:
        cleaned = [item.strip() for item in value if item and item.strip()]
        if not cleaned:
            raise ValueError("至少需要一个参与身份")
        return cleaned


class AreaCreate(BaseModel):
    code: str = Field(min_length=1, max_length=32)
    name: str = Field(min_length=1, max_length=96)


class RuleItem(BaseModel):
    identity: str
    area: str
    priority: int = 100


class RulesUpsert(BaseModel):
    rules: list[RuleItem]
