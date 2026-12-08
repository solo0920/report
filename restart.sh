#!/usr/bin/env bash
# 重啟本機研究控制台。需有 .env（或已 export OAuth 變數）。
set -euo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

if [ ! -f "$ROOT/.env" ] && { [ -z "${GOOGLE_OAUTH_CLIENT_ID:-}" ] || [ -z "${GOOGLE_OAUTH_CLIENT_SECRET:-}" ]; }; then
  echo "缺少 Google OAuth 設定；請先建立 .env 或 export 變數。" >&2
  exit 1
fi

echo "重啟控制台…"
./down.sh
./up.sh
echo "重啟完成；session 已持久化，通常不需重新登入。"
