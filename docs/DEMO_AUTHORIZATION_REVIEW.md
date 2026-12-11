# Demo 授權複核（Tier 1，2026-12-11）

> 範圍：`reports/demo/pilot_v1_method/`（含 `stock_cards/`）與 8788 demo app。
> 性質：工程與專案管理檢查，**不是法律意見**；條款可能更新，對外展示前請重讀 `docs/DATA_TERMS.md`。

## 1. 結論

**有條件通過：可作為本機／限時 lease 的 Tier 1 demo，不可公開常駐。**
條件是：只呈現衍生結果、保留 FinMind 顯名、不得再散布原始資料、不得接上永久公開 tunnel，
並由使用者確認目前 FinMind 方案與非商業用途。

## 2. 實際檢查

| 檢查 | 結果 |
|---|---|
| `verify_bundle(reports/demo/pilot_v1_method)` | 通過；MANIFEST 22 個檔案雜湊一致 |
| 所有 bundle JSON 的禁用欄位掃描 | 0 個命中（`config/demo_forbidden_fields.yaml`） |
| 所有 bundle JSON 的禁用詞掃描 | 0 個命中（`config/forbidden_terms.yaml`） |
| 8788 路由 | `/`、`/report`、`/api/meta`、`/api/summary`、`/api/universe`、`/api/performance`、`/api/cases`、`/api/report`、`/api/stock_cards`、`/stock_cards/{code}`、`/stock_cards/{code}/json`、`/stock_cards/{code}/pdf`、`/healthz` |
| 原始序列路由（`ohlcv`、`prices`、`volume`、`institutional`、`flows`、`revenue_series`、`valuation`） | 0 個 |
| FastAPI `/docs`、`/redoc`、`/openapi.json` | 已關閉 |
| 研究卡 `as_of` | `2024-12-31`，與 `pilot_v1_method` 研究窗口一致 |
| 研究卡欄位掃描 | `field_scan: passed` |
| FinMind 顯名 | demo footer 與 bundle meta 均有「FinMind」 |
| 即時資料 | 無；bundle 為 frozen，demo 不呼叫外部 API |
| 寫入能力 | demo app 只讀；不 import ingest／寫入模組 |

## 3. 條款對照（`DATA_TERMS.md`）

- **非商業用途：** 求職作品屬非商業；不得用於收費服務或商業產品。
- **不得再散布原始資料／建立鏡像服務：** demo 只放衍生量，沒有原始價格、成交量、營收金額、法人張數序列。
- **即時資料：** 未使用。
- **分點資料：** 未使用。
- **顯名：** 已保留 FinMind 字樣；TAIEX／交易所來源在 meta 說明。
- **Tier 1：** bundle 只呈現研究結果、組合層級時序、宇宙元資料、每檔彙總統計與少量個案衍生量。

## 4. 殘餘風險

1. **FinMind 方案條款：** Free／Backer 卡片沒有授權段落；目前 Tier 1 衍生結果是預設路徑，
   但對外展示前仍應確認方案與非商業用途。若要用 Tier 2 原始序列，必須走 `DATA_TERMS.md` 的路徑 A／B。
2. **公開網路：** 8788 只能在管理者開啟限時 lease 後對外；不得設定常駐 cloudflared／tunnel。
3. **截圖與 PDF：** 本機完整報告含原始金額與張數，只能留在 Tier 0；對外只使用 `reports/demo/*` 與研究卡。
4. **資料日期：** demo 為 2024-12-31 研究窗口；不是即時行情，頁面已標示。
5. **第三方圖表套件：** Lightweight Charts 僅在本機個股頁；demo bundle 不使用。

## 5. 簽核

- 檢查人：OpenCode（自動化檢查）
- 使用者確認：待填
- 展示方式：限時 lease／本機 loopback
- 有效期限：每次 lease 重新確認
