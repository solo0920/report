# 預先登記的結構性候選（最多兩個）

> 登記日：2026-12-09  
> 目的：避免在偏斜樣本上逐個試參數。先登記，等樣本代表性改善後，只在驗證期評估一次。  
> 2025–2026 最終 holdout 不動用。

## 共同前提

- 先滿足 `data_ready=true`（見 `docs/MODEL_READINESS.md`）；樣本產業差距 >5 pp 時不跑。
- 使用同一個 frozen snapshot。
- 只在 **2019–2022** 驗證期評估一次；2023–2024 只作 guardrail，不用來調參。
- 不改 g7、market mode、specific variance 的基本結構，除非候選本身指定。
- 最多兩個候選；不再新增第三個。

## 成功標準（跑之前寫死）

候選必須同時滿足：

1. **2019–2022 bias 進入 0.80–1.20。**
2. **2019–2022 bias 不劣於 Ledoit-Wolf**：候選 bias ≤ Ledoit-Wolf 同期 bias。
3. **預測／實現波動誤差不增加**：
   - `MAE = mean(|predicted_vol - realized_vol|)` 不高於目前 baseline。
   - `MALE = mean(|ln(realized_vol / predicted_vol)|)` 不高於目前 baseline。
4. **2023–2024 guardrail**：bias 不得比 baseline 差超過 0.05；超過就記錄警示，但不調參。
5. 若候選只在 overall bias 變好、2019–2022 沒進區間，視為失敗。

Baseline 數字以 frozen snapshot 的 `reports/risk_v1_snapshot_306_complete/summary.json` 為準（2019–2022 bias 1.298）。執行前先補 Ledoit-Wolf 同期 bias 與 baseline MAE/MALE；補齊後才可跑候選。

## 候選 A：日頻因子報酬

**假設：** 月頻因子報酬只有約 130 筆，covariance 估計慢又吵；用日頻因子報酬可降低估計誤差。

**曝露處理（重要）：**

- 目前曝露是**月頻、落後一期**。候選 A 不假裝有日頻曝露。
- 對每個月 t，使用 **t-1 月底的月頻曝露**，在整個 t 月內保持不變。
- 用 t 月的日報酬對這組固定曝露做 WLS（sqrt 市值權重），得到日頻 factor returns。
- 不得用 t 月底曝露解釋 t 月日報酬；不得在月內更新曝露。
- 股票若在月內缺價，該日不進橫斷面；不補值。

**Covariance：**

- 日頻 factor covariance：EWMA，half-life **60 個交易日**（固定）。
- 月頻 covariance = 日頻 covariance × 21（固定；不做參數選擇）。
- Specific variance：日頻殘差平方 EWMA（60 日）× 21。
- 其餘 risk aggregation 不變。

**評估：** 只跑一次；用成功標準 1–5。

## 候選 B：波動 regime 調整

**假設：** 模型在 2018、2020 低估波動，在 2019、2023、2024 高估；半衰期無法同時修好，需要外生 regime 調整。

**實作（固定參數）：**

- 市場因子日報酬的短期 EWMA 波動：**63 個交易日**。
- 長期 EWMA 波動：**756 個交易日**。
- `scale = clip(short_vol / long_vol, 0.5, 2.0)`。
- Factor covariance 與 specific variance 都乘上 `scale²`（事先決定，不因結果改）。
- 其餘結構不變。

**評估：** 只跑一次；用成功標準 1–5。

## 執行順序

1. 等 `data_ready=true`。
2. 凍結新 snapshot。
3. 先跑候選 A，再跑候選 B；兩者都記錄，不因 A 的結果改 B 的參數。
4. 若兩者都失敗，保持現狀；不新增第三個候選，也不回頭調 2019–2022。
5. 2025–2026 永遠不在此輪使用。

## 目前狀態

- 尚未執行；`data_ready=false`（產業差距 29.71 pp）。
- 先完成分層抓取與 25 檔下市股股數處理。
