#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
LOG=".run/run_risk.log"
{
  echo "[$(date '+%Y-%m-%d %H:%M:%S')] risk start"
  # 若全市場維護正在寫 clean_full，先等待，避免讀到半寫入的 parquet。
  for _ in $(seq 1 40); do
    if .venv/bin/python - <<'PY'
import fcntl
import sys
from pathlib import Path

path = Path(".run/history_maintenance.lock")
if not path.exists():
    sys.exit(0)
with path.open("r", encoding="utf-8") as handle:
    try:
        fcntl.flock(handle, fcntl.LOCK_SH | fcntl.LOCK_NB)
    except BlockingIOError:
        sys.exit(1)
sys.exit(0)
PY
    then
      break
    fi
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] waiting for history maintenance"
    sleep 30
  done
  .venv/bin/python -m src.risk.run --clean-dir data/clean_full --start 2013-01-01 --end 2024-12-31 --output reports/risk_v1
  .venv/bin/python -m src.ingest.action_quality --clean-dir data/clean_full --output reports/risk_v1/action_reconciliation.json
  echo "[$(date '+%Y-%m-%d %H:%M:%S')] risk done"
} >> "$LOG" 2>&1
