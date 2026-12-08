# Barra-style 風險模型（reduced）

產生時間：2026-12-09T00:46:29.672498
資料：`/Users/leesolomon/projects/report/data/clean_full` · 2013-01-01–2024-12-31

## 模型

- 因子：market, beta, momentum, resid_vol, liquidity, value, ind_傳產, ind_消費運輸, ind_營建, ind_生技, ind_能源, ind_金融, ind_電子
- 被移除的 style：size
- 月數：132
- 平均橫斷面檔數：128.9
- 平均 R²：0.204
- specific vol 中位數：0.005
- Size 可用：False

## 最近月歸因

日期：2024-12；總貢獻：-0.017720

| 因子／個股 | 貢獻 |
|---|---:|
| market | 0.021980 |
| beta | 0.000001 |
| momentum | -0.000159 |
| resid_vol | 0.000159 |
| liquidity | -0.000129 |
| value | -0.000038 |
| ind_傳產 | -0.027207 |
| ind_消費運輸 | -0.001736 |
| ind_營建 | -0.001641 |
| ind_生技 | -0.001234 |
| ind_能源 | -0.001646 |
| ind_金融 | -0.002502 |
| ind_電子 | -0.003569 |
| specific | -0.000000 |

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
