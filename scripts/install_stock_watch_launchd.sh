#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
AGENTS="$HOME/Library/LaunchAgents"
LAUNCHD_LOGS="$HOME/Library/Logs/dingtalk-stockwatch"
UID_GUI="gui/$(id -u)"

mkdir -p "$LAUNCHD_LOGS" "$ROOT/logs" "$AGENTS"
chmod +x "$ROOT/scripts/"*.sh

install_one() {
  local label="$1"
  local plist="$2"
  local dest="$AGENTS/${label}.plist"
  if launchctl print "$UID_GUI/$label" &>/dev/null; then
    launchctl bootout "$UID_GUI" "$dest" 2>/dev/null || true
  fi
  sed "s|__REPO_ROOT__|$ROOT|g" "$plist" > "$dest"
  launchctl bootstrap "$UID_GUI" "$dest"
  echo "已加载: $label"
}

install_one "com.dingtalk.stockwatch" "$ROOT/scheduling/launchd/com.dingtalk.stockwatch.plist"
install_one "com.dingtalk.stockwatch.bot" "$ROOT/scheduling/launchd/com.dingtalk.stockwatch.bot.plist"

echo ""
echo "完成。建议项目放在: $ROOT"
echo "  launchctl list | grep dingtalk.stockwatch"
echo "  tail -f $ROOT/logs/stock-watch.log"
