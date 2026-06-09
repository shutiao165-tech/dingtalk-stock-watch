from __future__ import annotations

import re

from app.dingtalk_text import normalize_user_text, is_push_test_command
from app.stock_watch.watchlist_store import (
    add_watch,
    format_watchlist,
    remove_watch,
)

_STOCK_HELP = """【大牛创造者 · 自选盯盘】
在群里 @ 我发送：

加自选 铂科新材     按名称或代码添加
删自选 300811       删除自选
自选列表            查看当前监控列表
测试推送            发一条盯盘测试消息到本群

智能问答（需 .env 配置 STOCK_AI_API_KEY）：
直接提问，例如：
  铂科新材今天怎么样？
  分析一下 300811 和板块资金
  自选里哪只更强？

说明：
· 需同时运行盯盘进程才会推送行情告警
  python scripts/run_stock_watch.py
· 修改自选后约 1 秒自动生效，无需重启
· 问答会拉实时行情后由大模型整理，不构成投资建议
· 盯盘推送与 @ 回复是同一应用机器人；在群里 @ 一次即自动绑定推送群"""


def handle_stock_command(text: str) -> str | None:
    """解析盯盘相关指令，非指令返回 None。"""
    text = normalize_user_text(text)
    if not text:
        return None

    if text in ("自选帮助", "盯盘帮助", "自选?", "盯盘?"):
        return _STOCK_HELP

    if text in ("自选", "自选列表", "我的自选", "列出自选"):
        return format_watchlist()

    if is_push_test_command(text):
        return None  # 由 dingtalk_bot 发第二条推送

    # 允许：
    # - 不带空格：如「删自选铂科新材」「加自选300811」
    # - 命令之间用逗号串联：如「删自选A，加自选B和C」
    # - 命令后直接跟标点：如「加自选，300835，300782」
    cmd_re = re.compile(
        r"(?P<cmd>加自选|添加自选|加入自选|删自选|删除自选|移除自选)\s*[,，、:：]*",
        re.I,
    )

    matches = list(cmd_re.finditer(text))
    if matches:
        ops: list[tuple[str, str]] = []  # (action, args)
        for i, m in enumerate(matches):
            cmd = m.group("cmd")
            action = "add" if "加" in cmd else "del"
            args = text[m.end() : matches[i + 1].start() if i + 1 < len(matches) else len(text)]
            ops.append((action, args))

        def split_queries(args: str) -> list[str]:
            a = (args or "").strip()
            if not a:
                return []
            # 若包含多个 6 位代码（空格分隔也算），直接提取，避免当成一个整体去搜索
            codes = re.findall(r"\d{6}", a)
            if len(codes) >= 2:
                return codes
            # 把“和/以及/及”当成分隔
            a = re.sub(r"[和及以及]+", ",", a)
            # 统一成逗号分隔
            a = re.sub(r"[，、/]+", ",", a)
            # 空白也作为分隔（用户常用：加自选 601123 688257）
            a = re.sub(r"\s+", ",", a)
            parts = [p.strip() for p in a.split(",") if p.strip()]
            queries: list[str] = []
            for p in parts:
                # 处理“300835：龙磁科技”这种写法，取冒号左侧优先（通常是代码）
                if "：" in p:
                    left = p.split("：", 1)[0].strip()
                    right = p.split("：", 1)[1].strip() if "：" in p else ""
                    p = left or right
                if ":" in p:
                    left = p.split(":", 1)[0].strip()
                    right = p.split(":", 1)[1].strip() if ":" in p else ""
                    p = left or right
                # 过滤掉太短的噪声
                if len(p) < 2:
                    continue
                queries.append(p)
            return queries

        results: list[str] = []
        for action, args in ops:
            for q in split_queries(args):
                if action == "add":
                    results.append(add_watch(q))
                else:
                    results.append(remove_watch(q))

        if results:
            return "\n".join(results)

        return None

    return None
