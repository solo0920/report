# Pipeline 與執行紀錄規格

> 版本：v1（2026-12-09）  
> 原則：本機單人工具、JSONL、不引入 Airflow；Pipeline 頁唯讀。

## 1. 執行紀錄

每次 Python 入口建立一個 **run**，run 下面有多個 **step**。API 次數、等待與錯誤只彙總在 step，不保存每一次 API 明細。

### 1.1 Run 欄位

| 欄位 | 型別 | 說明 |
|---|---|---|
| `schema_version` | int | 目前為 1 |
| `run_id` | string | `20261209T090336+0800-risk-60933e` |
| `pipeline` | enum | `fetch_full`、`rebuild`、`governance_actions`、`governance_shares`、`risk`、`action_quality` |
| `trigger` | enum | `schedule`、`manual`、`child` |
| `status` | enum | `running`、`succeeded`、`failed` |
| `started_at` / `ended_at` | ISO8601 | +08:00 |
| `duration_ms` | int | 總時間 |
| `compute_ms` | int | 總時間扣除 API／限流／重試等待 |
| `api_wait_ms` | int | API 回應等待 |
| `rate_limit_wait_ms` | int | 402／429 等待 |
| `retry_wait_ms` | int | 一般重試等待 |
| `api_calls` / `api_errors` / `rate_limit_hits` | int | API 統計 |
| `counts` | object | 股票數、筆數、bias 等 |
| `artifacts` | string[] | 輸出檔案 |
| `error_type` / `error_message` | string/null | 失敗原因 |
| `git_commit` / `config_hash` | string | 程式與設定版本 |

### 1.2 Step 欄位

| 欄位 | 說明 |
|---|---|
| `step` / `stage` | 例如 `walk_forward` / `validation` |
| `status` | `succeeded` / `failed` |
| `duration_ms` / `compute_ms` | 耗時 |
| `api_wait_ms` / `rate_limit_wait_ms` / `retry_wait_ms` | 等待拆解 |
| `api_calls` / `api_errors` / `cache_hits` / `rate_limit_hits` | API 統計 |
| `metadata` | 該 step 的參數 |
| `error_type` / `error_message` | 失敗原因 |

### 1.3 儲存

```text
.run/executions/<run_id>/
├── run.json
├── steps.jsonl
└── (stdout/stderr 由呼叫端保留)

.run/executions/index.jsonl
.run/executions/current.json
```

- `SURP_RUN_ID` 會設給 child process。
- `FinMindClient.fetch()` 量測 cache hit、API 耗時、402/429。
- `history_maintenance`、`full_universe`、`corporate_actions`、`shareholding`、`risk.run`、`action_quality` 已接入。
- 舊排程（2026-12-09 09:00 前）沒有紀錄。

## 2. 資料快照

第一版只做**手動凍結**；自動保留策略以後再加。

```bash
# 凍結
uv run python -m src.data.snapshot freeze \
  --clean-dir data/clean_full \
  --label "306-incomplete-20261209" \
  --status incomplete \
  --note "治理資料未補齊"

# 列出
uv run python -m src.data.snapshot list

# 用 snapshot 跑風險模型
uv run python -m src.risk.run \
  --snapshot clean_full-20261209T085536+0800-8dc3f9f5 \
  --output reports/risk_v1_snapshot_306
```

- `status=complete` 才能作模型基準；`incomplete` 只作現況重現。
- Manifest 記錄 clean parquet、governance、config hash、git commit、data hash、coverage、quality。
- 版本摘要放在 `reports/data_versions/`（可進 git）；完整 parquet 在 `data/snapshots/`（gitignored）。

目前凍結：

| snapshot | 狀態 | 股票 | 股數 | 備註 |
|---|---|---:|---:|---|
| `clean_full-20261209T085536+0800-8dc3f9f5` | incomplete | 306 | 231/306 | 06:50 治理 402；pre-fix 現況 |
| `clean_full-20261209T100354+0800-1ac164ad` | incomplete | 306 | 231/306 | zero-price/1529 已修；公司行動 272/306；不作模型基準 |
| `clean_full-20261209T104354+0800-a07ba747` | complete | 306 | 281/306（25 檔無資料） | 306/306 已查；177 open flags；`model_ready=false` |

## 3. Pipeline 頁（流程圖）

- 路由：`#/pipeline`；API：`GET /api/pipeline`。
- 唯讀，不提供任意 shell 或觸發按鈕。
- 每 5 秒更新；資料來自 run log、snapshot manifest、clean parquet metadata。
- 主體是**有分支與箭頭**的流程圖，不是卡片列表：
  - 股票清單 → 價量與營收／發行股數／公司行動（三分支）→ 清理與還原 → 跳空分類 → **資料快照** → 因子曝露 → 橫斷面回歸 → 風險模型 → 模型驗收。
  - **快照在模型之前**；模型節點只讀同一個 snapshot。
  - 抓取節點顯示 live 進度；下游節點顯示 snapshot 版本，兩者分開。
- 節點只顯示：名稱、燈號、任務單位、已處理／處理中／未處理；失敗數 **>0 才顯示**。
- 燈號代表**結果能不能用**，不是程式有沒有跑完：

| 燈號 | 意義 |
|---|---|
| 綠 `ok` | 結果可用 |
| 黃 `warn` | 需注意：未完成、未解釋、snapshot 不完整、資料過期 |
| 藍 `processing` | 處理中 |
| 紅 `failed` | 執行失敗或驗收未通過 |
| 灰 `unprocessed` | 尚未處理 |

- 每個節點任務單位固定：股票、事件或執行次數。
- Hover 顯示 tooltip；**點擊可固定**，Esc／點擊外部關閉；觸控裝置用點擊。
- Tooltip 綁定 `/api/pipeline`，顯示目的、主要功能、執行狀態、結果品質、資料版本、細項與失敗數。
- 耗時、覆蓋表、最近執行、瓶頸收到下方 `<details>` 摺疊區。

### 資料一致性規則

- 公司行動與股數的「已查」包含沒有事件的股票；沒有事件不是缺資料。
- 日行情／月營收覆蓋以候選宇宙為分母；股數／公司行動以 clean_full 股票為分母。
- API 次數與等待若沒有紀錄，顯示「未知」，不當成 0；全部快取顯示「全部快取（N）」。
- ETA 沒有新增檔數實測時顯示「無法估計」，不使用預設 55 檔／小時。
- 模型節點耗時使用 step 層級：曝露、回歸、covariance、walk-forward 分開，不重複套用整次 run 時間。
- 快照或資料超過門檻未更新，節點轉黃燈。

## 4. True-gap classifier v0（已實作）

規則必須避免「停牌／DR 直接放行」：

1. 先查已知公司行動與除權息參考價。
2. 再查掛牌／下市／暫停交易日期。
3. 漲跌幅門檻依日期：
   - **2015-06-01 前：7%**
   - **2015-06-01 起：10%**
   - 低價股需按 tick 與參考價計算，不能只用固定百分比。
4. 停牌、DR、ETF、新掛牌只能當**標籤**；沒有參考價或其他證據，仍標 `unexplained`。
5. 輸出 verdict、confidence、evidence、action；不自動刪除。

執行：

```bash
uv run python -m src.data.gaps \
  --clean-dir data/clean_full \
  --output reports/data_quality
```

2026-12-09 結果：

| verdict | 筆數 |
|---|---:|
| `known_capital_reduction` | 63 |
| `known_dividend` | 312 |
| `known_split` | 1 |
| `ipo_first_5d` | 11 |
| `stock_dividend_adjusted_outlier` | 4 |
| `unexplained_limit_breach` | 171 |
| `unexplained_resumption` | 31 |

- 事件 593 筆／212 檔；`unexplained` 202 筆（`investigate`）。
- 零價格列 6,190 筆／144 檔，已轉 NaN，不再當事件。
- 停牌後恢復與 DR 沒有被自動放行；仍列 `unexplained_resumption`／`unexplained_special_regime`。
- 4 筆股票股利調整後仍 >11%，標 `stock_dividend_adjusted_outlier`，待人工確認股利調整公式。

## 5. 本次資料修復

### 5.1 1529 漏抓

- FinMind API 有 2018-12-22 減資事件：2.36 → 21.45。
- `corporate_actions.parquet` 原本沒有；`close_adj` 在 2018-12-24 仍 +853%。
- 原因：06:50 治理抓取依股票代號排序，在 **1264** 遇到 HTTP 402 後 `break`；1529 排在後面，永遠沒被檢查，且沒有 coverage 記錄。
- 修正：
  - 新增 `corporate_actions_coverage.json` 與 `shareholding_coverage.json`。
  - 下次執行會跳過已 `ok` 的股票，從未檢查／限流的股票續抓。
  - 已補抓 1529，重建後 `close_adj` 連續，事件日不再 +853%。

### 5.2 零價格

- `_clean_prices()` 不再刪除零價格列，而是把 OHLC ≤0 轉成 NaN。
- `daily_prices` 的 OHLC schema 改為 nullable。
- `_month_end()` 先丟棄 NaN 再取月底值。
- 日報酬在缺口後為 NaN，不再跨缺口產生假報酬。
- 本次重建後有 6,190 筆 NaN 價格列。

## 6. 目前限制

- 日誌只從 2026-12-09 09:00 開始；之前排程沒有 run 紀錄。
- Snapshot 目前有兩份 incomplete（08:55 pre-fix、10:03 fixed）；尚無 complete。
- Pipeline 頁的 ETA 是粗略估算。
- Classifier v0 已實作；202 筆 unexplained 仍待人工複核。
- 模型調參暫停，直到 snapshot 與 gap flags 穩定。
