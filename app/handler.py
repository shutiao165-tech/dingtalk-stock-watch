"""统一消息处理：在这里接入你的业务逻辑（AI、数据库等）。"""

from app.config import settings
from app.dingtalk_text import normalize_user_text, is_push_test_command
from app.stock_watch.commands import handle_stock_command
from app.stock_watch.qa import ai_configured, answer_stock_question


async def on_message(platform: str, text: str, user_id: str, chat_id: str) -> str:
    """收到用户消息时调用，返回要回复的文本。"""
    text = normalize_user_text(text or "")
    if not text:
        return "请发送文字消息。"

    if text in ("帮助", "help", "?"):
        qa_hint = (
            "也可直接 @ 我提问，例如：铂科新材今天走势怎么样？\n"
            if ai_configured()
            else "配置 STOCK_AI_API_KEY 后可 @ 我进行股票智能分析。\n"
        )
        return (
            f"已连接 {platform} 机器人。\n\n"
            "发送「自选帮助」查看加/删自选股指令。\n"
            "示例：加自选 宁德时代\n"
            f"{qa_hint}\n"
            "本群已自动绑定盯盘推送（异动/简报会发到当前群）。"
        )

    if text in ("绑定本群", "绑定群"):
        return "本群已绑定盯盘推送；交易时段运行 run_stock_watch.py 即可收到告警。"

    if is_push_test_command(text):
        return (
            "已处理测试推送：请看本群是否出现另一条机器人消息（【测试】盯盘推送…）。\n"
            "若没有，请 Ctrl+C 停掉旧进程后重新运行：python scripts/run_dingtalk_only.py"
        )

    stock_reply = handle_stock_command(text)
    if stock_reply is not None:
        return stock_reply

    # 非指令消息：拉东方财富行情 + 大模型分析（需配置 STOCK_AI_API_KEY）
    return await answer_stock_question(text, user_id=user_id)
