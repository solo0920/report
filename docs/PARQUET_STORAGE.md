# Parquet 儲存設計評估（日 K）

> 目的：在資料量仍小的階段，選出體積最小、讀取最快、每日增量最容易的配置。  
> 對象：`daily_prices` 為主；其他日頻表沿用同一原則。

## 1. 實測資料量（2026-12-09）

`data/clean_full/daily_prices.parquet`：

- 1,748,418 筆
- 553 檔
- Parquet snappy：**56.7 MB**
- zstd：**45.4 MB**
- 單檔 zstd 寫入：0.44 秒

若擴到 2,218 檔，估計約 4 倍：**約 7M 筆、180 MB 左右（zstd）**。以本機來說仍屬小資料。

## 2. 分區方式實測

| 配置 | 檔案數 | 總大小 | 單檔 2330 全歷史讀取 |
|---|---:|---:|---:|
| 單一 zstd 檔 | 1 | **45.4 MB** | **0.024 秒** |
| 年分區 zstd | 14 | 59.1 MB | 0.063 秒 |
| 月分區 zstd | 168 | 69.5 MB | 0.255 秒 |

原因：

- 月分區檔案太小，Parquet metadata 與檔案開啟成本占比高。
- 單檔以 date、stock_id 排序後，row group statistics 可有效 prune，單檔反而最快。
- 月分區總大小比單檔大約 **54%**，沒有換到讀取優勢。

## 3. 建議配置：Base + Current

```text
data/parquet/daily_prices/
  base.parquet       # 所有已結束月份，zstd，依 date, stock_id 排序
  current.parquet    # 當月，snappy，每日重寫
  manifest.json      # 筆數、日期範圍、最後同步時間
```

規則：

1. 每日新資料只重寫 `current.parquet`，不碰 base。
2. 月初把上個月併入 `base.parquet`，以 **zstd** 重寫；清空 current。
3. 查詢時只讀 base + current 兩個檔；必要時用 `filters` prune row groups。
4. base 依 `date, stock_id` 排序；若之後單檔查詢變慢，再考慮個股索引，而不是拆成 168 個小檔。

### 為什麼不直接用月分區

月分區適合資料量大、雲端物件儲存、只需要讀少量月份的情境；本專案資料小、主要查詢是「單檔全歷史」與「全市場橫斷面」，單檔 zstd 的體積與讀取都更好。

## 4. 每日檢查與更新

建議每日收盤後：

1. 檢查各資料集最新日期與預期交易日。
2. 只抓有缺口的股票／日期；抓取遵守 FinAPI 頻率限制。
3. 更新 `data/clean_full`（研究用）與 `data/holdout`（2025–2026），維持既有隔離。
4. 重寫 `daily_prices/current.parquet`。
5. 月初執行 compact：current → base，`compression="zstd"`。
6. 寫入 manifest 與 log；失敗可從 raw cache 續傳。

## 5. 目前狀態

- 2354 等非 pilot 股票已可透過個股搜尋與 `/stocks/{code}` 開啟；先前是 stock page/search 只查 pilot 97 檔。
- 全市場快取已抓到 553 / 2,218，資料下載仍在進行。
- 已實作 `src/data/partition_store.py`：`data/parquet/{dataset}/base.parquet`（zstd）＋`current.parquet`（snappy）。
- 2026-12-09 首次建立：`daily_prices/base.parquet` 63.0 MB、`current.parquet` 0.1 MB（614 檔）。
- 每日價格／營收／法人／估值更新：`src/ingest/daily_update.py`／`scripts/daily_update.sh`，automation 每日 18:30 執行。
- 每日股數／公司行動補抓：`scripts/daily_governance.sh`，automation 每日 06:00 執行；只處理 coverage 尚未 ok 的股票。
- 目前研究與個股頁仍以 `data/clean_full`／`data/holdout` 為來源；partition store 是衍生的高速儲存層，尚未切換讀取路徑。
