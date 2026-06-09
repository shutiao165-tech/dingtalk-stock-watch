#!/usr/bin/env bash
# 登录后常驻：群里 @ 大牛创造者 对话（与盯盘推送分开）
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
mkdir -p "$ROOT/logs"
LOG="$ROOT/logs/dingtalk-bot.log"

if [[ ! -f "$ROOT/.env" ]]; then
  echo "$(date '+%Y-%m-%d %H:%M:%S') 缺少 .env" >>"$LOG"
  exit 1
fi

set -a
# shellcheck disable=SC1091
source "$ROOT/.env"
set +a

exec >>"$LOG" 2>&1
echo "$(date '+%Y-%m-%d %H:%M:%S') 启动钉钉对话服务"
exec "$ROOT/.venv/bin/python" "$ROOT/scripts/run_dingtalk_only.py"
