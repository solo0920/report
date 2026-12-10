# Barra-style 風險模型實作（Reduced Model）

> 版本：prototype v2（2026-12-09）
> 狀態：**架構、歸因與樣本外驗證已實作；驗收未通過，暫不可作正式風險預測。**
> 這不是 Barra 官方模型，而是 Barra-style reduced model。
>
> **2026-12-09 11:00 更新：** 最新 snapshot `clean_full-20261209T104354+0800-a07ba747` 為 **complete**（公司行動／股數 306/306 已查），但 `data_ready=false`（產業代表性不足）且 `model_validated=false`（bias 1.219），`model_ready=false`。預設風險報告已改為**排除 open/data-error flags**：等權 bias **1.219**、平均檔數 191.6。模型仍不能上線，調參暫停。量化門檻分為 `data_ready` 與 `model_validated`，見 `docs/MODEL_READINESS.md`。2025–2026 已實體隔離到 `data/holdout/`，見 `docs/HOLDOUT_PROTOCOL.md`。
>
> **2026-12-09 16:05 更新：** `clean_full` 已 365 檔；2025–2026 已切到 `data/holdout/`。目前 model 報告仍以 306 complete snapshot 為準，避免把抓取進度誤當模型改善。

## 1. 模組架構

```text
src/risk/
├── data.py          # clean parquet → 月報酬、估值、ADV、總市值、產業
├── exposures.py     # Beta、Momentum、Residual Vol、Liquidity、Value、Size
├── model.py         # 橫斷面回歸、factor covariance、specific risk、風險貢獻
├── run.py           # CLI、walk-forward 驗證、歸因、報告輸出
└── __init__.py
```

資料流：

```text
data/clean_full
  daily_prices / daily_valuation / benchmark_index / security_master
  + config/full_universe_candidates.csv（產業）
  + data/clean/shareholding.parquet（總發行股數，Size 用）
  + data/clean/corporate_actions.parquet（減資／分割參考價）
        ↓
月頻報酬、月頻估值、ADV60、總市值
        ↓
月底因子曝露（t）
        ↓
次月橫斷面回歸：r_{i,t+1} = f_market + Σ X_{i,t} f + Σ industry_{i,t} f + ε
        ↓
factor covariance + specific variance
        ↓
風險預測／報酬歸因／風險貢獻
```

**Point-in-time：** 月底曝露平移一個月，才與次月報酬合併；因子報酬不會用同月收盤後才知道的曝露解釋同月報酬。

## 2. 目前因子

| 因子 | 定義 | 狀態 |
|---|---|---|
| Market | 總市值加權市場報酬；與 TAIEX 月報酬相關 0.97 | 有 |
| Beta | 252 日 rolling beta vs TAIEX | 有 |
| Momentum | 12-1 月報酬 | 有 |
| Residual Volatility | 市場回歸殘差 252 日年化波動 | 有 |
| Liquidity | log(60 日 ADV) | 有 |
| Value | B/P、E/P、股息率的橫斷面 z-score 平均 | 有 |
| Size | log(總市值) | 有（184/209 有股數） |
| Industry | 7 個大類虛擬變數（其他為 baseline） | 有 |

> Size 以「總發行股數 × 未還原收盤價」計算總市值；free float 仍缺。

## 3. 估計方法

- 每月橫斷面：
  - style 曝露 winsorize（3 MAD）後 z-score。
  - 市場因子固定為**總市值加權報酬**；style／產業因子以 sqrt(市值) WLS 回歸**超額報酬**（無截距）。
  - 以 `np.linalg.solve` 解 weighted least squares；奇異時用 pinv。
  - 舊的「截距估計市場因子」保留為 `market_mode="regression"` 診斷，不設為預設。
- Factor covariance：指數加權（half-life 12 個月）＋特徵值半正定修正。
- Specific variance：殘差平方的 EWMA，缺失以中位數補。
- 風險：
  \[
  \sigma_p^2 = w^\top X F X^\top w + w^\top D w
  \]
  - `w`：投資組合權重欄向量（N×1）；相對基準時用主動權重。
  - `X`：個股×因子曝露矩陣（N×K）；列是個股、欄是因子。
  - `F`：因子 covariance 矩陣（K×K）；列與欄都是因子。
  - `D`：特異變異數對角矩陣（N×N）。
  - 上標 `⊤` 是**轉置（transpose）**，不是次方；`Xᵀ` 為 K×N，方向與 `X` 相反。
  - 乘法順序：`wᵀX`（1×K）→ `×F`（1×K）→ `×Xᵀ`（1×N）→ `×w`（1×1 純量）。
- 歸因：`factor contribution = (w * X_k) · f_k`，specific 為 `w · ε`。
- 風險貢獻：`(X^T w)_k (F X^T w)_k / σ_p^2`，specific 為 `w^T D w / σ_p^2`。
- Ledoit-Wolf：`sklearn.covariance.LedoitWolf` 作風險預測與最小變異基準。

## 4. 目前 prototype 結果

執行：

```bash
uv run python -m src.risk.run \
  --clean-dir data/clean_full \
  --start 2013-01-01 --end 2024-12-31 \
  --output reports/risk_v1
```

目前有兩組 prototype（2026-12-09 03:00 快照；全市場快取仍在增加）：

| 項目 | `risk_v1`（full clean） | `risk_v1_pilot`（pilot） |
|---|---:|---:|
| 月數 | 131 | 131 |
| 平均橫斷面檔數 | 123.2 | 83.6 |
| 平均 R² | 0.263 | 0.316 |
| specific vol 中位數 | 0.0054／月 | 0.0051／月 |
| Size | 有（184/209 股數） | 有（97 檔） |
| 公司行動修正 | 有（209 檔快取） | **有（97 檔）** |
| 樣本外驗證月數 | 108 | 108 |
| Barra-style bias（等權，全市場） | **1.192**（區間 0.867–1.133） | **1.190**（同區間） |
| Barra-style bias（市值加權） | 1.229 | 1.229 |
| Barra-style bias（共同子集） | 1.269 | 1.239 |
| Ledoit-Wolf bias（共同子集） | 1.510 | 1.496 |
| Historical equal-weight bias | 1.210 | 1.233 |
| 隨機組合 bias 中位數 | 1.176 | 1.167 |
| 隨機組合 10–90 百分位 | 1.131–1.212 | 1.107–1.224 |
| 隨機組合落在區間內比例 | 15% | 30% |

分期 bias（等權，全市場）：

| 期間 | `risk_v1` | `risk_v1_pilot` | 近似 95% 區間 | 月數 |
|---|---:|---:|---|---:|
| 2019–2022 | 1.254 | 1.296 | 0.800–1.200 | 48 |
| 2023–2024 | 0.678 | 0.701 | 0.717–1.283 | 24 |

**判定：** 架構可運行，但尚未通過風險驗收。等權全市場 bias 1.192 高於 108 個月的上緣 1.133；市值加權 1.229 更差；2019–2022 明顯低估波動（1.254），2023–2024 轉為高估（0.678）。Ledoit-Wolf 與歷史等權基準都沒有更好，代表問題不是單一估計器，而是 reduced model 少了共同風險來源（產業太粗、風格因子不足、殘差共同變異）與波動 regime 轉折。這是目前模型的警示，不是可上線的證明。

> 整體 108 個月的區間是 0.867–1.133；83 個月是 0.848–1.152；48 個月是 0.80–1.20；24 個月是 0.71–1.29。不可把 60 個月的 0.82–1.18 直接套用。隨機組合每月重新抽樣 20 組；分布是描述性壓力檢定，不是獨立統計檢定。

### 資料版本敏感度（209 → 306 檔）

2026-12-09 夜間全市場抓取把 `clean_full` 從 209 檔增加到 306 檔；同一套模型重跑後，bias 由 1.192 變成 1.213、R² 由 0.263 降到 0.246。這不是模型變好或變壞，而是**資料版本改變**。因此模型調參前必須先凍結 snapshot。

| 項目 | 209 檔（05:15） | 306 檔（07:20） |
|---|---:|---:|
| 平均橫斷面檔數 | 123.2 | 155.4 |
| 平均 R² | 0.263 | 0.246 |
| 等權 bias | 1.192 | 1.213 |
| 市值加權 bias | 1.229 | 1.225 |
| 隨機組合中位數 | 1.176 | 1.188 |
| 2019–2022 bias | 1.254 | 1.281 |
| 2023–2024 bias | 0.678 | 0.670 |
| 股數覆蓋 | 184/209 | 231/306 |

> 306 檔版本的治理抓取在 06:50 遇到 HTTP 402（股數停在 1445、公司行動停在 1264），所以 coverage 不完整；此表只作資料版本影響的證據，不是模型比較。

**08:55 凍結 snapshot 重跑：** 以 `--snapshot clean_full-20261209T085536+0800-8dc3f9f5` 重跑，等權 bias **1.509**、市值加權 1.233、2019–2022 1.613、2023–2024 0.879。07:20 的 1.213 是 08:05 批次更新前的資料；兩者不可直接比較，再次證明模型調參前必須固定 snapshot。

**10:03 修正後 snapshot：** `clean_full-20261209T100354+0800-1ac164ad`（incomplete；zero-price、1529、135 公司行動）等權 bias **1.504**、市值加權 1.234、平均檔數 155.4。與 08:55 的 1.509 相近，但仍未通過驗收。

**10:43 complete snapshot（排除 flags）：** `clean_full-20261209T104354+0800-a07ba747`（306/306 已查、149 公司行動、281 檔有股數）等權 bias **1.219**、市值加權 1.237、平均檔數 **191.6**。含 flags 為 1.222；排除 open/data-error flags 只差 0.003。

**資料 ablation：** 固定 306 檔後，old processing 1.526；只加 zero-price 1.526、只加 actions 1.516、只加 shares 1.241。**bias 1.5 → 1.22 的主因是 Size／股數覆蓋，不是資料變多。** 含 177 flags 1.222、排除 flags 1.219，差距很小。詳見 `docs/RISK_DIAGNOSTICS.md`。

**g12 候選（排除 flags；只用 2019–2022 選參）：** 等權 **1.214**、市值加權 **1.202**、2019–2022 **1.287**、2023–2024 0.681、R² 0.278。比 g7 略好，但 2019–2022 仍未進入 0.80–1.20；保留為候選，不改預設。covariance shrinkage 0.5 讓 2019–2022 升到 1.384，因此不採用。

**共同殘差因子＋shrinkage（含 flags 診斷，未重跑排除版）：** g12 + `resid_common` + shrink 0.5 可把整體 bias 降到 **1.102**、市值加權 0.947，但 2019–2022 仍 **1.292**。所有變體都停在 1.28–1.29，指向 2020 波動 regime，而不是產業分組或 covariance 收縮；因此不升為預設。


**產業分組敏感度（診斷，尚未採用）：** 把 7 組擴到 12 組，驗證期平均 R² 約 0.23 → 0.28，市值加權 bias 1.229 → 1.191；但等權 bias 1.192 → 1.199，2019–2022／2023–2024 分期偏誤幾乎不變。結論：細分產業能提升解釋力與市值加權表現，但不是通過驗收的萬靈丹。

**Factor covariance 收縮（診斷，尚未採用）：** 把 EWMA(12) 與 factor-level Ledoit-Wolf 以 50/50 混合，等權 bias 1.192 → 1.177、市值加權 1.229 → 0.941；但 2019–2022 由 1.254 升到 1.330，分期偏誤更大。市值加權改善明顯，等權仍未通過，因此暫不設為預設。

### 歸因與風險貢獻

最近月（2024-12）等權組合：

- 報酬貢獻合計與實際報酬差額：**0**（限制在回歸 panel 股票後）
- 風險占比合計：**1.000**
- 主要風險占比：market 約 **1.026**、specific 約 **0.045**；其餘因子合計約 -0.071（多為避險），合計 1。

## 5. 驗收標準

| 階段 | 條件 | 目前 |
|---|---|---|
| 績效歸因 | 市場＋產業＋風格＋個股貢獻 = 組合報酬（容許 1 bp） | **通過**（差額 0） |
| 風險控管 | 樣本外 bias 落在該月數區間；預測／實現波動誤差合理 | **未通過**（1.192） |
| 投組最佳化 | 扣除成本後，最小變異實現波動低於 Ledoit-Wolf | 尚未開始 |

## 6. 控制台

側欄「風險模型」讀取 `reports/risk_v1/summary.json`，API 為 `GET /api/risk`。
頁面顯示因子清單、bias（等權／市值加權／共同子集）、隨機組合分布、分期驗證、最近月報酬歸因與風險占比，並明確標示 prototype／未通過驗收。

## 7. 使用方式

```bash
# 建立公司行動事件表與股數（額度足夠時）
uv run python -m src.ingest.corporate_actions --stocks 1101,2330
uv run python -m src.ingest.shareholding --stocks 1101,2330

# 重建 clean（會使用公司行動表）
uv run python -m src.ingest.run

# 用快取重建全市場 clean_full，不呼叫 API
uv run python -m src.ingest.full_universe --rebuild-cache

# 跑風險模型（指定 snapshot）
uv run python -m src.risk.run \
  --snapshot clean_full-20261209T085536+0800-8dc3f9f5 \
  --start 2013-01-01 --end 2024-12-31 \
  --output reports/risk_v1_snapshot_306

# 或直接跑 live clean_full
uv run python -m src.risk.run \
  --clean-dir data/clean_full \
  --start 2013-01-01 --end 2024-12-31 \
  --output reports/risk_v1

# 對帳公司行動後的異常報酬
uv run python -m src.ingest.action_quality \
  --clean-dir data/clean_full \
  --output reports/risk_v1/action_reconciliation.json
```

輸出：

```text
reports/risk_v1/
├── summary.json
├── risk_report.md
├── factor_returns.csv
├── factor_cov.csv
├── latest_exposures.csv
├── attribution.csv
├── risk_contributions.csv
└── action_reconciliation.json
```

## 8. 實際代入示例（2026-12-10）

模型頁除了通式，也顯示最新月的實際矩陣與逐步運算。示例由 `src/risk/worked_example.py` 從報告設定的 snapshot 重算，輸出到報告旁的 `worked_example.json`，不改寫 `summary.json`：

```bash
uv run python -m src.risk.worked_example \
  --report reports/risk_v1_snapshot_306_complete/summary.json
uv run python -m src.risk.worked_example \
  --report reports/risk_v1_snapshot_306_complete_g12/summary.json
```

- Barra-style：w（N×1，左欄等權、右欄市值權重對照）、X（N×K，前 8 列＋完整 CSV）、F（K×K）、D（N×N 對角，前 10 個貢獻）、`Xᵀw`、`F(Xᵀw)`、因子貢獻、`wᵀDw`、σ²ₚ 與 σₚ。
- Ledoit-Wolf：S 與 Σ_LW 的 8×8 預覽、δ、μ、`wᵀSw`、`wᵀΣ_LWw`。
- Historical equal-weight：w、60 個月組合報酬、mean／std／min／max。
- 示例組合採等權，與 walk-forward 主要檢定一致；換 w 不改變 X、F、D。
- JSON 數值四捨五入到 8 位小數；矩陣方向在產生時用 `wᵀXFXᵀw` 重算比對，不一致會直接失敗。
- `GET /api/models/{id}/worked-example` 只讀取已生成的 JSON；沒有示例檔時回 404，不在請求中重跑模型。

## 9. 目前限制

1. 全市場快取只有 306 檔（候選 2,218 檔）；樣本偏傳產、少電子。新抓取已改為分層隨機，但舊 306 檔不會因改程式自動有代表性。
2. Size 有 281/306 檔股數；25 檔無股數中 24 檔是下市股。Size 保留，不以 bias 取捨；無 Size 版本只作診斷。free float 仍缺。
3. 財報 PIT 未完成，Value 只用 PBR／PER／殖利率，沒有完整 B/P、E/P 財報口徑。
4. 產業為現行分類，非 PIT；只有 7 個大類，無法捕捉半導體／零組件／光電等次產業的共同變異。
5. 樣本外 bias 未通過；目前 complete snapshot 排除 flags 等權 1.219、2019–2022 1.298、2023–2024 0.688。bias 對樣本組成敏感，1.5 → 1.22 主要是 Size 覆蓋讓平均檔數 155 → 192，不是模型本身改善。
6. `clean_full` 仍有 128 筆 |日報酬| >11%；True-gap classifier 仍有 177 筆 open、4 筆資料錯誤；4 筆股票股利已改判已知事件。風險模型預設排除 open/data-error flags。
7. specific risk 以常態 EWMA 估計，對肥尾與流動性衝擊偏低。
8. Ledoit-Wolf 基準使用 sklearn，已加入依賴。
9. 2023–2024 不是乾淨 holdout；`pilot_v1_method` 已用 2020–2024。若 2025–2026 未被使用，才可作最終 holdout。

## 10. 下一步

1. 擴大 `clean_full` 到完整宇宙；每次抓取後補 shares 與公司行動。
2. 增加產業分組（12–18 組）與至少一個共同殘差因子，測試能否降低 2019–2022／2023–2024 的分期偏誤。
3. 建立 2025–2026 最終 holdout；在此之前不得用該期間調參。
4. 通過歸因與風險驗收後，才做最小變異／風險平價最佳化，並與 Ledoit-Wolf 比較。
5. 完成 free float、PIT 財報與歷史產業分類。

## 11. 參考

- `docs/BARRA_RISK_MODEL_EVALUATION.md`
- `docs/RISK_DIAGNOSTICS.md`：資料 ablation、年度 bias、半衰期、樣本分布
- `docs/PRICE_ADJUSTMENT_REVIEW.md`
- `docs/ADJUSTMENT_IMPACT.md`
- `src/risk/`
