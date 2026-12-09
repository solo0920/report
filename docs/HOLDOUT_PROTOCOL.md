# 2025–2026 Final Holdout 協定

> 建立日：2026-12-09 15:50
> 適用：風險模型與任何以 2013–2024 開發的模型。
> 目的：讓「只看一次」不只是口頭承諾，而是資料與程式上的隔離。

## 1. 範圍

- Holdout：**2025-01-01 至 2026-12-31**。
- 研究與診斷：只能使用 **2024-12-31 以前**。
- 2025–2026 不得用於選參、選模型、挑產業分組、挑半衰期、挑 shrinkage，也不得用於「先看一下」的探索。

## 2. 實體隔離

- `data/clean_full/` 只保留 2024-12-31 以前的列。
- 2025+ 的列寫入 `data/holdout/clean_full/`。
- `write_clean_tables()` 每次寫 clean 時自動分流；`python -m src.data.holdout split` 可手動遷移既有資料。
- `python -m src.data.holdout status` 可檢查 holdout 日期範圍。
- 已凍結的 snapshot 可能仍含 2025+ 的列（split 前建立）；研究 loader 以日期保護阻擋，不修改凍結 snapshot。

## 3. 程式保護

- `src.data.holdout.assert_research_window()`：任何研究區間 end ≥ 2025-01-01 直接拋 `HoldoutAccessError`。
- `load_risk_data()` 預設呼叫此保護；一般 CLI 沒有繞過參數。
- `src/risk/data.py` 的原始價格讀取也過濾到研究期間，避免把 2025+ 載入記憶體。
- 只有專用 holdout 驗證腳本可傳 `allow_holdout=True`；該腳本必須另外建立，不得重用日常診斷入口。

## 4. 一次性驗證流程

1. 在 2013–2024 完成模型選擇，寫死 config、程式版本與 snapshot。
2. 建立 `holdout` 專用腳本，只載入 2025–2026，不改任何參數。
3. 只跑**一次**；結果寫入獨立 `reports/holdout/`，不覆寫開發期報告。
4. 不論結果好壞都保留；不得因結果重跑、改參數或改評估區間。

## 5. 驗收區間

| 用途 | 期間 | 區間 | 備註 |
|---|---|---|---|
| 生產驗收 `model_validated` | 2016–2024 全樣本 | 0.867–1.133 | 目前唯一正式門檻 |
| 候選探索篩選 | 2019–2022 | 0.80–1.20 | 已多次使用，**不是**驗收 |
| 輔助 guardrail | 2023–2024 | 不比 baseline 差超過 0.05 | 只看是否惡化 |
| 最終 holdout | 2025–2026 | 0.867–1.133 | 一次性；不得回頭調參 |

- 區間衝突時，以**生產驗收**與**最終 holdout**為準；不得挑對自己有利的那一套。
- 最終 holdout 只有 24 個月，bias 本身有抽樣誤差；寧可承認不確定，也不放寬區間。

## 6. 目前狀態

- `data/clean_full` 已切到 2024-12-31；2025–2026 在 `data/holdout/clean_full`。
- 尚未建立 holdout 驗證腳本；在模型選定前不建立。
- `model_validated=false`；`data_ready=false`。
