#!/usr/bin/env bash
# 工作日 9:25 由 launchd 拉起，15:10 自动结束（交易时段盯盘 + 钉钉推送）
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
mkdir -p "$ROOT/logs"
PIDFILE="$ROOT/logs/stock-watch.pid"
LOG="$ROOT/logs/stock-watch.log"

log() { echo "$(date '+%Y-%m-%d %H:%M:%S') $*" >>"$LOG"; }

if [[ ! -f "$ROOT/.env" ]]; then
  log "ERROR 缺少 .env，跳过"
  exit 1
fi

# 避免重复启动
if [[ -f "$PIDFILE" ]]; then
  old_pid="$(cat "$PIDFILE")"
  if kill -0 "$old_pid" 2>/dev/null; then
    log "已在运行 pid=$old_pid，跳过"
    exit 0
  fi
fi

set -a
# shellcheck disable=SC1091
source "$ROOT/.env"
set +a

log "启动盯盘进程"
"$ROOT/.venv/bin/python" "$ROOT/scripts/run_stock_watch.py" >>"$LOG" 2>&1 &
echo $! >"$PIDFILE"
log "盯盘 pid=$(cat "$PIDFILE")"

# 等到 15:10（北京时间）后结束
while true; do
  hm="$(TZ=Asia/Shanghai date +%H:%M)"
  if [[ "$hm" > "15:10" ]] || [[ "$hm" == "15:10" ]]; then
    log "到达收盘后停止时间，结束 pid=$(cat "$PIDFILE")"
    kill "$(cat "$PIDFILE")" 2>/dev/null || true
    rm -f "$PIDFILE"
    exit 0
  fi
  sleep 30
done
