#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
IDS="$(.venv/bin/python - <<'PY'
import pandas as pd
print(','.join(pd.read_parquet('data/clean_full/security_master.parquet')['stock_id'].astype(str).unique()))
PY
)"
LOG=".run/actions_cached.log"
{
  echo "[$(date '+%Y-%m-%d %H:%M:%S')] start actions"
  .venv/bin/python -m src.ingest.corporate_actions --stocks "$IDS"
  echo "[$(date '+%Y-%m-%d %H:%M:%S')] done actions"
} >> "$LOG" 2>&1
