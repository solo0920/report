# 2025–2026 Final Holdout 協定

> 建立日：2026-12-09 15:50；鎖與判定規則：2026-12-09 16:20
> 適用：風險模型與任何以 2013–2024 開發的模型。
> 目的：讓「只看一次」不只是口頭承諾，而是資料、程式與紀錄上的隔離。

## 1. 範圍

- Holdout：**2025-01-01 至 2026-12-31**。
- 研究與診斷：只能使用 **2024-12-31 以前**。
- 2025–2026 不得用於選參、選模型、挑產業分組、挑半衰期、挑 shrinkage，也不得用於「先看一下」的探索。

## 2. 實體隔離

- `data/clean_full/` 只保留 2024-12-31 以前的列。
- 2025+ 的列寫入 `data/holdout/clean_full/`。
- `write_clean_tables()` 每次寫 clean 時自動分流；`python -m src.data.holdout split` 可手動遷移既有資料。
- `python -m src.data.holdout status` 可檢查 holdout 日期範圍與一次性紀錄。
- 已凍結的 snapshot 可能仍含 2025+ 的列（split 前建立）；研究 loader 以日期保護阻擋，不修改凍結 snapshot。

## 3. 程式保護

- `assert_research_window()`：任何研究區間 end ≥ 2025-01-01 直接拋 `HoldoutAccessError`。
- `load_risk_data()` 預設呼叫此保護；一般 CLI 沒有繞過參數。
- `src/risk/data.py` 的原始價格與股數讀取也過濾到研究期間，避免把 2025+ 載入記憶體。
- `allow_holdout=True` 不是免死金牌：必須同時傳入有效的 `holdout_run_id`，且該 run 已有 claim 紀錄。
- 直接讀 `data/holdout/*.parquet` 繞過 loader 是違反協定；紀錄檔無法證明時，結果不得使用。

## 4. 一次性鎖

正式跑 holdout 前，必須先呼叫 `claim_holdout_run()`，寫入
`reports/holdout/run_record.json`。內容包含：

- `run_id`
- `status`（claimed／running／completed／failed）
- `claimed_at`／`finished_at`
- `git_commit` 與 claim 時 git 是否 dirty
- `model_config_sha256`（`config/main.yaml`、`config/models.yaml`、`config/model_readiness.yaml`）
- `snapshot_id` 與 `snapshot_data_hash`
- holdout 起訖

規則：

1. 紀錄檔以 `O_EXCL` 建立；已存在就直接拋 `HoldoutAlreadyRunError`，不覆寫。
2. claim 時 git working tree 必須乾淨；有未提交變更就拒絕，確保可追溯。
3. `load_risk_data(allow_holdout=True)` 會驗證 `run_id`、git commit、設定雜湊與 snapshot；任一不符就拒絕。
4. 執行中先標 `running`，結束後標 `completed` 或 `failed`；`failed` 也保留鎖，不得重跑。
5. 若程式在 claim 後崩潰，紀錄仍是 claimed／running；視為已用掉一次性機會，必須在文件中說明，不能刪檔重來。

## 5. 檢定力與區間

Holdout 目前約 **23 個月**（2025-01 至 2026-11 完整月）。在 iid、常態、預測波動正確的假設下，
bias statistic 的近似 95% 抽樣區間是：

```text
sqrt(chi2(0.025, 23) / 23) = 0.713
sqrt(chi2(0.975, 23) / 23) = 1.287
```

因此最終 holdout 採 **0.71–1.29**，而不是 full-sample 的 0.867–1.133。
0.867–1.133 對 23 個月太窄，會讓一個沒有明顯偏誤的模型很容易失敗；但只看 0.71–1.29 又太寬，
所以必須同時看相對基準與波動誤差。

實際月報酬有肥尾與序列相關，上面的區間只是近似，不是精確檢定。

## 6. 判定規則（跑之前寫死）

### 6.1 資料處理

- 2025–2026 的股數、公司行動、zero-price、gap flags 必須用**與 2013–2024 相同的規則**處理。
- 規則在查看 2025 報酬前凍結；不得因為 2025 的價格或報酬分布而改門檻、改事件分類或改補值方式。
- 若 holdout 資料品質不足，結果標為 **N/A**，只能修正資料處理錯誤，不能用結果調模型。

### 6.2 必須同時滿足

1. **bias 在 0.71–1.29**（23 個月近似 95% 區間）。
2. **不劣於 Ledoit-Wolf**：holdout bias 不得比 Ledoit-Wolf 同期 bias 差超過 **0.05**。
3. **預測／實現波動誤差不增加**：
   - `MAE = mean(|predicted_vol - realized_vol|)` 不得比 Ledoit-Wolf 差超過 **10%**。
   - `MALE = mean(|ln(realized_vol / predicted_vol)|)` 不得比 Ledoit-Wolf 差超過 **10%**。
4. 月數至少 **23**；不足則不判定。
5. 若 bias 通過但相對基準或 MAE／MALE 失敗，仍視為 **未通過**。

### 6.3 結果與下一步

| 結果 | 判定 | 下一步 |
|---|---|---|
| 全部通過 | holdout-confirmed research model | 可與 `model_validated` 一併列為 research candidate；仍不是正式上線，需標資料範圍與限制 |
| bias 通過、相對或波動誤差失敗 | 未通過 | 保留現行 baseline；不因 holdout 結果調參 |
| bias 失敗 | 未通過 | 保留現行 baseline，或退役此模型 |
| 資料品質不足 | N/A | 只修資料處理，不調模型；結果不得選擇性引用 |

- 不論結果好壞，**不得重跑 holdout**、不得改區間、不得改模型後再測。
- 若失敗，下一步只能是：維持現狀、收集 2027+ 的新樣本，或退役模型；不能把 2025–2026 變成第二個開發集。
- 若通過，也仍受 `data_ready`、樣本代表性與 `model_validated` 限制。
- 判定邏輯已實作為 `src.data.holdout.decide_holdout()`，門檻讀
  `config/model_readiness.yaml`；結果不是人工自由心證。

## 7. 目前狀態

- `data/clean_full` 已切到 2024-12-31；2025–2026 在 `data/holdout/clean_full`。
- 尚未建立 holdout 驗證腳本；在模型選定前不建立，也尚未 claim。
- `model_validated=false`；`data_ready=false`。
- 判定門檻在 `config/model_readiness.yaml` 的 `holdout` 區段。
