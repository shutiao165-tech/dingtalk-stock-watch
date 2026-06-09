#!/bin/bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
LOG="$ROOT/logs/start_now.log"
mkdir -p "$ROOT/logs"
{
  echo "=== $(date) ==="
  pkill -f 'run_dingtalk_only|run_stock_watch|stock_watch_scheduled' 2>/dev/null || true
  rm -f logs/stock-watch.pid
  PY="$ROOT/.venv/bin/python3.14"
  if [[ ! -x "$PY" ]]; then PY="$ROOT/.venv/bin/python"; fi
  nohup "$PY" scripts/run_dingtalk_only.py >>logs/dingtalk-bot.log 2>>logs/dingtalk-bot-launchd-error.log &
  echo "dingtalk pid=$!"
  nohup "$PY" scripts/stock_watch_scheduled.py >>logs/stock-watch-launchd.log 2>&1 &
  echo "scheduler pid=$!"
  sleep 4
  pgrep -fl 'run_dingtalk|run_stock_watch|stock_watch_scheduled' || echo "NO_PROCESS"
  tail -3 logs/stock-watch.log
} >>"$LOG" 2>&1
