# 資料版本（Snapshots）

本目錄只放**版本摘要**；完整 parquet 與 manifest 在 `data/snapshots/clean_full/<snapshot_id>/`（gitignored）。

| snapshot | 狀態 | 股票數 | 股數覆蓋 | 備註 |
|---|---|---:|---:|---|
| `clean_full-20261209T085536+0800-8dc3f9f5` | **incomplete** | 306 | 231/306 | 06:50 治理抓取 402；僅重現現況，不作模型基準 |

規則：

- `complete` 才能作模型基準。
- `incomplete` 只作現況重現與問題定位。
- 凍結後不再覆寫；修資料後建立新 snapshot。
- 模型報告需記錄 `snapshot_id` 與 `data_hash`。
