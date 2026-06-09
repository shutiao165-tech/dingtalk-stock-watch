#!/usr/bin/env python3
"""本机 A 股盯盘 → 钉钉群推送。

用法:
  python scripts/run_stock_watch.py          # 交易时段持续盯盘
  python scripts/run_stock_watch.py --test   # 收盘也可：拉一次数据并推钉钉
  python scripts/run_stock_watch.py --eod    # 收盘复盘：推送大盘+自选总结
"""
from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.ssl_fix import ensure_ssl_certificates

ensure_ssl_certificates()

from app.stock_watch.monitor import run_eod_report, run_monitor, run_test_report


def main() -> None:
    parser = argparse.ArgumentParser(description="A 股盯盘 → 钉钉群")
    parser.add_argument(
        "--test",
        action="store_true",
        help="收盘/休市测试：拉一次行情+板块资金并推送钉钉后退出",
    )
    parser.add_argument(
        "--eod",
        action="store_true",
        help="收盘复盘：推送大盘+自选总结后退出",
    )
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    if args.test:
        run_test_report()
    elif args.eod:
        run_eod_report()
    else:
        run_monitor()


if __name__ == "__main__":
    main()
