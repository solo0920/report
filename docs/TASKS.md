# TASKS.md（對應 SPEC v3）

狀態：`[ ]` 未開始　`[~]` 進行中　`[x]` 完成　`[-]` 取消／N/A

## 決策項目

| 編號 | 決策 | 狀態 | 備註 |
|---|---|---|---|
| D1 | 資料來源 | **已決** | Pilot 用 FinMind 免費層；無逐檔公告日，主版本採次月 11 日 |
| D2 | 正式版宇宙清單來源（TWSE／TPEx 歷史上市櫃與下市櫃） | **部分** | 候選清單 `config/full_universe_candidates.csv` 已建立；point-in-time 過濾待做 |
| D3 | 實際公告日來源 | OPEN | FinMind 已實測無可用公告時間；需 MOPS 等來源；R5 暫 N/A |
| D4 | 基準：TAIEX 報酬指數或 0050 還原價 | **已決** | 使用 FinMind `TaiwanStockTotalReturnIndex`（TAIEX）；`pilot_v1_method` 已實作 |
| D5 | 完整宇宙抓取的付費或分批策略 | OPEN | 免費層頻率限制，需多日分批 |
| D6 | 協作範圍（一人或兩人） | OPEN | 規則見 AGENTS.md |
| D7 | 主要資料源是否改官方 OpenAPI | **已決** | **不改**；TWSE／TAIFEX OpenAPI 無 2013–2024 歷史日資料；FinMind 維持 primary，OpenAPI 作驗證／宇宙 metadata，詳見 `docs/OPENAPI_EVALUATION.md` |
| D8 | Barra-style 多因子風險模型 | **原型已實作；驗收未通過** | reduced model、snapshot、Pipeline 日誌已接入；complete snapshot 306 檔、排除 flags 後 bias 1.219，`data_ready`／`model_validated` 皆 false，暫不可上線 |

## 未完成工作總覽（2026-12-08）

> 分成三條線：**正式研究**（能否成為正式版）、**展示**（能否給外部看）、**加分項**。
> Rust 已決定暫緩，不列入近期排程。

| 優先 | 工作 | 為什麼重要 | 依賴 | 估時 |
|---|---|---|---|---|
| P0 | 完整宇宙分批抓取（目前 183／2,218） | 正式版唯一的硬阻塞 | FinMind 額度 | 2026-12-08 實測：新增 61 檔後 HTTP 402；剩餘約 10,175 次請求，免費層約 300 次／小時，估 30+ 批、約 34 小時；已建每小時 automation |
| P0 | Point-in-time 上市／下市日期補齊 | 規則 3：不得用今日清單挑股 | 候選清單 | 3–5 天 |
| P0 | 公開展示 repo（清除 Tier 0 git 歷史） | 求職需要可公開連結 | repo 已 private | 0.5–1 天 |
| P0 | Demo 限時 lease＋8788 tunnel 實測 | 外部可實際操作 | Q30／Q31 條款確認 | 1–2 天 |
| P0 | README 截圖、一頁摘要 | 第一印象與面試開場 | 8787 | 1 天 |
| P1 | 全市場資料品質報告（覆蓋、缺失、極端值、還原價連續） | 正式結果可信度 | 抓取完成 | 2–3 天 |
| P1 | `spec-v3-freeze` tag＋正式版重跑（主版本、R1–R8、籌碼增量、分環境、樣本外、walk-forward） | 規則 4／5／7 | PIT 宇宙 | 3–5 天 |
| P1 | 宇宙敏感度（Pilot vs 完整宇宙）與成本／容量重檢 | 規則 3／6 | 正式重跑 | 2 天 |
| P1 | 策略版本／回測歷史保存 | 策略管理完整性 | 無 | 2–3 天 |
| P1 | 個股覆盤一勝一敗＋備用案例 | 面試敘事 | 正式結果 | 2 天 |
| P2 | 背景抓取任務 UI（進度、取消、排隊） | 只有要從網站驅動抓取才需要 | 無 | 3–5 天 |
| P2 | 探索區 `data/explore/` 與隔離測試 | 研究隔離規則 | 無 | 2 天 |
| P2 | 可驗證歷史利率資料 | 利率 regime 完整度 | 需新資料源 | 未知；暫 N/A |
| P2 | 新聞／MOPS 重大訊息 | 個股頁加分 | Q28／Q31 | 未知 |
| P2 | 使用者自訂策略沙箱 | 需求未定、安全成本高 | 無 | 不建議現在 |
| — | Rust backtest-core POC | 已決定暫緩 | 無 | 暫不排 |

### 建議順序

1. **先啟動抓取**：資料是 wall-clock 瓶頸，應與其他工作平行；每次 100–200 檔，遇到限流就停、隔天續傳。
2. **同時完成展示線**：公開 repo、Demo lease、README 截圖；這些只依賴已凍結的 `pilot_v1_method`，不必等全市場。
3. **抓完後做正式線**：PIT 宇宙 → 資料品質 → `spec-v3-freeze` → 正式重跑 → 敏感度。
4. **最後做交付線**：一頁摘要、5 分鐘簡報、一勝一敗覆盤、模擬面試。

## 階段 0：Pilot v0（已完成）
- [x] 專案骨架、`config/main.yaml`
- [x] 97 檔 Pilot 宇宙（84 現行 + 13 下市）
- [x] FinMind 抓取、快取、斷點續傳
- [x] 清洗、除權息還原、PBR、法人資料
- [x] SURP、籌碼時窗、五分組、IC、Fama-MacBeth、3×3 雙重排序
- [x] 成本模型（ADV 分級）、容量、分環境、R1–R8 初版
- [x] 本機控制台、報告、圖表、測試（89 passed）
- [x] **凍結結果：** 已複製至 `reports/pilot_v0/`，含 `MANIFEST.md` 與 git tag `pilot-v0`（2026-12-08）

## 階段 1（P0）：宇宙瀏覽頁
詳見 `docs/WEB_SPEC.md` 第 2 節。
- [x] `pilot_universe.csv` 新增 `selection_reason`、`selected_as_of`，補齊 97 檔
- [x] 後端：宇宙表 API（含資料覆蓋、Q5 入選次數、平均 SURP、Q5 貢獻）
- [x] 前端：主表、搜尋、排序、篩選、CSV 匯出
- [x] 組成圖：產業、現行 vs 下市、入選原因、Q5 貢獻前 10
- [x] 頁首固定限制說明
- [x] 測試：檔數一致、貢獻加總一致、匯出筆數一致

## 資料源與存取政策（2026-12-08）
- [x] 官方資料授權與歷史涵蓋 spike（`docs/OFFICIAL_DATA_SPIKE.md`）
- [x] Barra 多因子風險模型可行性評估（`docs/BARRA_RISK_MODEL_EVALUATION.md`）；D8 轉為原型實作
- [x] 抽測 FinMind 發行股數（18 檔中 17 檔有資料；總市值可自算）
- [x] 2408 減資跳空診斷（confirmed；`docs/PRICE_ADJUSTMENT_REVIEW.md`）
- [x] 還原價減資／分割修正：Pilot 已重建；2408 修正、異常 5 筆／4 檔
- [x] 209 檔快取重跑與對帳（0 筆 residual action jumps）
- [ ] 2,218 檔完整宇宙抓取與對帳
- [x] 以原參數重跑 `pilot_v1_adjusted`，與 `pilot_v1_method` 並列比較（結論不變）
- [x] 1529 減資漏抓原因與補抓（402 at 1264、排序中斷）
- [x] 零價格清理改為缺值；daily_prices OHLC 允許 nullable
- [x] 手動資料快照（306 檔 incomplete）與版本摘要
- [x] run／step 執行紀錄（JSONL）與 FinMind API 計時
- [x] Pipeline 唯讀頁（`#/pipeline`、`GET /api/pipeline`）
- [x] Pipeline 流程圖重設計（分支／箭頭、結果燈號、tooltip 點擊固定、下方摺疊）
- [x] 公司行動 coverage backfill（272/306 已查；含 0 事件）
- [x] 修正 API／ETA／覆蓋／step 計時顯示（未知不用 0 或預設值）
- [x] True-gap classifier v0（593 事件、202 unexplained、4 股票股利 outlier）
- [x] 人工複核：4 股票股利改判 known_stock_dividend；4 筆 3428 資料錯誤排除；177 筆仍 open
- [ ] 官方參考價補齊 177 筆 open gap flags
- [x] 治理 coverage 補齊（306/306 已查）並凍結 complete snapshot（model_ready=false）
- [x] 全市場抓取改為 group×industry 分層隨機（`data.fetch_seed`）
- [x] 量化 25 檔無股數：24 檔下市；無 Size 1.171 vs 有 Size 1.219
- [x] model_ready 改為量化條件（`config/model_readiness.yaml`；目前 false）
- [x] model_ready 拆分為 data_ready／model_validated；目前兩者皆 false
- [ ] 樣本代表性與 bias 通過後才 model_ready=true
- [x] 模型改良候選：g12 產業（2019–2022 選參；1.287，未通過）
- [x] 風險模型診斷：資料 ablation、年度 bias、半衰期、樣本分布
- [ ] 決定 g12 是否升為預設；等 model_ready
- [x] 預先登記兩個結構性候選（日頻因子報酬、波動 regime 調整）
- [x] 候選成功標準補上 full-sample 驗收、Ledoit-Wolf 對照與暖機規則
- [x] 產業差距預估：1,000 檔約 4.6 pp；可達 5 pp 門檻
- [x] 設定 500／1,000／2,218 檢查點（`scripts/checkpoint_full.sh`）
- [x] 500 檢查點完成（502 檔；產業差距 12.88 pp；股數 281/502 僅作紀錄）
- [ ] 樣本代表性改善後，先過 2019–2022 篩選與 full-sample 驗收，再各評估一次
- [x] 模型頁（`#/models`、`GET /api/models`、`config/models.yaml`）
- [x] 模型頁公式改 KaTeX、名稱／公式 hover tooltip、Pipeline 與模型字型 1.2x
- [x] 模型頁改為上方模型按鈕、下方單一模型內容（2026-12-10）
- [x] 公式符號表：`ᵀ` 轉置、w／X／Xᵀ／F／D 的維度與方向
- [x] 實際代入示例：`GET /api/models/{id}/worked-example`、`src/risk/worked_example.py`、報告旁 `worked_example.json`
- [x] Barra 示例逐步顯示 `Xᵀw`、`F(Xᵀw)`、因子貢獻、`wᵀDw` 與 σ²ₚ；Ledoit-Wolf／Historical 亦有示例
- [x] 矩陣實際代入圖（KaTeX＋SVG）：inline／modal／新分頁，滾輪縮放與拖移
- [ ] 1566 發行股數空白原因與替代資料
- [ ] 自由流通股數來源決策（D13 修訂；總市值已可自算）
- [x] 確認 2025–2026 為最終 holdout；已切到 `data/holdout/` 並加讀取保護
- [x] holdout 一次性 claim 鎖（設定雜湊、git commit、snapshot ID；重跑拒絕）
- [x] holdout 23 個月檢定力與判定規則（0.71–1.29＋Ledoit-Wolf／MAE／MALE）
- [x] Reduced Barra-style 模型骨架（曝露、橫斷面回歸、factor covariance、specific risk、歸因、Ledoit-Wolf）
- [~] 風險模型 prototype 驗證（等權 bias 1.192、市值加權 1.229，尚未通過）
- [x] Size 因子接入（184/209 檔有股數；free float 仍缺）
- [x] 公司行動修正後重跑 pilot 與風險模型
- [~] Barra-style 績效歸因（算術已驗證；獨立頁等 `data_ready` 後再做，目前留在風險報告並標註樣本限制）
- [ ] Barra-style 風險控管／最佳化（後續階段）
- [x] TWSE／TAIFEX OpenAPI 歷史深度評估（`docs/OPENAPI_EVALUATION.md`）；D7 決議不切換主來源
- [x] 更新 `DATA_TERMS`、Q31、`AGENTS.md` 的來源與存取規則
- [x] 管理者本機完整資料、Demo 只放無授權問題報告寫入規格
- [x] 公開 GitHub repo 改 private（2026-12-08）
- [ ] 清理 Tier 0 artifacts 的 git 歷史／建立乾淨的 public showcase repo
- [ ] 來源 adapter 與 `config/data_sources.yaml` provenance
- [x] Tier 1 demo report projection（`reports/demo/pilot_v1_method` + 8788）
- [x] 管理者 Google OAuth（allowlist、PKCE、state、session、登入／登出）
- [x] Session 持久化（`.run/sessions.json`，只存 token 雜湊、7 天；重啟不需重新登入）
- [x] 歷史資料維護頁：全市場狀態、指定日期覆蓋、TWSE／TPEx OpenAPI 檢查、分批更新
- [x] 檢查結果卡、缺資料原因 tooltip 與「回補缺資料」快速動作
- [x] 歷史資料頁以狀態 tabs 整合，tab 顯示數量 badge
- [x] 歷史資料列顯示缺少範圍（`missing_start`／`missing_end`，`缺少範圍:yyyy/mm/dd ~ yyyy/mm/dd`）
- [x] 歷史頁優先更新群組：台灣50群組（官方快照市值前 50 代理）與 Barra-style 投組（worked example 173 檔）；tabs hover tooltip 顯示成份股；全站自訂 tooltip 延遲 100ms
- [x] 更新進度 inline bar／錯誤訊息／續傳；批次可選全部待更新
- [x] 官方 OpenAPI 快照 collector（TWSE／TPEx 價格、估值、月營收）
- [x] 官方快照 anchored return 合併、parity 與 conflict 報告
- [x] 歷史頁更新按鈕改走混合流程（官方快照 → FinMind → merge）
- [x] 增量維護模組（`src/ingest/history_maintenance.py`）：只抓 stale／missing 下一批並合併 clean_full
- [ ] Demo 限時 lease 實作
- [x] 財務報表 ingest（三大報表）與個股財務分析 API／頁面
- [ ] 官方歷史 bulk 資料源決策（D2／D5／Q31）
- [x] 官方 OpenAPI 最新快照驗證 adapter（P2；2026-12-10 完成 collector＋merge）
- [ ] 以 TWSE 上市日／下市日補強 PIT 宇宙（P1；TPEx 需另尋官方清單）
- [ ] TAIFEX 期貨 regime 模組（P2；需先取得可授權每日歷史 bulk）

## 階段 2（P1）：方法修正（已完成；`pilot_v1_method` 凍結）
- [x] **主版本改為「持有至下次再平衡日」**，消除 cohort 重疊（Q11）；確認 Newey-West 與 alpha t 值設定
- [~] **Q21 驗證：** 已加 PIT winsorization helper 與測試（晚報不進入他人縮尾）；R5 實際公告日版本仍需逐檔 entry，待資料源
- [x] **基準改 TAIEX 報酬指數**（Q25；FinMind `TaiwanStockTotalReturnIndex`，2013–2024 完整），樣本等權保留作對照
- [x] Q25 資料源實測：FinMind TAIEX 報酬指數 2013-01-02–2024-12-31 共 2,933 筆
- [x] `benchmark_index.parquet` 接入 ingest 與 `pilot_v1_method` 的 alpha／beta
- [x] **R3 實作：** 1–2 月合併 YoY（11 期年度網格）
- [x] **R5 重定義：** 實測 FinMind 無可用公告時間；Pilot／目前資料源標 N/A（Q26）
- [x] **R7 重定義：** 流動性門檻加倍
- [x] 穩健性表加上「無資訊量」偵測（結果與主版本相同則標示）
- [x] 多重檢定：Holm／BH 校正
- [x] 集中度檢查：Q5 個股與產業貢獻
- [x] 重跑 Pilot，新結果寫入 `reports/pilot_v1_method/`，與 `pilot_v0` 並列比較
- [x] 檢查 `pilot_v1_method` 並凍結（MANIFEST + tag `pilot-v1-method`）

## 階段 3（P1）：完整宇宙正式版 v1
- [~] 完成 D2、D4、D5（D4 已完成；D2 候選清單已建立；D5 待分批抓取）
- [x] 建立全市場候選清單：`config/full_universe_candidates.csv`（2,218 檔）
- [~] 建立 point-in-time 宇宙：`src/universe/point_in_time.py` 已有 as-of 過濾；listing date 補齊與全市場抓取待做
- [~] 分批、可續傳的抓取工作（多日），含進度與失敗重試；`src/ingest/full_universe.py` 已可分批，**183/2,218 已快取**（2026-12-08 第一批新增 61 檔；第 62 檔遇 HTTP 402，可續傳）；`--fetch-only` 與每小時 automation（`scripts/fetch_full_hourly.sh`）已建立
- [ ] 下市股處理：最後行情日 + 1 近似下市日，下市前報酬不得丟棄
- [ ] 資料品質報告：覆蓋率、缺失、極端值、還原價連續性
- [ ] 寫入 git tag `spec-v3-freeze`（跑正式結果前）
- [ ] 跑主版本、R1–R8、籌碼增量、分環境、樣本外、walk-forward
- [ ] 宇宙敏感度對照：Pilot vs 完整宇宙
- [ ] 重新檢視成本與容量（小型股納入後）

## 階段 4（P2）：個股探索區
詳見 `docs/WEB_SPEC.md` 第 3 節。
- [x] 實測：FinMind 提供歷史下市名稱（`TaiwanStockDelisting`）
- [x] 建立 Pilot 宇宙名單與模糊搜尋（`rapidfuzz`）
- [x] 技術指標目錄頁（側欄「交易策略」上方）與成交量均線
- [x] Ripster EMA Clouds 多層 EMA 指標（Python 計算、Pine／PowerLanguage 範本、圖表 SVG 雲帶）
- [x] 個股技術分析優先使用 clean_full 最新快取（缺資料回退 pilot）
- [x] TradingView 風格指標設定抽屜（指標分類、雙擊圖例／線開啟、參數即時預覽）
- [x] 個股檔案頁（營收、SURP、事件、籌碼、價格；本機管理者限定）—基本／技術／事件／研究脈絡
- [ ] 背景抓取任務：進度、取消、排隊、限流處理
- [ ] 資料寫入 `data/explore/`
- [ ] 隔離測試：研究管線不得讀取 `data/explore/`
- [x] 測試：個股頁無單檔績效與買賣字樣
- [ ] 測試：探索抓取後主版本結果雜湊不變

## 個股研究報告產生器（2026-12-10）
- [x] 章節 registry 與預設／preset（摘要、公司、股價、指標、營收、財務、估值、產業、籌碼、策略、事件、量化觀察、資料品質、免責）
- [x] `GET /api/stocks/report/options` 與 `POST /api/stocks/{code}/report`
- [x] PDF／Markdown／Excel／Word／HTML／PowerPoint／JSON 七種匯出（reportlab／openpyxl／python-docx／python-pptx）
- [x] `POST /api/stocks/{code}/report/preview`：inline HTML，另開新分頁預覽，不建立檔案
- [x] `/research` 標的搜尋、分組 checklist、格式選擇、「預覽報告」與「產生報告」按鈕
- [x] 禁用詞、策略組合層級標示、產業鏈資料缺口標示
- [x] 測試：七種格式、HTML 預覽、PowerPoint 章節、JSON 結構、未知章節／格式／股票、未登入
- [x] P0：PDF 改用 vendored Noto Sans TC（嵌入子集）＋ Linux／本機字型渲染測試
- [x] P0：每個資料集獨立 freshness metadata、stale 警示、月營收以次月 10 日計算落後
- [x] P0：成立日／掛牌日改讀 TWSE OpenAPI `t187ap03_L`；缺失顯示未知，不以行情起日代替
- [x] P0：移除財務章節殘留句；量化觀察改為中性類別，移除法人賣超重複與低 PER＝機會的推論
- [x] P0：策略章節預設關閉，保留在「量化與籌碼」preset
- [x] P0：報告 provenance 骨架（report_id、config_hash、git_commit、input_hashes、holdout policy hash）
- [x] P1：2025–2026 財報 ingest 獨立 holdout 路徑（3 檔 pilot 完成並 promote：2330／2317／2454，2025Q1–2026Q3）
- [x] P1：2025–2026 財報分批補齊 pilot 宇宙（5 批完成；85 檔有資料、12 檔無 2025+ 資料已記錄 no_data；402 於 16:27 恢復）
- [x] P1：FinMind 402 觀測與續傳（第二批第 11 檔遇 402；額度恢復後以 `--only-missing` 完成；no_data ledger 防重試）
- [x] P1：真 TTM（4 季淨利合計 ÷ 期初／期末平均權益；現金流先由累計差分為單季）
- [x] P1：5 個關鍵數字對帳（2330／2317／2454：月營收、PER、PBR 對官方快照；TTM EPS／營收算術一致；見 `docs/REPORT_RECONCILIATION.md`）
- [x] P1：穩定 JSON schema、`report_run.json` 與報告 diff（`stock_bundle.py`、`diff.py`；見 `docs/REPORT_BUNDLE.md`）
- [x] P1：報告 diff 接入控制台 UI（`#/research` 報告版本比較；`/api/stocks/reports/bundles`、`/api/stocks/reports/diff`）
- [x] P2：一頁式 memo（`src/report/one_pager.py`；本地 PDF／Markdown）
- [x] P1：clean／holdout parquet 原子寫入（`src/data/io.py`；避免每小時排程與測試／控制台競態）
- [x] P2：official_profile 每週維護腳本（`scripts/update_official_profile.sh`；7 天內跳過）
- [ ] P2：把 official_profile 排進 cron／automation（每週一次；目前為手動腳本）
- [x] P1：新鮮度改以預期日期計（官方快照／月營收公告／季報期限；日頻以交易日）
- [x] P1：TAIEX 含本檔註記＋市值（自算）＋TWSE 總市值權重估算
- [x] P1：資本支出與自由現金流（TTM；現金流累計先差分為單季）
- [x] P1：凍結報告預設拒絕 dirty 工作樹（`--allow-dirty` 僅本機草稿）
- [x] P2：同業表依子產業分組（`config/peer_groups.csv`）並在表內保留資料日欄；群組為專案維護，非官方分類
- [x] P2：PDF 排版收尾（`CondPageBreak`、`KeepTogether`、移除估值圖 suptitle 重疊）
- [x] P2：描述性風險章節（波動、beta、回撤、ADV；標明營運監控用途）
- [x] P2：Tier 1 demo 授權複核（`docs/DEMO_AUTHORIZATION_REVIEW.md`；有條件通過，待使用者確認方案）
- [x] P2：Tier 1 demo-safe 研究卡（`src/report/demo_one_pager.py`；欄位掃描通過）
- [x] P2：demo card 接入 8788 唯讀 bundle（`stock_cards.json`、HTML／PDF／JSON 路由；`as_of=2024-12-31`）
- [ ] P2：official_profile 接入每週維護（新上市／TPEx 來源待補）
- [x] Demo 8788 唯讀報告 bundle（研究卡已接入；授權與欄位白名單見 Q42）

## 交易策略庫（2026-12-08）
- [x] 策略 registry：SMA／MACD／RSI／布林／KD／突破
- [x] 單檔 long/flat 訊號、下一個開盤執行、成本
- [x] 組合層級 regime：趨勢／波動率／利率（利率 N/A）
- [x] A–E Sharpe 分級
- [x] 策略管理：參數、啟停、狀態、標籤、備註（本機 override）
- [x] 個股技術圖表策略訊號（E／X）
- [x] 成交量整合至 K 線主圖底部，可用「成交量」按鈕 toggle
- [x] 技術指標改為圖表上方橫向排列；圖內左上顯示指標參數 legend
- [x] 指標設定改為中央可拖移 dialog，加入顏色選項且背景不模糊
- [x] K 線圖右鍵選單可進入 Settings、下載／複製圖表 PNG
- [x] 個股頁 descriptive 合併 holdout 全資料；研究 loader 仍只讀 2024 以前
- [x] Parquet base + current 儲存層（zstd／snappy）與每日 18:30 全市場更新
- [x] 每日 06:00 全市場股數／公司行動補抓（coverage 未 ok 才抓）
- [ ] 可驗證歷史利率資料
- [ ] 策略版本／回測歷史保存
- [ ] 使用者自訂策略沙箱
- [x] 回測引擎架構評估（`docs/BACKTEST_ENGINE_EVALUATION.md`）
- [x] Python 回測熱點優化（P0）：6 策略 18.2s → 3.97s，parity 一致
- [ ] Rust backtest-core POC（P2；需 parity test）

## 階段 5：交付與面試準備
- [ ] 核心圖一張、一頁摘要
- [ ] 5 分鐘簡報
- [~] README：專案說明、重現步驟、限制（主體已有；截圖與最終版待更新）
- [ ] 個股覆盤：一勝一敗（以正式版結果挑選）
- [ ] 一勝一敗以外的備用個案各 1 檔
- [ ] 模擬面試：對照 SPEC 第 11 節自問自答
- [ ] 網站截圖更新

## 工具：macOS 選單列 App（2026-12-12）
- [x] `scripts/reportctl.py` status／start／stop／restart／logs／login／diagnostics（schema 1.0）
- [x] Web／Demo phase：`healthy`／`starting`／`unhealthy`／`stopped`；啟動窗口內不提前標 healthy
- [x] Pipeline、資料新鮮度與 demo bundle 狀態列
- [x] 原生 SwiftUI `MenuBarExtra`；選單列狀態點與 phase 燈號
- [x] LaunchAgent：`com.report.menubar`（開機常駐）與 `com.report.web`（登入啟動 8787）
- [x] 建置／安裝腳本，安裝至 `/Applications/ReportMenuBar.app`
- [x] 文件：`docs/MENUBAR.md`、README 與測試（`tests/test_reportctl.py`）

## 控制台總覽功能儀表板（2026-12-12）
- [x] 總覽頁依側欄功能重整：研究與分析／資料與策略／治理與操作三組功能卡
- [x] `/api/overview` 新增 `features` 輕量摘要（個股報告、歷史資料、指標、策略、Pipeline、模型、風險、宇宙、操作台、參數、文件）
- [x] 功能卡顯示即時狀態、關鍵數字與直接跳轉；保留最新研究圖表、研究管線與待決焦點
- [x] 測試覆蓋 features payload 與總覽前端結構

## 已知限制追蹤（對應 `docs/open_questions.md`）

| 編號 | 內容 | 處理階段 |
|---|---|---|
| Q11 | 固定 20 日持有造成 0–2 日 cohort 重疊 | 已解決（pilot_v1_method） |
| Q21 | 縮尾使用當月全體樣本 | 階段 2（驗證）、R5 版本修正 |
| Q22 | Pilot 宇宙以 2026 年市值挑選 | 階段 3 |
| Q25 | alpha 基準為樣本等權 | 已解決（pilot_v1_method 改用 TAIEX） |
| — | R3 未實作 | 已解決（11 期網格） |
| — | R5／R7 與主版本相同 | R5 N/A；R7 已實作 |
| — | 無逐檔實際公告日 | D3 |
| — | 歷史總市值可自算；free float 仍缺 | 階段 3 評估 free float |

## 量化智研品牌與作品集平台（2026-12-25）
- [x] 網站更名為「量化智研 Quant Intelligence」，側欄改為品牌與能力／研究工作台／治理與操作分組，保留既有研究頁路由
- [x] 總覽加入品牌 hero、四條職能主線與三個代表作品，保留功能卡、研究快照與待決焦點
- [x] 作品集頁（`#/portfolio`）與 `/api/portfolio`：Judgment RAG、MIA Workstation、量化智研案例、職能對照、工作方式與產業跨越
- [x] 平台架構頁（`#/platform`）與 `/api/platform`：六層架構、資料流、BI／AI 證據摘要
- [x] AI 實驗室（`#/ai-lab`）與 `/api/ai-lab`：離線 Graph RAG（TF-IDF baseline + 1-hop 圖形擴展）、12 題固定題庫 Recall@3／MRR／nDCG@3、Cypher 匯出；不呼叫外部 LLM
- [x] 資料與 BI 頁（`#/bi`）與 `/api/bi`：Power BI-ready 星型模型（8 表）、manifest、品質檢查、白名單 CSV 下載與 DAX 範例
- [x] `src/export/bi_export.py` 與 `reports/bi_export/`（生成物，已加入 `.gitignore`）
- [x] Neo4j Cypher 完整匯出：實體節點、`Chunk` 節點、實體關係、`MENTIONS`、唯一性約束與安全跳脫；`GET /api/ai-lab/graph.cypher`、`src.export.neo4j_export` CLI、`graph_rag_demo --export-cypher PATH`；`reports/neo4j_export/` 為生成物
- [x] 測試：品牌 shell、portfolio／platform／AI Lab／BI API、Graph RAG 可重算評測與完整 Cypher 匯出；文件：`docs/WEB_SPEC.md` §8、README、AGENTS
