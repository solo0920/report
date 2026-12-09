# 資料檢查點（500 / 1,000 / 2,218）

> 目的：避免每多 55 檔就重新解讀 bias，把資料成長誤當成模型訊號。

## 檢查點

| 股票數 | 動作 |
|---:|---|
| 500 | ✅ 已完成 2026-12-09 18:36；實際 502 檔、產業差距 12.88 pp |
| 1,000 | 同上 |
| 2,218 | 同上；此時才可評估完整宇宙的模型結果 |

- 檢查點之間：**只更新覆蓋率與產業代表性**，不看 bias、不調參。
- 檢查點不是調參機會；看到 bias 也不能改參數。
- 檢查點報告中的 bias 標註「僅供紀錄，不得用於調參」。
- 2025–2026 holdout 全程不動用。

## 產業差距預估

依目前分層順序模擬（2026-12-09 15:45，362 檔）：

| 檢查點 | 最大產業差距 | 電子 | 其他 | 傳產 |
|---:|---:|---:|---:|---:|
| 362（現在） | 22.22 pp | 18.0% | 34.8% | 35.1% |
| 500 | 11.57 pp | 28.6% | 32.4% | 26.4% |
| 1,000 | 4.63 pp | 39.2% | 29.7% | 16.1% |
| 2,218 | 0.00 pp | 40.2% | 25.1% | 16.2% |

- 若 72 檔尚未取得價格資料的下市股最後仍補不到，最終約 2,146 檔，最大差距約 **2.51 pp**，仍在 5 pp 門檻內。
- 因此 5 pp 不是不可能；但 500 檔時預期仍 >5 pp，`data_ready` 應保持 false，不要因此改門檻。
- 若 2,218 一直達不到（可抓資料耗盡），由人工確認後以實際檔數跑最終檢查點，並列出缺少的股票；不得把缺少的股票當成為達標而跳過。
- 明細：`reports/risk_diagnostics/INDUSTRY_GAP_PROJECTION.md`。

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

- clean_full：502 檔（2026-12-09 18:36）；2025–2026 已切到 `data/holdout/`。
- 500 檢查點已完成：`reports/checkpoints/checkpoint_500.md`；股數僅 281/502、公司行動 307/502，bias 只作紀錄，不與 306 snapshot 比較。
- 下一個檢查點：1,000。
- 1,000 前 `data_ready` 預期仍為 false，不調模型。
- 注意：checkpoint snapshot 以 `incomplete` 凍結，`data_ready` 的 `snapshot_complete` 條件不會通過；1,000 檢查點應看產業差距、股數與覆蓋率，不期待 `data_ready` 轉綠。最終 2,218 的 complete snapshot 才可能通過全部門檻。
