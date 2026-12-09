#!/usr/bin/env bash
# 資料擴充檢查點：500／1,000／2,218 檔各跑一次完整診斷。
# 中途只更新覆蓋率與樣本代表性；不在 checkpoint 之間解讀 bias。
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
LOG=".run/checkpoints.log"
mkdir -p .run reports/checkpoints
{
  STATUS="$(.venv/bin/python -m src.data.checkpoints status)"
  export STATUS
  NEXT="$(.venv/bin/python - <<'PY'
import json
print(json.loads(__import__('os').environ['STATUS'])['next'] or '')
PY
)"
  if [ -z "$NEXT" ]; then
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] no checkpoint due"
    exit 0
  fi
  CURRENT="$(.venv/bin/python - <<'PY'
import json, os
print(json.loads(os.environ['STATUS'])['current'])
PY
)"
  if [ "$CURRENT" -lt "$NEXT" ]; then
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] checkpoint $NEXT not reached (current $CURRENT)"
    exit 0
  fi
  echo "[$(date '+%Y-%m-%d %H:%M:%S')] checkpoint $NEXT reached (current $CURRENT)"
  ./scripts/fetch_governance_cached.sh || true
  SNAP_JSON="$(.venv/bin/python -m src.data.snapshot freeze \
    --clean-dir data/clean_full \
    --label "checkpoint-${NEXT}" \
    --status incomplete \
    --note "partial universe checkpoint at ${CURRENT} stocks; data_ready pending")"
  export SNAP_JSON
  SNAP_ID="$(.venv/bin/python - <<'PY'
import json, os
print(json.loads(os.environ['SNAP_JSON'])['snapshot_id'])
PY
)"
  OUT="reports/checkpoints/${NEXT}/risk"
  mkdir -p "$OUT"
  .venv/bin/python -m src.risk.run \
    --snapshot "$SNAP_ID" \
    --start 2013-01-01 --end 2024-12-31 \
    --output "$OUT"
  .venv/bin/python -m src.data.checkpoints report \
    --checkpoint "$NEXT" \
    --snapshot "$SNAP_ID" \
    --risk-report "$OUT/summary.json"
  echo "[$(date '+%Y-%m-%d %H:%M:%S')] checkpoint $NEXT done"
} >> "$LOG" 2>&1
