import asyncio
import logging
from typing import Any

import httpx
from dingtalk_stream import AckMessage, ChatbotHandler, ChatbotMessage, Credential
from dingtalk_stream import DingTalkStreamClient
from dingtalk_stream.frames import CallbackMessage

from app.config import settings
from app.dingtalk_group_store import bind_group
from app.dingtalk_text import is_push_test_command, normalize_user_text
from app.handler import on_message

logger = logging.getLogger(__name__)


def _extract_message_text(incoming: ChatbotMessage) -> str:
    """群聊 @ 机器人可能是 text 或 richText，统一取出正文。"""
    parts = incoming.get_text_list() or []
    text = "".join(p for p in parts if p).strip()
    if not text and incoming.text and incoming.text.content:
        text = incoming.text.content.strip()
    return text


class BotChatHandler(ChatbotHandler):
    async def process(self, callback_message: CallbackMessage):
        incoming = ChatbotMessage.from_dict(callback_message.data)
        text = _extract_message_text(incoming)
        user_id = incoming.sender_staff_id or incoming.sender_id or ""
        chat_id = incoming.conversation_id or ""
        logger.info(
            "钉钉收到消息 chat_id=%s user=%s type=%s at_bot=%s robot=%s text=%r",
            chat_id,
            user_id,
            incoming.message_type,
            getattr(incoming, "is_in_at_list", None),
            getattr(incoming, "robot_code", None),
            text,
        )

        if not text:
            self.reply_text("没识别到文字内容，请直接发送：自选列表", incoming)
            return AckMessage.STATUS_OK, "OK"

        # 任意群聊 @ 消息均绑定盯盘推送（conversationId 即 openConversationId）
        conv_id = incoming.conversation_id or ""
        if conv_id:
            title = getattr(incoming, "conversation_title", None) or ""
            bind_group(
                conv_id,
                title,
                session_webhook=getattr(incoming, "session_webhook", None) or "",
                session_webhook_expires=int(
                    getattr(incoming, "session_webhook_expired_time", None) or 0
                ),
            )
            logger.info("已绑定盯盘推送群 title=%s", title or conv_id[:20])

        norm = normalize_user_text(text)
        try:
            reply = await on_message("钉钉", norm, user_id, chat_id)
            result = self.reply_text(reply, incoming)
            if result is None:
                logger.error("钉钉 reply_text 返回空，请检查 session_webhook 或应用发消息权限")
            else:
                logger.info("钉钉已回复 len=%s", len(reply))

            # 测试推送：用 sessionWebhook 再发一条（与回复不同气泡）
            if is_push_test_command(text) and incoming.session_webhook:
                from app.dingtalk_notify import send_via_session_webhook

                send_via_session_webhook(
                    incoming.session_webhook,
                    "【测试】盯盘推送已接通（本条是推送，上一条是对话回复）",
                )
                logger.info("测试推送第二条消息已发送")
        except Exception:
            logger.exception("钉钉回复失败")
            self.reply_text("处理失败，请稍后再试或查看服务端日志。", incoming)
        return AckMessage.STATUS_OK, "OK"


def start_dingtalk_stream() -> None:
    if not settings.dingtalk_client_id or not settings.dingtalk_client_secret:
        logger.warning("未配置钉钉 Client ID/Secret，跳过 Stream 机器人")
        return

    credential = Credential(
        settings.dingtalk_client_id,
        settings.dingtalk_client_secret,
    )
    client = DingTalkStreamClient(credential)
    client.register_callback_handler(ChatbotMessage.TOPIC, BotChatHandler())
    cid = settings.dingtalk_client_id
    logger.info(
        "钉钉 Stream 已启动 client_id=%s… robot_code=%s…（须与群里 @ 的机器人同一应用）",
        cid[:12] if len(cid) >= 12 else cid,
        settings.dingtalk_robot_code[:12]
        if len(settings.dingtalk_robot_code) >= 12
        else settings.dingtalk_robot_code,
    )
    client.start_forever()


async def run_dingtalk_stream_async() -> None:
    await asyncio.to_thread(start_dingtalk_stream)


async def send_dingtalk_group_webhook(text: str) -> dict[str, Any]:
    if not settings.dingtalk_group_webhook:
        raise ValueError("未配置 DINGTALK_GROUP_WEBHOOK")
    payload = {"msgtype": "text", "text": {"content": text}}
    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.post(settings.dingtalk_group_webhook, json=payload)
        resp.raise_for_status()
        return resp.json()
