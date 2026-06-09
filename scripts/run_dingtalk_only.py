#!/usr/bin/env python3
"""仅启动钉钉 Stream 机器人（不占用 8000、不启动飞书）。群聊 @ 机器人用此脚本。"""
from __future__ import annotations

import logging
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.ssl_fix import ensure_ssl_certificates

ensure_ssl_certificates()

from app.config import settings
from app.dingtalk_bot import start_dingtalk_stream


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
    )
    if not settings.dingtalk_client_id or not settings.dingtalk_client_secret:
        print(
            "请先在 .env 配置 DINGTALK_CLIENT_ID 和 DINGTALK_CLIENT_SECRET\n"
            "详见 docs/DINGTALK_SETUP.md",
            file=sys.stderr,
        )
        sys.exit(1)
    print("仅钉钉 Stream；保持本窗口运行。群里 @ 机器人发：自选列表")
    start_dingtalk_stream()


if __name__ == "__main__":
    main()
