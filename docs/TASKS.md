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
- [x] 更新 `DATA_TERMS`、Q31、`AGENTS.md` 的來源與存取規則
- [x] 管理者本機完整資料、Demo 只放無授權問題報告寫入規格
- [ ] 公開 GitHub repo 改 private 或清理 Tier 0 artifacts（q5_contributions、case 價格圖、case 價格欄位、報告歷史）
- [ ] 來源 adapter 與 `config/data_sources.yaml` provenance
- [ ] Tier 1 demo report projection
- [x] 管理者 Google OAuth（allowlist、PKCE、state、session、登入／登出）
- [ ] Demo 限時 lease 實作
- [x] 財務報表 ingest（三大報表）與個股財務分析 API／頁面
- [ ] 官方歷史 bulk 資料源決策（D2／D5／Q31）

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
- [~] 分批、可續傳的抓取工作（多日），含進度與失敗重試；`src/ingest/full_universe.py` 已可分批，122/2,218 已快取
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
- [x] 個股檔案頁（營收、SURP、事件、籌碼、價格；本機管理者限定）—基本／技術／事件／研究脈絡
- [ ] 背景抓取任務：進度、取消、排隊、限流處理
- [ ] 資料寫入 `data/explore/`
- [ ] 隔離測試：研究管線不得讀取 `data/explore/`
- [x] 測試：個股頁無單檔績效與買賣字樣
- [ ] 測試：探索抓取後主版本結果雜湊不變

## 交易策略庫（2026-12-08）
- [x] 策略 registry：SMA／MACD／RSI／布林／KD／突破
- [x] 單檔 long/flat 訊號、下一個開盤執行、成本
- [x] 組合層級 regime：趨勢／波動率／利率（利率 N/A）
- [x] A–E Sharpe 分級
- [x] 策略管理：參數、啟停、狀態、標籤、備註（本機 override）
- [x] 個股技術圖表策略訊號（E／X）
- [ ] 可驗證歷史利率資料
- [ ] 策略版本／回測歷史保存
- [ ] 使用者自訂策略沙箱
- [x] 回測引擎架構評估（`docs/BACKTEST_ENGINE_EVALUATION.md`）
- [x] Python 回測熱點優化（P0）：6 策略 18.2s → 3.97s，parity 一致
- [ ] Rust backtest-core POC（P2；需 parity test）

## 階段 5：交付與面試準備
- [ ] 核心圖一張、一頁摘要
- [ ] 5 分鐘簡報
- [ ] README：專案說明、重現步驟、限制
- [ ] 個股覆盤：一勝一敗（以正式版結果挑選）
- [ ] 一勝一敗以外的備用個案各 1 檔
- [ ] 模擬面試：對照 SPEC 第 11 節自問自答
- [ ] 網站截圖更新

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
| — | 無可靠歷史市值 | 階段 3 評估 |
