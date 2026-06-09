#!/usr/bin/env bash
set -euo pipefail
AGENTS="$HOME/Library/LaunchAgents"
UID_GUI="gui/$(id -u)"
for label in com.dingtalk.stockwatch com.dingtalk.stockwatch.bot; do
  dest="$AGENTS/${label}.plist"
  if [[ -f "$dest" ]]; then
    launchctl bootout "$UID_GUI" "$dest" 2>/dev/null || true
    rm -f "$dest"
    echo "已卸载: $label"
  fi
done
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
if [[ -f "$ROOT/logs/stock-watch.pid" ]]; then
  kill "$(cat "$ROOT/logs/stock-watch.pid")" 2>/dev/null || true
  rm -f "$ROOT/logs/stock-watch.pid"
fi
