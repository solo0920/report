# 資料來源與 Pilot 宇宙

本文件記錄 pilot 的資料抓取方式、欄位對應與已知偏誤。**Pilot 不是完整上市櫃宇宙**，
正式版需依 `docs/open_questions.md` Q22 重建。

## 1. 資料源

- **FinMind API v4**：`https://api.finmindtrade.com/api/v4/data`
- 使用免費層可逐檔取得的資料集：

| 資料集 | 用途 | 主要欄位 |
|---|---|---|
| `TaiwanStockPrice` | 日行情 | `date`、`open/max/min/close`、`Trading_Volume`、`Trading_money`、`spread` |
| `TaiwanStockMonthRevenue` | 月營收 | `revenue_year`、`revenue_month`、`revenue`、`date` |
| `TaiwanStockInstitutionalInvestorsBuySell` | 法人 | `name`、`buy`、`sell`（股數） |
| `TaiwanStockDividendResult` | 還原價 | `date`、`before_price`、`after_price` |
| `TaiwanStockPER` | 價值控制 | `date`、`PBR`、`PER`、`dividend_yield` |
| `TaiwanStockCapitalReductionReferencePrice` | 減資參考價 | `date`、前收盤價、減資後參考價、原因 |
| `TaiwanStockSplitPrice` | 分割／反分割參考價 | `date`、`type`、before/after price |
| `TaiwanStockParValueChange` | 面額變更參考價 | `date`、before_close、after_ref_close |
| `TaiwanStockTotalReturnIndex` | 市場基準 | `date`、`price`（TAIEX 報酬指數） |
| `TaiwanStockFinancialStatements` | 損益表 | `date`、`type`、`value`、`origin_name` |
| `TaiwanStockBalanceSheet` | 資產負債表 | 同上 |
| `TaiwanStockCashFlowsStatement` | 現金流量表 | 同上 |

- 免費層有 requests/hour 上限；超過時 API 回傳 HTTP 402。抓取器會停止、保留快取，
  稍後重跑會從已下載的股票續傳。原始 JSON 存放於 `data/raw/finmind/`（gitignore）。

### 1.1 2025–2026 財報（holdout 描述性）

- `uv run python -m src.ingest.financials_holdout --codes 2330,2317,2454 --start 2025-01-01`：
  使用獨立 start/end 與快取檔名，寫入 `data/holdout/pilot/`；`--promote` 才合併到
  `data/holdout/clean_full/financial_statements.parquet`。
- **不改 `config/main.yaml` 的 `data.end_date`**；研究 loader 仍只讀 2024-12-31 以前。
- 2026-12-11 3 檔 pilot：9 requests 全部 HTTP 200，無 402；涵蓋 2025Q1–2026Q3，3,049 rows。
- 2026-12-11 第二批（`--only-missing --limit 30`）在第 11 檔 2382 遇到 HTTP 402；
  前 10 檔已 promote。16:27 額度恢復後，以 5 個批次補齊 pilot 宇宙：
  **85 檔有 2025+ 財報、12 檔無資料（多為已下市）**，total 74,291 rows。
  無資料清單記在 `data/holdout/clean_full/financial_statements_no_data.json`，
  `--only-missing` 會跳過，避免重試。
- FinMind 現金流量表為年初至今累計；報告與 TTM 會先差分為單季，不能把 Q3 累計值當單季。

### 1.2 2026-12-10 跨市場日期差異（2330 行情為何停在 12/09）

- `.run/history_check.json`：`twse_price_date=2026-12-09`、`tpex_price_date=2026-12-10`。
- 2330 是 TWSE 股票；12/09 是 TWSE 官方快照的最新日，不是 2330 單獨落後。
- 同業表若混用 TWSE 與 TPEx，會出現 12/09 與 12/10 並存；比較時要對齊日期或明確標示。
- 2026-12-11 嘗試用 FinMind 補 12/10 時遇到 HTTP 402；額度恢復後應重跑，讓 TWSE 股票也能到 12/10。

## 2. Pilot 宇宙

固定清單：`config/pilot_universe.csv`（`selection_reason`、`selected_as_of` 已補齊）。

- 來源：TWSE 上市公司基本資料（`t187ap03_L`）與終止上市公司清單（`suspendListing`）。
- 現行股票：以 2026 年約當市值與產業為基礎，每個產業取市值前二，加上全市場市值前 30，
  再隨機抽 8 檔中型股；共 84 檔。
- 歷史下市股：13 檔 2013–2024 年間下市、且 FinMind 仍有月營收與價格資料的 TWSE 股票。
- 入選原因值：
  - `industry_top2`：產業市值前二（61 檔）
  - `mktcap_top30`：全市場市值前 30（15 檔）
  - `random_mid`：中型股隨機（8 檔）
  - `delisted`：歷史下市樣本（13 檔）
- `selected_as_of`：2026-12-08。

### 2.1 公司基本資料（顯示用）

- `uv run python -m src.ingest.official_profile` 抓取 TWSE OpenAPI `t187ap03_L`，快取於
  `data/official/company_profile/twse_listed.parquet`（gitignore）。
- 欄位：`stock_id`、`name`、`founded_date`、`listing_date`、`source`、`license`、`fetched_at`。
- 用途：個股報告的「成立日」與「掛牌日」。找不到官方值時顯示「未知（待官方來源）」，
  不以行情資料起日代替；行情起日單獨標為「近似」。
- 僅涵蓋 TWSE 上市公司；TPEx 與未收錄標的仍待官方來源。
- 每週維護：`./scripts/update_official_profile.sh`（預設 7 天內跳過；log 在 `.run/official_profile.log`）。
  cron 範例：`17 3 * * 1 cd /Users/leesolomon/projects/report && ./scripts/update_official_profile.sh`。

### 2.2 可比公司群組（`config/peer_groups.csv`）

- 依主要業務人工維護的子產業群組（晶圓代工、封測、IC 設計、矽晶圓、基板、記憶體）。
- **不是官方產業分類，也不是供應鏈關係**；只用於報告的同業比較分組。
- 未收錄的標的會 fallback 到既有產業大分類，並在報告中標示。
- 每筆有 `basis`、`reviewed_at`；新增或修改需在 PR／commit 說明依據。
- 刻意包含下市股以降低部分生存者偏誤，但**無法消除**以下偏誤：
  - 以 2026 年市值與現行清單選股，再回測 2013–2024，存在選擇與前視偏誤。
  - 未涵蓋完整上櫃（TPEx）與新上市／微型股。
  - 下市股清單只取部分樣本，不是全部下市股。

Pilot v0 已凍結於 `reports/pilot_v0/`，內含 `MANIFEST.md`、設定快照、
宇宙快照與 `universe_stats.csv` / `q5_contributions.csv`。

## 3. 清洗與還原

- **還原價**：以 `TaiwanStockDividendResult` 的 `after_price / before_price` 作為除權息因子，
  對該日之前的 OHLC 乘上累積因子。無成交或價格 ≤ 0 的列剔除。
- **漲跌停**：以開盤價相對前一日收盤的 ±9.5% 門檻近似 `open_limit_up/down`；
  不是交易所正式旗標（Q15）。
- **月營收月份**：以 `revenue_year` 與 `revenue_month` 重建，不直接使用 `date`；
  `date` 多為次月 1 日，並非實際公告日。
- **公告時間實測（2026-12-08）**：97 檔 `TaiwanStockMonthRevenue` 共 15,910 列，
  `create_time` 全部為空、`date` 全部為次月 1 日，無逐檔公告時間。
  因此 R5 實際公告日版本暫無資料源，標 N/A；正式版需接 MOPS 或其他可驗證來源（Q26）。
- **法人**：外資 = `Foreign_Investor` + `Foreign_Dealer_Self`；投信 = `Investment_Trust`；
  淨買超 = buy − sell（股數）。
- **市值**：FinMind `TaiwanStockShareholding.NumberOfSharesIssued` 可逐日取得發行股數，搭配未還原收盤價可自算**總市值**；自由流通股數仍缺。Pilot 目前仍以 PBR 作 B/P 控制、滑價用 60 日 ADV；總市值尚未接入正式管線。
- **上市／下市日**：以第一筆／最後一筆行情日近似；下市日 = 最後行情日 + 1 天。
- **市場基準**：`TaiwanStockTotalReturnIndex`（`data_id=TAIEX`）清洗為
  `data/clean/benchmark_index.parquet`（`index_id=TAIEX_TR`、`date`、`close`）。
  `pilot_v1_method` 以 close-to-close 計算月報酬；組合為 open-to-open，報告揭露
  少許日內 alignment 差異。
- **財務報表**：`TaiwanStockFinancialStatements`、`TaiwanStockBalanceSheet`、
  `TaiwanStockCashFlowsStatement` 清洗為 `data/clean/financial_statements.parquet`
  （long format：`stock_id`、`date`、`statement`、`type`、`value`、`origin_name`）。
  財報只有期別、沒有可驗證公告日；個股頁財務分析僅供描述，不用於回測（Q29）。
- **股利殖利率**：FinMind `TaiwanStockPER` 的 `dividend_yield` 原始單位為百分點，
  個股頁 API 轉為小數後再顯示。

## 3.5 完整宇宙候選清單（Stage 3 起點）

- 來源：FinMind `TaiwanStockInfo`（current，TWSE/TPEx）與 `TaiwanStockDelisting`（2013 後下市）。
- 產出：`config/full_universe_candidates.csv`，目前 2,218 檔（2,046 現行 + 172 下市）。
- 這**不是** point-in-time 宇宙：listing date 仍需用第一筆行情／月營收近似，且需在每個再平衡日套用當時上市／下市狀態。
- 完整歷史抓取受 FinMind 免費層限制，需分批續傳；`src/ingest/full_universe.py --limit N`
  會將資料寫入 `data/clean_full/`、進度寫入 `data/raw/finmind/full_progress.json`。
- 目前只完成 122/2,218 檔的快取與 partial clean tables，尚未跑正式版結果。

## 4. 樣本與限制
- 訊號期間：2013-01 至 2024-12；樣本內 2013–2019、樣本外 2020–2024。
- 2024-12 訊號需要 2025 年價格，pilot 價格資料只到 2024-12-31，因此最後可評價 cohort
  約在 2024-10。報告的 142 個月反映此限制。
- 沒有逐檔公告日，主版本採用 SPEC 第 4 節允許的保守進場：次月 11 日（或之後第一個交易日）。
- 詳細未決事項見 `docs/open_questions.md`。

## 4.1 官方資料源與 Demo 限制

- TWSE／TPEx OpenAPI、data.gov.tw 資源為 OGDL 1.0，可用於本機與合規 demo，需顯名。
- 但 OpenAPI／data.gov.tw 多為最新快照；實測無法單獨回補 2013–2024 歷史（見 `docs/OFFICIAL_DATA_SPIKE.md`、`docs/OPENAPI_EVALUATION.md`）。
- TAIFEX OpenAPI 同樣沒有 2013–2024 每日歷史；期貨日行情、三大法人、大額交易人只有最新交易日，僅有 3 日 tick、21 日 Put/Call、26 日匯率與月／年聚合。
- TWSE／TPEx／TAIFEX／MOPS 網站查詢頁不得自動化 bulk 抓取；只能人工核對或使用已確認授權管道。
- `twstock`／`tw_stocker` 的程式碼授權不等於資料授權；不得作為 demo/public 資料源。
- MBP 本機完整資料（含原始線圖、技術／基本面明細）只可在管理者 Google 登入後顯示；Demo 只放已生成、已凍結、無授權問題的報告。
- 詳細存取政策：`docs/DATA_TERMS.md`、`docs/DEMO_MODE_SPEC.md`。

## 5. 重現

```bash
uv run python -m src.ingest.run
uv run python -m src.inference.run_main
```

若要只重建分析、不重新抓取（快取優先）：

```bash
uv run python -m src.research.full
```
