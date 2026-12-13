"""EVT-04 执行表跳转桩：核验页「查看下一环节」入口。

EVT-04 交付前，前端 /stub/evt04 页面复刻执行表的只读骨架；交付后把 base 换成
EVT-04 的真实执行表地址即可，调用方只依赖 build_next_session_url 的返回结构。
"""
from __future__ import annotations

from urllib.parse import urlencode


def build_next_session_url(event_code: str, area_code: str, member_no: str) -> str:
    query = urlencode({"event": event_code, "area": area_code, "from": member_no, "source": "evt05-checkin"})
    return "/stub/evt04?" + query
