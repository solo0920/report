# Checkpoints

500／1,000／2,218 檔的完整診斷會寫在這裡：

- `checkpoint_<n>.md`
- `checkpoint_<n>.json`
- `checkpoint_<n>/risk/`（snapshot-linked risk report）

規則：

- 檢查點之間只更新覆蓋率與樣本代表性，不看 bias、不調參。
- 檢查點報告中的 bias **僅供紀錄，不得用於調參**。
- 2025–2026 最終 holdout 全程不動用。
