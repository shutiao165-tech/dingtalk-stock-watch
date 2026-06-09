from __future__ import annotations

import time
from collections import deque
from dataclasses import dataclass, field


@dataclass
class PriceSnapshot:
    ts: float
    price: float


@dataclass
class AlertState:
    price_history: dict[str, deque[PriceSnapshot]] = field(default_factory=dict)
    last_sector_ranks: dict[str, int] = field(default_factory=dict)
    last_alert_at: dict[str, float] = field(default_factory=dict)
    last_daily_alert_pct: dict[str, float] = field(default_factory=dict)

    def record_price(self, code: str, price: float, window_sec: int) -> float | None:
        """返回 window 内涨跌幅 %，数据不足时返回 None。"""
        now = time.time()
        hist = self.price_history.setdefault(code, deque())
        hist.append(PriceSnapshot(now, price))
        cutoff = now - window_sec
        while hist and hist[0].ts < cutoff:
            hist.popleft()
        if len(hist) < 2:
            return None
        base = hist[0].price
        if base <= 0:
            return None
        return (price - base) / base * 100

    def should_fire(self, key: str, cooldown_sec: int) -> bool:
        now = time.time()
        last = self.last_alert_at.get(key, 0)
        if now - last < cooldown_sec:
            return False
        self.last_alert_at[key] = now
        return True
