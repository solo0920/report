# 量化智研 Quant Intelligence

**Data Architecture · Graph RAG · Decision Intelligence**

以台股月營收公告為事件，研究標準化營收驚喜（SURP）在控制規模、價值、動能與短期反轉後，
是否仍有獨立超額報酬；並檢驗外資、投信籌碼的增量資訊，以及扣除交易成本後的可交易性。
負面結果同樣是有效結論。

本專案同時作為 AI Engineer／Data Architect／BI／Full Stack 作品集平台：以三個真實專案
（Judgment RAG、MIA Workstation、量化智研）對照職能，提供可重算的 Graph RAG 評測、
Neo4j Cypher 匯出，以及 Power BI-ready 星型模型匯出。所有數字由程式計算，未通過驗收的
模型與未完成項目均如實標示。

- 完整規格：[docs/SPEC.md](docs/SPEC.md)
- 資料來源與 pilot 宇宙：[docs/DATA_SOURCES.md](docs/DATA_SOURCES.md)
- 官方資料查核：[docs/OFFICIAL_DATA_SPIKE.md](docs/OFFICIAL_DATA_SPIKE.md)
- 官方 OpenAPI 歷史評估：[docs/OPENAPI_EVALUATION.md](docs/OPENAPI_EVALUATION.md)
- 資料條款與 demo 分級：[docs/DATA_TERMS.md](docs/DATA_TERMS.md)
- Demo 模式：[docs/DEMO_MODE_SPEC.md](docs/DEMO_MODE_SPEC.md)
- 個股檔案頁：[docs/STOCK_PROFILE_SPEC.md](docs/STOCK_PROFILE_SPEC.md)
- macOS 選單列 App：[docs/MENUBAR.md](docs/MENUBAR.md)
- 交易策略庫：[docs/STRATEGY_LIBRARY.md](docs/STRATEGY_LIBRARY.md)
- 回測引擎架構評估：[docs/BACKTEST_ENGINE_EVALUATION.md](docs/BACKTEST_ENGINE_EVALUATION.md)
- Barra-style 風險模型評估：[docs/BARRA_RISK_MODEL_EVALUATION.md](docs/BARRA_RISK_MODEL_EVALUATION.md)
- Barra-style 風險模型實作：[docs/RISK_MODEL_IMPLEMENTATION.md](docs/RISK_MODEL_IMPLEMENTATION.md)
- Pipeline 與執行紀錄：[docs/PIPELINE_SPEC.md](docs/PIPELINE_SPEC.md)
- 風險模型診斷：[docs/RISK_DIAGNOSTICS.md](docs/RISK_DIAGNOSTICS.md)
- Model readiness：[docs/MODEL_READINESS.md](docs/MODEL_READINESS.md)
- 資料檢查點：[docs/CHECKPOINTS.md](docs/CHECKPOINTS.md)
- Parquet 儲存：[docs/PARQUET_STORAGE.md](docs/PARQUET_STORAGE.md)
- Holdout 協定：[docs/HOLDOUT_PROTOCOL.md](docs/HOLDOUT_PROTOCOL.md)
- 跳空分類：[reports/data_quality/GAP_REVIEW.md](reports/data_quality/GAP_REVIEW.md)
- 還原價與減資／分割查核：[docs/PRICE_ADJUSTMENT_REVIEW.md](docs/PRICE_ADJUSTMENT_REVIEW.md)
- 修正前後 pilot 差異：[docs/ADJUSTMENT_IMPACT.md](docs/ADJUSTMENT_IMPACT.md)
- 進度追蹤：[docs/TASKS.md](docs/TASKS.md)
- 協作與硬性規則：[AGENTS.md](AGENTS.md)
- 決策與限制：[docs/open_questions.md](docs/open_questions.md)

## 目前狀態（2026-12-08）

已從「純骨架」推進到 **可重現的 pilot 研究＋本機控制台**：

| 模組 | 狀態 |
|---|---|
| FinMind 資料抓取、快取、清洗、schema 檢查 | ✅ pilot 宇宙 |
| SURP、保守進場日、法人籌碼時窗、控制變數 | ✅ |
| 月度分組、IC、Fama-MacBeth、雙重排序 | ✅ |
| 交易成本、ADV 部位上限、容量敏感度 | ✅ |
| R1–R8 穩健性 | ✅ R1–R4、R6–R8 已實作；R5 無公告日標 N/A；R8 與主版本相同（無資訊量） |
| 報告、圖表、summary JSON | ✅ |
| 本機網站控制台（FastAPI + 無 build 前端） | ✅ 量化智研品牌、作品集／平台架構／AI 實驗室／資料與 BI 頁 |
| 宇宙瀏覽頁（版本化、Q5 貢獻、CSV 匯出） | ✅ |
| Graph RAG 離線示範與評測 | ✅ 固定題庫、baseline vs 1-hop graph、Recall@3／MRR／nDCG@3、完整 Cypher 匯出（chunks／MENTIONS／約束） |
| Power BI 星型模型匯出 | ✅ `reports/bi_export/`：8 張表、manifest、checksum 與品質檢查 |
| Pilot v0 凍結 | ✅ `reports/pilot_v0/` + `MANIFEST.md` + tag `pilot-v0` |
| 方法修正版 pilot_v1_method | ✅ `reports/pilot_v1_method/` + `MANIFEST.md` + tag `pilot-v1-method` |
| 本機個股頁（Tier 0） | ✅ 基本分析、技術分析（Lightweight Charts）、近期事件、研究脈絡；探索背景抓取待做 |
| Tier 1 Demo 8788 | ✅ `reports/demo/pilot_v1_method/`；唯讀、manifest 驗證、無原始序列 |
| 交易策略庫（6 策略、regime A–E） | ✅ 組合層級 |
| 回測引擎 Python P0 | ✅ 6 策略 18.2s → 3.97s，parity 一致 |
| Barra-style 風險模型 | [~] reduced model 可跑；complete snapshot（model_ready=false）；bias 1.222；模型頁與 Pipeline 已接入 |
| 完整上市櫃＋歷史下市宇宙 | [~] 候選 2,218 檔 + point-in-time 過濾 + 分批抓取（183/2,218 快取）；全市場結果待抓完 |
| 實際逐檔公告日 | ⛔ 資料源沒有，pilot 採保守進場；R5 暫 N/A |

**Pilot 範圍與判讀限制：** 固定 97 檔 TWSE 樣本（84 檔現行 + 13 檔歷史下市），
2013–2024，無逐檔公告日，滑價以 60 日 ADV 分級替代歷史市值分級。
這是方法與系統的驗證，不應外推為完整台股結論。Pilot v0 與方法修正版
`pilot_v1_method` 均已凍結；正式版完整宇宙結果會寫入新的 `reports/<version>/`，
不得覆寫已凍結版本。詳細決策見 `docs/open_questions.md`。

## 啟動研究控制台

控制台需要管理者 Google 登入；未設定 OAuth 時只會顯示設定頁，不提供任何資料。
一次性設定（Google Cloud Console → OAuth 用戶端 → Web application）：

- 授權重新導向 URI：`http://127.0.0.1:8787/auth/callback`
- 「已授權的 JavaScript 來源」留空即可（伺服器端流程不需要）
- 只允許 `config/main.yaml` 的 `auth.admin_emails`（預設 `solo4study@gmail.com`）

```bash
cp .env.example .env
# 編輯 .env，填入 GOOGLE_OAUTH_CLIENT_ID 與 GOOGLE_OAUTH_CLIENT_SECRET

./up.sh
# 開啟 http://127.0.0.1:8787，以管理者 Google 帳號登入

./down.sh
# 修改程式後可自動重啟：
./restart.sh
```

`up.sh` 會在背景啟動，PID 寫入 `.run/console.pid`，log 寫入 `.run/console.log`；
若 8787 已被同一個控制台佔用會直接回報，不會重複啟動。
`down.sh` 會先送 SIGTERM，逾時才 SIGKILL；若 8787 被非預期程式佔用，需明確使用
`./down.sh --force`。

Session 持久化在 `.run/sessions.json`（只存 token 雜湊、檔案權限 600），預設 7 天；
重新啟動控制台後通常不需重新登入，登出、過期或移除 allowlist 才會失效。
Client secret 只從 `.env` 或環境變數讀取，不寫入 git。

控制台功能：

- **總覽**：量化智研品牌區、四條職能主線、代表作品，以及研究階段、待決問題、資料與功能狀態。
- **作品集**：Judgment RAG／MIA Workstation／量化智研三個案例、職能對照、產業跨越與工作方式。
- **平台架構**：從資料源、湖倉、資料契約、分析、AI 到交付的六層架構與資料流。
- **AI 實驗室**：離線 Graph RAG 沙盒（baseline vs 1-hop graph）、固定題庫評測與完整 Neo4j Cypher 下載（實體、Chunk、MENTIONS、唯一性約束）；不呼叫外部 LLM。
- **資料與 BI**：Power BI-ready 星型模型、manifest／品質檢查、表格預覽與 CSV 下載、DAX 範例量值。
- **研究報告**：版本選擇、績效、五分組、IC、雙重排序、事件時間、分環境、穩健性、容量、個股覆盤。
- **個股分析**：搜尋／快速選股、技術分析（預設）、基本資料、財務分析（估值／DuPont／會計比率）、近期事件、研究脈絡（需管理者登入）。
- **歷史資料**：全市場 2,218 檔的日行情／法人／估值／月營收／財報狀態、指定日期覆蓋查詢、官方 OpenAPI 最新日期檢查與分批更新。
- **技術指標**：SMA、布林、Ripster EMA Clouds、KD、RSI、MACD、成交量均線、波段高低點的參數與用途目錄；個股頁有 TradingView 風格「指標設定」抽屜；雙擊圖例可跳到該指標，參數變更即時預覽。
- **交易策略**：策略目錄、搜尋／篩選、參數與狀態管理、市場型態 A–E 分級、個股訊號。
- **風險模型**：reduced Barra-style 因子曝露、樣本外 bias、Ledoit-Wolf 基準與最近月歸因（prototype）。
- **Pipeline**：唯讀流程圖，顯示節點結果燈號、任務數、hover／點擊 tooltip、運算與 API 等待、覆蓋進度、ETA 與目前 snapshot。
- **模型**：每個模型一張卡，結構、公式、設計理由、輸入、限制與最新驗收；未通過明顯標示。
- **宇宙**：97 檔成分、搜尋／排序／篩選、CSV 匯出、產業／入選原因／Q5 貢獻圖。
- **操作台**：Selftest、lint、資料抓取、特徵、主版本檢定、穩健性；即時 log。
- **參數**：`config/main.yaml` 唯讀檢視，null／未設定會高亮。
- **決策**：解析 `docs/open_questions.md`，可搜尋與篩選 OPEN／DEFAULT／RESOLVED。
- **任務與文件**：解析 TASKS.md、瀏覽 SPEC／AGENTS／開放問題。

網站只綁定 `127.0.0.1`；所有可執行指令都在程式內以白名單定義，不接受任意 shell。

### Power BI 匯出

```bash
uv run python -m src.export.bi_export
# 重建 reports/bi_export/（CSV + manifest.json；預設研究期間 2013–2024，holdout 不匯出）
```

`manifest.json` 記錄每張表的 schema、主鍵、列數、checksum 與品質檢查；控制台「資料與 BI」頁
提供同一份資料的預覽、白名單 CSV 下載與 Power BI 載入步驟、DAX 範例。`reports/bi_export/`
屬於可由資料重建的本機生成物，不納入版控。

### Neo4j Cypher 匯出

```bash
uv run python -m src.export.neo4j_export
# 產生 reports/neo4j_export/quant_graph.cypher（可用 --output-dir／--filename 指定）
uv run python -m src.ai.graph_rag_demo --export-cypher reports/neo4j_export/quant_graph.cypher
```

匯出內容包含 25 個實體節點（Project／Capability／DataAsset／Domain／Role／Stack）、14 個
`Chunk` 節點、49 條實體關係、74 條 `Chunk-[:MENTIONS]->實體` 關係與唯一性約束，全部使用
`MERGE` 可重跑。可在 Neo4j Browser 貼上執行，或 `cypher-shell -f quant_graph.cypher`。
控制台 AI 實驗室也提供同內容的「下載 Neo4j Cypher」按鈕；`reports/neo4j_export/` 為生成物，
不納入版控。

個股頁（需管理者登入）：

```text
http://127.0.0.1:8787/stocks/2330
```

包含基本分析、技術分析（Lightweight Charts K 線／成交量／SMA／布林／EMA Clouds／KD／RSI／MACD）、
近期事件與研究脈絡；指標參數可在頁面調整，預設值寫在 `config/main.yaml`。
個股頁右側有可收合自選股 sidebar（帳號、加入／移除、報價），下方有大盤比較、
月／季／年線位置與 52 週新高／新低。不含單檔績效或買賣建議。
技術分析優先使用 `data/clean_full` 的最新快取；該檔尚無完整資料時回退 pilot。
研究報告、Q5 與凍結版本仍使用原本的 2024 年樣本。

### 控制台預覽

![研究控制台總覽](docs/console_overview.png)

![研究報告頁](docs/console_report.png)

![宇宙瀏覽頁](docs/console_universe.png)

## macOS 選單列 App（Menu Bar）

原生 SwiftUI `MenuBarExtra` 常駐選單列，顯示 Web（8787）、Demo（8788）、Pipeline、
資料新鮮度與 demo bundle 狀態；服務啟動中會顯示 `starting`（橘燈），而不是提前
標成 healthy。提供 Open Console、Restart Web、View Logs、Copy Diagnostics、
Launch at login 與 Start Web at login。

```bash
bash scripts/deploy_report_menubar_macos.sh
# 安裝到 /Applications/ReportMenuBar.app；不可寫時退回 ~/Applications

bash scripts/deploy_report_menubar_macos.sh --status
bash scripts/deploy_report_menubar_macos.sh --uninstall
```

底層狀態與生命週期由 `scripts/reportctl.py` 提供（JSON schema 1.0）：

```bash
./reportctl status --json
./reportctl restart web --json --wait
./reportctl logs --service web --tail 200
./reportctl diagnostics --json
./reportctl login web on       # 下次登入自動啟動 8787
```

詳細欄位、phase 語意與 LaunchAgent 分工見 [docs/MENUBAR.md](docs/MENUBAR.md)。

## Tier 1 Demo（8788）

Demo 只讀已凍結、已驗證 manifest 的衍生結果 bundle；不讀 `data/clean`、不生成報告、不載入外部 API 金鑰。

```bash
uv run python -m src.report.demo_bundle --version pilot_v1_method --force
uv run python -m src.web.demo_app
# http://127.0.0.1:8788
```

- `config/demo.yaml`：Demo port、bundle 版本、開放的 2–4 檔個案。
- `config/demo_forbidden_fields.yaml`：Tier 1 禁用欄位。
- Demo 不含原始價格、成交量、營收金額、法人張數或個股×月份面板。
- 目前只在 loopback；tunnel／限時 lease 尚未開啟。

## 完整宇宙分批抓取

免費層約 300 次請求／小時；每檔需 5 個資料集，因此一次抓 55 檔左右就會遇到
HTTP 402。抓取器支援續傳。日常維護優先用增量更新，只抓 stale／missing 的下一批：

```bash
# 推薦：抓 55 檔並增量合併 clean_full（更新到官方最新交易日）
uv run python -m src.ingest.history_maintenance --limit 55

# 只抓快取、不合併（背景預抓）
uv run python -m src.ingest.history_maintenance --fetch-only --limit 55

# 每小時自動抓一批（含 lock，避免重疊）
./scripts/fetch_full_hourly.sh

# 公司行動事件表（減資／分割／面額變更；FinMind）
uv run python -m src.ingest.corporate_actions --pilot

# 用修正後還原價重跑新版本（不可覆寫 frozen）
uv run python -m src.research.full --version pilot_v1_adjusted

# 初始全量重建（需要時才用）
uv run python -m src.ingest.full_universe --limit 0
```

控制台「歷史資料」頁會先檢查 TWSE／TPEx OpenAPI，再按「更新資料」執行上述增量流程。
目前每小時排程由 OpenCode automation 執行，日誌在 `.run/full_fetch.log`。

## Barra-style 風險模型（prototype）

Reduced model 已可執行；目前是研究原型，尚未通過風險驗收，不能作正式風險預測。

```bash
uv run python -m src.risk.run   --start 2013-01-01 --end 2024-12-31   --output reports/risk_v1
```

輸出 `reports/risk_v1/` 的 factor returns、factor covariance、summary 與 attribution。
目前模型包含 market、Beta、Momentum、Residual Volatility、Liquidity、Value 與 7 個產業；
Size 需 `data/clean/shareholding.parquet`，公司行動需 `data/clean/corporate_actions.parquet`。
詳見 [docs/RISK_MODEL_IMPLEMENTATION.md](docs/RISK_MODEL_IMPLEMENTATION.md)。

## 研究結果（pilot）


完整內容見 [`reports/pilot_v0/research_report.md`](reports/pilot_v0/research_report.md) 與
[`reports/pilot_v0/research_summary.json`](reports/pilot_v0/research_summary.json)。Pilot 為 97 檔
（84 現行 + 13 下市）、142 個月、保守公告日、扣除交易成本：

| 指標 | 結果 |
|---|---:|
| 多空 50/50 淨年化 | **-5.6%** |
| 多空 50/50 Sharpe | **-0.87** |
| 多空 50/50 最大回撤 | **-55.0%** |
| 多空 50/50 毛年化 | +6.3% |
| 交易成本拖累 | 約 12.0%／年 |
| Q5 純多淨年化 | **+11.1%** |
| Q5 相對樣本等權超額 | **+9.0%** |
| Q5 alpha（t） | **+8.6%（3.85）** |
| IC / ICIR | +0.051 / 0.39 |
| Rank IC | +0.061 |
| 樣本外多空 Sharpe | -0.21 |

重點：

- SURP 對 20 日報酬有正向 IC，且高 SURP 分組的純多頭超額在扣成本後仍存在。
- 多空價差在扣兩腿成本後明顯收縮；pilot 的 50/50 多空淨報酬為負。
- 成本、ADV 部位上限與空頭年份是主要壓力點；報告同時列出毛報酬、100/100 口徑與容量表。
- 籌碼增量證據薄弱：外資／投信 pre20 與 SURP 的交乘項未達穩定顯著。
- 結果屬 pilot，樣本選擇、公告日近似與滑價假設都會影響結論（見下方限制）。

> 註：表格是 Pilot v0 的數字，之後的方法修正會寫入新版本；請以
> `reports/<version>/research_report.md` 為準。

### 方法修正版 `pilot_v1_method`（已凍結）

同一 97 檔宇宙，但主版本改為 **持有至下次再平衡日開盤**，並以 **TAIEX 報酬指數**作 alpha 基準：

| 指標 | pilot_v0 | pilot_v1_method |
|---|---:|---:|
| 多空 50/50 淨年化 | -5.6% | -5.4% |
| 多空 50/50 Sharpe | -0.87 | -0.78 |
| Q5 純多淨年化 | +11.1% | +12.3% |
| Q5 超額 vs 樣本等權 | +9.0% | +9.3% |
| Q5 超額 vs TAIEX | — | **-1.1%** |
| Q5 alpha vs 樣本等權（t） | +8.6%（3.85） | +8.7%（3.73） |
| Q5 alpha vs TAIEX（t） | — | **+0.2%（0.05）** |

**重點：** 改用 TAIEX 後，Q5 的 alpha 幾乎消失（t = 0.05），beta 約 0.95；
Q5 的報酬大部分可由市場 beta 解釋。先前看似很強的正 alpha，主要是相對樣本等權，
而不是相對大盤。這是方法修正後更誠實的結果，也是後續完整宇宙研究的基準。

## 快速開始

```bash
uv sync
uv run pytest
uv run ruff check .
```

套件管理使用 `uv`，資料處理全專案統一用 `pandas`（`statsmodels` / `linearmodels`
原生使用 DataFrame）。資料抓取只用 Python 標準庫與 FinMind API，原始 JSON 快取在
`data/raw/finmind/`，可斷點續抓。

## 重現流程

```bash
# 1. 抓取 FinMind pilot 資料（免費層有額度限制，可重跑續傳）
uv run python -m src.ingest.run

# 1b. 抓取三大財務報表（個股財務分析用；可分批）
uv run python -m src.ingest.financials --all

# 2. 建 SURP／籌碼／控制變數
uv run python -m src.signals.build

# 3. 主版本檢定＋報告＋圖表（寫入 reports/dev；不會覆寫 pilot_v0）
uv run python -m src.inference.run_main

# 4. 穩健性總表
uv run python -m src.inference.run_robust

# 或一鍵重跑：抓取（快取優先）→ 特徵 → 報告
uv run python -m src.research.full
```

輸出：

```
reports/
├── pilot_v0/             # 凍結結果（docs/TASKS.md 階段 0）
├── dev/                  # 預設開發輸出（research.output_version）
├── （其他版本）/
└── README.md
```

## 目錄結構

```
.
├── AGENTS.md                 # OpenCode 自動載入
├── config/main.yaml          # 所有研究參數（唯讀介面）
├── config/pilot_universe.csv # 固定 pilot 宇宙（含下市股）
├── data/                     # gitignore；raw / clean / features
├── docs/                     # SPEC、TASKS、WEB_SPEC、DATA_SOURCES、open_questions
├── reports/                  # 結果版本容器：pilot_v0/、dev/
├── src/
│   ├── ingest/               # FinMind 抓取與清洗
│   ├── clean/                # 宇宙、還原價檢查
│   ├── signals/              # SURP、進場日、籌碼、控制變數
│   ├── backtest/             # 成本、部位上限
│   ├── research/             # 報酬、統計、圖表、報告 runner、宇宙統計
│   ├── inference/            # CLI：run_main / run_robust
│   ├── report/               # 結果版本管理
│   ├── ai/                   # 離線 Graph RAG 示範與評測
│   ├── export/               # Power BI 星型模型與 Neo4j Cypher 匯出
│   ├── web/                  # FastAPI 控制台與前端
│   ├── config.py             # 設定載入、未決參數檢查
│   └── schemas.py            # 每張表的欄位／型別／主鍵檢查
└── tests/
```

## 資料契約（data/clean）

| 檔案 | 主鍵 | 重點欄位 |
|---|---|---|
| `security_master.parquet` | `stock_id` | `listing_date`、`delisting_date` |
| `monthly_revenue.parquet` | `stock_id, revenue_month` | `revenue`、`announce_date`（pilot 為空） |
| `daily_prices.parquet` | `stock_id, date` | 還原 OHLC、成交量、成交金額、開盤漲跌停近似旗標 |
| `institutional_flows.parquet` | `stock_id, date` | 外資、投信淨買超股數 |
| `daily_valuation.parquet` | `stock_id, date` | PBR、PER、殖利率（控制變數用） |
| `financials.parquet` | `stock_id, period_end` | 預留；pilot 未使用 |
| `daily_market.parquet` | `stock_id, date` | 預留；pilot 未使用 |

完整 schema 定義與檢查見 `src/schemas.py`。

## 研究防護欄

1. **Point-in-time**：SURP 只用 t 月及以前營收；籌碼 pre 時窗只用訊號日前交易日；
   控制變數只用到訊號日前最後一個完成交易日。`tests/test_surp.py`、`tests/test_chips.py`
   有「改動未來資料，過去特徵不變」測試。
2. **進場時點**：pilot 採 SPEC 允許的保守版本（次月 11 日或之後第一個交易日開盤）。
3. **宇宙**：pilot 固定清單包含歷史下市股；不以「目前仍上市」篩選。
4. **參數**：全部放 `config/main.yaml`；穩健性固定 R1–R8，Config 會拒絕新增或刪減。
5. **樣本切分**：樣本內 2013–2019、樣本外 2020–2024；樣本外只驗證。
6. **成本**：所有績效預設扣成本；滑價未設定時成本函式直接報錯。
7. **不確定就標記**：所有 DEFAULT／OPEN 與已知限制見 `docs/open_questions.md`。

## 已知限制

- Pilot 樣本只有 97 檔，且以 2026 市值／產業挑選後回測 2013–2024，存在選擇與前視偏誤；樣本偏大型股，成本與容量可能偏樂觀；正式版需完整上市櫃宇宙。
- 資料源無逐檔公告日；主版本不是實際公告日版本。
- 上市／下市日以行情資料第一／最後一天近似。
- 20 日固定持有與月度再平衡可能造成 0–2 日 cohort 重疊（Q11）。
- 持有窗若出現 >11% 的還原價單日跳空，事件會剔除，避免未處理企業行動扭曲報酬。
- R3（1–2 月合併）未實作；R5／R7 與主版本相同。
- 個股覆盤只根據量化資料，未接入新聞或法說會，不宣稱基本面因果。
- Alpha／beta 對樣本等權基準，不是 TAIEX／0050；正式版需改用市場指數。
- 尚未加入多重檢定的完整校正（bootstrap / reality check）。
