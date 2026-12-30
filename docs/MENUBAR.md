# macOS Menu Bar App

> 版本：v1（2026-12-12）
> 對應：`scripts/reportctl.py`、`menubar/ReportMenuBar.swift`、`scripts/deploy_report_menubar_macos.sh`

原生 SwiftUI `MenuBarExtra` 常駐選單列，顯示本機研究控制台（8787）、Tier 1 Demo
（8788）、Pipeline、資料新鮮度與 demo bundle 狀態，並提供開啟控制台、重啟 web、
查看日誌、複製診斷資訊與開機啟動開關。

## 1. 架構

```
ReportMenuBar.app（SwiftUI，LSUIElement）
        │  spawn /usr/bin 或 .venv/bin/python
        ▼
scripts/reportctl.py（唯一狀態與生命週期入口，schema 1.0）
        ├── status / diagnostics（唯讀）
        ├── start|stop|restart web → up.sh / down.sh / restart.sh
        ├── start|stop|restart demo → .venv/bin/python -m src.web.demo_app
        ├── logs --service web|demo
        └── login web on|off → launchctl enable/disable com.report.web
```

- `com.report.menubar`：LaunchAgent，`KeepAlive` 只在非正常結束時重啟；關閉 App
  不影響 web。
- `com.report.web`：登入時執行 `scripts/menubar_web_login.sh`（內部呼叫 `up.sh`）；
  只負責登入啟動，不監督 web process。`login web on/off` 只改變下次登入行為，
  目前執行中的 process 不受影響。
- web 生命週期仍由既有 `up.sh`／`down.sh`／`restart.sh` 管理，menu bar app 與
  `reportctl` 不各自 spawn／kill web。
- Demo 由 `reportctl` 管理，PID 與日誌寫入 `.run/demo.pid`、`.run/demo.log`；
  子程序只繼承 PATH、HOME、LANG 等最小環境變數，不繼承 FinMind／Google 等金鑰。
- menu bar app 只能呼叫 `reportctl` 固定子命令，不接受任意 shell。

## 2. 狀態 JSON（schema 1.0）

`reportctl status --json` 的頂層欄位：

| 欄位 | 說明 |
|---|---|
| `schema_version` | 固定 `1.0` |
| `overall` | `ok`／`starting`／`degraded`／`down` |
| `checked_at` | 收集時間（UTC ISO8601） |
| `web` | 8787 控制台狀態 |
| `demo` | 8788 Demo 狀態 |
| `pipeline` | 最近一次 Pipeline run |
| `data` | `data/clean_full` 主要 parquet 新鮮度 |
| `bundle` | `reports/demo/<version>` manifest 與檔案完整性 |
| `last_error` | 最近一筆 web／demo 日誌錯誤（已去識別化） |

`web`／`demo` 共同欄位：`state`、`phase`、`port`、`pid`、`uptime`、
`uptime_seconds`、`healthy`、`health_detail`。`web` 另有 `installed`（登入
LaunchAgent 是否存在）、`loaded`、`login_enabled`、`last_exit_code`、`runs`。

## 3. Phase 語意

`phase` 代表「結果能不能用」，不是程式有沒有啟動：

| phase | 燈號 | 意義 |
|---|---|---|
| `healthy` | 綠 | 健康檢查通過（web：`/api/auth/me`；demo：`/api/meta`） |
| `starting` | 橘 | process 存在但尚未通過健康檢查，且仍在啟動窗口內（web 120 秒、demo 240 秒） |
| `unhealthy` | 紅 | 超過啟動窗口仍健康檢查失敗，或連接埠被其他 process 佔用 |
| `stopped` | 灰 | 沒有 process／listener |

Pipeline `phase`：`processing`（藍）、`healthy`（綠）、`failed`（紅）、`idle`（灰）。
Data `phase`：`healthy`（48 小時內）、`stale`（超過 48 小時）、`missing`（主要檔案缺失）。

`overall` 規則：

- web 啟動中 → `starting`；web 停止或 unhealthy → `down`。
- demo 啟動中 → `starting`。
- demo unhealthy、Pipeline 最近失敗、資料過期／缺失、bundle 不完整 → `degraded`。
- demo 停止不算 degraded；Demo 是面試時的選用服務。
- 其餘 → `ok`。

## 4. 選單列 UI

- 選單列圖示沿用 `menubar/Resources/menubar.svg`；`overall != ok` 時右下角疊加
  橘／黃／紅點。
- 標題列顯示 `Report` 與 `OK`／`STARTING`／`DEGRADED`／`DOWN`。
- 服務列：Web、Demo、Pipeline、Data、Report（bundle）；右側顯示連接埠。
- 按鈕：Open Console、Restart Web、View Logs（可切換 web／demo）、Copy
  Diagnostics、Refresh。
- 開關：Launch at login（`com.report.menubar`）、Start Web at login
  （`com.report.web`）。
- 選單開啟時才刷新，不在背景輪詢；Restart／Refresh 後立即重拉狀態。

## 5. 安裝與操作

```bash
# 安裝到 /Applications/ReportMenuBar.app（不可寫時退回 ~/Applications）
bash scripts/deploy_report_menubar_macos.sh

# 狀態／重啟／移除／只建置
bash scripts/deploy_report_menubar_macos.sh --status
bash scripts/deploy_report_menubar_macos.sh --restart
bash scripts/deploy_report_menubar_macos.sh --uninstall
bash scripts/deploy_report_menubar_macos.sh --build-only
```

可用 `REPORT_MENUBAR_APP_DIR` 覆寫安裝目錄、`REPORT_REPO_DIR` 指定專案路徑。
建置需要 Xcode Command Line Tools（`swiftc`）。本機採 ad-hoc 簽章；對外散布需
Developer ID 與 notarization。

## 6. 診斷與隱私

`reportctl diagnostics --json` 只包含狀態、系統版本、路徑、LaunchAgent 摘要與
工具版本；不輸出環境變數值，也不讀取 `.env` 內容。日誌中的 token、password、
secret、cookie、`Authorization`、PostgreSQL URL 與 Google access token 會先置換為
`<redacted...>`。
