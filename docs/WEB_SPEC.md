# WEB_SPEC：研究控制台新增功能規格

> 對應 `SPEC.md` v3。本文件定義兩個新功能：**宇宙瀏覽頁**與**個股探索區**。
> 控制台現有限制不變：只綁定 `127.0.0.1`，可執行指令一律為後端白名單，不接受任意 shell。

## 1. 設計原則

1. **研究樣本與探索樣本分離。** 主宇宙凍結，探索區的股票不得進入任何檢定。
2. **不產生單檔策略績效。** 單檔沒有統計意義，也容易被誤讀為買賣建議。
3. **透明優先。** 使用者必須能看到「樣本是什麼、怎麼選的、限制是什麼」。
4. **可重現。** 頁面上的每個數字都要能追溯到 `data/` 或 `reports/` 的檔案。

---

## 2. 功能 A：宇宙瀏覽頁（P0）

### 2.1 頁首固定說明（不可關閉）
- 目前宇宙版本（Pilot v0／正式版 v1）與 `selected_as_of`。
- 限制摘要：僅 TWSE、以 2026 年市值與產業挑選、偏大型股、不可外推全市場。
- 連結：`docs/DATA_SOURCES.md`、`docs/open_questions.md` Q22。

### 2.2 主表欄位

| 欄位 | 說明 | 來源 |
|---|---|---|
| 代號、名稱 | | `config/pilot_universe.csv` |
| 產業 | 31 類 | 同上 |
| 狀態 | 現行／下市 | 同上 |
| 下市日 | 以最後行情日 + 1 近似，標註「近似」 | 同上 |
| 入選原因 | `industry_top2`／`mktcap_top30`／`random_mid`／`delisted` | **新增欄位 `selection_reason`** |
| 入選基準日 | | **新增欄位 `selected_as_of`** |
| 資料起訖日 | 日行情、月營收各自起訖 | `data/clean/` |
| 月營收筆數、日行情筆數、法人筆數 | 資料覆蓋 | `data/clean/` |
| Q5 入選次數 | 進入 Q5 的月數 | `reports/tables/` |
| 平均 SURP | | `data/features/` |
| Q5 報酬貢獻 | 對 Q5 組合累計報酬的貢獻 | `reports/tables/` |

### 2.3 互動
- 搜尋（代號、名稱、產業）、欄位排序、多選篩選（產業、狀態、入選原因）。
- 匯出目前篩選結果為 CSV。
- 點列進入個股檔案頁（見 3.2）。

### 2.4 組成圖
- 產業權重（檔數）。
- 現行 vs 下市。
- 入選原因分布。
- Q5 報酬貢獻前 10 檔與產業貢獻（集中度檢查，對應 SPEC 7.8）。

### 2.5 驗收條件
- [ ] `pilot_universe.csv` 含 `selection_reason`、`selected_as_of`，且 97 檔皆已填寫。
- [ ] 頁面股票數與 `pilot_universe.csv` 一致（97）。
- [ ] 頁首限制說明在所有狀態下可見。
- [ ] Q5 貢獻加總與報告中的 Q5 組合報酬一致（容差寫入測試）。
- [ ] CSV 匯出與畫面筆數相同。

---

## 3. 功能 B：個股探索區（P2）

### 3.1 搜尋
- 範圍：TWSE 與 TPEx 全部代號（含可取得的歷史下市股）。
- 比對方式：代號前綴、中文全名、簡稱、產業關鍵字；模糊比對用 `rapidfuzz`。
- 名單來源：先以 TWSE／TPEx 公開清單建立；FinMind 是否提供歷史下市股名稱**需先實測**，記錄於 `docs/open_questions.md`。
- 搜尋結果須標示：是否在主宇宙、是否已有快取資料。

### 3.2 個股檔案頁（描述性，非策略）

**可顯示：**
- 營收：月營收、YoY、SURP 時序（依 SPEC v3 主版本定義）。
- 事件：歷次營收公告後的事件時間報酬圖（相對基準的累積超額報酬）。
- 籌碼：外資、投信買賣超時序。
- 價格：還原價、成交金額、ADV。個股頁為描述性 UI，可顯示資料庫最新完整序列（含 2025–2026 holdout），但不得用於模型或研究特徵。
- 基本資料：產業、上市櫃日、下市日。

**不得顯示：**
- 單檔 Sharpe、單檔策略年化、單檔回測曲線。
- 任何「買進／賣出／目標價」字樣。

**頁面固定標示：**
- 若不在主宇宙：「本股票不屬於研究樣本，不參與任何統計檢定」。

### 3.3 抓取機制
- 搜尋後由使用者按「抓取資料」才觸發，不自動抓取。
- 背景任務執行，顯示進度、可取消、錯誤訊息可見。
- 沿用現有快取與斷點續傳；遵守 FinMind 免費層頻率限制，**不得同步阻塞頁面**。
- 抓取結果寫入 `data/explore/`，與 `data/clean/` 分開。
- 同時只允許 1 個抓取任務，其餘排隊。

### 3.4 隔離規則（硬性）
- 研究管線（`src/signals`、`src/inference`、`src/backtest`）**不得讀取 `data/explore/`**，以測試強制檢查。
- 探索區股票若日後要納入宇宙，必須走「宇宙改版」流程（更新 `selected_as_of`、宇宙版本號、重跑全部結果並寫入新目錄），不能因為使用者搜尋就併入。

### 3.5 驗收條件
- [ ] 搜尋「2330」「台積」「tsmc」「電」皆能得到合理結果。
- [ ] 抓取一檔不在主宇宙的股票後，主版本檢定結果的雜湊值不變。
- [ ] 個股頁無單檔績效指標與買賣字樣（以測試掃描頁面文字）。
- [ ] 抓取失敗（API 限流、無資料）時顯示可理解的錯誤，不使頁面當掉。
- [ ] 隔離測試：模擬 `src/inference` 讀取 `data/explore/` 時測試失敗。

---

## 3A 功能 C：歷史資料維護頁（2026-12-08）

- 側欄「歷史資料」，位於「個股分析」與「技術指標」之間。
- 顯示 `config/full_universe_candidates.csv` 全部 2,218 檔的：
  - 日行情、法人、估值、月營收、財報快取
  - 最新本地日期、官方 expected 日期、狀態（最新／待更新／缺資料／待重建／未檢查／下市）
- 狀態以 tab 整合顯示：全部／待更新／缺資料／最新／未檢查／下市；tab 上附數量 badge，點選直接列出該狀態。
- 顏色：最新＝綠色；待更新／待重建＝灰色；缺資料＝紅色；未檢查＝中性。
- 「檢查更新」只打 TWSE／TPEx OpenAPI，不消耗 FinMind 額度：
  - TWSE `STOCK_DAY_ALL`
  - TPEx `tpex_mainboard_daily_close_quotes`
  - TWSE `t187ap05_L` 月營收
  - FinMind 遠端不檢查，避免免費層 402
- 「檢查完成」後顯示明確結果卡：TWSE／TPEx／月營收日期、待更新／缺資料／未檢查數量、建議下一步。
- 更新進度直接顯示在歷史資料頁：進度 bar、處理檔數、耗時、目前步驟、RATE LIMITED／錯誤訊息與續傳按鈕；不自動開右側 drawer。
- 提供「回補缺資料」快速動作；批次 25／55／100 檔或全部待更新，優先 stale，其次 missing；使用增量合併，不重寫全部 clean_full。
- 更新順序：先抓官方 OpenAPI 快照（TWSE／TPEx 價格、估值、月營收），再跑 FinMind 補歷史／法人，最後把官方快照併入 clean／holdout。
- 缺資料列以 tooltip 說明原因（尚未抓取、額度中斷、下市股無資料、財報僅 Pilot 等）。
- 資料源限制以提示卡說明：OpenAPI 多為最新快照、FinMind 免費層限流、MOPS 網站不得自動化 bulk 抓取。
- TWSE／TPEx／月營收檢查以平行請求執行，避免三個 20 秒 timeout 串行等待。
- 指定日期查詢：顯示該日行情／法人／估值／該月營收的覆蓋，支援完整／部分／無資料篩選。
- API：
  - `GET /api/history/status`
  - `POST /api/history/check`
  - `POST /api/history/update?limit=55`
- 更新流程受 `history_maintenance.lock` 保護；指令走白名單，不接受任意 shell。
- 測試：`tests/test_web.py::test_history_status_and_date_coverage`、`test_history_check_marks_stale_and_validates_update_limit`。

## 3B 功能 D：風險模型頁（prototype）

- 側欄「風險模型」。
- 讀取 `reports/risk_v1/summary.json`，顯示：
  - 因子清單
  - 月數、平均檔數、平均 R²
  - Barra-style（等權／市值加權／共同子集）／Ledoit-Wolf／Historical bias
  - 隨機組合 bias 分布
  - 分期 bias（2019–2022、2023–2024）
  - 最近月報酬歸因與風險占比
  - 市場因子與 TAIEX 月報酬相關
- 明確標示 prototype、非 Barra 官方模型、未通過驗收。
- API：`GET /api/risk`。
- 不在頁面提供下單、最佳化或投資建議。

## 3C 功能 E：Pipeline 頁（唯讀流程圖）

- 側欄「Pipeline」，路由 `#/pipeline`。
- API：`GET /api/pipeline`；每 5 秒更新。
- 主體是有分支與箭頭的流程圖：
  - 股票清單 → 價量與營收／發行股數／公司行動 → 清理與還原 → 跳空分類 → **資料快照** → 因子曝露 → 橫斷面回歸 → 風險模型 → 模型驗收。
  - 快照必須在模型之前；下游節點只讀同一個 snapshot。
- 節點只顯示名稱、燈號、任務單位、已處理／處理中／未處理；失敗數 >0 才顯示。
- 燈號代表結果能不能用：綠正常、黃需注意、藍處理中、紅失敗／未通過、灰未處理。
- Hover tooltip；點擊固定；Esc／點擊外部關閉。Tooltip 顯示目的、主要功能、執行狀態、結果品質、資料版本、細項。
- 耗時、覆蓋表、最近執行、瓶頸放在下方摺疊區。
- 未記錄的 API／ETA 顯示「未知」或「無法估計」，不得用 0 或預設值代替。
- 唯讀；不提供任意 shell 或觸發按鈕。
- 無日誌時顯示「尚無執行紀錄」，不得假造狀態。

## 3D 功能 F：模型頁

- 側欄「模型」，路由 `#/models`；API `GET /api/models`。
- 版面（2026-12-10 改版）：
  - 上方一個 `models-switcher` section，每個模型一個單行名稱按鈕，只負責快速切換；狀態 pill、版本與類型留在下方開啟的內容，不放在按鈕上。
  - 選中模型先顯示結構、公式、符號表、因子、輸入、限制、最新驗收（bias、區間、市值加權、隨機組合、平均檔數、R²、月數）、snapshot、`model_ready`、報告路徑與設計理由。
  - 說明之後是「實際代入」：用報告最後一個月的資料排列 w、X、F、D，逐矩陣計算到 σ²ₚ。
  - 「矩陣實際代入圖」以 SVG 畫出 `wᵀ × X × F × Xᵀ × w` 與 `wᵀ × D × w` 的形狀、方向與實際 4×4 切片，並用 KaTeX 顯示通式。矩陣只列前 4 列／欄，省略處以矩陣內的 `…／⋮` 表示，不在乘號旁加省略號。
  - 維度標示使用實際數字（例如 `173×14`、`14×14`、`14×173`、`173×1`）；圖下以 KaTeX 補上 `Σ_{i=1}^{N} w_i`、`w_1 + ⋯ + w_N = 1`、`(Xᵀw)_k = Σ_i x_{i,k} w_i`、`wᵀDw = Σ_i w_i² d_i` 等化簡式。
  - 檢視方式：inline 圖、modal「放大檢視」、新分頁三種；三者都支援滾輪縮放（100–400%）、按住拖移、`＋／−`（每次 20%）與重設。縮放採 SVG `viewBox`，不是點陣放大，因此高倍率仍保持向量銳利；圖放在固定高度容器內，不影響頁面其他內容。
- 公式與符號：
  - `config/models.yaml` 提供 `formula`、`formula_note`、`formula_hint`、`formula_symbols`。
  - 上標 `ᵀ` 必須明確標示為轉置（transpose），並列出每個矩陣的維度與方向：
    - `w`：N×1 權重欄向量
    - `X`：N×K 曝露矩陣（列個股、欄因子）
    - `Xᵀ`：K×N（列因子、欄個股）
    - `F`：K×K 因子 covariance
    - `D`：N×N 特異變異數對角矩陣
- 實際代入（`GET /api/models/{id}/worked-example`）：
  - 資料由 `src/risk/worked_example.py` 從報告設定的 snapshot 重算，寫入報告旁的 `worked_example.json`；不改寫 `summary.json`。
  - Barra-style 顯示：w 權重（左欄等權、右欄市值權重對照）、X 前 8 列與完整 CSV、F 全矩陣、D 前 10 個貢獻、`Xᵀw`、`F(Xᵀw)`、因子貢獻、`wᵀDw`、σ²ₚ 與 σₚ。
  - Ledoit-Wolf 顯示：S 與 Σ_LW 的 8×8 預覽、δ、μ、`wᵀSw`、`wᵀΣ_LWw`。
  - Historical equal-weight 顯示：w、最近 12 個月組合報酬（可展開全部 60 個月）、mean／std／min／max。
  - 示例組合採等權，與 walk-forward 主要檢定一致；換 w 不改變 X、F、D。
- 數字由 report 自動讀取；結構／公式／限制來自 `config/models.yaml`；只有設計理由手寫。
- 未通過的模型用紅燈，不得寫成可上線。
- 模型調參仍暫停；此頁只呈現現況。
- 重算示例：
  ```bash
  uv run python -m src.risk.worked_example \
    --report reports/risk_v1_snapshot_306_complete/summary.json
  uv run python -m src.risk.worked_example \
    --report reports/risk_v1_snapshot_306_complete_g12/summary.json
  ```

## 4. 研究報告頁調整（配合 SPEC v3）

### 4.1 個股研究報告產生器（2026-12-10）

- 位置：`#/research` 的 pilot 結果摘要下方；不需離開研究頁。
- 標的選擇：沿用 `/api/stocks/search`，涵蓋 `config/full_universe_candidates.csv` 全部候選股；選取後以 `/api/stocks/{code}/profile` 顯示名稱、產業、市場與群組。
- 章節：由 `src/report/stock_report.py` 的 section registry 提供，前端依 category 分組 checklist；免責聲明為必要章節，固定勾選且不可取消。
- 預設章節：執行摘要、公司基本資料、股價、技術指標、月營收、財務報告、估值、產業比較、籌碼、量化觀察、資料品質、免責聲明。策略排名預設關閉，放在「量化與籌碼」preset。
- 可選章節另含「近期事件時間軸」；使用者可用 preset（核心／財務／量化／完整）快速切換。
- 報告版本比較：`#/research` 下方可選兩個已凍結 bundle，呼叫 diff API，以表格顯示方法／資料／指標變更；只比 JSON，不比 PDF 排版。
- 匯出格式：PDF、Markdown、Excel（xlsx）、Word（docx）、HTML、PowerPoint（pptx）、JSON；檔名含代號、名稱、日期與 report_id 前 8 碼，HTTP header 同時提供 ASCII fallback 與 UTF-8 檔名。
- 報告 provenance：封面與 JSON 含 report_id、snapshot_id（目前為 live）、config_hash、git_commit、input_hashes 與 holdout policy hash。
- 資料新鮮度：封面與資料品質章節列出各資料集截至日、落後天數、門檻與狀態；落後時顯示警示。
- 預覽：格式選擇區的「預覽報告」按鈕位於「產生報告」上方；先以 `POST /api/stocks/{code}/report/preview` 產生 inline HTML，並在新分頁開啟。預覽不建立下載檔案，使用者看過內容後再決定是否匯出。
- API：
  - `GET /api/stocks/report/options`：回傳 sections、formats、defaults、presets、標題長度上限與限制說明。
  - `GET /api/stocks/reports/bundles`：列出 `reports/stock/*` 已凍結報告 bundle（需 report_run.json 與 report.json）。
  - `GET /api/stocks/reports/diff?old=&new=`：比較兩個 bundle 的 report.json，回傳方法／資料／指標變更與 Markdown。
  - `POST /api/stocks/{code}/report`：body 為 `{sections: string[], format: "pdf"|"markdown"|"xlsx"|"docx"|"html"|"pptx"|"json", title?: string}`；回傳二進位檔案，`Cache-Control: no-store`。
  - `POST /api/stocks/{code}/report/preview`：body 為 `{sections: string[], title?: string}`；回傳 `text/html; charset=utf-8` 與 `Content-Disposition: inline`，不建立檔案。
  - 未知章節回 400；未知格式由 Pydantic 回 422；未知股票回 404；未登入回 401。
- 內容限制：
  - 個股報告不得出現單檔 Sharpe、單檔策略年化、單檔回測曲線或買進／賣出／目標價字樣。
  - 策略章節只列 pilot 97 檔等權組合層級的排名（2013–2024），並明確標示不是本檔個股績效；本檔只列訊號日期、持有狀態與持有天數。
  - 產業鏈章節在沒有可驗證上下游對照表前，只做同產業比較，並在報告中標示資料缺口，不得推論供應鏈關係。
  - 2025–2026 僅作描述性顯示；報告需標示 holdout 隔離與非投資建議。
- 實作：
  - 資料組裝：`src/web/stock_report.py`；純文件模型與七種 renderer：`src/report/stock_report.py`。
  - PDF 使用 `reportlab` + `STSong-Light` CID 字型；Excel 使用 `openpyxl`；Word 使用 `python-docx`；PowerPoint 使用 `python-pptx`；HTML 為 standalone 文件，圖表以 base64 內嵌；Markdown 為純文字；JSON 為結構化資料。
  - 圖表在 PDF／Word／HTML／PowerPoint 產生並內嵌；JSON 產生圖表但只輸出中介資料（標題、說明、長寬比、PNG 位元組數），不含影像；Excel 與 Markdown 只保留圖表說明，避免檔案過大；所有圖表由程式重繪，不手動修圖。
  - PowerPoint 為 16:9，長章節、大表與圖表會自動分頁；HTML 支援螢幕預覽與列印樣式。
  - JSON schema：`schema_version`、`generated_at`、`data_as_of`、`version`、`stock`、`title`、`subtitle`、`source_note`、`disclaimer`、`sections`。每個 section 含 `id`、`title`、`subtitle`、`paragraphs`、`metrics`、`bullets`、`tables`、`charts`（僅中介資料，不含 PNG）、`notes`。
  - 測試：`tests/test_web.py` 覆蓋七種格式 magic bytes／content type、HTML 預覽、PowerPoint 章節內容、JSON 結構與表格欄數、選取章節、預設章節、禁用詞、策略與產業限制、未知章節／格式／股票、未登入。


- 穩健性表 R1–R8 每列顯示狀態：已實作／待實作／N/A／**無資訊量（與主版本相同）**。
- 新增 Holm／BH 校正後顯著性欄位。
- 新增「宇宙敏感度」區塊：Pilot v0 vs 正式版 v1 並列。
- 報告頁頂部顯示結果所屬宇宙版本與規格版本。
- Alpha 區塊標示基準（TAIEX／0050／樣本等權）。

## 5. 非目標
- 不做投資建議、選股推薦、個股評分。
- 不做多租戶使用者系統或雲端部署（維持本機）；但 v3.1 起本機完整資料需管理者 Google 登入，見第 6 節。
- 不做即時行情。

## 6. 存取控制與資料分級（v3.1）

- **本機 8787：** 完整資料、原始線圖、技術分析、基本面明細與報告生成，只允許管理者登入後使用。
  - 認證：Google OAuth。
  - Allowlist：`config/main.yaml` 的 `auth.admin_emails`，預設只有 `solo4study@gmail.com`。
  - 未登入或非 allowlist：只顯示登入頁或 403，不得回傳任何完整資料、原始序列或報告內容。
  - 8787 永遠不得被 cloudflared 指向。
- **Demo 8788：** 只讀取已生成、已凍結、已通過授權檢查的報告 bundle；只顯示 Tier 1 處理後資訊。
  - 有授權疑問的資料（例如 FinMind 原始序列）只留在本機，不得進 Demo。
  - 不讀 `data/clean`、不生成／寫入、不載入外部 API 金鑰、不對外抓取。
- **分級：** Tier 0 本機完整；Tier 1 對外衍生；Tier 2 對外原始序列需授權。詳見 `docs/DATA_TERMS.md`、`docs/DEMO_MODE_SPEC.md`。
- **測試：** 需有測試證明未登入時本機完整資料路由回 401／403，且 Demo 回應不含 `config/demo_forbidden_fields.yaml` 的欄位。

### 6.1 實作（2026-12-08）

- **模組：** `src/web/auth.py`，使用標準函式庫實作 Google OAuth 2.0 Authorization Code + PKCE + state。
- **路由：**
  - `GET /login`：登入頁（公開）。
  - `GET /auth/login`：建立 state／PKCE，導向 Google。
  - `GET /auth/callback`：驗證 state cookie、換 token、檢查 `email_verified` 與 allowlist，建立 session。
  - `POST /auth/logout`：刪除伺服器端 session 與 cookie。
  - `GET /api/auth/me`：只回傳登入狀態與 email。
- **門禁：** middleware 對所有非公開路徑要求有效 session；`/api/*` 未登入回 401 JSON，頁面與 `/reports/*` 導向 `/login`。
- **Cookie：** session 只放隨機 token，`HttpOnly`、`SameSite=Lax`、`Path=/`；state cookie 限制在 `/auth` 且 10 分鐘過期。
- **Session：** 伺服器端保存，持久化在 `.run/sessions.json`（只存 token 雜湊，權限 600），預設 7 天；重啟後仍有效，登出或到期即刪除。
- **Fail closed：** 缺少 `GOOGLE_OAUTH_CLIENT_ID`／`GOOGLE_OAUTH_CLIENT_SECRET` 時，`/login` 只顯示設定說明，不提供任何資料或測試用繞過。
- **設定：** `config/main.yaml` 的 `auth` 區段；secret 只從環境變數讀取，不進 git。
- **Origin 檢查：** 非 GET 請求若帶 `Origin` 且與目前 host 不符，回 403，降低 CSRF 風險。
- **測試：** `tests/test_auth.py` 覆蓋 PKCE、state 單次使用、過期、allowlist、未驗證 email、無設定 fail closed；`tests/test_web.py` 覆蓋未登入 401／導向、OAuth callback、重放、登出與 cross-origin POST。
