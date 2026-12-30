#!/usr/bin/env bash
# 安裝原生 Report menu bar app 與 LaunchAgents。
#
# 用法：
#   bash scripts/deploy_report_menubar_macos.sh
#   bash scripts/deploy_report_menubar_macos.sh --status
#   bash scripts/deploy_report_menubar_macos.sh --restart
#   bash scripts/deploy_report_menubar_macos.sh --uninstall
#   bash scripts/deploy_report_menubar_macos.sh --build-only
set -euo pipefail

LABEL="${REPORT_MENUBAR_AGENT_LABEL:-com.report.menubar}"
WEB_LABEL="${REPORT_WEB_AGENT_LABEL:-com.report.web}"
DOMAIN="gui/$(id -u)"
REPO_DIR="$(cd "$(dirname "$0")/.." && pwd)"
APP_NAME="ReportMenuBar"
APP_DIR="${REPORT_MENUBAR_APP_DIR:-/Applications}"
if [[ ! -w "${APP_DIR}" ]]; then
  APP_DIR="${HOME}/Applications"
fi
DEST="${APP_DIR}/${APP_NAME}.app"
LEGACY_DEST="${HOME}/Applications/${APP_NAME}.app"
PLIST="${HOME}/Library/LaunchAgents/${LABEL}.plist"
WEB_PLIST="${HOME}/Library/LaunchAgents/${WEB_LABEL}.plist"
LOG_FILE="${HOME}/Library/Logs/report-menubar.log"
WEB_LOGIN_LOG="${HOME}/Library/Logs/report-web-login.log"

usage() {
  cat <<'EOF'
安裝原生 Report menu bar app。

Usage:
  bash scripts/deploy_report_menubar_macos.sh
  bash scripts/deploy_report_menubar_macos.sh --status
  bash scripts/deploy_report_menubar_macos.sh --restart
  bash scripts/deploy_report_menubar_macos.sh --uninstall
  bash scripts/deploy_report_menubar_macos.sh --build-only
EOF
}

require_macos() {
  if [[ "$(uname -s)" != "Darwin" ]]; then
    echo "此腳本只支援 macOS（目前：$(uname -s)）。" >&2
    exit 1
  fi
  if ! command -v swiftc >/dev/null 2>&1; then
    echo "找不到 swiftc，請先安裝 Xcode Command Line Tools。" >&2
    exit 1
  fi
}

agent_loaded() {
  local label="$1"
  launchctl print "${DOMAIN}/${label}" >/dev/null 2>&1
}

wait_for_unload() {
  local label="$1"
  local attempts="${2:-40}"
  for _ in $(seq 1 "${attempts}"); do
    if ! agent_loaded "${label}"; then
      return 0
    fi
    sleep 0.5
  done
  return 1
}

bootstrap_agent() {
  local label="$1"
  local plist="$2"
  local attempt
  launchctl enable "${DOMAIN}/${label}" >/dev/null 2>&1 || true
  for attempt in $(seq 1 10); do
    if launchctl bootstrap "${DOMAIN}" "${plist}" 2>/dev/null; then
      return 0
    fi
    sleep 1
  done
  echo "錯誤：無法 bootstrap ${label}。" >&2
  return 1
}

python_bin() {
  if [[ -x "${REPO_DIR}/.venv/bin/python" ]]; then
    printf '%s' "${REPO_DIR}/.venv/bin/python"
  else
    printf '%s' "/usr/bin/python3"
  fi
}

show_status() {
  echo "LaunchAgent：${LABEL}"
  echo "App：${DEST}"
  echo "Plist：${PLIST}"
  echo "Web 登入 LaunchAgent：${WEB_LABEL}"
  echo "Web 登入 Plist：${WEB_PLIST}"
  echo "日誌：${LOG_FILE}"
  echo
  if agent_loaded "${LABEL}"; then
    echo "menu bar launchd：已載入"
    launchctl print "${DOMAIN}/${LABEL}" 2>/dev/null \
      | grep -E '^\s*(state|pid|last exit code|program) =' | sed 's/^/  /' || true
  else
    echo "menu bar launchd：未載入"
  fi
  if agent_loaded "${WEB_LABEL}"; then
    echo "web 登入 launchd：已載入"
  else
    echo "web 登入 launchd：未載入（下次登入時由 launchd 載入）"
  fi
  if [[ -f "${WEB_PLIST}" ]]; then
    if launchctl print-disabled "${DOMAIN}" 2>/dev/null \
      | grep -q "\"${WEB_LABEL}\" => disabled"; then
      echo "web 登入啟動：已停用"
    else
      echo "web 登入啟動：已啟用"
    fi
  fi
  if [[ -f "$(python_bin)" ]]; then
    echo
    "$(python_bin)" "${REPO_DIR}/scripts/reportctl.py" status || true
  fi
  if [[ -f "${LOG_FILE}" ]]; then
    echo
    echo "最近 menu bar 日誌："
    tail -n 10 "${LOG_FILE}" | sed 's/^/  /'
  fi
}

xml_escape() {
  local value="$1"
  value="${value//&/&amp;}"
  value="${value//</&lt;}"
  value="${value//>/&gt;}"
  printf '%s' "${value}"
}

build_app() {
  local built
  built="$(bash "${REPO_DIR}/scripts/build_report_menubar_app.sh" | tail -1)"
  if [[ ! -d "${built}" ]]; then
    echo "建置失敗：找不到 ${built}" >&2
    exit 1
  fi
  printf '%s' "${built}"
}

write_menubar_plist() {
  local repo_xml log_xml dest_xml
  repo_xml="$(xml_escape "${REPO_DIR}")"
  log_xml="$(xml_escape "${LOG_FILE}")"
  dest_xml="$(xml_escape "${DEST}")"

  cat >"${PLIST}" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key>
  <string>${LABEL}</string>
  <key>ProgramArguments</key>
  <array>
    <string>${dest_xml}/Contents/MacOS/${APP_NAME}</string>
  </array>
  <key>RunAtLoad</key>
  <true/>
  <key>KeepAlive</key>
  <dict>
    <key>SuccessfulExit</key>
    <false/>
  </dict>
  <key>ThrottleInterval</key>
  <integer>10</integer>
  <key>LimitLoadToSessionType</key>
  <string>Aqua</string>
  <key>ProcessType</key>
  <string>Interactive</string>
  <key>EnvironmentVariables</key>
  <dict>
    <key>REPORT_REPO_DIR</key>
    <string>${repo_xml}</string>
    <key>PATH</key>
    <string>/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin</string>
  </dict>
  <key>StandardOutPath</key>
  <string>${log_xml}</string>
  <key>StandardErrorPath</key>
  <string>${log_xml}</string>
</dict>
</plist>
EOF
  chmod 600 "${PLIST}"
  plutil -lint "${PLIST}" >/dev/null
}

write_web_login_plist() {
  local repo_xml log_xml script_xml
  repo_xml="$(xml_escape "${REPO_DIR}")"
  log_xml="$(xml_escape "${WEB_LOGIN_LOG}")"
  script_xml="$(xml_escape "${REPO_DIR}/scripts/menubar_web_login.sh")"

  cat >"${WEB_PLIST}" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key>
  <string>${WEB_LABEL}</string>
  <key>ProgramArguments</key>
  <array>
    <string>/bin/bash</string>
    <string>${script_xml}</string>
  </array>
  <key>RunAtLoad</key>
  <true/>
  <key>ThrottleInterval</key>
  <integer>60</integer>
  <key>LimitLoadToSessionType</key>
  <string>Aqua</string>
  <key>EnvironmentVariables</key>
  <dict>
    <key>REPORT_REPO_DIR</key>
    <string>${repo_xml}</string>
    <key>PATH</key>
    <string>/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin</string>
  </dict>
  <key>StandardOutPath</key>
  <string>${log_xml}</string>
  <key>StandardErrorPath</key>
  <string>${log_xml}</string>
</dict>
</plist>
EOF
  chmod 600 "${WEB_PLIST}"
  plutil -lint "${WEB_PLIST}" >/dev/null
}

install_agent() {
  require_macos
  local built
  built="$(build_app)"

  mkdir -p "${APP_DIR}" "${HOME}/Library/LaunchAgents" "${HOME}/Library/Logs"
  launchctl bootout "${DOMAIN}/${LABEL}" >/dev/null 2>&1 || true
  launchctl bootout "${DOMAIN}/${WEB_LABEL}" >/dev/null 2>&1 || true
  # 一併結束手動啟動的舊 instance，避免 LSMultipleInstancesProhibited 讓
  # launchd 反覆啟動失敗。
  pkill -x "${APP_NAME}" >/dev/null 2>&1 || true
  rm -rf "${DEST}"
  if [[ "${DEST}" != "${LEGACY_DEST}" ]]; then
    rm -rf "${LEGACY_DEST}"
  fi
  cp -R "${built}" "${DEST}"
  xattr -dr com.apple.quarantine "${DEST}" >/dev/null 2>&1 || true
  codesign --force --deep --sign - "${DEST}" >/dev/null 2>&1 || true
  /System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister \
    -f "${DEST}" >/dev/null 2>&1 || true

  write_menubar_plist
  write_web_login_plist
  touch "${LOG_FILE}" "${WEB_LOGIN_LOG}"
  chmod 600 "${LOG_FILE}" "${WEB_LOGIN_LOG}" 2>/dev/null || true

  wait_for_unload "${LABEL}" 80 || true
  bootstrap_agent "${LABEL}" "${PLIST}"

  echo "已安裝 ${LABEL}。"
  echo "  App：${DEST}"
  echo "  Plist：${PLIST}"
  echo "  Web 登入 Plist：${WEB_PLIST}（下次登入時啟動 8787）"
  echo "  日誌：${LOG_FILE}"
  echo
  echo "選單列圖示應已出現；若沒有，請執行："
  echo "  launchctl kickstart -k ${DOMAIN}/${LABEL}"
}

uninstall_agent() {
  launchctl bootout "${DOMAIN}/${LABEL}" >/dev/null 2>&1 || true
  launchctl bootout "${DOMAIN}/${WEB_LABEL}" >/dev/null 2>&1 || true
  pkill -x "${APP_NAME}" >/dev/null 2>&1 || true
  rm -f "${PLIST}" "${WEB_PLIST}"
  rm -rf "${DEST}"
  if [[ "${DEST}" != "${LEGACY_DEST}" ]]; then
    rm -rf "${LEGACY_DEST}"
  fi
  echo "已移除 ${LABEL}、${WEB_LABEL} 與 ${DEST}。"
  echo "目前執行中的控制台不受影響。"
}

restart_agent() {
  if ! agent_loaded "${LABEL}"; then
    echo "尚未載入 ${LABEL}；請先執行 bash $0。" >&2
    exit 1
  fi
  launchctl kickstart -k "${DOMAIN}/${LABEL}"
  echo "已重啟 ${LABEL}。"
}

case "${1:-}" in
  -h|--help)
    usage
    exit 0
    ;;
  --status)
    show_status
    ;;
  --restart)
    restart_agent
    ;;
  --uninstall)
    uninstall_agent
    ;;
  --build-only)
    build_app
    ;;
  "")
    install_agent
    ;;
  *)
    echo "未知參數：$1" >&2
    usage >&2
    exit 2
    ;;
esac
