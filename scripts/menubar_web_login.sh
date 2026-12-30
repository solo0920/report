#!/usr/bin/env bash
# 登入時啟動本機研究控制台（由 com.report.web LaunchAgent 呼叫）。
# up.sh 本身具備重複啟動保護；此腳本只負責切換到專案目錄。
set -euo pipefail

ROOT="$(cd -- "$(dirname -- "$0")/.." && pwd)"
cd "$ROOT"

exec ./up.sh
