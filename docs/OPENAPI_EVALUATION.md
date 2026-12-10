# TWSE／TAIFEX OpenAPI 歷史資料評估

> 評估日：2026-12-08
> 範圍：臺灣證券交易所 OpenAPI（`https://openapi.twse.com.tw/`）與臺灣期貨交易所 OpenAPI（`https://openapi.taifex.com.tw/`）
> 目的：判斷能否以官方 OpenAPI 取代 FinMind，成為 2013–2024 主研究資料源。
> 結論先行：**不能取代。TWSE／TAIFEX OpenAPI 都沒有 2013–2024 的完整歷史日資料；主研究仍以 FinMind 為主，OpenAPI 只作最新快照驗證、宇宙 metadata 補強與未來的期貨 regime 模組。**

## 1. 結論

| 問題 | 結論 |
|---|---|
| TWSE OpenAPI 能否回補 2013–2024 日行情？ | **不能**。抽查端點都只回最新交易日、近 5 個交易日、當月或當季資料。 |
| TWSE OpenAPI 有日期參數嗎？ | **沒有**。Swagger 143 個路徑，參數數為 0；實測 `?date=` 被忽略。 |
| TAIFEX OpenAPI 能否回補 2013–2024 期貨日行情？ | **不能**。日行情、三大法人、大額交易人都是最新交易日；另有 3 日 tick、21 日 Put/Call、26 日匯率、月／年聚合。 |
| 是否改以證交所 OpenAPI 為主要資料源？ | **否**。歷史深度不足，會直接讓 2013–2024 回測無法重建。 |
| FinMind 有最新資料嗎？ | **有盤後日資料與長期歷史**；但不是盤中即時，且免費層有額度限制。本專案快取只到 2024-12-31，是 `data.end_date` 設定造成，不是 FinMind 缺少 2025–2026 資料。 |
| OpenAPI 還有什麼用？ | 最新快照交叉驗證；TWSE 上市日期／終止上市清單可補強 point-in-time 宇宙；TAIFEX 可在取得授權歷史資料後做期貨 regime。 |
| 何時才可切換？ | 取得可授權、可重現、每日覆蓋 2013–2024 的官方歷史 bulk，並通過與 FinMind 的逐筆 parity 測試。 |

## 2. 方法

1. 讀取兩家 OpenAPI 的 Swagger／OAS：
   - TWSE：`https://openapi.twse.com.tw/v1/swagger.json`
   - TAIFEX：`https://openapi.taifex.com.tw/swagger.json`
2. 盤點路徑數、參數數與資料主題。
3. 對與研究相關的端點實際發出請求，記錄：
   - HTTP 狀態
   - 回傳列數
   - 日期欄位的最小值／最大值
   - 是否可用 `date`、`start_date`、`year`、`month` 等參數回查歷史
4. 只使用 OpenAPI 端點與 data.gov.tw 已釋出資料；**不自動化 TWSE／TAIFEX 網站查詢頁或歷史下載頁**。
5. 將結果對照本專案需要的主研究欄位：日行情、月營收、法人、估值、股利、TAIEX 報酬指數、下市宇宙、財報。

## 3. TWSE OpenAPI

### 3.1 結構

- OpenAPI 標題：臺灣證券交易所 OpenAPI
- Swagger 路徑數：**143**
- 路徑參數／query 參數：**0**
- 回傳格式：以 JSON 為主
- 日期格式：民國年，例如 `1151207` = 2026-12-07
- 認證：未見 API key；可直接 GET
- 授權：Swagger info 直接連結 `https://data.gov.tw/license`，屬 OGDL 1.0

### 3.2 實測覆蓋

| 端點 | 用途 | 列數 | 實測日期範圍 |
|---|---|---:|---|
| `exchangeReport/STOCK_DAY_ALL` | 上市個股日成交資訊 | 1,395 | `1151207`（單日） |
| `exchangeReport/STOCK_DAY_AVG_ALL` | 日收盤價及月平均價 | 26,027 | `1151207`（單日） |
| `exchangeReport/BWIBBU_ALL` | 本益比／殖利率／PBR | 1,087 | `1151207`（單日） |
| `exchangeReport/BWIBBU_d` | 依日期查詢估值 | 1,087 | `20261207`（單日） |
| `exchangeReport/FMSRFK_ALL` | 上市個股月成交資訊 | 38,380 | `11511`（單月） |
| `exchangeReport/FMNPTK_ALL` | 上市個股年成交資訊 | 72,048 | `114`（2025 單年） |
| `exchangeReport/FMTQIK` | 集中市場每日成交資訊 | 5 | `1151201`–`1151207`（5 日） |
| `indicesReport/MI_5MINS_HIST` | 加權指數歷史資料 | 5 | `1151201`–`1151207`（5 日） |
| `indicesReport/TAI50I` | 臺灣 50 指數歷史資料 | 5 | `1151201`–`1151207`（5 日） |
| `indicesReport/FRMSA` | 寶島股價指數歷史資料 | 5 | `1151201`–`1151207`（5 日） |
| `indicesReport/MFI94U` | 發行量加權股價報酬指數 | 5 | `1151201`–`1151207`（5 日） |
| `opendata/t187ap05_L` | 上市公司每月營業收入 | 1,091 | 資料年月 `11510`（2026-10 單月） |
| `opendata/t187ap06_L_ci` | 上市公司綜合損益表（一般業） | 1,053 | 2026 Q3（單季） |
| `opendata/t187ap07_L_ci` | 上市公司資產負債表（一般業） | 1,053 | 2026 Q3（單季） |
| `opendata/t187ap45_L` | 上市公司股利分派情形 | 1,280 | 股利年度 `114`（2025） |
| `opendata/t187ap03_L` | 上市公司基本資料 | 1,098 | 含成立日期、**上市日期** |
| `company/suspendListingCsvAndHtml` | 終止上市公司 | 266 | `090/01/20`–`115/11/18`（2001–2026） |

> 市值、歷史還原價、逐檔每日法人買賣超等主研究欄位，未見可回補 2013–2024 的端點。

### 3.3 日期參數測試

- `GET /v1/exchangeReport/STOCK_DAY?date=20240102&stockNo=2330`
  - 回應 `302`，導向 `404.html`；此路徑不在 Swagger。
- `GET /v1/exchangeReport/BWIBBU_d?date=20240102`
  - 仍回傳 `Date=20261207`；`date` 被忽略。
- `GET /v1/exchangeReport/FMTQIK?date=20240102`
  - 仍回傳 `1151201`–`1151207`；`date` 被忽略。
- `GET /v1/indicesReport/MFI94U?date=20240102`
  - 仍回傳 `1151201`–`1151207`；`date` 被忽略。

**判定：** OpenAPI 是「最新快照＋少量滾動窗口」，不是歷史查詢 API。官方網站的 `exchangeReport` 歷史查詢頁不屬於 OpenAPI，依 `AGENTS.md` 不得自動化 bulk 抓取。

### 3.4 可用的部分

1. **最新快照驗證**
   - 可每日比對 FinMind 最新日行情、估值、月營收是否與官方一致。
   - 適合做資料品質監控，不適合回測。

2. **Point-in-time 宇宙 metadata**
   - `t187ap03_L` 有上市公司成立日期與上市日期。
   - `company/suspendListingCsvAndHtml` 有終止上市日期。
   - 可補強 TWSE 的上市／下市時間軸；但仍缺 TPEx 完整清單、歷史市值與歷史股數，不能單獨完成全市場 PIT 宇宙。

3. **公開資訊揭露**
   - 財報、股利、董監事、ESG 等最新揭露，可作為個股頁補充；不進歷史回測。

## 4. TAIFEX OpenAPI

### 4.1 結構

- OAS 標題：臺灣期貨交易所 OAS
- 路徑數：**135**
- 參數數：**0**
- 回傳格式：**JSON 與 CSV 混用**；部分端點即使送 `Accept: application/json` 仍回 CSV
- 日期格式：西元 `YYYYMMDD` 或民國年，依端點而異
- 認證：未見 API key
- 授權：OpenAPI info 只連結期交所網站使用條款；部分資料集在 data.gov.tw 以 OGDL 1.0 釋出，並把同一個 OAS 端點列為 API 文件。**使用前需逐端點核對授權，未確認前只放本機。**

### 4.2 實測覆蓋

| 端點 | 用途 | 列數 | 實測日期範圍 |
|---|---|---:|---|
| `DailyMarketReportFut` | 期貨每日交易行情 | 2,269 | `20261207`（單日） |
| `DailyMarketReportOpt` | 選擇權每日交易行情 | 12,806 | `20261207`（單日） |
| `MarketDataOfMajorInstitutionalTradersGeneralBytheDate` | 三大法人總表 | 3（CSV） | `20261207`（單日） |
| `MarketDataOfMajorInstitutionalTradersDetailsOfFuturesContractsBytheDate` | 三大法人期貨契約明細 | 66 | `20261207`（單日） |
| `OpenInterestOfLargeTradersFutures` | 期貨大額交易人未沖銷部位 | 1,410 | `20261207`（單日） |
| `PutCallRatio` | 臺指選擇權 Put/Call 比 | 21 | `20261109`–`20261207`（21 日） |
| `TimeAndSalesData` | 每日期貨每筆成交 | 1,380,199 | `20261204`–`20261207`（3 日） |
| `DailyForeignExchangeRates` | 每日外幣參考匯率 | 26 | `20261102`–`20261207`（26 日） |
| `FinalSettlementPrice` | 最後結算價 | 392 | 13 個結算日，`20250711`–`20251205` |
| `FinalSettlementPriceIndexFutures` | 指數期貨最後結算價 | 1 | `20261202` |
| `MonthlyTradingStatisticsFutures` | 期貨各類交易人月統計 | 4（CSV） | `202611`（單月） |
| `AnnualTradingVolume` | 各商品年成交量 | 585 | `1998`–`2025`（年度聚合） |
| `AnnualTradingIndexFutures` | 股價指數類期貨年成交量 | 263（CSV） | `1998`–`2025`（年度聚合） |
| `va04` | 股價指數類期貨每月平均成交金額 | 100（CSV） | `201808`–`202611`（100 個月） |

### 4.3 日期參數測試

對 `DailyMarketReportFut` 與 `PutCallRatio` 分別測試：

- `?date=20240102`
- `?queryDate=20240102`
- `?start_date=2024-01-01&end_date=2024-01-05`
- `?year=2024&month=1`

四次都回傳最新資料，日期沒有改變。

**判定：** TAIFEX OpenAPI 沒有可用的歷史日期查詢；每日行情、三大法人、大額交易人都只有最新交易日。年度與月聚合雖可追溯較長，但不能重建每日價格、每日部位或每日 regime。

### 4.4 對本研究的可能用途

期貨資料理論上可作為：

- 台指期基差（basis）
- 外資期貨淨部位
- 大額交易人未沖銷部位
- Put/Call ratio
- 期貨成交量／未平倉量 regime

但這些都需要**每日歷史序列**才能進 2013–2024 回測。目前 OpenAPI 只有最新日或短期窗口，因此：

- 不能用來回補歷史 regime。
- 不能用最新一日資料假裝歷史。
- 只能在取得授權歷史 bulk 後，另做「期貨 regime 模組」，且不改變主研究基準。

## 5. 與研究需求逐項比較

| 研究需求 | FinMind（現況） | TWSE OpenAPI | TAIFEX OpenAPI |
|---|---|---|---|
| 2013–2024 逐股日行情 | 有，pilot 2011–2024 | **只有最新日** | 不適用 |
| 月營收與 YoY | 有，2010-12–2024-12 | **只有當月** | 不適用 |
| 逐股每日法人買賣超 | 有，2011–2024 | 未見可回補端點 | 期貨法人只有最新日 |
| PE／PBR／殖利率 | 有，2011–2024 | **只有最新日** | 不適用 |
| 股利與還原價 | 有歷史 | 只有當年度股利分派 | 不適用 |
| TAIEX 報酬指數 | 2013–2024，2,933 筆 | **只有近 5 日** | 不適用 |
| 下市股清單 | 172 檔（2013 後） | 266 檔（2001–2026） | 不適用 |
| 上市／下市日期 | 以首末行情日近似 | **有官方上市日／下市日** | 不適用 |
| 財報歷史 | 有歷史季度 | **只有當季** | 不適用 |
| 期貨日行情 | 無 | 不適用 | **只有最新日** |
| 期貨三大法人 | 無 | 不適用 | **只有最新日** |
| Put/Call ratio | 無 | 不適用 | **21 日** |
| 期貨年成交量 | 無 | 不適用 | 1998–2025 年度聚合 |
| 期貨月平均成交金額 | 無 | 不適用 | 2018-08–2026-11 月聚合 |

> 2026-12-10 補充：TPEx OpenAPI 另有 `tpex_mainboard_peratio_analysis`（上櫃 PER／PBR／殖利率最新日），已納入混合資料源 collector；TPEx 月營收未見對應端點，仍由 FinMind 補。

### 5.1 FinMind 的最新資料與歷史資料

**歷史資料：** FinMind 支援以 `start_date`／`end_date` 逐檔查詢，不是固定快照。本專案已快取：

| 資料表 | 筆數 | 股票數 | 期間 |
|---|---:|---:|---|
| 日行情（pilot） | 322,704 | 97 | 2011-01-03–2024-12-31 |
| 日行情（full 開發中） | 481,753 | 183 | 2011-01-03–2024-12-31 |
| 月營收 | 21,704 | 178 | 2010-12–2024-12 |
| 法人 | 401,269 | 183 | 2011-01-03–2024-12-31 |
| 估值 | 475,472 | 182 | 2011-01-03–2024-12-31 |
| TAIEX 報酬指數 | 3,430 | 1 | 2011-01-03–2024-12-31 |

這是 FinMind 的主要價值：**有足夠長的歷史，且欄位能支撐回測**。

**最新資料：** FinMind 是盤後更新的日資料源，不是盤中即時報價。股價、法人、月營收等資料依官方來源分批更新，實際可用時間以 FinMind 公告與 API 回傳為準。

**本專案目前的限制：**

- `config/main.yaml` 的 `data.end_date` 是 `2025-01-01`，所以本地快取只到 2024-12-31。
- 這不代表 FinMind 沒有 2025–2026 資料；只是研究管線沒有抓。
- 2026-12-08 22:25 實測時，FinMind 免費層回傳 HTTP 402（Requests reach the upper limit），當下無法再查最新日期；這是額度問題，不是資料缺失。
- 若要抓 2025–2026，應另開新版本、調整 `data.end_date`，不可直接混入已凍結的 `pilot_v0`／`pilot_v1_method`。

**與 OpenAPI 的分工：**

| 面向 | FinMind | TWSE OpenAPI | TAIFEX OpenAPI |
|---|---|---|---|
| 最新交易日 | 盤後更新；受免費額度影響 | 官方最新收盤快照 | 官方最新收盤快照 |
| 歷史深度 | 2011–2024（本專案快取） | 1–5 日／當月／當季 | 1–3 日／21 日；另有月年聚合 |
| 逐檔歷史查詢 | 有 `start_date`／`end_date` | 無 | 無 |
| 欄位廣度 | 高 | 中 | 中（期貨） |
| 免費額度 | 約 300 次（未帶 token） | 未見限制 | 未見限制 |
| 主要用途 | 歷史回測 | 最新快照驗證 | 期貨 regime（未來） |

**結論：** FinMind 同時有「歷史」與「盤後最新日資料」，但最新資料受更新時間與額度限制；OpenAPI 的優勢是「官方、最新、無歷史」，兩者互補，不是替代關係。

## 6. 準備度評估

以「能否直接支撐 2013–2024 正式版回測」為標準：

| 面向 | TWSE OpenAPI | TAIFEX OpenAPI | FinMind |
|---|---|---|---|
| 歷史深度 | 低（1 日～5 日／當月／當季） | 低（1 日～3 日／21 日；另有月年聚合） | 高（2011–2024） |
| 欄位完整度 | 中（行情、估值、營收、財報、股利） | 中（期貨、選擇權、法人、大額交易人） | 高（本專案所需欄位齊） |
| 歷史宇宙 | 中（上市日、下市日） | 不適用 | 中（含下市，但日期近似） |
| 格式穩定度 | 高（JSON、民國日期） | 中（JSON／CSV 混用、欄位中文） | 中（既有 adapter） |
| 授權明確度 | 高（OGDL 1.0） | 中（需逐端點核對） | 中（FinMind 條款） |
| 直接替代主來源 | **否** | **否** | 是（現況） |

## 7. 決策

### D7：主要資料源不切換

**維持 FinMind 作為 2013–2024 主研究資料源。**
理由：

1. OpenAPI 沒有完整歷史日資料，切換會讓主研究無法重建。
2. FinMind 已與現有清洗、PIT、回測、報告管線整合，並已凍結 `pilot_v0`／`pilot_v1_method`。
3. 官方 OpenAPI 的價值在「驗證、宇宙 metadata、最新揭露」，不在歷史回補。
4. 在沒有 parity 測試前切換資料源，會破壞研究結果的可重現性。

### OpenAPI 的正式角色

| 角色 | 用途 | 優先 |
|---|---|---|
| 最新快照驗證 | 每日比對 FinMind 與官方最新日行情／估值／月營收 | P2 |
| 宇宙 metadata | 用 TWSE 上市日／下市日補強 PIT 宇宙 | P1（D2 的一部分） |
| 個股頁補充 | 最新財報、股利、公司治理揭露 | P2 |
| 期貨 regime | 台指期基差、外資期貨部位、Put/Call | P2，需先取得歷史 bulk |

### 不可做的事

- 不自動化 TWSE／TAIFEX／MOPS 網站查詢頁或歷史下載頁。
- 不用最新快照假裝歷史序列。
- 不把 TAIFEX 最新一日部位當成 2013–2024 regime。
- 不在沒有逐筆 parity 的情況下把正式結果改成 OpenAPI 版本。

### 切換條件（未來若取得官方歷史 bulk）

1. 每日覆蓋 2013–2024，且欄位與頻率固定。
2. 可程式化、可續傳、授權明確。
3. 與 FinMind 在同一組股票、同一期間逐筆比對：
   - 日期、開高低收、成交量、還原價
   - 月營收、法人、估值
   - TAIEX 報酬指數
4. 差異有明確解釋（例如除權息調整方式），且不改變研究結論。
5. 通過後才建立 `data_sources.yaml` 的 primary／validation 角色，並另開新版本重跑。

## 8. 建議下一步

1. **不改主研究資料源**；正式版仍用 FinMind。
2. 在 `config/data_sources.yaml`（尚未建立）將來源分角色：
   - `finmind`：primary historical
   - `twse_openapi`：validation / universe metadata
   - `taifex_openapi`：optional / local only
3. 另開 P1 工作：用 TWSE `t187ap03_L` 與 `suspendListingCsvAndHtml` 補強 TWSE PIT 上市／下市日期；TPEx 仍需另尋官方清單。
4. TAIFEX 暫不進研究管線；若要做期貨 regime，先找可授權的每日歷史資料，並以獨立版本測試。
5. 每次使用 OpenAPI 資料時，頁面與報告需標示「資料來源：臺灣證券交易所 OpenAPI／臺灣期貨交易所 OpenAPI；OGDL 1.0；非投資建議」。

## 9. 重現指令

```bash
# Swagger／OAS
curl -s https://openapi.twse.com.tw/v1/swagger.json -o /tmp/twse_swagger.json
curl -s https://openapi.taifex.com.tw/swagger.json -o /tmp/taifex_swagger.json

# TWSE 最新快照
curl -s https://openapi.twse.com.tw/v1/exchangeReport/STOCK_DAY_ALL
curl -s https://openapi.twse.com.tw/v1/exchangeReport/BWIBBU_d
curl -s 'https://openapi.twse.com.tw/v1/exchangeReport/BWIBBU_d?date=20240102'
curl -s 'https://openapi.twse.com.tw/v1/exchangeReport/FMTQIK?date=20240102'
curl -s https://openapi.twse.com.tw/v1/indicesReport/MFI94U
curl -s https://openapi.twse.com.tw/v1/opendata/t187ap05_L
curl -s https://openapi.twse.com.tw/v1/opendata/t187ap03_L
curl -s https://openapi.twse.com.tw/v1/company/suspendListingCsvAndHtml

# TAIFEX 最新快照與滾動窗口
curl -s https://openapi.taifex.com.tw/v1/DailyMarketReportFut
curl -s 'https://openapi.taifex.com.tw/v1/DailyMarketReportFut?date=20240102'
curl -s https://openapi.taifex.com.tw/v1/MarketDataOfMajorInstitutionalTradersGeneralBytheDate
curl -s https://openapi.taifex.com.tw/v1/PutCallRatio
curl -s https://openapi.taifex.com.tw/v1/AnnualTradingVolume
curl -s https://openapi.taifex.com.tw/v1/va04
```

## 10. 附錄：判定依據

- Swagger 路徑與參數：TWSE 143 路徑／0 參數；TAIFEX 135 路徑／0 參數。
- 實測日期參數：`date`、`queryDate`、`start_date`／`end_date`、`year`／`month` 都被忽略，回傳最新資料。
- 實測端點日期範圍：見第 3.2、4.2 節。
- 官方網站歷史查詢頁不在 OpenAPI 範圍，依 `AGENTS.md` 不得自動化抓取。
- 本報告只記錄工程與專案判斷，不是法律意見；授權細節仍需依 data.gov.tw 與各機關條款確認。
