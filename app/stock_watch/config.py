from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[2]

# 运行目录（launchd）优先；避免 Desktop / AI_cursor 各写各的导致群里改自选不同步
_CANONICAL = Path.home() / "stock-watch" / "config" / "stock_watch.yaml"
_LOCAL = ROOT / "config" / "stock_watch.yaml"


def resolve_config_path(path: Path | None = None) -> Path:
    if path is not None:
        return path
    env = os.environ.get("STOCK_WATCH_CONFIG", "").strip()
    if env:
        return Path(env).expanduser()
    if _CANONICAL.exists():
        return _CANONICAL
    return _LOCAL


def config_mirror_paths(primary: Path | None = None) -> list[Path]:
    """保存自选时同步到所有已知副本。"""
    primary = resolve_config_path(primary)
    candidates = [
        primary,
        _CANONICAL,
        Path.home() / "stock-watch" / "config" / "stock_watch.yaml",
        Path.home() / "stock-watch" / "config" / "stock_watch.yaml",
        _LOCAL,
    ]
    seen: set[str] = set()
    out: list[Path] = []
    for p in candidates:
        key = str(p.expanduser())
        if key in seen or not p.parent.exists():
            continue
        seen.add(key)
        out.append(p)
    return out


# 兼容旧引用
DEFAULT_CONFIG = resolve_config_path()


@dataclass(frozen=True)
class WatchItem:
    code: str
    market: str
    name: str

    @property
    def secid(self) -> str:
        prefix = "1" if self.market.lower() in ("sh", "ss") else "0"
        return f"{prefix}.{self.code}"


@dataclass(frozen=True)
class StockWatchConfig:
    watchlist: list[WatchItem]
    quotes_sec: float
    sector_flow_sec: float
    summary_sec: float
    watchlist_pulse_enabled: bool
    window_sec: int
    price_change_pct: float
    speed_pct: float
    volume_ratio: float
    daily_pct_enabled: bool
    daily_pct_threshold: float
    daily_pct_realert_step: float
    minute_vp_enabled: bool
    minute_vp_drop_only: bool
    minute_intrabar_pct: float
    minute_vp_multiple: float
    minute_vp_min_abs_pct: float
    minute_vp_cooldown_sec: int
    fund_flow_summary_enabled: bool
    eod_summary_enabled: bool
    sector_top_n: int
    sector_rotation_enabled: bool
    sector_new_in_top: bool
    sector_rank_jump: int
    cooldown_sec: int
    sessions: list[tuple[str, str]]


def load_config(path: Path | None = None) -> StockWatchConfig:
    cfg_path = resolve_config_path(path)
    raw: dict[str, Any] = yaml.safe_load(cfg_path.read_text(encoding="utf-8")) or {}

    watchlist = [
        WatchItem(
            code=str(item["code"]),
            market=str(item.get("market", "sz")),
            name=str(item.get("name", item["code"])),
        )
        for item in raw.get("watchlist", [])
    ]
    refresh = raw.get("refresh", {})
    alerts = raw.get("alerts", {})
    hours = raw.get("trading_hours", {})
    sessions = [tuple(pair) for pair in hours.get("sessions", [["09:30", "11:30"], ["13:00", "15:00"]])]

    return StockWatchConfig(
        watchlist=watchlist,
        quotes_sec=float(refresh.get("quotes_sec", 1)),
        sector_flow_sec=float(refresh.get("sector_flow_sec", 30)),
        summary_sec=float(refresh.get("summary_sec", 600)),
        watchlist_pulse_enabled=bool(alerts.get("watchlist_pulse_enabled", True)),
        window_sec=int(alerts.get("window_sec", 60)),
        price_change_pct=float(alerts.get("price_change_pct", 2.0)),
        speed_pct=float(alerts.get("speed_pct", 1.5)),
        volume_ratio=float(alerts.get("volume_ratio", 2.5)),
        daily_pct_enabled=bool(alerts.get("daily_pct_enabled", False)),
        daily_pct_threshold=float(alerts.get("daily_pct_threshold", 3.0)),
        daily_pct_realert_step=float(alerts.get("daily_pct_realert_step", 0.5)),
        minute_vp_enabled=bool(alerts.get("minute_vp_enabled", True)),
        minute_vp_drop_only=bool(alerts.get("minute_vp_drop_only", False)),
        minute_intrabar_pct=float(
            alerts.get("minute_intrabar_pct", alerts.get("minute_intrabar_drop_pct", 0.5))
        ),
        minute_vp_multiple=float(alerts.get("minute_vp_multiple", 2.0)),
        minute_vp_min_abs_pct=float(alerts.get("minute_vp_min_abs_pct", 0.25)),
        minute_vp_cooldown_sec=int(alerts.get("minute_vp_cooldown_sec", 90)),
        fund_flow_summary_enabled=bool(alerts.get("fund_flow_summary_enabled", True)),
        eod_summary_enabled=bool(alerts.get("eod_summary_enabled", True)),
        sector_top_n=int(alerts.get("sector_top_n", 5)),
        sector_rotation_enabled=bool(alerts.get("sector_rotation_enabled", True)),
        sector_new_in_top=bool(alerts.get("sector_new_in_top", True)),
        sector_rank_jump=int(alerts.get("sector_rank_jump", 3)),
        cooldown_sec=int(alerts.get("cooldown_sec", 300)),
        sessions=sessions,
    )
