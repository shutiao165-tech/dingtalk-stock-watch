#!/usr/bin/env python3
"""工作日由 launchd 在 9:25 拉起，15:10 自动停止盯盘。"""
from __future__ import annotations

import os
import signal
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
TZ = ZoneInfo("Asia/Shanghai")
PIDFILE = ROOT / "logs" / "stock-watch.pid"
LOG = ROOT / "logs" / "stock-watch.log"
STOP_AFTER = (15, 10)
EOD_SENT = ROOT / "logs" / "eod-summary.sent"
MORNING_SENT = ROOT / "logs" / "morning-ready.sent"
MORNING_WINDOW = ((9, 25), (9, 35))


def log(msg: str) -> None:
    LOG.parent.mkdir(parents=True, exist_ok=True)
    line = f"{datetime.now(TZ):%Y-%m-%d %H:%M:%S} {msg}\n"
    with LOG.open("a", encoding="utf-8") as f:
        f.write(line)


def _in_watch_window(now: datetime) -> bool:
    """工作日 9:25–15:10（含）才需要盯盘调度进程。"""
    if now.weekday() >= 5:
        return False
    hm = (now.hour, now.minute)
    if hm < (9, 25):
        return False
    return hm <= STOP_AFTER


class _MonitorHandle:
    """接管已有 pid 或包装新启动的子进程，统一监控退出。"""

    def __init__(self, pid: int, popen: subprocess.Popen | None = None) -> None:
        self.pid = pid
        self._popen = popen

    def poll(self) -> int | None:
        if self._popen is not None:
            return self._popen.poll()
        try:
            os.kill(self.pid, 0)
            return None
        except OSError:
            return -1


def _adopt_running() -> _MonitorHandle | None:
    if not PIDFILE.exists():
        return None
    try:
        old = int(PIDFILE.read_text().strip())
        os.kill(old, 0)
        return _MonitorHandle(old)
    except (OSError, ValueError):
        PIDFILE.unlink(missing_ok=True)
        return None


def _in_morning_window(now: datetime) -> bool:
    hm = (now.hour, now.minute)
    return MORNING_WINDOW[0] <= hm <= MORNING_WINDOW[1]


def _send_morning_ready(now: datetime) -> None:
    """工作日 9:25 左右推送一次就绪通知，告知程序正常跟盘。"""
    stamp = now.strftime("%Y-%m-%d")
    if MORNING_SENT.exists() and MORNING_SENT.read_text(encoding="utf-8").strip() == stamp:
        return
    if not _in_morning_window(now):
        return

    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    from app.ssl_fix import ensure_ssl_certificates

    ensure_ssl_certificates()
    from app.stock_watch.config import load_config
    from app.stock_watch.monitor import send_dingtalk

    cfg = load_config()
    names = "、".join(w.name for w in cfg.watchlist) or "（暂无自选）"
    time_str = now.strftime("%H:%M")
    msg = f"{time_str} 【盯盘就绪】\n{names}\n程序正常跟盘中，有【1分钟倍量涨/跌】会及时推送"
    if send_dingtalk(msg):
        MORNING_SENT.parent.mkdir(parents=True, exist_ok=True)
        MORNING_SENT.write_text(stamp, encoding="utf-8")
        log("已推送 9:25 就绪通知")
    else:
        log("9:25 就绪通知推送失败")


def main() -> None:
    now = datetime.now(TZ)
    if not _in_watch_window(now):
        log(f"当前非盯盘时段 {now:%H:%M} 周{now.weekday()}，跳过")
        return

    _send_morning_ready(now)

    py = ROOT / ".venv" / "bin" / "python"
    script = ROOT / "scripts" / "run_stock_watch.py"
    if not py.exists():
        log(f"ERROR 未找到 {py}")
        sys.exit(1)

    LOG.parent.mkdir(parents=True, exist_ok=True)

    def start_monitor() -> _MonitorHandle:
        with LOG.open("a", encoding="utf-8") as out:
            child = subprocess.Popen(
                [str(py), str(script)],
                cwd=str(ROOT),
                stdout=out,
                stderr=subprocess.STDOUT,
                start_new_session=True,
            )
        PIDFILE.write_text(str(child.pid), encoding="utf-8")
        log(f"启动盯盘 pid={child.pid}")
        return _MonitorHandle(child.pid, child)

    adopted = _adopt_running()
    if adopted:
        log(f"接管已有盯盘 pid={adopted.pid}")
        proc = adopted
    else:
        proc = start_monitor()

    while True:
        now = datetime.now(TZ)
        if (now.hour, now.minute) >= STOP_AFTER:
            log(f"到达 {STOP_AFTER[0]:02d}:{STOP_AFTER[1]:02d}，停止 pid={proc.pid}")
            # 收盘复盘（每天只发一次）
            try:
                stamp = now.strftime("%Y-%m-%d")
                if EOD_SENT.exists() and EOD_SENT.read_text(encoding="utf-8").strip() == stamp:
                    pass
                else:
                    with LOG.open("a", encoding="utf-8") as out:
                        subprocess.run(
                            [str(py), str(script), "--eod"],
                            cwd=str(ROOT),
                            stdout=out,
                            stderr=subprocess.STDOUT,
                            timeout=120,
                            check=False,
                        )
                    EOD_SENT.write_text(stamp, encoding="utf-8")
                    log("已触发收盘复盘推送")
            except Exception as exc:
                log(f"收盘复盘触发失败: {exc}")
            try:
                os.kill(proc.pid, signal.SIGTERM)
            except OSError:
                pass
            PIDFILE.unlink(missing_ok=True)
            return
        if proc.poll() is not None:
            log(f"盯盘进程已退出 code={proc.returncode}，30 秒后重启")
            PIDFILE.unlink(missing_ok=True)
            time.sleep(30)
            if not _in_watch_window(datetime.now(TZ)):
                log("已过盯盘时段，不再重启")
                return
            proc = start_monitor()
            continue
        time.sleep(30)


if __name__ == "__main__":
    main()
