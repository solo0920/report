# 預先登記的結構性候選（最多兩個）

> 登記日：2026-12-09；修訂：2026-12-09 15:55
> 目的：避免在偏斜樣本上逐個試參數。先登記，等樣本代表性改善後才跑。
> 2025–2026 最終 holdout 不動用；最終只能拿一個選定的模型驗證一次。

## 共同前提

- 先滿足 `data_ready=true`（見 `docs/MODEL_READINESS.md`）；樣本產業差距 >5 pp 時不跑。
- 使用同一個 frozen snapshot，先補齊 baseline 的 Ledoit-Wolf 同期 bias 與 MAE／MALE。
- 不改 g7、market mode、specific variance 的基本結構，除非候選本身指定。
- 最多兩個候選；不再新增第三個。

## 評估期間與用途

2019–2022 已經被 g7／g12／半衰期／shrinkage 反覆看過，不能當乾淨驗收。

| 期間 | 用途 | 區間 |
|---|---|---|
| 2019–2022 | **探索性篩選**（不是驗收） | 0.80–1.20 |
| 2016–2024 全樣本 | `model_validated` 生產門檻 | **0.867–1.133** |
| 2023–2024 | 輔助 guardrail | 不比 baseline 差 >0.05 |
| 2025–2026 | 最終 holdout，一次性 | 0.71–1.29＋相對基準 |

- 候選必須先過 2019–2022 篩選，再過 full-sample 0.867–1.133，才有資格進入最終 holdout。
- 最終 holdout 只能驗證**一個**已選定模型；不得把兩個候選都丟進 holdout 再挑。
- Holdout 只有約 23 個月，區間用 0.71–1.29；另要求不劣於 Ledoit-Wolf、MAE／MALE 不增加。
- 區間衝突時，以 full-sample 與最終 holdout 為準；不得挑對自己有利的一套。

## 成功標準（跑之前寫死）

候選必須同時滿足：

1. **2019–2022 探索性篩選**：bias 進入 0.80–1.20。
2. **Full-sample 驗收**：2016–2024 bias 進入 **0.867–1.133**。
3. **不劣於 Ledoit-Wolf**：看 `|bias − 1|`，不是 raw bias；2019–2022 與 full-sample 的距離都不大於 Ledoit-Wolf 同期值 + 0.05。
4. **預測／實現波動誤差不增加**：
   - `MAE = mean(|predicted_vol - realized_vol|)` 不高於 baseline。
   - `MALE = mean(|ln(realized_vol / predicted_vol)|)` 不高於 baseline。
5. **2023–2024 guardrail**：bias 不得比 baseline 差超過 0.05；超過就記錄警示，但不調參。
6. 若候選只在 overall bias 變好、2019–2022 或 full-sample 沒進區間，視為失敗。

Baseline 數字以 frozen snapshot 的 `reports/risk_v1_snapshot_306_complete/summary.json` 為準（full-sample 1.219、2019–2022 1.298）。執行前先補 Ledoit-Wolf 同期 bias 與 baseline MAE／MALE；補齊後才可跑候選。

## 候選 A：日頻因子報酬

**假設：** 月頻因子報酬只有約 130 筆，covariance 估計慢又吵；用日頻因子報酬可降低估計誤差。

**曝露處理（重要）：**

- 目前曝露是**月頻、落後一期**。候選 A 不假裝有日頻曝露。
- 對每個月 t，使用 **t-1 月底的月頻曝露**，在整個 t 月內保持不變。
- 用 t 月的日報酬對這組固定曝露做 WLS（sqrt 市值權重），得到日頻 factor returns。
- 不得用 t 月底曝露解釋 t 月日報酬；不得在月內更新曝露。
- 股票若在月內缺價，該日不進橫斷面；不補值。
- 日頻 factor returns 從 2011 年起算，但 covariance 需 60 個交易日暖機；**2013 年以前不列入評估**。

**Covariance：**

- 日頻 factor covariance：EWMA，half-life **60 個交易日**（固定）。
- 月頻 covariance = 日頻 covariance × 21（固定；不做參數選擇）。
- Specific variance：日頻殘差平方 EWMA（60 日）× 21。
- 其餘 risk aggregation 不變。

**評估：** 只跑一次；用成功標準 1–6。

## 候選 B：波動 regime 調整

**假設：** 模型在 2018、2020 低估波動，在 2019、2023、2024 高估；半衰期無法同時修好，需要外生 regime 調整。

**實作（固定參數）：**

- 市場因子日報酬的短期 EWMA 波動：**63 個交易日**。
- 長期 EWMA 波動：**756 個交易日**。
- `scale = clip(short_vol / long_vol, 0.5, 2.0)`。
- Factor covariance 與 specific variance 都乘上 `scale²`（事先決定，不因結果改）。
- 其餘結構不變。

**暖機期（重要）：**

- 長期窗 756 個交易日約 3 年；資料從 2011 年開始。
- 前 756 個交易日 **`scale = 1.0`**，不做 regime 調整。
- 暖機完成前（約 2014-01）的結果不得解讀；正式評估從 **2014-02-01** 起。
- 2016 年以後才是主要驗收期，暖機規則不因結果調整。

**評估：** 只跑一次；用成功標準 1–6。

## 執行順序

1. 等 `data_ready=true`。
2. 凍結新 snapshot。
3. 先跑候選 A，再跑候選 B；兩者都記錄，不因 A 的結果改 B 的參數。
4. 只有通過 full-sample 驗收且經人工選定的**一個**候選，才可進最終 holdout。
5. 若兩者都失敗，保持現狀；不新增第三個候選，也不回頭調 2019–2022。
6. 2025–2026 只在最後一次性驗證使用；不得先看結果再選模型。

## 目前狀態

- 尚未執行；`data_ready=false`（snapshot 306 產業差距 29.71 pp；工作區 362 檔約 22.2 pp）。
- 先完成分層抓取與 25 檔下市股股數處理。
- 2025–2026 已實體隔離到 `data/holdout/`，研究 loader 只讀 2024 以前。
