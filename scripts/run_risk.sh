#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
LOG=".run/run_risk.log"
{
  echo "[$(date '+%Y-%m-%d %H:%M:%S')] risk start"
  .venv/bin/python -m src.risk.run --clean-dir data/clean_full --start 2013-01-01 --end 2024-12-31 --output reports/risk_v1
  .venv/bin/python -m src.ingest.action_quality --clean-dir data/clean_full --output reports/risk_v1/action_reconciliation.json
  echo "[$(date '+%Y-%m-%d %H:%M:%S')] risk done"
} >> "$LOG" 2>&1
