# Barra-style 風險模型（reduced）

產生時間：2026-12-09T00:43:59.673872
資料：`/Users/leesolomon/projects/report/data/clean_full` · 2013-01-01–2024-12-31

## 模型

- 因子：market, beta, momentum, resid_vol, liquidity, value, ind_傳產, ind_消費運輸, ind_營建, ind_生技, ind_能源, ind_金融, ind_電子
- 被移除的 style：size
- 月數：132
- 平均橫斷面檔數：128.9
- 平均 R²：0.204
- specific vol 中位數：0.005
- Size 可用：False

## 樣本外風險驗證

| 模型 | bias statistic | 近似 95% 區間 | 月數 |
|---|---:|---|---:|
| Barra-style | 1.198 | 0.848–1.152 | 83 |
| Ledoit-Wolf | 1.935 | 0.848–1.152 | 83 |

## 限制

- 這是 reduced model，不是 Barra 官方模型。
- 若 `shares_available=False`，Size 被移除；不能稱為完整 Barra-style。
- `close_adj` 的公司行動修正完成前，報酬與風險數字僅供原型參考。
- 驗證區間依月數變動；24 個月檢定力弱。
