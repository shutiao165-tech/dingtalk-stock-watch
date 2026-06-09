from __future__ import annotations

import logging
from typing import Any

import httpx

logger = logging.getLogger(__name__)

_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36",
    "Referer": "https://quote.eastmoney.com/",
}

# f2 最新价 f3 涨跌幅% f6 成交量 f10 量比 f12 代码 f14 名称 f22 涨速%
QUOTE_FIELDS = "f2,f3,f6,f10,f12,f14,f22,f62"
# 板块：f12 代码 f14 名称 f3 涨跌幅 f62 主力净流入(元)
SECTOR_FIELDS = "f12,f14,f3,f62"

# push2 在部分网络下会空连接；push2delay 为同源备用节点
_API_HOSTS = (
    "https://push2delay.eastmoney.com",
    "https://push2.eastmoney.com",
)


def _safe_float(val: Any, default: float = 0.0) -> float:
    """东方财富缺数时常为 '-'，不能直接用 float('-')。"""
    if val in (None, "", "-", "--"):
        return default
    try:
        return float(val)
    except (TypeError, ValueError):
        return default


def _get(client: httpx.Client, path: str, params: dict[str, Any]) -> dict[str, Any]:
    last_err: Exception | None = None
    for host in _API_HOSTS:
        url = f"{host}{path}"
        try:
            resp = client.get(url, params=params, headers=_HEADERS, timeout=15)
            resp.raise_for_status()
            data = resp.json()
            if data.get("rc") not in (0, None) and data.get("data") is None:
                raise RuntimeError(f"Eastmoney API error: {data}")
            return data
        except (httpx.HTTPError, RuntimeError) as exc:
            last_err = exc
            logger.warning("Eastmoney 请求失败 host=%s path=%s err=%s", host, path, exc)
    raise last_err or RuntimeError("Eastmoney request failed")


def fetch_quotes(client: httpx.Client, secids: list[str]) -> list[dict[str, Any]]:
    if not secids:
        return []
    data = _get(
        client,
        "/api/qt/ulist.np/get",
        {
            "fltt": "2",
            "invt": "2",
            "fields": QUOTE_FIELDS,
            "secids": ",".join(secids),
        },
    )
    diff = (data.get("data") or {}).get("diff") or []
    rows: list[dict[str, Any]] = []
    for item in diff:
        price = item.get("f2")
        if price in ("-", None):
            continue
        rows.append(
            {
                "code": str(item.get("f12", "")),
                "name": str(item.get("f14", "")),
                "price": _safe_float(price),
                "pct": _safe_float(item.get("f3")),
                "volume": _safe_float(item.get("f6")),
                "volume_ratio": _safe_float(item.get("f10")),
                "speed_pct": _safe_float(item.get("f22")),
                "main_net": _safe_float(item.get("f62")),
            }
        )
    return rows


def fetch_industry_fund_flow(client: httpx.Client, limit: int = 30) -> list[dict[str, Any]]:
    """行业板块按主力净流入排序（当日）。"""
    data = _get(
        client,
        "/api/qt/clist/get",
        {
            "pn": "1",
            "pz": str(limit),
            "po": "1",
            "np": "1",
            "ut": "bd1d9ddb04089700cf9c27f6f7426281",
            "fltt": "2",
            "invt": "2",
            "fid": "f62",
            "fs": "m:90+t:2",
            "fields": SECTOR_FIELDS,
        },
    )
    diff = (data.get("data") or {}).get("diff") or []
    rows: list[dict[str, Any]] = []
    for rank, item in enumerate(diff, start=1):
        net = item.get("f62")
        if net in ("-", None):
            continue
        rows.append(
            {
                "rank": rank,
                "code": str(item.get("f12", "")),
                "name": str(item.get("f14", "")),
                "pct": _safe_float(item.get("f3")),
                "main_net_yi": _safe_float(net) / 1e8,
            }
        )
    return rows
