from __future__ import annotations

import re
from datetime import datetime
from zoneinfo import ZoneInfo

import httpx

from app.stock_watch.config import WatchItem, load_config
from app.stock_watch.eastmoney import fetch_industry_fund_flow, fetch_quotes
from app.stock_watch.monitor import in_trading_session
from app.stock_watch.watchlist_store import search_stock

TZ = ZoneInfo("Asia/Shanghai")

_NAME_PATTERNS = (
    r"(?:分析|看看|查一下|了解一下|走势|怎么样|能买吗|估值|点评)[\s:：、]*([^\s，,。.?？!！\d]{2,12})",
    r"([^\s\d]{2,8})(?:怎么样|能买吗|走势如何|估值如何)",
)


def _market_from_code(code: str) -> str:
    return "sh" if code.startswith(("6", "5")) else "sz"


def extract_related_stocks(text: str) -> list[WatchItem]:
    """从用户问题中解析可能相关的 A 股（代码、自选名、搜索）。"""
    seen: set[str] = set()
    items: list[WatchItem] = []

    def add(item: WatchItem | None) -> None:
        if not item or item.code in seen:
            return
        seen.add(item.code)
        items.append(item)

    for code in re.findall(r"\d{6}", text):
        add(
            WatchItem(
                code=code,
                market=_market_from_code(code),
                name=code,
            )
        )

    cfg = load_config()
    for w in cfg.watchlist:
        if w.name in text:
            add(w)

    for pat in _NAME_PATTERNS:
        m = re.search(pat, text)
        if m:
            add(search_stock(m.group(1).strip()))

    # 未点名时至少带上全部自选，便于「今天自选怎么样」类问题
    if not items:
        items = list(cfg.watchlist)
    return items[:8]


def build_market_context(text: str, client: httpx.Client | None = None) -> str:
    """拉取行情与板块资金，拼成给大模型的上下文（纯文本）。"""
    cfg = load_config()
    now = datetime.now(TZ)
    session = "交易中" if in_trading_session(cfg, now) else "已收盘/非交易时段"
    related = extract_related_stocks(text)
    secids = [w.secid for w in related]

    own = client is None
    if own:
        client = httpx.Client(trust_env=False, timeout=20)

    lines = [
        f"数据时间：{now.strftime('%Y-%m-%d %H:%M:%S')}（北京时间）",
        f"市场状态：{session}",
        f"当前自选股：{', '.join(f'{w.name}({w.code})' for w in cfg.watchlist) or '无'}",
        "",
        "—— 相关个股行情（东方财富 push2，Level-1）——",
    ]

    try:
        quotes = fetch_quotes(client, secids) if secids else []
        by_code = {q["code"]: q for q in quotes}
        for w in related:
            q = by_code.get(w.code)
            if q:
                lines.append(
                    f"{w.name}({w.code})  现价{q['price']:.2f}  今日{q['pct']:+.2f}%  "
                    f"量比{q['volume_ratio']:.2f}  涨速{q['speed_pct']:+.2f}%"
                )
            else:
                lines.append(f"{w.name}({w.code})  暂无行情数据")
    except Exception as exc:
        lines.append(f"（个股行情拉取失败：{exc}）")

    lines.extend(["", "—— 行业板块主力净流入 Top10 ——"])
    try:
        sectors = fetch_industry_fund_flow(client, limit=30)
        for s in sectors[:10]:
            lines.append(
                f"#{s['rank']} {s['name']}  净流入{s['main_net_yi']:+.2f}亿  板块{s['pct']:+.2f}%"
            )
        if sectors:
            tail = sectors[-3:]
            lines.append("… 净流出靠后：")
            for s in tail:
                lines.append(
                    f"  {s['name']}  净流入{s['main_net_yi']:+.2f}亿  ({s['pct']:+.2f}%)"
                )
    except Exception as exc:
        lines.append(f"（板块资金拉取失败：{exc}）")

    if own and client is not None:
        client.close()

    return "\n".join(lines)
