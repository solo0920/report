# 開放問題（Open Questions）

依 `AGENTS.md` 規則 11：資料欄位、公告日、除權息處理或研究設計有疑問時，先記錄於此，
不要自行假設後悄悄繼續。**狀態 `DEFAULT` 表示已暫採預設值；`RESOLVED` 表示已寫入
config 或程式；`OPEN` 表示尚未決策。**

> 本檔已對照 `docs/TASKS.md` 的 D1–D6 與 SPEC v3；舊版 Q2/Q3 曾使用「D2/D3」標籤，
> 與新 TASKS 的 D2（宇宙來源）、D3（公告日來源）衝突，已移除舊標籤，對照見下表。
> 官方資料查核與存取政策見 `docs/OFFICIAL_DATA_SPIKE.md`、`docs/DATA_TERMS.md`。

| 編號 | 問題 | 狀態 | 目前處理 |
|---|---|---|---|
| Q1 | Pilot 資料來源（原 D1） | RESOLVED | FinMind API v4 免費層逐檔抓取；主版本採保守次月 11 日 |
| Q2 | 60 日均成交金額門檻 | RESOLVED | `liquidity.min_adv_twd = 30,000,000` |
| Q3 | 滑價、手續費與稅 | RESOLVED | 手續費 0.1425%×0.6（最低 20）、證交稅 0.3%、ADV 45／30／20／10 bps |
| Q4 | 協作方式（D6） | OPEN | 目前以單人專案建立 |
| Q5 | `sigma_floor` | RESOLVED | 0.10（10 個百分點） |
| Q6 | 基期營收過低門檻 | RESOLVED | 5,000 萬 TWD；負值一律剔除 |
| Q7 | σ_12m 是否包含當月？ | DEFAULT | 不含當月，使用 t-12…t-1 |
| Q8 | 期望值缺值處理 | DEFAULT | 要求前 3 個月 YoY 皆非缺值 |
| Q9 | 標準差自由度 | DEFAULT | `ddof=1` |
| Q10 | Pilot 實際公告日缺漏 | RESOLVED | 資料源無公告日，主版本直接採保守版本；不混用兩種日期 |
| Q11 | 固定 20 日持有與 cohort 重疊 | RESOLVED | `pilot_v1_method` 改為持有至下次再平衡日開盤；相鄰 cohort 不重疊；R6 保留固定 60 日 |
| Q12 | R7 定義 | RESOLVED | SPEC v3 定義為「流動性門檻加倍」；`pilot_v1_method` 已實作（60M TWD） |
| Q13 | `delisting_date` 語意 | DEFAULT | 下市日（當日起不可交易）；pilot 以最後行情日 +1 近似 |
| Q14 | 分環境精確起訖 | DEFAULT | 暫以 2018／2020／2022 全年為窗 |
| Q15 | 開盤鎖漲停判定 | DEFAULT | 以開盤價 ≥ 前一日收盤 × 1.095 近似；正式版需用資料源旗標 |
| Q16 | 財務資料 point-in-time | RESOLVED | 無完整歷史淨值；pilot 以 FinMind PBR 倒數作 B/P，滑價改 ADV 分級 |
| Q17 | 每月最少檔數 | DEFAULT | 20 |
| Q18 | polars 或 pandas？ | RESOLVED | pandas |
| Q19 | 文件位置 | RESOLVED | `SPEC/TASKS/WEB_SPEC/DATA_SOURCES` 留在 `docs/`；`AGENTS.md` 在根目錄 |
| Q20 | 專案套件名稱 | RESOLVED | `tw-surp-flow` |
| Q21 | 縮尾是否使用進場後才公開的資料 | DEFAULT | 已加 PIT winsorization helper 與測試；Pilot 無公告日時假設依法定期限；R5 實際日期版仍需逐檔 entry |
| Q22 | Pilot 選擇偏誤與正式版宇宙來源（D2） | OPEN | Pilot 以 2026 市值／產業挑選；正式版需 point-in-time TWSE+TPEx 完整上市櫃＋下市櫃 |
| Q23 | 多空報酬口徑 | RESOLVED | 主口徑 50/50（gross 100%），同時報告 100/100；成本扣兩腿 |
| Q24 | 公告後 1 日籌碼定義 | RESOLVED | 使用進場日當日買賣超／成交量 |
| Q25 | 市場基準（D4） | RESOLVED | `pilot_v1_method` 使用 FinMind `TaiwanStockTotalReturnIndex`（TAIEX）；樣本等權保留對照 |
| Q26 | 正式版實際公告日來源（D3） | OPEN | FinMind 無可用公告時間；需 MOPS 或其他來源；R5 暫 N/A；不得假設可爬網站（Q31） |
| Q27 | 完整宇宙抓取策略（D5） | OPEN | 免費層限流；需決定付費、分批排程與快取策略 |
| Q28 | 新聞與公開資訊觀測站重大訊息可得性 | OPEN | 先實測 FinMind 免費層與官方合法管道，再決定是否做 UI；不得爬網站 |
| Q29 | 財報資料是否有可驗證公告日 | OPEN | FinMind 三大報表可用但只有期別；2025–2026 已接入 holdout 描述性顯示（`financials_holdout.py`），公告日仍未逐檔驗證，不用於回測 |
| Q30 | FinMind 贊助頁條款核對與展示範圍詢問 | OPEN | 使用者處理；見 DATA_TERMS 第 7、8 節 |
| Q31 | TWSE／TPEx／TAIFEX OpenAPI 與 MOPS 官方資料管道與條款 | OPEN | TWSE／TPEx OpenAPI 與 data.gov.tw 為 OGDL 1.0；TAIFEX 需逐端點核對；TWTAUU 減資參考價頁禁止自動化下載，但可手動 CSV 核對；歷史 bulk 不足 |
| Q32 | FinMind 維護時段（週日 00:00–03:00）時區 | OPEN | 確認前抓取排程避開兩個時區 |
| Q33 | Named Tunnel 所需網域（第二階段） | OPEN | 選做；Quick Tunnel 訪客用 allowed-mail |
| Q34 | Demo 報告可公開欄位白名單 | DEFAULT | 只放 Tier 1／已授權來源的處理後資訊；原始序列與金額留在本機 |
| Q35 | 管理者 Google OAuth 與 session | RESOLVED | `src/web/auth.py`；Authorization Code + PKCE + state；allowlist 預設 `solo4study@gmail.com`；7 天 session 持久化於 `.run/sessions.json`（只存 token 雜湊） |
| Q36 | R3 1–2 月合併方法 | RESOLVED | Jan+Feb 營收合併為 2 月觀察，移除 1 月；11 期年度網格、lag=11、σ window=11、年化 11 期 |
| Q37 | Holm／BH 檢定家族 | RESOLVED | factor（SURP、外資／投信、交乘）與 robustness（R1/R2/R4/R6）各自校正；p 值用常態近似 |
| Q38 | 完整宇宙還原價與減資／分割 | OPEN | Pilot 與 306 檔快取已套用；1529 漏抓已補；177 筆 open flags；TWTAUU 可手動 CSV 核對，但不得自動化；2,218 檔候選仍待抓取 |
| Q39 | 歷史市值／自由流通股數來源 | DEFAULT | 總市值用 `NumberOfSharesIssued × 未還原收盤`；209 檔中 184 檔有股數；free float 仍缺 |
| Q41 | TPEx 公司成立日／掛牌日官方來源 | OPEN | TWSE `t187ap03_L` 已覆蓋上市公司；TPEx 尚無對應快取，報告顯示「未知（待官方來源）」，不以行情起日代替 |
| Q42 | 凍結個股報告與對外 demo 的授權 | OPEN | 對外展示前先查 `DATA_TERMS.md`；FinMind 原始序列不得再散布；只放已凍結、已授權的衍生報告 bundle |

## TASKS D1–D6 ↔ Open Questions 對照

| TASKS | Open Question | 合併方式 |
|---|---|---|
| D1 資料來源 | Q1 | 直接合併；Q1 已解決 Pilot 來源 |
| D2 正式版宇宙來源 | Q22 | 合併進 Q22；Q22 同時保留 Pilot 限制 |
| D3 實際公告日來源 | Q26 | 新增；與 Q1 的 Pilot 決策分開 |
| D4 基準 | Q25 | 直接合併；Q25 已含基準選擇 |
| D5 完整宇宙抓取策略 | Q27 | 新增；不與 Q22 的宇宙定義混在一起 |
| D6 協作範圍 | Q4 | 直接合併；Q4 原本就是協作問題 |

## 已完成的關鍵決策

### Q1 Pilot 資料來源
- FinMind API v4 免費層，逐檔抓取日行情、月營收、法人、股利結果與 PBR。
- 宇宙固定在 `config/pilot_universe.csv`：84 檔現行 TWSE + 13 檔歷史下市股。
- 月營收資料沒有可驗證的逐檔公告日，因此依 SPEC v3 主版本採「次月 10 日之後的下一個交易日開盤」的保守版本；Pilot 實作等價於次月 11 日或之後第一個交易日。

### Q2／Q3 交易假設
- 流動性門檻：60 日均成交金額 ≥ 3,000 萬 TWD。
- 成本：手續費 0.1425% × 0.6、最低 20 元、證交稅 0.3% 賣出、ADV 分級滑價 45／30／20／10 bps（單邊）。
- 歷史總市值可用 FinMind 發行股數 × 未還原收盤自算；自由流通股數仍缺。Pilot 目前仍以 60 日 ADV 分級替代市值分級，報告與網站均已揭露。

### Q5／Q6 SURP 參數
- σ_floor = 0.10；基期營收 < 5,000 萬 TWD 或 ≤ 0 一律剔除。
- 兩個值都在看結果前寫入 config，後續不得因結果調整。

### Q23 多空口徑
- 主要口徑：Q5 50% + Q1 空 50%，gross exposure 100%，與純多同樣使用滿資本。
- 同時報告 100/100 口徑（gross exposure 200%）。
- 成本對多空兩腿各自扣一次。

### Q26 實際公告日實測（2026-12-08）
- 檢視全部 97 檔 `TaiwanStockMonthRevenue` 原始快取，共 15,910 列。
- `create_time` **全部為空**；`date` **全部為次月 1 日**，不是逐檔公告日。
- 因此 FinMind 月營收表無法支援 R5 的實際公告日版本；Pilot R5 標 **N/A**。
- 正式版若要 R5，需另外接入 MOPS 公告日或可驗證的逐檔公告時間；否則 R5 保持 N/A，不得用主版本充數。
- 不得假設可自動化爬 TWSE／TPEx／MOPS 網站；資料管道與條款見 Q31、`DATA_TERMS` 第 2、3 節。

## 尚未完成（正式版前必須處理）

### Q4 協作方式
目前假設單人；若兩人共用，依 `AGENTS.md` 的共用／獨立範圍與 PR review 規則執行。

### Q22 完整宇宙（D2）
Pilot 只有 97 檔，且以 2026 年市值／產業與現行清單挑選，再回測 2013–2024；
這會產生選擇與前視偏誤，不只是生存者偏誤。正式版必須：
1. 取得完整上市櫃與歷史下市清單；
2. 對所有股票抓取至少 2011 年以來的營收與價格；
3. 以歷史當時可得的宇宙重新執行流動性與存活篩選；
4. 不以現行市值、現行清單或「目前仍上市」作為回測宇宙條件。
5. 與 Pilot v0 並列比較，量化宇宙選擇偏誤。
6. 不得假設可自動化爬 TWSE／TPEx 網站；只能使用 OpenAPI、data.gov.tw 或已確認授權管道（Q31）。

### Q25 市場基準（D4）
`pilot_v1_method` 已改用 **FinMind `TaiwanStockTotalReturnIndex`（`data_id=TAIEX`）** 作市場基準：
- 2013-01-02 至 2024-12-31 共 2,933 筆，歷史完整；clean 表為 `data/clean/benchmark_index.parquet`。
- 這是含股利再投資的報酬指數；組合為 open-to-open、指數為 close-to-close，報告已揭露 alignment 差異。
- 樣本等權（`universe_net`）保留作對照；Q5 同時報告對 TAIEX 與對樣本等權的 alpha。
- 官方 OpenAPI 只有近期資料，不作長期基準。
- 若之後改用 0050 還原價，需另做資料源與授權查核。

### Q27 完整宇宙抓取策略（D5）
FinMind 免費層有 requests/hour 限制。需決定：
1. 是否使用付費層／sponsor；
2. 分批抓取的排程、優先順序與進度保存；
3. 失敗重試與資料版本標記；
4. 抓取期間如何避免部分資料造成結果漂移。

**2026-12-08 實測：** 第一批 200 檔在新增 61 檔後遇到 HTTP 402，耗時約 3.5 分鐘；累計 183／2,218。以每檔 5 個資料集估算，限額約 300 次請求／小時，剩餘約 10,175 次請求，需分 30+ 批、約 34 小時。排程應以 50–60 檔為單位，遇 402 立即停止並記錄，下一小時或隔日續傳；不應用睡眠硬重試。已建立 `--fetch-only` 與每小時 automation（`scripts/fetch_full_hourly.sh`），每批只抓新檔，最後再一次性重建 clean tables。

### Q29 財報公告日（2026-12-08）
- FinMind `TaiwanStockFinancialStatements`、`TaiwanStockBalanceSheet`、
  `TaiwanStockCashFlowsStatement` 免費層可用，但只有期別 `date`，沒有逐檔公告日。
- 個股頁「財務分析」只作描述性揭露，明確標示公告日未確認，不用於回測或訊號。
- 若未來要做 PIT 財報因子，需先取得可驗證公告日；在此之前不把期別結束日當公開日。

### Q31 官方資料查核（2026-12-08）
- TWSE／TPEx OpenAPI、data.gov.tw 資料集為 **OGDL 1.0**，可使用與改作，需依條款顯名。
- 實測 OpenAPI／data.gov.tw 多為**最新快照**：日行情、估值、大盤、月營收、TAIEX 報酬指數都沒有 2013–2024 完整歷史。
- **TAIFEX OpenAPI**：135 個路徑、0 個參數；期貨／選擇權日行情、三大法人、大額交易人都只有最新交易日；Put/Call 21 日、tick 3 日、匯率 26 日；年成交量 1998–2025、月平均成交金額 2018-08–2026-11（聚合）。**不能回補 2013–2024 日期貨日序列。**
- TAIFEX OpenAPI 入口只連結期交所網站使用條款；部分資料集在 data.gov.tw 以 OGDL 1.0 釋出並標示同一 OAS 端點。使用前需逐端點核對，未確認前只放本機。
- TWSE／TPEx／TAIFEX／MOPS **網站查詢頁**受網站條款限制，不得自動化 bulk 抓取；只能作人工核對。
- `twstock`、`tw_stocker` 的程式碼授權不等於資料授權；不得作為 demo/public 來源。
- 決策 D7：**不切換主要資料源**；FinMind 維持 2013–2024 主線，OpenAPI 只作最新快照驗證、TWSE 上市／下市 metadata 補強與未來期貨 regime。
- 詳細實測：`docs/OFFICIAL_DATA_SPIKE.md`、`docs/OPENAPI_EVALUATION.md`。
- 結論：官方資料可用於 demo 的合規來源與本機核對，但**不足以單獨重建歷史回測**；正式版仍需 FinMind 或已授權歷史 bulk 資料。

### Q34 Demo 報告欄位白名單
目前預設僅允許：
- 股票代號／名稱／產業／狀態、宇宙入選原因
- Q5 入選月數、平均 SURP、Q5 貢獻
- SURP / YoY 等衍生指標、事件後相對超額
- 事件日期與來源標示
不允許：
- K 線、成交量、均線、KD、RSI、MACD
- 月營收金額、PBR/PER 序列、法人張數
- 進出場價格、ADV 等原始數值
此白名單需經 `docs/DATA_TERMS.md` Tier 1 與 `docs/DEMO_MODE_SPEC.md` 測試確認。

### Q35 管理者 Google OAuth（2026-12-08）
- 實作：`src/web/auth.py`，標準函式庫，不新增第三方認證套件。
- 流程：Authorization Code + PKCE（S256）+ state；state 同時存在伺服器記憶體與 HttpOnly cookie。
- Allowlist：`config/main.yaml` 的 `auth.admin_emails`，預設只有 `solo4study@gmail.com`。
- Session：伺服器端隨機 token，cookie `HttpOnly`、`SameSite=Lax`；預設 7 天，持久化於 `.run/sessions.json`（只存 token 雜湊、權限 600），重啟不需重新登入。
- Fail closed：缺少 `GOOGLE_OAUTH_CLIENT_ID`／`GOOGLE_OAUTH_CLIENT_SECRET` 時只顯示設定頁，不提供繞過。
- 門禁：未登入的 `/api/*` 回 401；頁面與 `/reports/*` 導向 `/login`。
- 未登入者不得取得完整資料；Demo 8788 仍只讀 Tier 1 報告，兩者分開。
- 待辦：Demo 限時 lease（不是本項）。

### Q36 R3 1–2 月合併（2026-12-08）
- 將每年 1 月與 2 月營收合併為單一「2 月」觀察，移除 1 月列。
- 合併營收只有在 2 月營收公告後才可得，因此訊號月為 2 月，進場為 3 月 11 日後的下一個交易日。
- 為維持年度對齊，R3 使用 11 期年度網格：`yoy_lag_months=11`、`sigma_window=11`、年化期數 11。
- `announce_date` 取 1、2 月較晚者；主版本仍無逐檔公告日，R5 另標 N/A。

### Q37 Holm／BH 檢定家族（2026-12-08）
- factor 家族：SURP（+ controls）、外資 pre20、投信 pre20、SURP × 外資、SURP × 投信。
- robustness 家族：R1、R2、R4、R6、R8；R5 為 N/A、R7 另列、R8 若與主版本相同則排除。
- p 值以常態近似（雙尾）；Holm 與 BH 分別在家族內校正，並同時輸出兩者。
- 這是保守但可重現的設計；更嚴格的推論仍需 bootstrap／White reality check。

### Q38 還原價與減資／分割（2026-12-09）
- 2408 在 2014-09-09 的 `close_adj` 報酬 +832.10%，已確認是發行股數由 239.6 億降至 23.98 億造成的機械性跳空，不是真實報酬。
- `_adjust_prices()` 只處理 `TaiwanStockDividendResult`，沒有處理減資、分割或股數變動。
- 目前 `data/clean_full` 183 檔中有 144 筆 >11% 異常報酬、分布 62 檔；只有 3 筆在除權息事件附近，其餘多為疑似未調整的企業行動或資料異常。
- 修正前，`close_adj` 不可直接用於 Beta、動能、波動、風險歸因或 Barra-style／Ledoit-Wolf。
- 1566 的 `TaiwanStockShareholding` 抽測為 0 筆，但行情、營收、股利、PER、法人存在；原因待查，不可推估補值。
- 詳細清單與根因：`docs/PRICE_ADJUSTMENT_REVIEW.md`。
- **2026-12-09 進度：** Pilot 97 檔與 `clean_full` 209 檔已用公司行動事件表重建；2408 事件日報酬由 +832.10% 降為 -6.71%；Pilot >11% 異常由 28 筆／21 檔降至 5 筆／4 檔；29 筆減資事件 0 筆殘留 >11% 跳空。`pilot_v1_method` 未覆寫。

### Q39 歷史市值／自由流通股數（2026-12-09 修訂）
- **總市值可自算**：FinMind `TaiwanStockShareholding` 提供逐日 `NumberOfSharesIssued`；以「未還原收盤價 × 發行股數」計算。
- 抽測 18 檔（上市／上櫃／下市／減資）中 17 檔有資料；上市櫃從掛牌日起、下市股到最後交易日。1566 抽測空白，正式版仍需全市場覆蓋率檢查。
- 2408 在 2014-09-04 的發行股數由約 239.6 億降至 23.98 億，對應大幅減資，也解釋品質報告的 +832% 跳空。
- **自由流通股數仍缺**：第一版用總市值，標示「total market cap, not free-float adjusted」；free-float 調整第二階段再做。
- 需新增 `close_raw`（目前 clean 只存 `close_adj`）與 `shares_issued`，並處理股數異動日、`RecentlyDeclareDate=0`、減資／分割。
- 不需要為總市值購買 Backer；D13 轉為評估 free-float 或其他授權資料，而不是市值本身。

### Q11 持有期與重疊（階段 2）
`pilot_v1_method` 已改為「持有至下次再平衡日開盤」：
- M 月訊號在 M+1 月 11 日後進場，持有至 M+2 月 11 日後的下一次再平衡開盤。
- 相鄰 cohort 不重疊；R6 仍以固定 60 日重疊部位作對照。
- 最後一個 cohort 因缺下一次再平衡日不評價。

### Q12 R7 重定義（階段 2）
SPEC v3 的 R7 為「流動性門檻加倍」，不是舊版的「不重疊報酬」。
`pilot_v1_method` 已將 60 日均 ADV 門檻由 30M 提高到 60M TWD 並列為 R7。

### Q21 縮尾 PIT（已加測試，仍需正式資料）
- 實作：`src/signals/surp.py` 的 `_known_by_uniform_entry` 與 `winsorize_by_month`。
- 測試：`tests/test_surp.py` 驗證晚於進場日公告的極端值不會進入其他股票的縮尾橫斷面，且該事件 SURP 為 NaN。
- 限制：Pilot 的 `announce_date` 全為空，程式假設「依法定期限已公告」；若正式資料有晚報／更正，必須使用實際公告日才能完全驗證。
- R5 實際公告日版本需逐檔 entry date，不能用統一 11 日 cutoff。

### Q40 個股報告產生器的資料邊界（2026-12-10）
- 報告只彙編本機已授權資料，不新增外部抓取；未登入、未知股票、未知章節都會被拒絕。
- 策略章節只列 pilot 97 檔等權組合層級的歷史排名，不是本檔個股績效；本檔只顯示訊號日期與持有狀態。
- 產業鏈章節目前只有同產業比較；授權資料沒有可驗證的上下游對照表，報告明確標示缺口，不推論供應鏈關係。
- 量化觀察由規則化描述統計產生，不含管理層訪談、訂單能見度、競爭格局或法規變化；估值百分位只作位置描述，不推論便宜／貴或機會／威脅。
- 2025–2026 僅作描述性顯示，不進入研究特徵、模型或 holdout 驗證。
- HTML 預覽與 HTML 匯出都使用同一份 renderer，圖表以 base64 內嵌；預覽端點是 inline，不寫入檔案。PowerPoint 使用 python-pptx，長章節自動分頁。JSON 只輸出結構化內容與圖表中介資料，不含 PNG，適合程式再利用。

### Q41 模型頁實際代入示例的邊界（2026-12-10）
- 示例用報告最後一個月（目前 2024-12）與等權組合，和 walk-forward 的主要檢定一致；不是使用者實際持有的組合。
- 換成市值權重或主動權重時，只需換 w；X、F、D 不變。頁面已明示這點。
- JSON 數值四捨五入到 8 位小數；矩陣方向在產生時以 `wᵀXFXᵀw` 重算比對，不一致會失敗。
- 示例只供理解模型與驗算，不代表模型已通過驗收；`data_ready`／`model_validated` 仍為 false。
- 示例檔由 `src/risk/worked_example.py` 重算；API 只讀檔，不在請求中重跑模型。

## 資料與程式上的已知限制
- 上市日以第一筆行情日近似；下市日以最後一筆行情日 + 1 天近似。
- 還原價使用 FinMind 股利結果的 before/after price 比例；未捕捉的減資或特殊企業行動可能留下跳空；持有窗含 >11% 還原價跳空的事件會剔除。
- 漲停以開盤價相對前收的 9.5% 門檻近似，不是交易所正式旗標。
- 完整宇宙目前 183 檔中有 144 筆還原後 |日報酬| > 11%、分布 62 檔；2408 的 +832% 已確認為未處理減資，其餘待逐檔確認（Q38）。
- 個股覆盤只根據量化資料，沒有新聞、法說會或財報附註，因此不宣稱基本面因果。
- R3（1–2 月合併）已實作；R5 因無公告日標 N/A；R7 已重定義為流動性門檻加倍。
- 多重檢定（Holm／BH）已實作於 `pilot_v1_method`。
- 單檔績效不得出現在個股探索頁；探索區資料不得進入研究管線。
