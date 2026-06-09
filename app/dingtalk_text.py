from __future__ import annotations

import re


def normalize_user_text(text: str) -> str:
    """去掉 @机器人、特殊空白，便于匹配指令。"""
    t = text or ""
    t = re.sub(r"@[\w\u4e00-\u9fff0-9a-zA-Z·\-]+", "", t)
    t = re.sub(r"[\u2005\u2006\u00a0]+", " ", t)
    return t.strip()


def is_push_test_command(text: str) -> bool:
    n = normalize_user_text(text)
    return n in ("测试推送", "测试盯盘", "推送测试") or "测试推送" in n
