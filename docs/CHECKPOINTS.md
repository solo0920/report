# 資料檢查點（500 / 1,000 / 2,218）

> 目的：避免每多 55 檔就重新解讀 bias，把資料成長誤當成模型訊號。

## 檢查點

| 股票數 | 動作 |
|---:|---|
| 500 | 凍結 partial snapshot；跑一次完整診斷（risk + readiness + 樣本代表性） |
| 1,000 | 同上 |
| 2,218 | 同上；此時才可評估完整宇宙的模型結果 |

- 檢查點之間：**只更新覆蓋率與產業代表性**，不看 bias、不調參。
- 檢查點不是調參機會；看到 bias 也不能改參數。
- 2025–2026 holdout 全程不動用。

## 自動化

- `scripts/checkpoint_full.sh` 每小時 :40 檢查一次（在 :05 抓取之後）。
- 未達下一個門檻：只寫 log，不跑模型。
- 達到門檻：
  1. 補抓 governance（可能因 402 中斷，會留下 coverage 缺口）。
  2. 凍結 `checkpoint-<n>` snapshot（incomplete，代表 partial universe）。
  3. 跑 risk 模型（預設排除 open/data-error flags）。
  4. 跑 `src.data.readiness`。
  5. 寫 `reports/checkpoints/checkpoint_<n>.{json,md}`。
- 狀態：`.run/checkpoints.json`；log：`.run/checkpoints.log`。

## 目前

- clean_full：362 檔（2026-12-09 15:15）。
- 下一個檢查點：500。
- 目前不跑 model-ready 判讀；先等樣本代表性改善。
