from __future__ import annotations

import json
import logging
import time

import httpx

from app.config import settings
from app.dingtalk_group_store import PushTarget

logger = logging.getLogger(__name__)


def _access_token() -> str:
    resp = httpx.post(
        "https://api.dingtalk.com/v1.0/oauth2/accessToken",
        json={
            "appKey": settings.dingtalk_client_id,
            "appSecret": settings.dingtalk_client_secret,
        },
        timeout=15,
    )
    resp.raise_for_status()
    data = resp.json()
    token = data.get("accessToken")
    if not token:
        raise RuntimeError(f"获取钉钉 accessToken 失败: {data}")
    return token


def _send_via_session_webhook(text: str, target: PushTarget) -> dict:
    if not target.session_webhook:
        raise ValueError("无 sessionWebhook")
    now_ms = int(time.time() * 1000)
    if target.session_webhook_expires and now_ms >= target.session_webhook_expires:
        raise ValueError("sessionWebhook 已过期，请在群里再 @ 机器人 一条消息")
    return send_via_session_webhook(target.session_webhook, text)


def _send_via_open_api(text: str, target: PushTarget) -> dict:
    token = _access_token()
    body = {
        "robotCode": settings.dingtalk_robot_code,
        "openConversationId": target.open_conversation_id,
        "msgKey": "sampleText",
        "msgParam": json.dumps({"content": text}, ensure_ascii=False),
    }
    resp = httpx.post(
        "https://api.dingtalk.com/v1.0/robot/groupMessages/send",
        headers={
            "x-acs-dingtalk-access-token": token,
            "Content-Type": "application/json",
        },
        json=body,
        timeout=30,
    )
    resp.raise_for_status()
    return resp.json()


def send_via_session_webhook(webhook: str, text: str) -> dict:
    """用当前会话 sessionWebhook 发一条群消息（与 reply 同源，最稳）。"""
    payload = {"msgtype": "text", "text": {"content": text}}
    resp = httpx.post(
        webhook,
        headers={"Content-Type": "application/json"},
        json=payload,
        timeout=30,
    )
    resp.raise_for_status()
    body = resp.json()
    if body.get("errcode") not in (0, None):
        raise RuntimeError(f"sessionWebhook 发送失败: {body}")
    return body


def send_group_text(text: str, target: PushTarget | None = None) -> dict:
    """用「机器人」向已绑定群推送（与 @ 回复同一机器人）。"""
    target = target or PushTarget.from_file()
    if not target:
        raise ValueError(
            "尚未绑定推送群：请在群里 @机器人 发一条消息（如：自选列表）"
        )

    errors: list[str] = []
    try:
        data = _send_via_open_api(text, target)
        logger.info(
            "钉钉 OpenAPI 推送成功 群=%s",
            target.conversation_title or target.open_conversation_id[:16],
        )
        return data
    except Exception as exc:
        errors.append(f"OpenAPI: {exc}")
        logger.warning("钉钉 OpenAPI 推送失败: %s", exc)

    try:
        data = _send_via_session_webhook(text, target)
        logger.info("钉钉 sessionWebhook 推送成功")
        return data
    except Exception as exc:
        errors.append(f"Webhook: {exc}")
        logger.warning("钉钉 sessionWebhook 推送失败: %s", exc)

    raise RuntimeError("；".join(errors))
