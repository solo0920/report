# 風險模型資料處理 ablation

固定 306 檔、同一批 raw cache；只改 zero-price、公司行動與股數覆蓋。

| variant | zero-price | actions | shares | 平均檔數 | R² | 等權 bias | 市值加權 | 2019–22 | 2023–24 |
|---|---|---|---|---:|---:|---:|---:|---:|---:|
| old_zero_old | False | old | old | 155.4 | 0.245 | 1.526 | 1.234 | 1.637 | 0.880 |
| zero_only | True | old | old | 155.4 | 0.245 | 1.526 | 1.234 | 1.637 | 0.880 |
| actions_only | False | new | old | 155.4 | 0.246 | 1.516 | 1.235 | 1.632 | 0.883 |
| zero_actions | True | new | old | 155.4 | 0.246 | 1.516 | 1.235 | 1.632 | 0.883 |
| zero_shares | True | old | new | 191.6 | 0.227 | 1.241 | 1.234 | 1.321 | 0.689 |
| zero_actions_shares | True | new | new | 191.6 | 0.229 | 1.236 | 1.238 | 1.323 | 0.690 |

解讀：若 bias 只在 shares=new 時下降，主因是 Size 覆蓋；若只在 actions=new 時下降，主因是公司行動。
