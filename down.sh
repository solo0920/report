#!/usr/bin/env bash
# 停止本機研究控制台。
# 用法：./down.sh [--force]
#   --force：若 8787 被非預期程式佔用，仍強制停止該 PID（請先確認）。
set -euo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

PYTHON="$ROOT/.venv/bin/python"
if [ ! -x "$PYTHON" ]; then
  echo "找不到 ${PYTHON}；請先執行 uv sync。" >&2
  exit 1
fi

FORCE=0
case "${1:-}" in
  "") ;;
  --force) FORCE=1 ;;
  *)
    echo "用法：./down.sh [--force]" >&2
    exit 2
    ;;
esac

PORT="$("$PYTHON" -c 'from src.config import load_config; print(load_config().get("web.port", 8787))')"

RUN_DIR="$ROOT/.run"
PID_FILE="$RUN_DIR/console.pid"
LOG_FILE="$RUN_DIR/console.log"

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

targets=()
add_target() {
  local pid="${1:-}"
  [ -n "$pid" ] || return 0
  local existing
  for existing in "${targets[@]:-}"; do
    [ "$existing" = "$pid" ] && return 0
  done
  targets+=("$pid")
}

if [ -f "$PID_FILE" ]; then
  pid="$(cat "$PID_FILE" 2>/dev/null || true)"
  if is_our_pid "$pid"; then
    add_target "$pid"
  fi
  rm -f "$PID_FILE"
fi

existing="$(listener_pid || true)"
if [ -n "$existing" ]; then
  if is_our_pid "$existing"; then
    add_target "$existing"
  elif [ "$FORCE" -eq 1 ]; then
    echo "警告：PID $existing 不是預期的控制台程式，仍依 --force 停止。" >&2
    ps -p "$existing" -o pid=,command= >&2 || true
    add_target "$existing"
  else
    echo "Port $PORT 被其他程式佔用（PID ${existing}）：" >&2
    ps -p "$existing" -o pid=,command= >&2 || true
    echo "若確定它是控制台，請執行 ./down.sh --force。" >&2
    exit 1
  fi
fi

if [ "${#targets[@]}" -eq 0 ]; then
  echo "控制台沒有在執行。"
  exit 0
fi

for pid in "${targets[@]}"; do
  echo "停止控制台 PID $pid..."
  kill -TERM "$pid" 2>/dev/null || true
done

for _ in $(seq 1 40); do
  alive=0
  for pid in "${targets[@]}"; do
    if kill -0 "$pid" 2>/dev/null; then
      alive=1
      break
    fi
  done
  [ "$alive" -eq 0 ] && break
  sleep 0.25
done

for pid in "${targets[@]}"; do
  if kill -0 "$pid" 2>/dev/null; then
    echo "PID $pid 未在時限內結束，送出 SIGKILL。" >&2
    kill -KILL "$pid" 2>/dev/null || true
  fi
done

echo "已停止。Log：$LOG_FILE"
