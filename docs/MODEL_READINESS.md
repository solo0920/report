# Model Readiness：可量化條件

> `complete` 只代表資料覆蓋完成；`model_ready` 不是單一旗標，而是兩個獨立條件的交集：  
> **`data_ready`（資料能不能用）** 與 **`model_validated`（模型有沒有過驗收）**。  
> 門檻在 `config/model_readiness.yaml`，由 `python -m src.data.readiness` 計算。

## 1. `data_ready`

| 檢查 | 門檻 | 目前 | 結果 |
|---|---|---:|---|
| snapshot 狀態 | complete | complete | ✅ |
| 未解決 flags 影響的股票月份比例 | ≤ 1% | 0.19%（39 / 20,694） | ✅ |
| 無股數股票占比 | ≤ 10% | 8.17%（25 / 306） | ✅ |
| 樣本產業占比最大差距 | ≤ 5 pp | **29.71 pp（電子）** | ❌ |

目前 **`data_ready=false`**：唯一卡點是樣本產業偏斜，不是 flags 或股數占比。

## 2. `model_validated`

| 檢查 | 門檻 | 目前 | 結果 |
|---|---|---:|---|
| 模型 bias 在驗收區間 | 0.867–1.133 | **1.219** | ❌ |
| 2025–2026 holdout 未使用 | true | true | ✅ |

目前 **`model_validated=false`**：bias 未通過。

## 3. `model_ready`

```text
model_ready = data_ready AND model_validated
```

目前 `model_ready=false`，但兩個原因要分開看：

- 不能靠調 bias 讓 `data_ready` 變真。
- 不能靠補資料讓 `model_validated` 變真。
- 兩者都通過才叫 model-ready。

## 4. 警告與偏誤方向

- 無股數 25 檔中，**24 檔是下市股（96%）**；Size 覆蓋有生存者偏誤風險。
- 177 筆 open/data-error flags 預設排除。**若其中含真實極端行情，排除會讓風險估計偏低、bias 偏小**；目前影響約 0.003，樣本擴大後要重查。
- Size 因子保留，不因 bias 數字取捨；無 Size 版本只作診斷，不是替代方案。

## 5. 政策

- 177 筆 open/data-error flags 預設排除；`risk.gap_review` 指向 `gap_review_decisions.csv`。
- g12 仍是候選，不升預設。
- 2025–2026 保留最終 holdout，不調參、不評估。
- 不因 `model_ready=false` 而手動放行；要改善樣本與模型，不是改門檻。

## 6. 指令

```bash
uv run python -m src.data.readiness \
  --snapshot clean_full-20261209T104354+0800-a07ba747 \
  --report reports/risk_v1_snapshot_306_complete/summary.json
```

## 7. 檢查點

- 500、1,000、2,218 檔：各跑一次完整診斷並記錄；中途只更新覆蓋率與樣本代表性。
- 檢查點不是調參機會；看到 bias 也不能改參數。
- 明細：`docs/CHECKPOINTS.md`。
