#!/usr/bin/env bash
# 每週更新 TWSE 上市公司基本資料（成立日／上市日）。
# 由 automation 或 cron 每週呼叫；同一時間只允許一個實例。
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

LOCK_DIR=".run/official_profile.lock"
LOG=".run/official_profile.log"
STALE_DAYS="${OFFICIAL_PROFILE_STALE_DAYS:-7}"
mkdir -p .run

if ! mkdir "$LOCK_DIR" 2>/dev/null; then
  echo "[$(date '+%Y-%m-%d %H:%M:%S')] skip：上一個更新仍在執行" >> "$LOG"
  exit 0
fi
trap 'rmdir "$LOCK_DIR"' EXIT

{
  echo "[$(date '+%Y-%m-%d %H:%M:%S')] start：if-stale-days=$STALE_DAYS"
  if [ -x ".venv/bin/python" ]; then
    .venv/bin/python -m src.ingest.official_profile --if-stale-days "$STALE_DAYS"
  else
    uv run python -m src.ingest.official_profile --if-stale-days "$STALE_DAYS"
  fi
  echo "[$(date '+%Y-%m-%d %H:%M:%S')] done"
} >> "$LOG" 2>&1
