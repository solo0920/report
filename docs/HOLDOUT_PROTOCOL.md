# 2025–2026 Final Holdout 協定

> 建立日：2026-12-09 15:50；鎖與判定規則：2026-12-09 16:20
> 適用：風險模型與任何以 2013–2024 開發的模型。
> 目的：讓「只看一次」不只是口頭承諾，而是資料、程式與紀錄上的隔離。

## 1. 範圍

- Holdout：**2025-01-01 至 2026-12-31**。
- 研究與診斷：只能使用 **2024-12-31 以前**。
- 2025–2026 不得用於選參、選模型、挑產業分組、挑半衰期、挑 shrinkage，也不得用於「先看一下」的探索。

### 1.1 用途區分：研究 vs 營運監控

同樣是 2025–2026 的資料，依用途分成兩條線；兩條線不得互相支援。

| 用途 | 是否可用 2025–2026 | 規則 |
|---|---|---|
| 研究訓練、調參、模型選擇、策略最佳化 | **不可** | 只能使用 2024-12-31 以前。 |
| 研究診斷、候選評估、產業分組 | **不可** | 不得以描述性觀察回頭修改研究設計。 |
| 預先登記的最終 holdout 驗證 | **可，一次** | 必須先 claim；結果不得用於改模型。 |
| 個股頁／報告的描述性顯示 | **可** | 必須標示「最終 holdout，僅描述性顯示」，且不得進入研究特徵。 |
| 營運監控（目前部位、最新波動） | **可** | 必須標示「營運監控，不用於研究或驗證」；不得回填研究資料。 |
| 凍結模型的最新資料推論（Production SURP） | **有條件** | 固定參數、固定模板、只顯示、不回填、不調參；需在紀錄中標記。 |

**原則：holdout 可以被顯示，但不能因為顯示結果而回頭修改模型。** 這是治理原則，不是程式保證；程式只能記錄暴露，不能阻止人腦受影響。

### 1.2 2025–2026 財報

- 2025+ 財報存放於 `data/holdout/clean_full/financial_statements.parquet`，由
  `src/ingest/financials_holdout.py` 產生；不得寫入 `data/clean/`。
- 個股頁與報告可在描述性章節合併 holdout 財報，顯示季度與 TTM；TTM 只用於描述，不進研究特徵、
  回測或 holdout 判定。
- 財報公告日仍未逐檔驗證（Q29）；2025–2026 的季度數字只能說「期別結束日」，不能說「當時已公開」。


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
- 研究 loader 直接讀 `data/holdout/*.parquet` 是違反協定；紀錄檔無法證明時，結果不得使用。
- **唯一例外：** `src/web/stocks.py` 的個股描述性頁可讀 holdout 顯示最新走勢；它不得把資料送入研究特徵、風險模型、候選評估或 holdout 判定，且畫面必須標示「最終 holdout，僅描述性顯示」。

### 3.1 暴露紀錄（human leakage）

程式可以阻止研究 loader 讀取 holdout，但無法阻止研究者看描述性頁面或 PDF。因此另建
`reports/holdout/exposure_log.json`，記錄「誰、何時、看了什麼、之後有沒有改模型」。

- 欄位：`schema_version`、`policy_version`、`entries`。
- 每筆 entry：`exposed_at`、`recorded_at`、`actor`、`surface`、`stock_id`、`scope`、`purpose`、
  `post_exposure_changes`、`backfilled`、`notes`。
- **補登規則：** 在 log 建立前已發生的暴露，要如實補登，不能假裝從今天開始。
- **變更規則：** 看過 holdout 之後才做的模型／參數變更，必須在 run record 與結果標記
  `post_exposure=true`；最終 holdout 結果要加註「研究者已接觸描述性 holdout」。
- 這個 log 靠自覺填寫；它的作用是讓日後面試、報告或內部審查時能誠實說明，而不是假裝隔離完美。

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
5. 若程式在 claim 後崩潰且**尚未產生任何績效數字**，可依 4.1 標為 `void`；其他情況一律視為已用掉一次性機會。
6. claim 前先 commit **並 push** 程式；claim 後立即把 `run_record.json` commit 並 push（會成為 claim commit 的後代），commit message 附上紀錄的 SHA-256。驗證時允許 HEAD 是 claim commit 的後代，但 claim 之後只能新增／修改紀錄檔與 void 檔，不能夾帶程式或設定變更。
7. `claim_holdout_run()` 也會檢查 git 歷史中是否已有 `run_record.json`；即使把工作區檔案刪掉，只要歷史有紀錄就不能重新 claim。
8. **holdout 結束日在 claim 時固定**；`assert_research_window()` 會拒絕超過紀錄中 `holdout_end` 的區間。之後資料再多，也不能把 2027 以後的月份加進同一次驗證。

### 4.1 技術性 `void`

`void` 只適用於**程式錯誤、路徑錯、記憶體不足、claim 後尚未載入資料**等技術性失敗，而且必須確認：

- 尚未輸出任何績效數字、圖表或報告。
- 沒有用 holdout 結果做任何模型決策。

流程：

1. 呼叫 `void_holdout_run()`，註明 `reason`、`approved_by`、`no_results_confirmed=True`，並傳入可能的輸出路徑；任何檔案已存在就拒絕。
2. 舊紀錄會被歸檔為 `run_record.<run_id>.void.json`，新 claim 才能建立。
3. 在 `void_log.json` 記錄時間、理由、簽核人與舊紀錄雜湊。
4. 將舊紀錄、void 檔與新 claim 一起 commit／push。

`void` 不是結果不好時的逃生門；看到 bias 或任何績效後才 void，視為違反協定。

### 4.2 Production inference（僅限顯示）

凍結模型可以用最新資料做推論，但只能作為描述性顯示，不能成為研究結果。

- 只允許使用已凍結、已記錄參數的模型；不得重新估計、重新選參或重新訓練。
- 輸出必須標示「production inference，未經 holdout 驗證」。
- 不得回填 `data/clean`、`data/features` 或任何研究特徵。
- 不得用 production 輸出比較模型好壞、調整權重或選擇策略。
- 每次 production 推論都要留下 `model_version`、`input_as_of`、`output_path` 與 `generated_at`。

目前唯一允許的候選是「最新月營收的 SURP 顯示」；啟用前要另寫實作與測試，不能只改報告文案。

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

即使通過 0.71–1.29，也只能說「沒有明顯偏誤」，**不代表模型好**。對外描述必須保留這句，不能寫成「模型已通過驗證」或「風險預測準確」。

## 6. 判定規則（跑之前寫死）

### 6.1 資料處理

- 2025–2026 的股數、公司行動、zero-price、gap flags 必須用**與 2013–2024 相同的規則**處理。
- 規則在查看 2025 報酬前凍結；不得因為 2025 的價格或報酬分布而改門檻、改事件分類或改補值方式。
- 若 holdout 資料品質不足，結果標為 **N/A**，只能修正資料處理錯誤，不能用結果調模型。

### 6.2 必須同時滿足

1. **bias 在 0.71–1.29**（23 個月近似 95% 區間）。
2. **離 1 的距離不劣於 Ledoit-Wolf**：比較 `|bias − 1|`，不是比較 bias 本身；候選的距離不得比 Ledoit-Wolf 同期距離差超過 **0.05**。例如 bias 1.25 與 0.80 離 1 的距離相近，不能只因為 1.25 > 0.80 就判定較差。
3. **預測／實現波動誤差不增加**：
   - `MAE = mean(|predicted_vol - realized_vol|)` 不得比 Ledoit-Wolf 差超過 **10%**。
   - `MALE = mean(|ln(realized_vol / predicted_vol)|)` 不得比 Ledoit-Wolf 差超過 **10%**。
4. 月數至少 **23**；不足則不判定。
5. 若 bias 通過但相對基準或 MAE／MALE 失敗，仍視為 **未通過**。

### 6.3 結果與下一步

| 結果 | 判定 | 下一步 |
|---|---|---|
| 全部通過 | holdout 無明顯偏誤 | 可列為 research candidate；仍不是「模型好」或正式上線，需標資料範圍與限制 |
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
- 暴露紀錄已建立：`reports/holdout/exposure_log.json`；第一筆為 2026-12-10 的 2330 報告 PDF 檢視，**事後補登**，`backfilled=true`。
- 目前沒有任何 `post_exposure_changes`；若未來看過 holdout 後改模型，必須補上並標記。
