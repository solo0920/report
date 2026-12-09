#!/usr/bin/env bash
# 每日補抓全市場股數與公司行動；只處理 coverage 尚未 ok 的股票。
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
LOCK_DIR=".run/daily_governance.lock"
LOG=".run/daily_governance.log"
mkdir -p .run

if ! mkdir "$LOCK_DIR" 2>/dev/null; then
  echo "[$(date '+%Y-%m-%d %H:%M:%S')] skip：上一個治理更新仍在執行" >> "$LOG"
  exit 0
fi
trap 'rmdir "$LOCK_DIR"' EXIT

{
  echo "[$(date '+%Y-%m-%d %H:%M:%S')] governance start"
  .venv/bin/python -m src.ingest.shareholding --all
  .venv/bin/python -m src.ingest.corporate_actions --all
  echo "[$(date '+%Y-%m-%d %H:%M:%S')] governance done"
} >> "$LOG" 2>&1
