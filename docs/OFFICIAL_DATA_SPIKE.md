# 官方資料來源查核（Spike）

> 查核日：2026-12-08  
> 目的：確認 TWSE／TPEx OpenAPI、data.gov.tw、MOPS 等官方來源的授權、歷史深度與可程式化存取方式，決定 formal v1 與 demo 的資料來源。  
> 本文件是工程與專案管理紀錄，不是法律意見。

## 1. 結論

1. **TWSE／TPEx OpenAPI 與 data.gov.tw 資源屬 OGDL 1.0 授權範圍**，可在遵守顯名義務下重製、散布、改作與再授權。
2. **但 OpenAPI 多數是「最新快照」**；本次實測的日行情、估值、指數、月營收等資源都沒有 2013–2024 的完整歷史 bulk archive。TAIFEX OpenAPI 的期貨日行情、三大法人與大額交易人同樣只有最新交易日，不能回補 2013–2024 日期貨序列。
3. **TWSE／TPEx 網站查詢頁、歷史頁與 MOPS 網站頁不屬於 OpenAPI 授權範圍**；網站條款限制未經同意的自動化擷取，不能當 bulk 歷史資料源。
4. `twstock`、`tw_stocker` 等開源專案的**程式碼授權不等於資料授權**；其抓取來源仍是網站頁面者，不應作為 demo/public 的資料來源。
5. `stock-strategies-only` 是策略研究專案，不是資料源。
6. **官方資料目前不能單獨支撐 2013–2024 的歷史回測**；formal v1 仍需 FinMind 或其他已授權歷史資料，或另行取得官方歷史 bulk 授權。
7. **Demo 只可使用沒有授權問題的已生成報告**；完整與原始資料留在 MBP 本機，且只在管理者 Google 登入後顯示。
8. **管理者預設 allowlist：`solo4study@gmail.com`**；demo 訪客不是管理者，不能取得完整資料。

## 2. 授權查核

### TWSE／TPEx OpenAPI

- TWSE OpenAPI 入口：https://openapi.twse.com.tw/
- TWSE OpenAPI Swagger：https://openapi.twse.com.tw/v1/swagger.json
- TPEx OpenAPI 入口：https://www.tpex.org.tw/openapi/
- TPEx OpenAPI Swagger：https://www.tpex.org.tw/openapi/swagger.json
- 授權：政府資料開放授權條款第 1 版（OGDL 1.0）
  - https://data.gov.tw/license
- 義務：依條款附件做顯名聲明；不得誤導為官方背書。

### TWSE／TPEx 網站頁面

- TWSE 網站使用條款與 TPEx 網站使用條款都限制未經同意的自動化下載／爬取。
- 例外：已釋出到 data.gov.tw／OpenAPI 的資料。
- 因此：
  - 可用：OpenAPI、data.gov.tw 提供的 CSV／資料集。
  - 不可直接用於 bulk：TWSE `exchangeReport`／歷史查詢頁、TPEx 網頁查詢頁、MOPS 網頁查詢，除非已確認授權或手動人工核對。
- 手動抽查官方頁面可以作為資料品質驗證，但不得成為程式化資料管線。

### 第三方／開源

- `voidful/tw_stocker`：開源整理與抓取工具；資料授權取決於上游，不能只看 repo license。
- `mlouielu/twstock`：程式庫；資料來自 TWSE/TPEx/MOPS 頁面者仍受上游條款限制。
- `stock-strategies-only`：策略研究，不是資料源。
- 結論：**不作為 demo/public 的資料授權依據**；可用來參考程式結構與資料格式。

## 3. 實測結果

### TWSE OpenAPI

- Swagger 共 143 個路徑。
- 本次抽查的市場端點（`STOCK_DAY_ALL`、`MI_INDEX`、`BWIBBU_ALL`、`TWT48U_ALL` 等）**沒有 date 參數**。
- `STOCK_DAY_ALL` 回傳當日快照：`Date=1151207`（民國 115-12-07）。
- `MI_INDEX` 回傳當日大盤統計：`1151207`。
- `BWIBBU_ALL` 回傳當日 PBR／PER／殖利率：`1151207`。
- TPEx `tpex_mainboard_peratio_analysis` 回傳上櫃當日 PER／PBR／殖利率：`1151209`；`tpex_mainboard_daily_close_quotes` 為上櫃日行情快照。
- 這些端點無法直接回補 2013–2024 歷史。

### TPEx OpenAPI

- Swagger 共 225 個路徑。
- `tpex_mainboard_daily_close_quotes` 回傳 13,734 筆當日行情：`Date=1151207`。
- 同樣是每日快照，不能直接回補歷史。

### TAIFEX OpenAPI

- 入口：https://openapi.taifex.com.tw/
- OAS：https://openapi.taifex.com.tw/swagger.json
- 共 135 個路徑、0 個參數。
- `DailyMarketReportFut` 只回 `20261207` 單日；`MarketDataOfMajorInstitutionalTradersGeneralBytheDate` 只有 3 列當日資料；`OpenInterestOfLargeTradersFutures` 只有當日。
- 滾動窗口：`PutCallRatio` 21 日、`TimeAndSalesData` 3 日、`DailyForeignExchangeRates` 26 日。
- 聚合資料：`AnnualTradingVolume` 1998–2025、`va04` 2018-08–2026-11。
- 實測 `?date=`、`?start_date=`、`?year=` 等參數都被忽略，回傳最新資料。
- 因此不能回補 2013–2024 日期貨日行情、每日法人部位或每日 regime。
- 授權：入口只連結期交所網站使用條款；部分資料集在 data.gov.tw 以 OGDL 1.0 釋出並標示同一 OAS 端點，使用前需逐端點核對。
- 完整評估：`docs/OPENAPI_EVALUATION.md`。

### data.gov.tw 個股日成交（資料集 11549）

- 頁面：https://data.gov.tw/dataset/11549
- 授權：OGDL 1.0。
- CSV 資源：`https://www.twse.com.tw/exchangeReport/STOCK_DAY_ALL?response=open_data`
- 內容為最新交易日全市場快照，不是 2013–2024 歷史 archive。

### data.gov.tw 上市公司每月營業收入（資料集 18420）

- 頁面：https://data.gov.tw/dataset/18420
- 授權：OGDL 1.0。
- CSV 資源：`https://mopsfin.twse.com.tw/opendata/t187ap05_L.csv`
- 實測 2026-12-08 回傳 1,092 列，資料年月 `11510`（2026-10），只有最新月，沒有 2013–2024 歷史，也沒有逐檔公告日。
- **不能直接取代 FinMind 的歷史月營收與公告日。**

### data.gov.tw 發行量加權股價報酬指數（資料集 11871）

- 頁面：https://data.gov.tw/dataset/11871
- 授權：OGDL 1.0。
- CSV 資源：`https://www.twse.com.tw/indicesReport/MFI94U?response=open_data`
- 實測只有 5 個最近交易日（`1151201`–`1151207`），不是長期歷史。
- **不能直接作為 2013–2024 的 TAIEX 報酬指數基準。**

### FinMind：TAIEX 報酬指數（對照組，非官方來源）

- 資料集：`TaiwanStockTotalReturnIndex`，`data_id=TAIEX`。
- 實測請求：`start_date=2013-01-01`、`end_date=2024-12-31`。
- 回傳 2,933 筆日資料（`2013-01-02` 至 `2024-12-31`），**歷史完整**。
- 授權依 FinMind 條款與 `DATA_TERMS.md`；可用於研究與 Tier 1 基準統計，需顯名「FinMind」。
- 因此 D4／Q25 的資料源已可確定：**基準改用 FinMind `TaiwanStockTotalReturnIndex`**，不需要等官方歷史 bulk。
- 注意：這是「報酬指數」（含股利再投資），與官方僅近期的 CSV 不同；報告需標示基準名稱與期間。

### MOPS

- 月營收、財報、重大訊息多為網站查詢介面。
- 是否有可程式化的官方 bulk 管道、歷史深度與公告日欄位，仍需個別查證（Q28/Q29/Q31）。
- 目前不假設 MOPS 網站可自動化爬取。

## 4. 對本專案的影響

| 用途 | 官方資料 | FinMind | 結論 |
|---|---|---|---|
| 2013–2024 歷史回測 | 目前 OpenAPI/資料集不足 | 有歷史，但受條款 | 保持 FinMind 主線；官方資料只能做驗證／補強 |
| Formal v1 完整宇宙 | 需另尋官方歷史 bulk 或授權 | 需分批抓取 | 先做 D2/D5 來源決策 |
| TAIEX 報酬指數基準 | 目前只有近期 | `TaiwanStockTotalReturnIndex` 2013–2024 完整（實測 2,933 筆） | D4 改用 FinMind 報酬指數，Stage 2 實作 |
| Demo 技術面／基本面原始序列 | OGDL 可用者需確認歷史與欄位 | Tier 2 | 預設不進 demo |
| Demo 量化衍生報告 | 可用已授權資料 | Tier 1 可行 | 只放無授權問題的報告 |
| 本機完整報告 | 可用 FinMind + 官方 | Tier 0 | 只限管理者登入後顯示 |

## 5. 存取政策（本次確認）

- **MBP 本機 8787**：完整資料、原始線圖、技術分析、基本面明細、報告生成。
  - Google 登入，allowlist 預設只有 `solo4study@gmail.com`。
  - 不接 Cloudflare Tunnel。
- **Demo 8788**：只讀取已生成、已凍結、已確認無授權問題的報告 bundle。
  - 不讀 `data/clean`、不生成、不寫入、不載入外部 API 金鑰。
  - 只顯示處理後資訊；原始序列與有授權疑問的資料不得出現。
  - 管理者可限時開啟／關閉。
- **每一份 demo 報告**必須標示：
  - 資料來源（例如 TWSE OpenAPI、FinMind）
  - 授權與顯名
  - 資料日期／as-of
  - 非投資建議
- 任何無法確認授權的資料：留在本機；不得進 demo。

## 6. 後續動作

1. 以本文件更新 `docs/DATA_TERMS.md`、`docs/open_questions.md` Q31、`AGENTS.md`；完整歷史深度評估見 `docs/OPENAPI_EVALUATION.md`。
2. 建立 `config/data_sources.yaml` 與來源 whitelist，將官方 OpenAPI、data.gov.tw、FinMind 分開記錄。
3. 查核 D2、Q28、Q29、Q31 的歷史深度與公告日；未確認前不替換主研究資料源。D4 已確認可用 FinMind 報酬指數。
4. Formal v1 若要純官方歷史資料，先取得可驗證的歷史 bulk 授權；否則保留 FinMind／已授權資料。
5. Demo 報告只使用已確認授權的欄位與來源；管理員完整報告留在 MBP。

## 7. 查核指令（可重現）

```bash
# TWSE OpenAPI 當日快照
curl -s https://openapi.twse.com.tw/v1/exchangeReport/STOCK_DAY_ALL
curl -s https://openapi.twse.com.tw/v1/exchangeReport/BWIBBU_ALL
curl -s https://openapi.twse.com.tw/v1/exchangeReport/MI_INDEX

# TPEx OpenAPI 當日行情
curl -s https://www.tpex.org.tw/openapi/v1/tpex_mainboard_daily_close_quotes

# data.gov.tw CSV 資源
curl -s https://mopsfin.twse.com.tw/opendata/t187ap05_L.csv
curl -s https://www.twse.com.tw/indicesReport/MFI94U?response=open_data

# FinMind TAIEX 報酬指數（對照；需依 FinMind 條款顯名）
curl -s "https://api.finmindtrade.com/api/v4/data?dataset=TaiwanStockTotalReturnIndex&data_id=TAIEX&start_date=2013-01-01&end_date=2024-12-31"
```
