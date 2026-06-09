#!/usr/bin/env bash
# launchd 入口：工作日 9:25 定时 / 登录后补启（交易时段内）
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
exec "$ROOT/.venv/bin/python3.14" "$ROOT/scripts/stock_watch_scheduled.py"
