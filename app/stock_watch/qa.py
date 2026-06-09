from __future__ import annotations

import asyncio
import logging
import time
from typing import Any

import httpx

from app.config import settings
from app.stock_watch.context import build_market_context

logger = logging.getLogger(__name__)

_SYSTEM = """你是钉钉群里的 A 股助手「大牛创造者」，帮用户解读行情与板块资金。

规则：
1. 必须主要依据用户消息附带的「实时行情上下文」回答；不得编造现价、涨跌幅、资金流向数字。
2. 若上下文无某只股票数据，明确说明并建议用户发 6 位代码或全名再问。
3. 用简体中文，条理清晰，适合手机阅读；控制在 600 字以内，可用短列表。
4. 结尾加一句：以上基于公开行情与模型整理，不构成投资建议。
5. 不讨论内幕、操纵、保证收益；不确定时直说。"""

# user_id -> last reply monotonic time
_COOLDOWN_SEC = 12
_last_reply: dict[str, float] = {}


def ai_configured() -> bool:
    return bool(settings.stock_ai_api_key)


def _cooldown_remaining(user_id: str) -> float:
    if not user_id:
        return 0.0
    last = _last_reply.get(user_id, 0.0)
    remain = _COOLDOWN_SEC - (time.monotonic() - last)
    return max(0.0, remain)


def _mark_replied(user_id: str) -> None:
    if user_id:
        _last_reply[user_id] = time.monotonic()


def _not_configured_message() -> str:
    return (
        "智能问答尚未开启。\n"
        "请在项目 .env 配置大模型（OpenAI 兼容接口），例如：\n"
        "  STOCK_AI_API_KEY=你的密钥\n"
        "  STOCK_AI_BASE_URL=https://api.deepseek.com/v1\n"
        "  STOCK_AI_MODEL=deepseek-chat\n"
        "保存后重启：python scripts/run_dingtalk_only.py\n\n"
        "仍可使用：自选列表 / 加自选 / 删自选 / 自选帮助"
    )


async def _call_llm(user_text: str, market_context: str) -> str:
    base = settings.stock_ai_base_url.rstrip("/")
    url = f"{base}/chat/completions"
    payload: dict[str, Any] = {
        "model": settings.stock_ai_model,
        "temperature": 0.35,
        "max_tokens": 1200,
        "messages": [
            {"role": "system", "content": _SYSTEM},
            {
                "role": "user",
                "content": (
                    f"【实时行情上下文】\n{market_context}\n\n"
                    f"【用户问题】\n{user_text}"
                ),
            },
        ],
    }
    headers = {
        "Authorization": f"Bearer {settings.stock_ai_api_key}",
        "Content-Type": "application/json",
    }
    async with httpx.AsyncClient(timeout=90) as client:
        resp = await client.post(url, json=payload, headers=headers)
        resp.raise_for_status()
        data = resp.json()
    choices = data.get("choices") or []
    if not choices:
        raise RuntimeError(f"模型无返回内容: {data}")
    content = (choices[0].get("message") or {}).get("content") or ""
    text = str(content).strip()
    if not text:
        raise RuntimeError("模型返回为空")
    if len(text) > 1800:
        text = text[:1790] + "\n…（已截断）"
    return text


async def answer_stock_question(
    user_text: str,
    user_id: str = "",
) -> str:
    """拉行情上下文 + 大模型分析，供 @ 机器人自由提问。"""
    if not ai_configured():
        return _not_configured_message()

    remain = _cooldown_remaining(user_id)
    if remain > 0:
        return f"提问太频繁，请 {int(remain) + 1} 秒后再试。"

    try:
        market_context = await asyncio.to_thread(build_market_context, user_text)
    except Exception as exc:
        logger.exception("构建行情上下文失败")
        return f"暂时无法拉取行情数据：{exc}\n请稍后重试。"

    try:
        reply = await _call_llm(user_text, market_context)
        _mark_replied(user_id)
        logger.info("股票问答完成 user=%s q_len=%s reply_len=%s", user_id, len(user_text), len(reply))
        return reply
    except httpx.HTTPStatusError as exc:
        logger.warning("大模型 HTTP 错误: %s %s", exc.response.status_code, exc.response.text[:300])
        return f"模型接口报错（{exc.response.status_code}），请检查 STOCK_AI_API_KEY / BASE_URL / MODEL。"
    except Exception as exc:
        logger.exception("股票问答失败")
        return f"分析失败：{exc}\n请查看 logs/dingtalk-bot.log"
