# 台股月營收意外驚喜（SURP）× 法人籌碼

以台股月營收公告為事件，研究標準化營收驚喜（SURP）在控制規模、價值、動能與短期反轉後，
是否仍有獨立超額報酬；並檢驗外資、投信籌碼的增量資訊，以及扣除交易成本後的可交易性。
負面結果同樣是有效結論。

- 完整規格：[docs/SPEC.md](docs/SPEC.md)
- 進度追蹤：[docs/TASKS.md](docs/TASKS.md)
- 協作與硬性規則：[docs/AGENTS.md](docs/AGENTS.md)
- 待決問題：[docs/open_questions.md](docs/open_questions.md)

## 目前狀態（2026-12-07）

**這是一個尚未接上資料的專案骨架＋核心純函式，沒有任何研究結果。**
資料來源（D1）與部分研究參數尚未決策；未決參數在 `config/main.yaml` 中為 `null`，
程式取用時會明確報錯，不會以預設值悄悄產生結果。

| 模組 | 狀態 |
|---|---|
| 專案骨架、設定、schema、測試 | ✅ 完成 |
| `src/signals/surp.py` SURP 主版本計算 | ✅ 可測試單元完成 |
| `src/signals/dates.py` 公告日／進場日 | ✅ 可測試單元完成 |
| `src/signals/chips.py` 籌碼時窗 | ✅ 可測試單元完成 |
| `src/clean/universe.py` 下市櫃宇宙 | ✅ 可測試單元完成 |
| `src/backtest/costs.py` 成本、`portfolio.py` 部位上限 | ✅ 可測試單元完成 |
| `src/inference/ic.py`、`quantiles.py` | ✅ 可測試單元完成 |
| `src/ingest/run.py` 資料抓取 | ⛔ 等待 D1 |
| `src/signals/build.py` 特徵管線 | ⚠️ 已接好契約，但需清洗後資料與 D2/D3 參數 |
| Fama-MacBeth、回測、穩健性 R1–R8、圖表 | ⛔ TASKS 第 3–4 週 |

## 快速開始

```bash
uv sync
uv run pytest          # 69 個測試
uv run ruff check .
```

套件管理使用 `uv`，資料處理全專案統一用 `pandas`（理由：`statsmodels` /
`linearmodels` 原生使用 DataFrame；避免 polars/pandas 轉換造成時點與索引錯誤）。

## 目錄結構

```
.
├── config/main.yaml     # 所有研究參數；null = 尚未決策
├── data/                # gitignore；raw / clean / features
├── docs/                # SPEC、TASKS、AGENTS、open_questions
├── notebooks/           # 僅探索，結論回寫 src/
├── reports/             # 最終圖表與報告
├── src/
│   ├── ingest/          # 資料抓取（待 D1）
│   ├── clean/           # 宇宙、還原價檢查
│   ├── signals/         # SURP、進場日、籌碼
│   ├── backtest/        # 成本、部位上限
│   ├── inference/       # IC、分組、後續 FM
│   ├── report/          # 圖表（待第 4 週）
│   ├── config.py        # 設定載入、未決參數檢查
│   └── schemas.py       # 每張表的欄位／型別／主鍵檢查
└── tests/
```

## 資料契約（data/clean）

| 檔案 | 主鍵 | 重點欄位 |
|---|---|---|
| `security_master.parquet` | `stock_id` | `listing_date`、`delisting_date`（下市日起不可交易） |
| `monthly_revenue.parquet` | `stock_id, revenue_month` | `revenue`、`announce_date`（可為空） |
| `daily_prices.parquet` | `stock_id, date` | 還原 OHLC、`volume_shares`、`turnover_twd`、開盤漲跌停旗標 |
| `institutional_flows.parquet` | `stock_id, date` | `foreign_net_shares`、`trust_net_shares` |
| `financials.parquet` | `stock_id, period_end` | `announce_date`、`book_equity_twd` |
| `daily_market.parquet` | `stock_id, date` | `market_cap_twd` |

完整 schema 定義與檢查見 `src/schemas.py`。

## 研究防護欄（節錄自 AGENTS.md）

1. **Point-in-time**：特徵只用訊號日已知資料；`tests/test_surp.py` 有「改動未來營收，
   過去特徵不變」測試。σ 與期望值皆排除當月。
2. **進場時點**：實際公告日的下一個交易日開盤；保守版本為次月 11 日後第一個交易日。
3. **宇宙**：`eligible_universe` 含歷史下市櫃，不以「目前仍上市」篩選。
4. **參數**：只放 `config/main.yaml`；穩健性固定 R1–R8，Config 會拒絕新增或刪減版本。
5. **樣本切分**：樣本內 2013–2019、樣本外 2020 起；樣本外只驗證。
6. **成本**：預設扣成本；尚未設定滑價級距（D3）時成本函式直接報錯。
7. **不確定就標記**：所有未決與暫採預設見 `docs/open_questions.md`。

## 重現流程（待資料源接上後）

```bash
uv run python -m src.ingest.run            # 1. 抓資料（D1）
uv run python -m src.signals.build         # 2. 建 SURP／籌碼特徵
uv run python -m src.inference.run_main    # 3. 主版本檢定
uv run python -m src.inference.run_robust  # 4. R1–R8 穩健性
```

## 已知限制

- 尚未接入任何資料，未產生績效或統計結果；README 不宣稱任何結論。
- `σ_floor`、基期營收門檻、流動性門檻、滑價級距均待決，見 `docs/open_questions.md`。
- 持有期「20 個交易日、月度無重疊」的精確定義（出場價、同月訊號是否統一出場）
  尚未實作，列為 Q11。
