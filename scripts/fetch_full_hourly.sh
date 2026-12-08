#!/usr/bin/env bash
# 每小時抓取一批完整宇宙資料；只更新快取，不重建 clean tables。
# 由 automation 或 cron 呼叫；同一時間只允許一個實例。
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

LOCK_DIR=".run/full_fetch.lock"
LOG=".run/full_fetch.log"
LIMIT="${FULL_FETCH_LIMIT:-55}"
mkdir -p .run

if ! mkdir "$LOCK_DIR" 2>/dev/null; then
  echo "[$(date '+%Y-%m-%d %H:%M:%S')] skip：上一批仍在執行" >> "$LOG"
  exit 0
fi
trap 'rmdir "$LOCK_DIR"' EXIT

{
  echo "[$(date '+%Y-%m-%d %H:%M:%S')] start：limit=$LIMIT"
  if [ -x ".venv/bin/python" ]; then
    .venv/bin/python -m src.ingest.full_universe --fetch-only --limit "$LIMIT"
  else
    uv run python -m src.ingest.full_universe --fetch-only --limit "$LIMIT"
  fi
  CACHED="$(find data/raw/finmind/TaiwanStockPrice -maxdepth 1 -name '*.json' ! -name 'ALL_*' | wc -l | tr -d ' ')"
  echo "[$(date '+%Y-%m-%d %H:%M:%S')] done；price cache files=$CACHED"
} >> "$LOG" 2>&1
