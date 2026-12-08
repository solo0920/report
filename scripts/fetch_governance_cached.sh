#!/usr/bin/env bash
# 對目前 clean_full 宇宙補抓發行股數與公司行動；不重建 clean tables。
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
LOG=".run/governance_cached.log"
IDS="$(.venv/bin/python - <<'PY'
import pandas as pd
print(",".join(pd.read_parquet("data/clean_full/security_master.parquet")["stock_id"].astype(str).unique()))
PY
)"
{
  echo "[$(date '+%Y-%m-%d %H:%M:%S')] governance start"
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
  .venv/bin/python -m src.ingest.shareholding --stocks "$IDS"
  .venv/bin/python -m src.ingest.corporate_actions --stocks "$IDS"
  echo "[$(date '+%Y-%m-%d %H:%M:%S')] governance done"
} >> "$LOG" 2>&1
