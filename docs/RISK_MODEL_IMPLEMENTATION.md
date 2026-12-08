# Barra-style 風險模型實作（Reduced Model）

> 版本：prototype v1（2026-12-09）  
> 狀態：**架構與程式已實作；資料尚未完成公司行動修正與 Size，暫不可作正式風險預測。**  
> 這不是 Barra 官方模型，而是 Barra-style reduced model。

## 1. 模組架構

```text
src/risk/
├── data.py          # clean parquet → 月報酬、估值、ADV、總市值、產業
├── exposures.py     # Beta、Momentum、Residual Vol、Liquidity、Value、Size
├── model.py         # 橫斷面回歸、factor covariance、specific risk
├── run.py           # CLI、walk-forward 驗證、報告輸出
└── __init__.py
```

資料流：

```text
data/clean_full
  daily_prices / daily_valuation / benchmark_index / security_master
  + config/full_universe_candidates.csv（產業）
  + data/clean/shareholding.parquet（總發行股數，Size 用）
        ↓
月頻報酬、月頻估值、ADV60、總市值
        ↓
月底因子曝露（t）
        ↓
逐月橫斷面回歸：r_{i,t} = f_market + Σ X f + Σ industry f + ε
        ↓
factor covariance + specific variance
        ↓
風險預測／歸因
```

## 2. 目前因子

| 因子 | 定義 | 狀態 |
|---|---|---|
| Market | 常數曝露 1，截距／市場因子 | 有 |
| Beta | 252 日 rolling beta vs TAIEX | 有 |
| Momentum | 12-1 月報酬 | 有 |
| Residual Volatility | 市場回歸殘差 252 日年化波動 | 有 |
| Liquidity | log(60 日 ADV) | 有 |
| Value | B/P、E/P、股息率的橫斷面 z-score 平均 | 有 |
| Size | log(總市值) | **目前缺 shares，已自動移除** |
| Industry | 7 個大類虛擬變數（其他為 baseline） | 有 |

> 目前不是完整 Barra-style：Size 尚未納入。`data/clean/shareholding.parquet` 建立後會自動加入。

## 3. 估計方法

- 每月橫斷面：
  - style 曝露 winsorize（3 MAD）後 z-score。
  - 權重預設 **sqrt(總市值)**；沒有市值時用等權。
  - 以 `np.linalg.solve` 解 weighted least squares；奇异時用 pinv。
- Factor covariance：指數加權（half-life 12 個月）＋特徵值半正定修正。
- Specific variance：殘差變異數，缺失以中位數補。
- 風險：
  \[
  \sigma_p^2 = w^\top X F X^\top w + w^\top D w
  \]
- 歸因：`factor contribution = (w * X_k) · f_k`，specific 為 `w · ε`。
- Ledoit-Wolf：`sklearn.covariance.LedoitWolf` 作風險預測與最小變異基準。

## 4. 目前 prototype 結果

執行：

```bash
uv run python -m src.risk.run \
  --start 2013-01-01 --end 2024-12-31 \
  --output reports/risk_v1
```

目前有兩組 prototype：

| 項目 | `risk_v1`（full clean） | `risk_v1_pilot`（pilot + Size） |
|---|---:|---:|
| 月數 | 132 | 132 |
| 平均橫斷面檔數 | 128.9 | 83.6 |
| 平均 R² | 0.204 | 0.360 |
| specific vol 中位數 | 0.0049／月 | 0.0047／月 |
| Size | **未納入** | **已納入** |
| 公司行動修正 | 尚未套用 | **已套用** |
| 樣本外驗證月數 | 83 | 83 |
| Barra-style bias | 1.198 | **1.204**（區間 0.848–1.152） |
| Ledoit-Wolf bias | 1.935 | 1.496 |
| Historical equal-weight bias | — | 1.233 |

分期 bias（`risk_v1_pilot`）：

| 期間 | bias | 近似 95% 區間 | 月數 |
|---|---:|---|---:|
| 2019–2022 | 1.245 | 0.800–1.200 | 48 |
| 2023–2024 | 0.707 | 0.717–1.283 | 24 |

**判定：** 架構可運行，但尚未通過風險驗收；2019–2022 超出區間，2023–2024 低於區間下緣。24 個月檢定力弱。`risk_v1_pilot` 已含 Size 與公司行動修正，但仍只能作 prototype。Ledoit-Wolf 與歷史等權基準都不比 Barra-style 好，這是目前模型的警示，不是可上線的證明。

> 整體 83 個月的區間是 0.848–1.152；48 個月是 0.80–1.20；24 個月是 0.71–1.29。不可把 60 個月的 0.82–1.18 直接套用。

## 5. 驗收標準

| 階段 | 條件 | 目前 |
|---|---|---|
| 績效歸因 | 市場＋產業＋風格＋個股貢獻 = 組合報酬（容許 1 bp） | 尚未正式驗收 |
| 風險控管 | 樣本外 bias 落在該月數區間；預測／實現波動誤差合理 | **未通過**（1.198） |
| 投組最佳化 | 扣除成本後，最小變異實現波動低於 Ledoit-Wolf | 尚未開始 |

## 6. 使用方式

```bash
# 建立公司行動事件表（額度重置後）
uv run python -m src.ingest.corporate_actions --pilot
uv run python -m src.ingest.shareholding --pilot

# 重建 clean（會使用公司行動表）
uv run python -m src.ingest.run

# 跑風險模型
uv run python -m src.risk.run --start 2013-01-01 --end 2024-12-31
```

輸出：

```text
reports/risk_v1/
├── summary.json
├── risk_report.md
├── factor_returns.csv
└── factor_cov.csv
```

## 7. 目前限制

1. `close_adj` 尚未重算；2408 等減資跳空仍在。
2. Size 需要 `shareholding.parquet`；目前未建立。
3. 財報 PIT 未完成，Value 只用 PBR／PER／殖利率，沒有完整 B/P、E/P 財報口徑。
4. 產業為現行分類，非 PIT。
5. 驗證 bias 略超出區間，不能上線。
6. Ledoit-Wolf 基準使用 sklearn，已加入依賴。

## 8. 下一步

1. 抓 pilot 公司行動與 shares；重建 clean。
2. 重跑 `pilot_v1_adjusted` 與事件研究，確認修正前後差異。
3. 加入 Size、檢查 VIF 與因子報酬穩定度。
4. 修正 walk-forward 驗證與 Ledoit-Wolf 基準。
5. 通過歸因與風險驗收後，才做最佳化。
6. 全市場 2,218 檔完成後再擴張模型。

## 9. 參考

- `docs/BARRA_RISK_MODEL_EVALUATION.md`
- `docs/PRICE_ADJUSTMENT_REVIEW.md`
- `src/risk/`
