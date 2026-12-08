# 回測引擎架構評估報告

> 評估日：2026-12-08  
> 範圍：個股／策略庫回測引擎，不含資料抓取、財報清洗、統計報告與前端。  
> 結論先行：**不建議現在全面改寫 Rust；先做 Python 熱點優化，再視需求抽出 Rust 回測核心。**

## 1. 結論

| 選項 | 建議 | 理由 |
|---|---|---|
| 全面 Rust 重寫（Polars + Axum） | **不建議** | 2–4 個月、失去 pandas/statsmodels 生態、數值與成本模型 parity 風險高 |
| Python 熱點優化 | **已完成 P0** | 6 策略 18.2 s → 3.97 s；parity 完全一致 |
| Python 编排 + Rust backtest-core | **推薦的長期方案** | 保留研究與 Web，僅把訊號／回測／績效抽成 Rust，可用 parity test 控制風險 |
| PyO3 嵌入 Rust | 可選 | 效能好，但與 Python 版本／部署綁定較深 |
| 只做 Rust POC | **建議下一步** | 1–2 週可驗證效益與 parity，不影響主線 |

**決策原則：** 先用最小成本解決 Python 瓶頸；只有當全市場、參數掃描或多策略批次回測真的超過可接受時間，才啟用 Rust 核心。

## 2. 目前工作量與實測

Pilot 規模：

- 97 檔股票
- 322,704 筆日行情
- 3,430 個交易日
- 6 個策略
- 每個策略需要 97 次單檔回測，再等權聚合

本次實測（同一台 MBP、已載入資料、未使用 profiler）：

| 策略 | 耗時 |
|---|---:|
| SMA Cross | 1.19 s |
| MACD Cross | 1.27 s |
| RSI Reversion | 2.86 s |
| Bollinger Reversion | 7.94 s |
| KD Cross | 1.34 s |
| Breakout | 3.60 s |
| **6 策略合計** | **約 18.2 s** |
| 最大 RSS | 約 290 MB |

> 這是「策略 regime 全量重算」的耗時；不是單次點擊的 API 延遲，頁面有快取。

### 2.1 熱點

`cProfile` 顯示 Bollinger Reversion 的主要成本：

- 333,369 次 pandas `.iat` 寫入
- 645,817 次 DataFrame `__getitem__`
- 大多發生在逐列的 stateful 訊號迴圈

也就是說，**目前慢在 pandas 逐列操作，不是 Python 直譯器本身**。把迴圈改成 NumPy 陣列或向量化，通常可先取得 5–20 倍改善。

### 2.2 P0 優化結果（2026-12-08）

已完成：

- `strategy_specs()`／override 快取，避免每檔重讀 YAML
- stateful 訊號改用 NumPy 陣列，不再逐列 `.iat`
- 成本只對實際交易列計算
- 與舊版逐筆 parity：6 策略的 target／signal／position／trade／cost／net_return／equity 完全一致

| 策略 | 優化前 | 優化後 | 改善 |
|---|---:|---:|---:|
| SMA Cross | 1.19 s | 0.54 s | 2.2× |
| MACD Cross | 1.27 s | 0.58 s | 2.2× |
| RSI Reversion | 2.86 s | 0.71 s | 4.0× |
| Bollinger Reversion | 7.94 s | 0.74 s | 10.7× |
| KD Cross | 1.34 s | 0.70 s | 1.9× |
| Breakout | 3.60 s | 0.71 s | 5.1× |
| **6 策略合計** | **18.2 s** | **3.97 s** | **4.6×** |

結論：P0 已把目前規模的 Python 回測降到約 4 秒；Rust 的觸發條件應以全市場、參數掃描或每日批次為準，而不是現有 97 檔規模。

## 3. 現行架構

```text
FinMind / Parquet
      ↓
src/ingest, src/clean        pandas
      ↓
src/indicators               pandas / rolling
      ↓
src/strategies
  generate_signals           逐列 stateful 訊號
  backtest_stock             逐列成本與部位
  strategy_regime_table      97 檔等權聚合
      ↓
FastAPI / 前端
```

優點：

- 與研究管線、財報、pandas、statsmodels 共用資料格式
- 策略與指標改動快
- 容易做 PIT、schema、成本模型的可讀審查

缺點：

- 逐列 pandas 操作慢
- 全市場 2,218 檔 × 多策略 × 參數掃描時會放大
- 每個策略重複讀取策略 YAML／override（可快取）

## 4. 需求盤點

| 需求 | 目前 | Rust 是否必要 |
|---|---|---|
| 單檔訊號與圖表 | 已有 | 否 |
| 97 檔策略回測 | 約 1–8 秒/策略 | 否，先優化 |
| 全市場 2,218 檔 | 尚未抓完 | 可能受益 |
| 多策略批次 | 6 策略約 18 秒 | 可能受益 |
| 參數掃描（數百組） | 尚未實作 | 是，Rust 較合適 |
| PIT／成本／Parquet | Python 已可 | 需 parity |
| Fama-MacBeth／Newey-West | statsmodels | Rust 需自建，不建議 |
| Pine／PowerLanguage 執行 | 無引擎 | Rust 不會解決 |

## 5. 選項比較

### 選項 A：Python 熱點優化（1–2 天）

做法：

1. `strategy_specs()` 加 `lru_cache`，避免每檔重讀 YAML。
2. stateful 訊號改用 NumPy 陣列迴圈，不再用 pandas `.iat`。
3. 成本計算向量化；最低手續費另處理。
4. 快取 regime labels 與 indicator frames。
5. 需要時才引入 Numba（可選，不作为第一選）。

預期：

- 6 策略從 18 秒降到 1–3 秒
- 不改資料格式與研究結果
- 風險低

### 選項 B：Python 编排 + Rust CLI（建議長期）

資料流：

```text
Python: 讀 Parquet、組參數、呼叫 CLI
   ↓
Rust backtest-core:
  - 讀 Parquet（polars）
  - 指標／訊號
  - next-open 執行
  - 成本
  - 日報酬／績效／regime
   ↓
輸出 signals.parquet / daily.parquet / metrics.json
   ↓
Python: API、報告、圖表
```

優點：

- 不重寫 Web、財報、研究
- 可用 `backend: python | rust` 切換
- Rust 只處理 deterministic 的數值核心
- 容易做 parity test

缺點：

- 需要維護兩套實作直到 parity 穩定
- CLI I/O 與 schema 需要版本化
- 部署需多一個 binary

### 選項 C：PyO3 嵌入

優點：呼叫無 process 邊界，速度最好。  
缺點：Python/ABI、編譯、部署、除錯耦合；不適合第一版。

### 選項 D：全面 Rust

優點：單一效能核心、部署單一 binary。  
缺點：

- 需重寫 FastAPI、報告、財報、資料清洗
- statsmodels 的 FM／NW 需自建
- 研究迭代變慢
- 2–4 個月工作量
- 對求職作品的就業信號不一定比「可重現研究」高

## 6. 建議架構

### 6.1 分層

```text
Tier A：Python 研究與 orchestration
  ingest / clean / financials / inference / report / web

Tier B：穩定回測契約
  input: prices.parquet + params.json
  output: signals / daily / metrics / regimes

Tier C：可替換核心
  backend = python（預設）
  backend = rust（可選）
```

### 6.2 Rust crate 設計

```text
rust/backtest-core/
├── Cargo.toml
├── src/
│   ├── main.rs          # CLI：--prices --params --out
│   ├── data.rs          # polars Parquet schema
│   ├── indicators.rs    # SMA/EMA/RSI/KD/MACD/Bollinger
│   ├── strategy.rs      # Strategy trait + registry
│   ├── execution.rs     # next-open、long/flat
│   ├── costs.rs         # fee/tax/ADV slippage
│   ├── metrics.rs       # return/Sharpe/MDD/hit rate
│   └── regime.rs        # trend/volatility labels
└── tests/
    ├── parity_python.rs
    └── golden_pilot.rs
```

依賴：

- `polars`：Parquet 與欄位運算
- `serde`、`serde_json`：參數與結果
- `clap`：CLI
- `rayon`：多標的平行
- `anyhow`：錯誤處理

### 6.3 契約

`params.json`：

```json
{
  "schema_version": 1,
  "strategy": "sma_cross",
  "params": {"fast": 20, "slow": 60},
  "portfolio_value_twd": 100000000,
  "costs": {"fee_rate": 0.001425, "fee_discount": 0.6, "min_fee_twd": 20, "tax_rate": 0.003}
}
```

輸出：

- `signals.parquet`：date、stock_id、target、signal
- `daily.parquet`：date、stock_id、position、net_return、cost、equity
- `metrics.json`：組合與 regime 指標
- `manifest.json`：版本、輸入 hash、參數

## 7. Parity 與驗收

Rust 上線前必須通過：

1. 同一 97 檔、同一策略、同一參數
2. 每日部位、交易次數、成本、淨報酬逐筆比對
3. 誤差 < 1e-9（或明確 float 容差）
4. Sharpe／MDD／年化誤差 < 1e-9
5. regime bucket 與 A–E 等級完全一致
6. 樣本外期間不因引擎不同而改變結論

没有 parity，不得把 Rust 結果寫入正式版本或報告。

## 8. 遷移計畫

| 階段 | 工作 | 時間 | 驗收 |
|---|---|---|---|
| P0 | Python 快取＋向量化 | 1–2 天 | **完成：6 策略 3.97 秒、parity 一致** |
| P1 | 定義 Parquet/JSON 契約 | 2–3 天 | schema 測試 |
| P2 | Rust POC：SMA Cross | 3–5 天 | 與 Python 單檔 parity |
| P3 | Rust：6 策略＋成本＋regime | 1–2 週 | 97 檔 parity |
| P4 | Python adapter + feature flag | 3–5 天 | 可切換、可回退 |
| P5 | 全市場／參數掃描壓測 | 1 週 | 決定是否正式採用 |

## 9. 風險

| 風險 | 影響 | 對策 |
|---|---|---|
| 數值／排序差異 | 結果不可比 | parity test、固定排序、明確 float 容差 |
| 成本模型差異 | 績效不一致 | 成本公式與測試共用 fixture |
| Schema drift | Rust/Python 讀錯 | schema_version、manifest、CI |
| 雙實作維護 | 長期成本 | 只保留一個正式 backend，另一個標 experimental |
| 部署複雜 | MBP 啟動失敗 | 靜態 binary、版本檢查、fallback Python |
| Pine/PowerLanguage 期待 | 以為 Rust 能執行 | 文件明確：只支援草稿，不執行專有語言 |

## 10. 建議決策

**現在：**

1. 先做 Python 優化（P0），量測改善。
2. 完成全市場抓取與策略庫功能。
3. 建立回測契約與 parity fixture。
4. 若 P0 後 6 策略 < 3 秒，暫不引入 Rust。

**未來觸發 Rust 的條件（任一）：**

- 全市場 2,218 檔 × 6 策略 > 60 秒
- 參數掃描 100 組以上需要數分鐘
- 每日自動重跑需要平行處理
- 需要提供獨立 CLI 給其他系統

**不建議：** 在策略與資料來源仍在快速變動時全面 Rust 化；這會把研究迭代速度換成過早的最佳化。

## 11. 附錄：量測指令

```bash
uv run python - <<'PY'
import time
import pandas as pd
from src.config import load_config
from src.strategies.library import strategy_regime_table

cfg = load_config()
clean = cfg.resolve_path("paths.clean_dir")
prices = pd.read_parquet(clean / "daily_prices.parquet")
universe = pd.read_csv(cfg.resolve_path("data.universe_file"), dtype={"stock_id": "string"})
benchmark = pd.read_parquet(clean / "benchmark_index.parquet")
for key in ["sma_cross", "bollinger_reversion", "rsi_reversion"]:
    start = time.perf_counter()
    result = strategy_regime_table(cfg, key, prices, universe, benchmark)
    print(key, round(time.perf_counter() - start, 3), "s", result["overall"]["n_days"])
PY
```

```bash
# profiler（Bollinger）
uv run python - <<'PY'
import cProfile, pstats, io
import pandas as pd
from src.config import load_config
from src.strategies.library import strategy_regime_table
# ... 載入資料後 ...
pr = cProfile.Profile(); pr.enable()
strategy_regime_table(cfg, "bollinger_reversion", prices, universe, benchmark)
pr.disable(); pstats.Stats(pr).sort_stats("cumtime").print_stats(15)
PY
```
