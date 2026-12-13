"""EVT-10 名单导入桩：接收参与记录写入与疑似重复标记。

本单不解析 EVT-10 的整份名单，只提供写入接口与疑似重复队列；集成时 EVT-10 调
ingest_suspected_duplicate() 即可，字段与真实实现保持一致。
"""
from __future__ import annotations

import uuid

from sqlalchemy.orm import Session

from ..models import DuplicateCandidate


def ingest_suspected_duplicate(
    session: Session,
    event_id: uuid.UUID,
    left_participation_id: uuid.UUID,
    right_participation_id: uuid.UUID,
    reason: str = "same_name_phone_tail",
) -> DuplicateCandidate:
    candidate = DuplicateCandidate(
        event_id=event_id,
        left_participation_id=left_participation_id,
        right_participation_id=right_participation_id,
        reason=reason,
        created_by="evt10-stub",
    )
    session.add(candidate)
    return candidate
