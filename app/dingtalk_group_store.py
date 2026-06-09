from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
STORE_PATH = ROOT / "config" / "dingtalk_push_target.json"
TZ = ZoneInfo("Asia/Shanghai")


@dataclass
class PushTarget:
    open_conversation_id: str
    conversation_title: str = ""
    session_webhook: str = ""
    session_webhook_expires: int = 0
    updated_at: str = ""

    @classmethod
    def from_file(cls) -> PushTarget | None:
        if not STORE_PATH.exists():
            return None
        raw = json.loads(STORE_PATH.read_text(encoding="utf-8"))
        oid = (raw.get("open_conversation_id") or "").strip()
        if not oid:
            return None
        return cls(
            open_conversation_id=oid,
            conversation_title=str(raw.get("conversation_title", "")),
            session_webhook=str(raw.get("session_webhook", "")),
            session_webhook_expires=int(raw.get("session_webhook_expires") or 0),
            updated_at=str(raw.get("updated_at", "")),
        )

    def save(self) -> None:
        STORE_PATH.parent.mkdir(parents=True, exist_ok=True)
        STORE_PATH.write_text(
            json.dumps(
                {
                    "open_conversation_id": self.open_conversation_id,
                    "conversation_title": self.conversation_title,
                    "session_webhook": self.session_webhook,
                    "session_webhook_expires": self.session_webhook_expires,
                    "updated_at": self.updated_at,
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )


def bind_group(
    open_conversation_id: str,
    title: str = "",
    session_webhook: str = "",
    session_webhook_expires: int = 0,
) -> PushTarget:
    target = PushTarget(
        open_conversation_id=open_conversation_id,
        conversation_title=title,
        session_webhook=session_webhook,
        session_webhook_expires=session_webhook_expires,
        updated_at=datetime.now(TZ).strftime("%Y-%m-%d %H:%M:%S"),
    )
    target.save()
    return target
