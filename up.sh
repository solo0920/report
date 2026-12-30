#!/usr/bin/env bash
# 啟動本機研究控制台（背景執行）。
# 用法：./up.sh
set -euo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

PYTHON="$ROOT/.venv/bin/python"
if [ ! -x "$PYTHON" ]; then
  echo "找不到 ${PYTHON}。" >&2
  echo "請先執行：uv sync" >&2
  exit 1
fi

# 可選：從 .env 載入 Google OAuth 設定（.env 已被 gitignore）。
if [ -f "$ROOT/.env" ]; then
  set -a
  # shellcheck disable=SC1091
  . "$ROOT/.env"
  set +a
fi

HOST="$("$PYTHON" -c 'from src.config import load_config; print(load_config().get("web.host", "127.0.0.1"))')"
PORT="$("$PYTHON" -c 'from src.config import load_config; print(load_config().get("web.port", 8787))')"
URL_HOST="$HOST"
case "$HOST" in
  *:*) URL_HOST="[$HOST]" ;;
esac

RUN_DIR="$ROOT/.run"
PID_FILE="$RUN_DIR/console.pid"
LOG_FILE="$RUN_DIR/console.log"
mkdir -p "$RUN_DIR"

is_our_pid() {
  local pid="${1:-}"
  [ -n "$pid" ] || return 1
  kill -0 "$pid" 2>/dev/null || return 1
  local command
  command="$(ps -p "$pid" -o command= 2>/dev/null || true)"
  case "$command" in
    *"src.web.app"*) return 0 ;;
    *) return 1 ;;
  esac
}

listener_pid() {
  if command -v lsof >/dev/null 2>&1; then
    lsof -nP -iTCP:"$PORT" -sTCP:LISTEN -t 2>/dev/null | head -n 1
  fi
}

if [ -f "$PID_FILE" ]; then
  pid="$(cat "$PID_FILE" 2>/dev/null || true)"
  if is_our_pid "$pid"; then
    echo "控制台已在執行：PID $pid"
    echo "網址：http://$URL_HOST:$PORT"
    echo "Log：$LOG_FILE"
    exit 0
  fi
  rm -f "$PID_FILE"
fi

existing="$(listener_pid || true)"
if [ -n "$existing" ]; then
  if is_our_pid "$existing"; then
    echo "$existing" > "$PID_FILE"
    echo "控制台已在執行：PID $existing"
    echo "網址：http://$URL_HOST:$PORT"
    echo "Log：$LOG_FILE"
    exit 0
  fi
  echo "Port $PORT 已被其他程式佔用（PID ${existing}）：" >&2
  ps -p "$existing" -o pid=,command= >&2 || true
  echo "請先停止該程式；若確定它是控制台，可執行 ./down.sh --force。" >&2
  exit 1
fi

if [ -z "${GOOGLE_OAUTH_CLIENT_ID:-}" ] || [ -z "${GOOGLE_OAUTH_CLIENT_SECRET:-}" ]; then
  echo "缺少 Google OAuth 設定。" >&2
  echo "請複製 .env.example 為 .env，填入 client id／secret 後再執行 ./up.sh。" >&2
  exit 1
fi

echo "啟動 量化智研 Quant Intelligence Console..."
: > "$LOG_FILE"
nohup "$PYTHON" -m src.web.app >>"$LOG_FILE" 2>&1 &
pid=$!
echo "$pid" > "$PID_FILE"
disown "$pid" 2>/dev/null || true

for _ in $(seq 1 40); do
  if ! kill -0 "$pid" 2>/dev/null; then
    break
  fi
  if curl -fsS --max-time 2 "http://$URL_HOST:$PORT/api/auth/me" >/dev/null 2>&1; then
    echo "已啟動：http://$URL_HOST:$PORT"
    echo "PID ${pid}；Log：${LOG_FILE}"
    exit 0
  fi
  sleep 0.25
done

echo "啟動失敗，最近 log：" >&2
tail -n 30 "$LOG_FILE" >&2 || true
kill "$pid" 2>/dev/null || true
rm -f "$PID_FILE"
exit 1
