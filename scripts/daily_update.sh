#!/usr/bin/env bash
# 每日全市場檢查與增量更新；由 automation 呼叫。同一時間只允許一個實例。
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
LOCK_DIR=".run/daily_update.lock"
LOG=".run/daily_update.log"
mkdir -p .run

if ! mkdir "$LOCK_DIR" 2>/dev/null; then
  echo "[$(date '+%Y-%m-%d %H:%M:%S')] skip：上一個每日更新仍在執行" >> "$LOG"
  exit 0
fi
trap 'rmdir "$LOCK_DIR"' EXIT

{
  echo "[$(date '+%Y-%m-%d %H:%M:%S')] daily update start"
  .venv/bin/python -m src.ingest.daily_update
  echo "[$(date '+%Y-%m-%d %H:%M:%S')] daily update done"
} >> "$LOG" 2>&1
