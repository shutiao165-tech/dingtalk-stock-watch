from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import httpx
import yaml

from app.stock_watch.config import WatchItem, config_mirror_paths, load_config, resolve_config_path

MAX_WATCHLIST = 30
_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36",
    "Referer": "https://quote.eastmoney.com/",
}


def _read_raw(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def list_watchlist(path: Path | None = None) -> list[WatchItem]:
    return load_config(path).watchlist


def save_watchlist(items: list[WatchItem], path: Path | None = None) -> None:
    primary = resolve_config_path(path)
    raw = _read_raw(primary)
    raw["watchlist"] = [
        {"code": w.code, "market": w.market, "name": w.name} for w in items
    ]
    content = yaml.dump(
        raw, allow_unicode=True, default_flow_style=False, sort_keys=False
    )
    for cfg_path in config_mirror_paths(primary):
        cfg_path.parent.mkdir(parents=True, exist_ok=True)
        cfg_path.write_text(content, encoding="utf-8")


def _market_from_mkt(mkt: str | int | None, code: str) -> str:
    if mkt in (1, "1"):
        return "sh"
    if mkt in (0, "0"):
        return "sz"
    if code.startswith(("6", "5")):
        return "sh"
    return "sz"


def search_stock(query: str, client: httpx.Client | None = None) -> WatchItem | None:
    """按股票代码或名称解析 A 股，失败返回 None。"""
    q = query.strip()
    if not q:
        return None

    own_client = client is None
    if own_client:
        client = httpx.Client(trust_env=False, timeout=15)
    try:
        # 代码也走 suggest：可拿到中文名称（例如 688257 -> 新锐股份）
        if re.fullmatch(r"\d{6}", q):
            resp = client.get(
                "https://searchapi.eastmoney.com/api/suggest/get",
                params={"input": q, "type": "14"},
                headers=_HEADERS,
            )
            resp.raise_for_status()
            data = resp.json()
            table = (data.get("QuotationCodeTable") or {}).get("Data") or []
            for row in table:
                code = str(row.get("Code", ""))
                if code != q:
                    continue
                name = str(row.get("Name", "")) or q
                market = _market_from_mkt(row.get("MktNum"), code)
                return WatchItem(code=code, market=market, name=name)
            market = "sh" if q.startswith(("6", "5")) else "sz"
            return WatchItem(code=q, market=market, name=q)

        resp = client.get(
            "https://searchapi.eastmoney.com/api/suggest/get",
            params={"input": q, "type": "14"},
            headers=_HEADERS,
        )
        resp.raise_for_status()
        data = resp.json()
        table = (data.get("QuotationCodeTable") or {}).get("Data") or []
        for row in table:
            name = str(row.get("Name", ""))
            code = str(row.get("Code", ""))
            if len(code) != 6:
                continue
            # 优先 A 股（含科创板/创业板/主板）。东方财富字段有时不含“股/A”，不要误过滤。
            security_type = str(row.get("SecurityTypeName", "")).strip()
            market = _market_from_mkt(row.get("MktNum"), code)
            if market not in ("sh", "sz"):
                continue
            # 明确排除非 A 股常见类型
            if security_type and any(
                k in security_type
                for k in (
                    "港",
                    "美",
                    "期货",
                    "期权",
                    "基金",
                    "债",
                    "指数",
                    "外汇",
                    "现货",
                    "期指",
                )
            ):
                continue
            return WatchItem(code=code, market=market, name=name)
        return None
    finally:
        if own_client:
            client.close()


def add_watch(query: str, path: Path | None = None) -> str:
    cfg_path = resolve_config_path(path)
    items = list_watchlist(cfg_path)
    if len(items) >= MAX_WATCHLIST:
        return f"自选股已达上限 {MAX_WATCHLIST} 只，请先删除后再加。"

    found = search_stock(query)
    if not found:
        return f"未找到股票「{query}」，请发 6 位代码或完整名称，如：加自选 铂科新材"

    if any(w.code == found.code for w in items):
        return f"{found.name}({found.code}) 已在自选列表中。"

    items.append(found)
    save_watchlist(items, cfg_path)
    return f"已加入自选：{found.name}({found.code})，共 {len(items)} 只。盯盘进程约 1 秒内生效。"


def remove_watch(query: str, path: Path | None = None) -> str:
    cfg_path = resolve_config_path(path)
    items = list_watchlist(cfg_path)
    if not items:
        return "当前自选列表为空。"

    q = query.strip()
    target: WatchItem | None = None
    if re.fullmatch(r"\d{6}", q):
        target = next((w for w in items if w.code == q), None)
    else:
        matches = [w for w in items if q in w.name or w.name in q]
        if len(matches) == 1:
            target = matches[0]
        elif len(matches) > 1:
            names = "、".join(f"{w.name}({w.code})" for w in matches)
            return f"匹配到多只：{names}，请发代码或全名删除，如：删自选 300811"

    if not target:
        found = search_stock(q)
        if found:
            target = next((w for w in items if w.code == found.code), None)

    if not target:
        return f"自选列表中没有「{query}」。"

    items = [w for w in items if w.code != target.code]
    save_watchlist(items, cfg_path)
    return f"已移除自选：{target.name}({target.code})，剩余 {len(items)} 只。"


def format_watchlist(path: Path | None = None) -> str:
    items = list_watchlist(path)
    if not items:
        return "当前自选为空。发送「加自选 股票名」添加，例如：加自选 宁德时代"
    lines = [f"当前自选（{len(items)} 只）："]
    for i, w in enumerate(items, 1):
        lines.append(f"{i}. {w.name}  {w.code}  ({w.market.upper()})")
    return "\n".join(lines)
