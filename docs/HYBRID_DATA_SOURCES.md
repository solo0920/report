# 混合資料源：官方 OpenAPI + FinMind

> 決策方向：**不把官方 OpenAPI 當歷史主來源，而是把它當每日最新快照來源，與 FinMind 合併。**  
> 目的：降低 FinMind 免費層 402，同時保留 2011–2024 歷史與 PIT 可重建性。

## 1. 為什麼不能只用官方 OpenAPI

`docs/OPENAPI_EVALUATION.md` 已確認：

- TWSE／TPEx OpenAPI 多為最新交易日或短期窗口，沒有 2013–2024 完整歷史 bulk。
- 沒有可回補的逐檔每日法人歷史。
- 沒有歷史股數、公司行動、完整財報。
- TAIFEX 是期貨／選擇權，只有最新日或短期窗口，不能當台股價格與基本面來源。

因此官方資料只能做「最新快照」，不能取代歷史主線。

## 2. 合併策略

| 資料 | 最新日期 | 歷史／回補 | 備註 |
|---|---|---|---|
| 日行情 | TWSE／TPEx OpenAPI | FinMind | 官方為未還原價，需 anchored return 合併 |
| 估值 PER／PBR／殖利率 | TWSE BWIBBU_ALL | FinMind | 可直接依 date／stock_id 覆蓋 |
| 月營收 | TWSE t187ap05_L | FinMind | 官方只有最新月 |
| 法人 | FinMind | FinMind | OpenAPI 未見完整逐檔歷史端點 |
| 股數 | FinMind／TPEx `Capitals` 輔助 | FinMind | 仍需 coverage 與替代來源 |
| 公司行動 | FinMind／官方參考價人工核對 | FinMind | 不可自動化爬網站 |
| 財報 | FinMind | FinMind | 官方 OpenAPI 只有最新期別 |
| 期貨 regime | TAIFEX OpenAPI | 需授權歷史 bulk | 只用於期貨模組，不用於個股 |

## 3. 日行情合併：Anchor Return

官方 `STOCK_DAY_ALL`／TPEx 日行情是**未還原價**；`clean_full` 的 `close_adj` 是還原價。不能把官方 raw close 直接寫進 `close_adj`。

合併公式：

```text
factor_t   = adj_{t-1} / raw_{t-1}
open_adj_t = raw_open_t  × factor_t
high_adj_t = raw_high_t  × factor_t
low_adj_t  = raw_low_t   × factor_t
close_adj_t= raw_close_t × factor_t
```

- `raw_{t-1}` 可由官方 `ClosingPrice - Change` 或前一交易日官方快照取得。
- `adj_{t-1}` 取本地 clean/holdout 最後一筆。
- 若 `t` 是公司行動日（除權息、減資、分割），**不用官方資料推算**，回退 FinMind 或人工核對 reference price。
- 若本地沒有 `adj_{t-1}`（新上市），保留 raw 並標記 `no_adjustment_base`，不假裝有還原價。
- 每日只覆蓋最新日期；**不重寫歷史**。

## 4. 每日流程

1. 一次抓取官方快照：
   - TWSE `STOCK_DAY_ALL`
   - TPEx `tpex_mainboard_daily_close_quotes`
   - TWSE `BWIBBU_ALL`
   - TWSE `t187ap05_L`
2. 寫入 staging：`data/official/YYYY-MM-DD/`（含 source、fetched_at、raw response hash）。
3. 與本地最後日期比對；只處理新日期。
4. 估值與月營收可直接 merge。
5. 日行情用 anchored return merge；公司行動日跳過並標記。
6. FinMind 只抓：
   - 法人
   - 股數／公司行動／財報的缺口
   - 官方資料不足的股票
7. 寫入 clean/holdout 與 Parquet base/current。

## 5. Parity 與安全閥

第一次合併前必須：

- 官方 raw OHLCV 與 FinMind 同日 raw OHLCV 逐筆比對；差異超過容差就停止。
- 用 anchored return 算出的 `close_adj` 與 FinMind 還原價比對；差異超過容差就停止。
- 估值 PER／PBR／殖利率與 FinMind 同日值比對。
- 月營收與 FinMind 同月值比對。
- 任一項不一致時，**保留 FinMind 值並記錄 conflict**，不靜默覆蓋。

## 6. 分階段實作

| 階段 | 內容 | 風險 | 狀態 |
|---|---|---|---|
| 1 | 官方 snapshot collector + staging + 原始欄位測試 | 低 | 完成 |
| 2 | 估值、月營收 merge + parity | 低 | 完成（TPEx 估值已納入） |
| 3 | 日行情 anchored return merge + 公司行動 fallback | 中 | 完成（缺基底／缺口會跳過） |
| 4 | UI provenance（official／FinMind）與 conflict 顯示 | 低 | 待做 |
| 5 | FinMind 只做法人／治理／財報／回補 | 中 | 待做 |

目前狀態：**階段 1–3 已實作並接入每日 18:30 排程**。

- collector：`src/ingest/official_daily.py`
- merge：`src/ingest/official_merge.py`
- staging：`data/official/YYYY-MM-DD/`（gitignore）
- 合併報告：`data/official/YYYY-MM-DD/merge_report.json`

2026-12-09 首次實測：

| 表 | 官方列數 | 新增 | 已存在 | 衝突 | 跳過 |
|---|---:|---:|---:|---:|---:|
| 日行情 | 1,945 | 659 | 59 | 0 | 1,227（無還原價基底 1,215、缺參考價 12） |
| 估值 | 1,984 | 1,924 | 60 | 0 | 0 |
| 月營收 | 1,090 | 610 | 480 | 0 | 0 |

- 價格新增只涵蓋本地已有前一交易日還原價的股票；沒有歷史基底的股票不憑空塞入。
- 月營收官方單位為千元，collector 已轉成元。
- TPEx 估值使用 `tpex_mainboard_peratio_analysis`；TPEx 月營收目前仍由 FinMind 補。

## 7. 預期效果

- 每日價格、估值、月營收不再逐檔消耗 FinMind 額度。
- FinMind 402 主要只剩法人與治理回補，可用較少批次慢慢補。
- 歷史與 holdout 仍完全由既有 clean/holdout 控制；官方 snapshot 不進最終 holdout 模型。
