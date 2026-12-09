# Model Readiness：可量化條件

> `complete` 只代表資料覆蓋完成；`model_ready` 是另一個量化門檻。  
> 門檻在 `config/model_readiness.yaml`，由 `python -m src.data.readiness` 計算。

## 1. 條件

| 檢查 | 門檻 | 目前 | 結果 |
|---|---|---:|---|
| 未解決 flags 影響的股票月份比例 | ≤ 1% | 0.19%（39 / 20,694） | ✅ |
| 無股數股票占比 | ≤ 10% | 8.17%（25 / 306） | ✅ |
| 樣本產業占比最大差距 | ≤ 5 pp | **29.71 pp（電子）** | ❌ |
| 模型 bias 在驗收區間 | 0.867–1.133 | **1.219** | ❌ |
| snapshot 狀態 | complete | complete | ✅ |
| 2025–2026 holdout 未使用 | true | true | ✅ |

目前 `model_ready=false`。主要卡在**樣本產業偏斜**與**模型 bias 未通過**，不是 flag 數量或股數占比。

## 2. 警告

- 無股數 25 檔中，**24 檔是下市股（96%）**。
- 因此「無股數占比 8.17%」雖在門檻內，Size 覆蓋仍有生存者偏誤風險。
- 已寫入 readiness 的 `warnings`；不把它硬改成通過。

## 3. 政策

- 177 筆 open/data-error flags 預設**排除**於風險模型；`risk.gap_review` 指向 `gap_review_decisions.csv`。
- 排除後 bias 1.219；含 flags 1.222，差距很小，但政策仍以排除為預設。
- 2025–2026 保留最終 holdout，不調參、不評估。
- g12 仍是候選，不升預設。
- 不因 `model_ready=false` 而手動放行；要改善樣本與模型，不是改門檻。

## 4. 指令

```bash
uv run python -m src.data.readiness \
  --snapshot clean_full-20261209T104354+0800-a07ba747 \
  --report reports/risk_v1_snapshot_306_complete/summary.json
```

## 5. 下一步

1. 用新的分層抓取順序擴大樣本，讓電子／傳產占比接近全候選。
2. 優先補 24 檔下市股股數；若無來源，保留 warning，不硬補。
3. 樣本代表性與 bias 兩項都通過後，才把 `model_ready` 設為 true。
