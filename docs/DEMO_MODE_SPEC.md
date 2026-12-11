# DEMO_MODE_SPEC：面試 Demo 模式（Cloudflare Tunnel，修訂版）

> 對應 `SPEC.md` v3、`WEB_SPEC.md`、`DATA_TERMS.md`。
> **修訂說明：** 依 FinMind 第 4 條（禁止對外再散布原始資料、禁止鏡像服務），demo 預設只呈現衍生結果（Tier 1）；原始序列僅在取得書面確認後以 Tier 2 開啟。
> 目標：面試時讓面試官從瀏覽器操作研究控制台，資料與程式留在本機 MacBook，外部只看到唯讀的衍生結果。

## 1. 設計原則
1. **獨立入口，不是旗標。** demo 是另一支應用程式；操作台、抓取、寫入相關路由在 demo 程序中根本不存在。
2. **預設拒絕。** 只有白名單內的 GET 路由可用。
3. **資料分級。** 預設 Tier 1（衍生結果）；Tier 2（原始序列）需書面授權才能啟用（見 `DATA_TERMS.md`）。
4. **只服務凍結版本。** 只讀取含 `MANIFEST.md` 的結果目錄。
5. **可預檢、可關閉、有備援。**

### 1.1 管理者、本機完整資料與 Demo 報告（v3.1）

- **管理者登入：** 本機 8787 控制台使用 Google OAuth；allowlist 預設只有 `solo4study@gmail.com`。只有通過此登入者可檢視完整／原始資料、原始線圖、技術／基本面明細，並生成報告與開啟 demo lease。
- **Demo 不含完整資料：** 8788 demo 只讀取已生成、已凍結、已通過授權檢查的報告 bundle；不得讀 `data/clean`、不得生成／寫入、不得載入外部 API 金鑰、不得對外抓取。
- **授權閘門：** 有授權疑問的資料（FinMind 原始序列、未授權的個股價格／成交量／營收金額／法人張數等）只能留在 MBP 本機；不得進 demo。
- **來源標示：** Demo 報告每個區塊需標示來源（TWSE OpenAPI／TPEx OpenAPI／data.gov.tw／FinMind 等）、授權、資料日期與非投資建議。
- **官方資料：** TWSE／TPEx OpenAPI、data.gov.tw 的 OGDL 資料可用於合規報告，但多為最新快照；歷史覆蓋不足時不得冒充長期歷史（見 `OFFICIAL_DATA_SPIKE.md`）。
- **Tunnel：** 8787 永遠不得被 cloudflared 指向；只允許 8788 demo，且須管理者建立限時 lease。
- **訪客認證：** 第一階段 Quick Tunnel 使用 `--allowed-mail` Email OTP；若要訪客 Google 登入，需 Named Tunnel + Cloudflare Access Google IdP（第二階段）。

## 2. 架構

```
面試官瀏覽器
    │  HTTPS
    ▼
Cloudflare（Quick Tunnel；Email 一次性驗證碼）
    │  cloudflared 出站連線
    ▼
MacBook（127.0.0.1:8788）
    └─ demo_app（唯讀，Tier 1 預設）
         ├─ reports/<frozen_version>/    ← 衍生結果（唯讀）
         └─ （Tier 1 不讀取 data/clean/ 原始序列）
            （無：操作台、抓取、寫入、外部 API、金鑰）

原控制台（含操作台）：127.0.0.1:8787，永遠不對外
```

## 3. Cloudflare Tunnel 方案（查證日 2026-12-08）

| 項目 | Quick Tunnel | Named Tunnel |
|---|---|---|
| 需要帳號與網域 | 不需要 | 需要 Cloudflare 帳號與託管網域 |
| 網址 | 每次啟動隨機產生 | 固定主機名稱 |
| 存取限制 | 預設知道網址的人都能進；可用 `--allowed-mail` 要求 Email 一次性驗證碼 | 搭配 Cloudflare Access |
| 穩定性 | 無運行時間保證，定位為測試與開發 | 較適合長期使用 |
| 限制 | 最多 200 個同時請求（超過回 429）；不支援 SSE；Email 驗證需互動式瀏覽器 | — |
| 變更允許名單 | 停止並重開 | 在 Access 政策調整 |

**決策（D7）：** 第一階段 Quick Tunnel + `--allowed-mail`；第二階段視需要改 Named Tunnel。**絕對不要不加驗證就開 Quick Tunnel。** demo 不使用 SSE。

## 4. 資料分級（核心修訂）

| 分級 | 內容 | 啟用條件 |
|---|---|---|
| **Tier 1（預設）** | 研究結果、組合層級時序、宇宙元資料、每檔彙總統計、跨股事件時間圖、個案覆盤（衍生量） | 無 |
| **Tier 2** | 個股 K 線、成交量、法人序列、營收金額序列、PBR／PER 序列 | `data_tier: 2` 且 `tier2_authorization_ref` 指向有效的書面授權存檔 |

詳細允許與禁止清單見 `DATA_TERMS.md` 第 4 節。

### 4.1 Tier 1 的個股頁（個案頁）
- 僅限 `config/demo.yaml` 的 `case_codes`（2–4 檔，與一勝一敗覆盤對應）可進入完整個案頁。
- 個案頁只顯示衍生量：SURP 值、是否入選 Q5、事件前後相對基準累積超額報酬、該股在宇宙中的入選原因與彙總統計。
- **不顯示**價格、成交量、法人數量、營收金額。
- 其餘 Pilot 股票在 Tier 1 只提供宇宙頁的元資料與彙總統計。
- Tier 1 不註冊任何「依代號與日期區間」查詢序列的端點。

### 4.2 Tier 1 研究卡（2026-12-11）
- 來源：`reports/demo/stock_cards/<code>/`，由 `src/report/demo_one_pager.py` 產生。
- 只放衍生量：SURP、Q5 入選月數／平均 SURP／Q5 貢獻、TTM 淨利率／ROE、負債比、
  PER／PBR 百分位；不含原始價格、營收金額、法人張數或 PER／PBR 原值。
- 對外 demo 版本固定 `as_of=2024-12-31`，與 `pilot_v1_method` 研究窗口一致。
- `demo_bundle.py` 會把 `case_codes` 的研究卡放進 bundle，並在 `stock_cards.json` 列路徑。
- `demo_app.py` 路由：`GET /api/stock_cards`、`GET /stock_cards/{code}`、
  `GET /stock_cards/{code}/json`、`GET /stock_cards/{code}/pdf`。
- JSON 產生時已對 `config/demo_forbidden_fields.yaml` 做欄位掃描；Demo 啟動時驗證 bundle manifest。

### 4.3 Tier 2 啟動檢查
- 啟動時若 `data_tier: 2`：檢查 `tier2_authorization_ref` 檔案存在且非空，否則拒絕啟動，並提示依 `DATA_TERMS.md` 取得授權。
- Tier 2 啟用時，橫幅需顯示「含原始序列」，並在日誌記錄。

## 5. 實作要求

### 5.1 獨立入口
- 新增 `src/web/demo_app.py`，只註冊唯讀路由模組。
- **不得 import 原控制台 `src/web/app.py`**；只能重用經過審查的純讀取邏輯、schema 與 frozen report bundle。
- 不得 import：操作台執行器、`src/ingest`、任何寫入檔案的模組、外部 API 客戶端。
- Tier 1 下，個股原始序列的路由模組**不得被 import 或註冊**。
- 監聽 `127.0.0.1:8788`。
- 8787 是管理者本機完整資料入口，永遠不掛到 demo 或 tunnel。
- 實作：`src/web/demo_app.py` 只讀 `reports/demo/<version>/`；bundle 由 `src/report/demo_bundle.py` 從已凍結版本投影，`MANIFEST.json` 在啟動時驗證所有檔案雜湊。

### 5.2 路由稽核（硬性測試）
- 列舉所有路由：只允許 GET、HEAD、OPTIONS；路徑必須在 `config/demo.yaml` 白名單；不得含 `ops`、`run`、`exec`、`ingest`、`fetch`、`admin`、`shell`。
- **Tier 1 額外檢查：** 不得存在 `ohlcv`、`prices`、`volume`、`institutional`、`flows`、`revenue_series`、`valuation` 等原始序列路徑。
- 失敗時 demo 不得啟動。

### 5.3 回應內容稽核（Tier 1，硬性測試）
- 對所有白名單端點的回應做**欄位掃描**：不得含 `open`、`high`、`low`、`close`、`adj_close`、`volume`、`foreign_net`、`trust_net`、`revenue`（金額）等原始欄位名稱，禁用清單放 `config/demo_forbidden_fields.yaml`。
- 個案端點回應中，數值序列只能是衍生量，並以測試明確列出其欄位。
- 掃描失敗時 demo 不得啟動。

### 5.4 存取控制
- 第一層：`--allowed-mail`（Email 一次性驗證碼）。
- 第二層（可選）：`DEMO_TOKEN` cookie，預設關閉。
- 驗證 `Host` 標頭。
- 啟動腳本印出本次允許的 Email。

### 5.5 資料保護
- demo 程序不得載入 `FINMIND_TOKEN` 或任何外部金鑰；偵測到則拒絕啟動。
- demo 程序不得對外發出任何資料抓取請求；測試攔截對外 HTTP。
- 版本參數只接受含 `MANIFEST.md` 的目錄名稱，且符合 `^[a-z0-9_]+$`。
- 個案頁代號需在 `case_codes` 內（Tier 1）或在宇宙內（Tier 2）。
- 關閉所有下載功能（`allow_downloads: false`），後端無對應端點。
- 範圍與筆數上限只適用於 Tier 2（預設 5 年、2,000 筆）。

### 5.6 唯讀與凍結
- demo 對 `reports/`、`data/`、`config/` 不得有寫入行為；啟動前後雜湊相同。
- 預設為最新凍結版本；未凍結版本不可選。
- Demo 只可服務 `data_tier` 與授權檢查通過的報告 bundle；有授權疑問的資料必須被排除。
- 階段 2 的 `pilot_v1_method` 必須先凍結才可出現在 demo。

### 5.7 速率與回應限制
- 每個來源 IP 每分鐘上限預設 60 次，超過回 429。
- 來源 IP 優先取 `CF-Connecting-IP`，以實測為準。
- 安全標頭：`Content-Security-Policy`、`X-Content-Type-Options: nosniff`、`Referrer-Policy: no-referrer`、`X-Frame-Options: DENY`；不啟用 CORS。

### 5.8 日誌
- 本機存取日誌，記錄時間、路徑、狀態碼、來源 IP；不記錄 token 與 Email。
- 保留 30 天後刪除。

### 5.9 前端 Demo 外觀
- 頂部橫幅：`DEMO 模式 · 唯讀 · 結果版本：<version> · 資料層級：Tier 1（衍生結果）· 非投資建議`。
- 頁尾資料來源聲明（見 `DATA_TERMS.md` 第 5 節）。
- `/demo` 導覽首頁：5 分鐘建議路徑。
- 隱藏操作台、執行歷史、錯誤訊息頁、含本機路徑的文件內容、所有下載按鈕。
- 不使用 SSE。

### 5.10 啟停與預檢腳本
- `scripts/demo_start.sh`：預檢 → `caffeinate -dimsu` 包住 demo 程序 → 啟動 `demo_app` → 啟動 `cloudflared tunnel --url http://localhost:8788 --allowed-mail '<emails>'`（Email 由參數或環境變數傳入，不進 git）→ 印出網址、允許名單、資料層級、停止指令。
- `scripts/demo_stop.sh`：停止並確認埠釋放。
- `scripts/demo_check.py` 預檢，全部通過才可啟動：
  - [ ] `pytest`、`ruff` 通過
  - [ ] 路由稽核（5.2）與回應內容稽核（5.3）通過
  - [ ] 預設版本含 `MANIFEST.md` 且雜湊相符
  - [ ] 環境中無金鑰
  - [ ] Tier 2 授權檢查（若設定 Tier 2）
  - [ ] 埠與 `cloudflared` 可用
  - [ ] 接電源與網路（警告）、工作目錄乾淨（警告）

### 5.11 備援方案
- **備案 A：** 本機 `127.0.0.1:8788`（或 8787）以螢幕分享操作；個股 K 線與原始序列只在此情境使用。此做法是否在授權範圍內，仍應一併詢問 FinMind（見 `DATA_TERMS.md` 信件草稿）。
- **備案 B：** 預錄 5 分鐘操作影片與截圖（含原始序列的截圖僅供自己使用，不公開）。
- **備案 C：** 凍結版本報告 PDF（衍生結果）。
- 面試前 30 分鐘完整演練一次。

## 6. 不做的事
- 不提供公開常駐網站。
- 不提供寫入、抓取、執行指令的功能。
- 不提供原始資料下載。
- Tier 1 不提供任何原始序列端點。
- demo 不支援 Pilot 以外的即時抓取。
- 不用 Quick Tunnel 做長期常駐服務。

## 7. 驗收條件
- [ ] 路由稽核：任何非 GET 或含禁用字樣的路徑使測試失敗
- [ ] Tier 1 路由稽核：出現原始序列路徑使測試失敗
- [ ] Tier 1 回應欄位掃描：出現 `demo_forbidden_fields.yaml` 內欄位使測試失敗
- [ ] `data_tier: 2` 但無有效授權存檔時拒絕啟動
- [ ] 允許名單外的 Email 無法進入 tunnel 網址
- [ ] 環境含 `FINMIND_TOKEN` 時拒絕啟動
- [ ] 運行期間攔截對外 HTTP，確認 0 次外呼
- [ ] 啟動前後 `reports/`、`data/`、`config/` 雜湊相同
- [ ] 版本參數 `../`、`dev`、不存在目錄皆被拒絕
- [ ] 非 `case_codes` 的代號在 Tier 1 被拒絕
- [ ] 連續請求超過速率限制回 429
- [ ] 頁面無下載按鈕且後端無對應端點
- [ ] 橫幅（含資料層級）與資料來源聲明在所有頁面可見
- [ ] 8787 管理者完整資料只在 `solo4study@gmail.com` 登入後可見
- [ ] Demo 報告不含任何授權疑問資料或原始序列
- [ ] 官方資料報告標示 OGDL 顯名；FinMind 衍生報告標示 FinMind
- [ ] 預檢未通過時 `demo_start.sh` 中止
- [ ] 全流程演練：啟動、Email 驗證登入、走完 5 分鐘路徑、停止、確認埠釋放

## 8. 面試 5 分鐘導覽路徑（Tier 1）
1. **總覽（30 秒）：** 研究問題與兩階段設計。
2. **宇宙頁（60 秒）：** 97 檔怎麼選、為什麼有選擇偏誤、Q5 貢獻集中度。
3. **研究報告（90 秒）：** 主版本結果、穩健性表、Pilot v0 與方法修正版並列、基準與成本。
4. **個案頁（60 秒）：** 一勝一敗的衍生量圖，說明策略何時失效。
5. **限制與下一步（60 秒）：** 完整宇宙、實際公告日、多重檢定。

## 9. 待決策
- **D7：** 第一階段 Quick Tunnel，第二階段 Named Tunnel。
- **D8：** 是否啟用第二層 `DEMO_TOKEN`。
- **D9：** 面試官 Email 不明時：公司網域萬用字元，或改走備案 A。
- **D11：** Tier 2 是否申請；取得書面授權前一律 Tier 1。
