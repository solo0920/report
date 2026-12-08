#!/usr/bin/env bash
# 抓 pilot 的公司行動與發行股數；在 FinMind 額度重置後執行。
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
LOG=".run/governance_pilot.log"
mkdir -p .run
{
  echo "[$(date '+%Y-%m-%d %H:%M:%S')] start"
  .venv/bin/python -m src.ingest.corporate_actions --pilot
  .venv/bin/python -m src.ingest.shareholding --pilot
  echo "[$(date '+%Y-%m-%d %H:%M:%S')] done"
} >> "$LOG" 2>&1
