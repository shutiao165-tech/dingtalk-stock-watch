#!/usr/bin/env bash
# launchd 入口：使用 venv 内真实 Python 路径，避免 .venv/bin/python 符号链接导致 EX_CONFIG(78)
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
exec "$ROOT/.venv/bin/python3.14" "$ROOT/scripts/run_dingtalk_only.py"
