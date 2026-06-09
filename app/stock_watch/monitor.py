from __future__ import annotations

import logging
import os
import time
from datetime import datetime, time as dt_time
from zoneinfo import ZoneInfo

import httpx

from app.config import settings
from app.stock_watch.alerts import AlertState
from app.stock_watch.config import StockWatchConfig, WatchItem, load_config
from app.stock_watch.eastmoney import fetch_industry_fund_flow, fetch_quotes

logger = logging.getLogger(__name__)
TZ = ZoneInfo("Asia/Shanghai")

_MINUTE_EPS = 1e-9


def _pct_change(open_price: float, close_price: float) -> float:
    if open_price <= 0:
        return 0.0
    return (close_price - open_price) / open_price * 100


def _fmt_vol_wan(v: float) -> str:
    """成交量差分（手/股）仅用于倍量对比，展示为万。"""
    return f"{v / 1e4:.0f}万"


def _projected_minute_vol(cur_v: float, now: datetime) -> float:
    """按当分钟已过去时长外推整分钟成交，避免盘初误报。"""
    elapsed = max(now.second + now.microsecond / 1_000_000, 8.0)
    return cur_v * (60.0 / elapsed)


def _minute_vp_message(
    *,
    name: str,
    code: str,
    direction: str,
    phase: str,
    now: datetime,
    open_p: float,
    close_p: float,
    high: float,
    low: float,
    minute_pct: float,
    cur_vol: float,
    prev_vol: float,
    multiple: float,
    q: dict,
) -> str:
    prev = _fmt_vol_wan(prev_vol) if prev_vol > 0 else "--"
    cur = _fmt_vol_wan(cur_vol)
    extra = "≈" if phase == "盘中" else ""
    return (
        f"{now:%H:%M}{phase} 【1分钟倍量{direction}】{name}\n"
        f"{minute_pct:+.2f}%  {multiple:.2f}x  成交{extra}{cur}/{prev}  "
        f"现价{close_p:.2f}  今日{q['pct']:+.2f}%"
    )


def _try_minute_vp_alert(
    cfg: StockWatchConfig,
    state: AlertState,
    *,
    w: WatchItem,
    q: dict,
    now: datetime,
    phase: str,
    open_p: float,
    close_p: float,
    high: float,
    low: float,
    cur_vol: float,
    prev_vol: float,
    use_projected: bool,
) -> str | None:
    if cur_vol <= 0 or prev_vol <= 0:
        return None
    eff_vol = _projected_minute_vol(cur_vol, now) if use_projected else cur_vol
    multiple = eff_vol / max(prev_vol, _MINUTE_EPS)
    minute_pct = _pct_change(open_p, close_p)
    if abs(minute_pct) < cfg.minute_vp_min_abs_pct:
        return None
    if multiple < cfg.minute_vp_multiple:
        return None
    is_drop = minute_pct < 0
    if cfg.minute_vp_drop_only and not is_drop:
        return None
    direction = "跌" if is_drop else "涨"
    key = f"mvp:{w.code}:{direction}"
    if not state.should_fire(key, cfg.minute_vp_cooldown_sec):
        return None
    return _minute_vp_message(
        name=w.name,
        code=w.code,
        direction=direction,
        phase=phase,
        now=now,
        open_p=open_p,
        close_p=close_p,
        high=high,
        low=low,
        minute_pct=minute_pct,
        cur_vol=eff_vol if use_projected else cur_vol,
        prev_vol=prev_vol,
        multiple=multiple,
        q=q,
    )


def _check_minute_volume_price(
    cfg: StockWatchConfig,
    state: AlertState,
    items: list[WatchItem],
    quotes: list[dict],
    now: datetime,
    minute_state: dict,
) -> list[str]:
    """1 分钟倍量涨跌：收线确认 + 盘中自高/低点突破（不等整分）。"""
    if not cfg.minute_vp_enabled:
        return []
    by_code = {q["code"]: q for q in quotes}
    current_minute = now.strftime("%Y-%m-%d %H:%M")

    last_cum: dict[str, float] = minute_state.setdefault("last_cum", {})
    cur_minute: str | None = minute_state.get("cur_minute")
    cur: dict[str, dict] = minute_state.setdefault("cur", {})
    prev_vol: dict[str, float] = minute_state.setdefault("prev_vol", {})

    messages: list[str] = []

    if cur_minute is None:
        minute_state["cur_minute"] = current_minute
        cur_minute = current_minute
    elif current_minute != cur_minute:
        for w in items:
            agg = cur.get(w.code)
            if not agg:
                continue
            q = by_code.get(w.code)
            if not q:
                continue
            v = float(agg.get("vol") or 0.0)
            prev = float(prev_vol.get(w.code) or 0.0)
            msg = _try_minute_vp_alert(
                cfg,
                state,
                w=w,
                q=q,
                now=now,
                phase="收线",
                open_p=float(agg["open"]),
                close_p=float(agg["close"]),
                high=float(agg.get("high") or agg["close"]),
                low=float(agg.get("low") or agg["close"]),
                cur_vol=v,
                prev_vol=prev,
                use_projected=False,
            )
            if msg:
                messages.append(msg)
            prev_vol[w.code] = v
        cur.clear()
        minute_state["cur_minute"] = current_minute

    intrabar_pct = cfg.minute_intrabar_pct
    for w in items:
        q = by_code.get(w.code)
        if not q:
            continue
        price = float(q["price"])
        cum = float(q.get("volume") or 0.0)
        last = float(last_cum.get(w.code) or 0.0)
        delta = cum - last
        if delta < 0:
            delta = 0.0
        last_cum[w.code] = cum

        agg = cur.get(w.code)
        if not agg:
            cur[w.code] = {
                "open": price,
                "close": price,
                "high": price,
                "low": price,
                "vol": max(0.0, delta),
            }
            continue

        agg["close"] = price
        agg["high"] = max(float(agg.get("high") or price), price)
        agg["low"] = min(float(agg.get("low") or price), price)
        agg["vol"] = float(agg.get("vol") or 0.0) + max(0.0, delta)

        if intrabar_pct <= 0:
            continue

        high = float(agg["high"])
        low = float(agg["low"])
        prev = float(prev_vol.get(w.code) or 0.0)
        cur_v = float(agg["vol"] or 0.0)
        drop_from_high = (high - price) / high * 100 if high > 0 else 0.0
        rise_from_low = (price - low) / low * 100 if low > 0 else 0.0
        open_p = float(agg["open"])

        if drop_from_high >= intrabar_pct:
            msg = _try_minute_vp_alert(
                cfg,
                state,
                w=w,
                q=q,
                now=now,
                phase="盘中",
                open_p=high,
                close_p=price,
                high=high,
                low=low,
                cur_vol=cur_v,
                prev_vol=prev,
                use_projected=True,
            )
            if msg:
                messages.append(msg)

        if not cfg.minute_vp_drop_only and rise_from_low >= intrabar_pct:
            msg = _try_minute_vp_alert(
                cfg,
                state,
                w=w,
                q=q,
                now=now,
                phase="盘中",
                open_p=low,
                close_p=price,
                high=high,
                low=low,
                cur_vol=cur_v,
                prev_vol=prev,
                use_projected=True,
            )
            if msg:
                messages.append(msg)

    return messages


def _dingtalk_keyword() -> str:
    return os.getenv("DINGTALK_WEBHOOK_KEYWORD", os.getenv("STOCK_WATCH_DINGTALK_KEYWORD", "盯盘")).strip()


def send_dingtalk(text: str) -> bool:
    """优先用应用机器人推送到已绑定群；否则回退 Webhook。失败只记日志，不抛异常。"""
    from app.dingtalk_notify import send_group_text

    try:
        send_group_text(text)
        return True
    except ValueError as exc:
        logger.info("应用机器人推送跳过: %s", exc)
    except Exception as exc:
        logger.warning("应用机器人推送失败，尝试 Webhook: %s", exc)

    webhook = settings.dingtalk_group_webhook
    if not webhook:
        logger.warning(
            "无法推送：请先在群里 @大牛创造者 发一条消息以绑定本群，或配置 DINGTALK_GROUP_WEBHOOK"
        )
        return False
    keyword = _dingtalk_keyword()
    content = f"{keyword}\n{text}" if keyword and keyword not in text else text
    payload = {"msgtype": "text", "text": {"content": content}}
    try:
        with httpx.Client(timeout=30, trust_env=False) as client:
            resp = client.post(webhook, json=payload)
            resp.raise_for_status()
            body = resp.json()
            if body.get("errcode") not in (0, None):
                raise RuntimeError(f"DingTalk webhook error: {body}")
        return True
    except Exception as exc:
        logger.warning("钉钉推送失败: %s", exc)
        return False


def in_trading_session(cfg: StockWatchConfig, now: datetime | None = None) -> bool:
    now = now or datetime.now(TZ)
    if now.weekday() >= 5:
        return False
    t = now.time()
    for start_s, end_s in cfg.sessions:
        start = dt_time.fromisoformat(start_s)
        end = dt_time.fromisoformat(end_s)
        if start <= t <= end:
            return True
    return False


def _fmt_money_yi(v: float) -> str:
    sign = "+" if v >= 0 else ""
    return f"{sign}{v:.2f}亿"


def _check_watchlist_alerts(
    cfg: StockWatchConfig,
    state: AlertState,
    items: list[WatchItem],
    quotes: list[dict],
) -> list[str]:
    by_code = {q["code"]: q for q in quotes}
    messages: list[str] = []
    for w in items:
        q = by_code.get(w.code)
        if not q:
            continue
        window_chg = state.record_price(w.code, q["price"], cfg.window_sec)
        pulse: list[str] = []
        if window_chg is not None and abs(window_chg) >= cfg.price_change_pct:
            pulse.append(f"{cfg.window_sec}秒涨跌 {window_chg:+.2f}%")
        if abs(q["speed_pct"]) >= cfg.speed_pct:
            pulse.append(f"涨速 {q['speed_pct']:+.2f}%")
        if q["volume_ratio"] >= cfg.volume_ratio:
            pulse.append(f"量比 {q['volume_ratio']:.2f}")

        if pulse and state.should_fire(f"stock:{w.code}:pulse", cfg.cooldown_sec):
            messages.append(
                f"【异动】{w.name}({w.code})\n"
                f"现价 {q['price']:.2f}  今日 {q['pct']:+.2f}%\n"
                + "  ".join(pulse)
            )

        if cfg.daily_pct_enabled and abs(q["pct"]) >= cfg.daily_pct_threshold:
            last = state.last_daily_alert_pct.get(w.code)
            step = cfg.daily_pct_realert_step
            worsened = last is None or abs(q["pct"]) >= abs(last) + step
            if worsened and state.should_fire(f"stock:{w.code}:daily", cfg.cooldown_sec):
                state.last_daily_alert_pct[w.code] = float(q["pct"])
                detail = f"今日累计 {q['pct']:+.2f}%"
                if last is not None:
                    detail += f"（较上次告警扩大 {abs(q['pct']) - abs(last):.2f}pt）"
                messages.append(
                    f"【异动】{w.name}({w.code})\n"
                    f"现价 {q['price']:.2f}  今日 {q['pct']:+.2f}%\n"
                    + detail
                )
    return messages


def _check_sector_rotation(
    cfg: StockWatchConfig,
    state: AlertState,
    sectors: list[dict],
) -> list[str]:
    if not sectors:
        return []
    top_n = cfg.sector_top_n
    current_top = sectors[:top_n]
    messages: list[str] = []
    new_codes = {s["code"] for s in current_top}
    prev_ranks = state.last_sector_ranks

    if cfg.sector_new_in_top and prev_ranks:
        for s in current_top:
            if s["code"] not in prev_ranks:
                key = f"sector_new:{s['code']}"
                if state.should_fire(key, cfg.cooldown_sec):
                    messages.append(
                        f"【板块轮动】{s['name']} 冲进净流入 Top{top_n}\n"
                        f"主力净流入 {_fmt_money_yi(s['main_net_yi'])}  板块涨跌 {s['pct']:+.2f}%"
                    )

    for s in sectors:
        old_rank = prev_ranks.get(s["code"])
        if old_rank is not None:
            jump = old_rank - s["rank"]
            if jump >= cfg.sector_rank_jump:
                key = f"sector_jump:{s['code']}"
                if state.should_fire(key, cfg.cooldown_sec):
                    messages.append(
                        f"【板块轮动】{s['name']} 排名上升 {jump} 位 → 第{s['rank']}名\n"
                        f"主力净流入 {_fmt_money_yi(s['main_net_yi'])}"
                    )

    state.last_sector_ranks = {s["code"]: s["rank"] for s in sectors}
    return messages


def _format_fund_flow_summary(sectors: list[dict], top_n: int = 5) -> str:
    inflow = sorted(sectors, key=lambda x: x["main_net_yi"], reverse=True)[:top_n]
    outflow = sorted(sectors, key=lambda x: x["main_net_yi"])[:top_n]
    lines = ["【资金流向简报】行业板块（主力净流入）"]
    lines.append("▲ 流入前列：")
    for s in inflow:
        lines.append(f"  {s['name']} {_fmt_money_yi(s['main_net_yi'])} ({s['pct']:+.2f}%)")
    lines.append("▼ 流出前列：")
    for s in outflow:
        lines.append(f"  {s['name']} {_fmt_money_yi(s['main_net_yi'])} ({s['pct']:+.2f}%)")
    return "\n".join(lines)

def _format_index_line(index_quotes: list[dict]) -> str:
    if not index_quotes:
        return "大盘：暂无数据"
    parts = []
    for q in index_quotes:
        name = str(q.get("name") or "").strip()
        code = str(q.get("code") or "").strip()
        pct = float(q.get("pct") or 0.0)
        price = float(q.get("price") or 0.0)
        label = name or code
        parts.append(f"{label} {price:.0f} ({pct:+.2f}%)")
    return "大盘：" + "  |  ".join(parts)


def run_eod_report(config_path: str | None = None) -> None:
    """收盘复盘：自选表现 + 大盘概览 + 行业资金一句话。"""
    from pathlib import Path

    cfg = load_config(Path(config_path) if config_path else None)
    if not cfg.eod_summary_enabled:
        logger.info("收盘复盘已关闭，跳过")
        return

    now = datetime.now(TZ)
    secids = [w.secid for w in cfg.watchlist]

    # 常用指数（上证/深成指/创业板/沪深300）
    index_secids = ["1.000001", "0.399001", "0.399006", "1.000300"]

    with httpx.Client(trust_env=False) as client:
        quotes = fetch_quotes(client, secids)
        index_quotes = fetch_quotes(client, index_secids)
        try:
            sectors = fetch_industry_fund_flow(client, limit=30)
        except Exception as exc:
            logger.warning("板块资金流拉取失败: %s", exc)
            sectors = []

    # 自选股按涨跌幅排序
    by_code = {q["code"]: q for q in quotes}
    rows = []
    for w in cfg.watchlist:
        q = by_code.get(w.code)
        if not q:
            rows.append((w.name, w.code, None, None))
            continue
        rows.append((w.name, w.code, float(q["pct"]), float(q["price"])))
    rows.sort(key=lambda x: (x[2] is None, -(x[2] or -1e9)))

    lines = [f"【收盘复盘】{now.strftime('%Y-%m-%d')}"]
    lines.append(_format_index_line(index_quotes))

    lines.append("")
    lines.append("自选：")
    for name, code, pct, price in rows[:10]:
        if pct is None or price is None:
            lines.append(f"- {name}({code}) --")
        else:
            lines.append(f"- {name}({code}) {price:.2f} ({pct:+.2f}%)")

    if sectors:
        inflow = sorted(sectors, key=lambda x: x["main_net_yi"], reverse=True)[:3]
        outflow = sorted(sectors, key=lambda x: x["main_net_yi"])[:3]
        inflow_s = "、".join(f"{s['name']}{_fmt_money_yi(s['main_net_yi'])}" for s in inflow)
        outflow_s = "、".join(f"{s['name']}{_fmt_money_yi(s['main_net_yi'])}" for s in outflow)
        lines.append("")
        lines.append(f"行业资金：流入 {inflow_s}；流出 {outflow_s}")

    lines.append("")
    lines.append("以上为公开行情复盘，不构成投资建议。")

    send_dingtalk("\n".join(lines))
    logger.info("收盘复盘已推送")


def run_test_report(config_path: str | None = None) -> None:
    """收盘/休市也可跑：拉一次行情+板块并推送钉钉，用于连通性测试。"""
    from pathlib import Path

    cfg = load_config(Path(config_path) if config_path else None)
    secids = [w.secid for w in cfg.watchlist]
    now = datetime.now(TZ)
    session = "交易中" if in_trading_session(cfg, now) else "已收盘/非交易时段"

    with httpx.Client(trust_env=False) as client:
        quotes = fetch_quotes(client, secids)
        try:
            sectors = fetch_industry_fund_flow(client, limit=30)
        except Exception as exc:
            logger.warning("板块资金流拉取失败: %s", exc)
            sectors = []

    if not quotes:
        raise RuntimeError("未获取到自选股行情，请检查网络或股票代码配置")

    lines = [
        f"【收盘测试】盯盘连通正常 ({now.strftime('%Y-%m-%d %H:%M')} {session})",
        "",
        "—— 自选股（收盘/最新价）——",
    ]
    for w in cfg.watchlist:
        q = next((x for x in quotes if x["code"] == w.code), None)
        if q:
            lines.append(
                f"{w.name}({w.code})  {q['price']:.2f}  今日{q['pct']:+.2f}%  "
                f"量比{q['volume_ratio']:.2f}  涨速{q['speed_pct']:+.2f}%"
            )
        else:
            lines.append(f"{w.name}({w.code})  暂无数据")

    if sectors:
        lines.extend(["", _format_fund_flow_summary(sectors, cfg.sector_top_n)])

    lines.extend(
        [
            "",
            "—— 说明 ——",
            "非交易时段不会触发「异动/板块轮动」实时告警（涨速多为 0）。",
            "正式盯盘请在交易时段运行: python scripts/run_stock_watch.py",
        ]
    )
    report = "\n".join(lines)
    try:
        send_dingtalk(report)
        logger.info("收盘测试报告已推送钉钉")
    except Exception as exc:
        logger.warning("钉钉 Webhook 推送失败（@对话机器人不受影响）: %s", exc)
        print(report)


def _format_watchlist_line(items: list[WatchItem], quotes: list[dict]) -> str:
    by_code = {q["code"]: q for q in quotes}
    if not items:
        return "自选股：暂无（自选列表为空）"
    parts = []
    for w in items:
        q = by_code.get(w.code)
        if q:
            parts.append(f"{w.name} {q['price']:.2f} ({q['pct']:+.2f}%)")
        else:
            parts.append(f"{w.name} --")
    # 用中文冒号 + 分隔，避免钉钉折叠/截断时只剩 “自选股 |”
    return "自选股：" + "  |  ".join(parts)


def run_monitor(config_path: str | None = None) -> None:
    from pathlib import Path

    cfg = load_config(Path(config_path) if config_path else None)
    eod_sent = Path(__file__).resolve().parents[2] / "logs" / "eod-summary.sent"

    state = AlertState()
    secids = [w.secid for w in cfg.watchlist]
    last_sector_fetch = 0.0
    last_summary = 0.0
    last_sectors: list[dict] = []
    error_cooldown_key = "api_error"
    minute_state: dict = {}
    last_watch_codes: tuple[str, ...] = tuple(w.code for w in cfg.watchlist)

    logger.info(
        "盯盘启动 自选股=%s 行情间隔=%ss 板块间隔=%ss",
        [w.name for w in cfg.watchlist],
        cfg.quotes_sec,
        cfg.sector_flow_sec,
    )
    try:
        morning_sent = Path(__file__).resolve().parents[2] / "logs" / "morning-ready.sent"
        stamp = datetime.now(TZ).strftime("%Y-%m-%d")
        hm = (datetime.now(TZ).hour, datetime.now(TZ).minute)
        skip_startup_push = (
            morning_sent.exists()
            and morning_sent.read_text(encoding="utf-8").strip() == stamp
            and (9, 25) <= hm <= (9, 35)
        )
        if not skip_startup_push:
            send_dingtalk(
                f"盯盘已启动（仅 1 分钟倍量涨跌）\n"
                f"监控: {', '.join(f'{w.name}({w.code})' for w in cfg.watchlist)}\n"
                f"条件: 分钟涨跌≥{cfg.minute_vp_min_abs_pct}% 且成交≥上分钟{cfg.minute_vp_multiple}x；"
                f"盘中自高/低点波动≥{cfg.minute_intrabar_pct}% 也会报\n"
                f"刷新 {cfg.quotes_sec}s | 同方向冷却 {cfg.minute_vp_cooldown_sec}s"
            )
    except Exception as exc:
        logger.warning("启动通知推送失败（盯盘继续运行）: %s", exc)

    with httpx.Client(trust_env=False) as client:
        while True:
            try:
                now = datetime.now(TZ)
                if not in_trading_session(cfg, now):
                    # 收盘复盘：不依赖 launchd 调度，15:10 后只推一次
                    if cfg.eod_summary_enabled and now.weekday() < 5 and (now.hour, now.minute) >= (15, 10):
                        stamp = now.strftime("%Y-%m-%d")
                        last = eod_sent.read_text(encoding="utf-8").strip() if eod_sent.exists() else ""
                        if last != stamp:
                            try:
                                run_eod_report(config_path=config_path)
                                eod_sent.parent.mkdir(parents=True, exist_ok=True)
                                eod_sent.write_text(stamp, encoding="utf-8")
                                logger.info("已触发收盘复盘推送 stamp=%s", stamp)
                            except Exception as exc:
                                logger.warning("收盘复盘触发失败: %s", exc)
                    time.sleep(30)
                    continue

                # 支持小牛在群里改自选后热加载（统一读 ~/AI_cursor 配置）
                cfg = load_config(Path(config_path) if config_path else None)
                cfg_watchlist = cfg.watchlist
                watch_codes = tuple(w.code for w in cfg_watchlist)
                if watch_codes != last_watch_codes:
                    logger.info(
                        "自选列表已更新: %s",
                        [f"{w.name}({w.code})" for w in cfg_watchlist],
                    )
                    last_watch_codes = watch_codes
                secids = [w.secid for w in cfg_watchlist]

                t0 = time.monotonic()
                quotes = fetch_quotes(client, secids)
                if cfg.watchlist_pulse_enabled:
                    for msg in _check_watchlist_alerts(cfg, state, cfg_watchlist, quotes):
                        send_dingtalk(msg)
                        logger.info("推送异动: %s", msg.split("\n")[0])

                for msg in _check_minute_volume_price(
                    cfg, state, cfg_watchlist, quotes, now, minute_state
                ):
                    if send_dingtalk(msg):
                        logger.info("推送1分钟量价: %s", msg.split("\n")[0])

                if t0 - last_sector_fetch >= cfg.sector_flow_sec:
                    last_sectors = fetch_industry_fund_flow(client, limit=30)
                    last_sector_fetch = t0
                    if cfg.sector_rotation_enabled:
                        for msg in _check_sector_rotation(cfg, state, last_sectors):
                            send_dingtalk(msg)
                            logger.info("推送板块: %s", msg.split("\n")[0])

                if cfg.fund_flow_summary_enabled and last_sectors and t0 - last_summary >= cfg.summary_sec:
                    summary = _format_fund_flow_summary(last_sectors, cfg.sector_top_n)
                    watch_line = _format_watchlist_line(cfg_watchlist, quotes)
                    send_dingtalk(f"{summary}\n\n{watch_line}")
                    last_summary = t0
                    logger.info("推送定时简报")

                elapsed = time.monotonic() - t0
                time.sleep(max(0.05, cfg.quotes_sec - elapsed))

            except KeyboardInterrupt:
                send_dingtalk("盯盘服务已手动停止")
                logger.info("用户中断，退出")
                break
            except Exception as exc:
                logger.exception("盯盘循环异常")
                if state.should_fire(error_cooldown_key, 600):
                    send_dingtalk(f"【盯盘异常】{exc}\n请检查网络或数据源是否限流")
                time.sleep(5)
