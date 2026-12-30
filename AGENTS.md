# AGENTS.md

## 專案目標
台股「月營收意外驚喜（SURP）× 法人籌碼」因子研究，並以 **量化智研 Quant Intelligence**（Data Architecture · Graph RAG · Decision Intelligence）作為 AI Engineer／Data Architect／BI／Full Stack 求職作品平台；研究硬性規則不因展示層調整。

必讀文件（動工前）：
- `AGENTS.md`（本文件）：協作與硬性規則
- `docs/SPEC.md`（v3）：研究規格
- `docs/TASKS.md`：進度與決策
- `docs/WEB_SPEC.md`：控制台功能規格
- `docs/DATA_SOURCES.md`、`docs/open_questions.md`：資料來源與已知限制
- `docs/DATA_TERMS.md`、`docs/DEMO_MODE_SPEC.md`、`docs/STOCK_PROFILE_SPEC.md`
- `docs/STRATEGY_LIBRARY.md`：交易策略庫、regime 分級與管理
- `docs/BACKTEST_ENGINE_EVALUATION.md`：回測引擎架構、Python/Rust 評估與遷移
- `docs/BARRA_RISK_MODEL_EVALUATION.md`：Barra-style 多因子風險模型可行性與資料缺口
- `docs/RISK_MODEL_IMPLEMENTATION.md`：reduced Barra-style 模型架構、驗收與目前結果
- `docs/PIPELINE_SPEC.md`：執行紀錄、資料快照與 Pipeline 頁規格
- `docs/REPORT_BUNDLE.md`：個股報告凍結 bundle、report_run.json 與 diff
- `docs/REPORT_RECONCILIATION.md`：報告關鍵數字對帳紀錄
- `docs/DEMO_AUTHORIZATION_REVIEW.md`：Tier 1 demo 授權複核與殘餘風險
- `docs/MENUBAR.md`：macOS 選單列 App、reportctl schema 與 phase 語意
- `docs/RISK_DIAGNOSTICS.md`：資料 ablation、年度 bias、半衰期與樣本分布
- `docs/MODEL_READINESS.md`：model_ready 量化條件與目前結果
- `docs/STRUCTURAL_CANDIDATES.md`：預先登記的兩個結構性候選
- `docs/CHECKPOINTS.md`：500／1,000／2,218 資料檢查點
- `docs/PARQUET_STORAGE.md`：日 K Parquet 儲存配置與體積／讀取評估
- `docs/HYBRID_DATA_SOURCES.md`：官方 OpenAPI＋FinMind 混合資料源與 anchored return 合併
- `docs/HOLDOUT_PROTOCOL.md`：2025–2026 實體隔離、讀取保護與一次性驗證
- `docs/PRICE_ADJUSTMENT_REVIEW.md`：還原價、減資／分割與異常報酬查核
- `docs/ADJUSTMENT_IMPACT.md`：公司行動修正前後 pilot 差異
- `docs/OFFICIAL_DATA_SPIKE.md`：官方資料授權與歷史涵蓋查核

> OpenCode 會從專案根目錄自動載入 `AGENTS.md`；以下所有路徑都以專案根目錄為基準。

## 目前階段
- Pilot v0（97 檔 TWSE）已完成並**凍結**，結果在 `reports/pilot_v0/`，不得覆寫。
- 方法修正版 `pilot_v1_method` 已完成並**凍結**，結果在 `reports/pilot_v1_method/`，tag `pilot-v1-method`。
- Tier 1 Demo 8788 已完成（唯讀 bundle）；本機個股頁與完整宇宙為進行中。

## 技術棧
- Python 3.11+，套件管理 `uv`
- 資料處理：沿用現有選擇（polars 或 pandas），不混用
- 統計：`statsmodels`、`linearmodels`
- 儲存：Parquet
- 模糊搜尋：`rapidfuzz`
- 圖表：`matplotlib`
- 測試與檢查：`pytest`、`ruff`

## 目錄結構
```
.
├── AGENTS.md                  # OpenCode 自動載入（根目錄）
├── config/
│   ├── main.yaml              # 所有研究參數
│   ├── report.yaml            # 報告顯示層設定（新鮮度門檻；非研究參數）
│   └── pilot_universe.csv     # 含 selection_reason、selected_as_of
├── assets/
│   └── fonts/                 # Noto Sans TC（OFL）與授權；PDF／圖表內嵌用
├── data/                      # gitignore
│   ├── raw/  clean/  features/
│   └── explore/               # 探索區專用，研究管線禁止讀取
├── docs/
│   ├── SPEC.md                # 研究規格
│   ├── TASKS.md               # 進度與決策
│   ├── WEB_SPEC.md            # 控制台規格
│   ├── DATA_SOURCES.md
│   └── open_questions.md
├── src/
│   ├── ingest/  clean/  signals/  backtest/  inference/  research/  report/
│   ├── ai/                    # 離線 Graph RAG 示範與評測（不呼叫外部 LLM）
│   ├── export/                # Power BI 星型模型與 Neo4j Cypher 匯出（reports/*_export 為生成物）
│   └── web/                   # 控制台（僅 127.0.0.1）
├── tests/
└── reports/
    ├── pilot_v0/              # 凍結
    ├── （其他版本各自目錄）
    └── README.md              # 版本與產出說明
```

## 硬性規則（違反會讓研究無效）
1. **Point-in-time：** 特徵只能用訊號日當天已公開資料；每個特徵函式需有測試證明改動未來資料不會改變過去特徵值。
2. **進場時點：** 主版本為次月 10 日之後的下一個交易日開盤；開盤鎖漲停視為無法成交。
3. **宇宙：** 含歷史下市櫃股票。正式版禁止用今日市值或今日清單挑股。
4. **參數：** 全部放 `config/main.yaml`。主版本只有一組；穩健性版本 R1–R8 於 `spec-v3-freeze` 之後**不得新增或調整**，也不得因結果不好而修改。
5. **樣本切分：** 樣本內 2013–2019，樣本外 2020 起；樣本外只驗證，不得調參。
6. **成本：** 績效預設扣除成本，淨報酬為主要結果。
7. **無資訊量版本：** 若某穩健性版本與主版本結果完全相同，報告必須標示「無資訊量」；無法實作者標 N/A，不得悄悄略過。
8. **凍結結果：** `reports/pilot_v0/` 不得覆寫；方法修正的新結果寫入新目錄並與舊版並列。
9. **隔離：** `src/signals`、`src/inference`、`src/backtest` 不得讀取 `data/explore/`；探索區股票不得進入任何檢定。
10. **不產生單檔績效：** 個股頁不得顯示單檔 Sharpe、單檔策略年化或回測曲線，也不得出現「買進／賣出／目標價」字樣。
11. **不確定就標記：** 資料欄位、公告日、除權息處理有疑問時，寫入 `docs/open_questions.md`，不要自行假設後悄悄繼續。
12. **不捏造引用：** 不得宣稱某學術論文或業界做法採用 X，除非有可查證來源。
13. **結論保守：** Pilot 結果不得寫成「台股因子結論」；報告與網站必須標示宇宙版本與限制。

## 資料來源與 Demo 存取（v3.1 前置；編號待 PATCH 合併）

- **官方來源：** 只可使用 TWSE／TPEx OpenAPI、TAIFEX OpenAPI（需逐端點確認授權）、data.gov.tw 的 OGDL 資料集，或 FinMind 與已書面授權來源；使用時依條款顯名。不得自動化抓取 TWSE／TPEx／TAIFEX／MOPS 的網站查詢頁或歷史頁。
- **第三方工具：** `twstock`、`tw_stocker` 等開源專案的程式碼授權不等於資料授權；不得把它們當成 demo／public 的資料授權來源。`stock-strategies-only` 不是資料源。
- **本機完整資料：** 原始資料、原始線圖、技術分析、基本面明細與完整報告只可在 MBP 本機 8787 顯示；必須通過 Google 登入，allowlist 預設只有 `solo4study@gmail.com`。
- **Demo 只放無授權問題報告：** 8788 demo 只讀取已生成、已凍結、已通過授權檢查的報告 bundle；不得讀 `data/clean`、不得生成／寫入、不得載入外部 API 金鑰、不得外呼。
- **來源與日期：** 每份 demo 報告需標示資料來源、授權、資料日期／as-of 與非投資建議；有授權疑問的資料一律留在本機。
- **Tunnel：** 8787 永遠不得被 cloudflared 指向；只有 8788 demo 可在管理者開啟限時 lease 後對外。
- **官方歷史限制：** 目前 TWSE／TPEx／TAIFEX OpenAPI 多為最新快照或短期滾動窗口，不足以單獨重建 2013–2024 歷史；D7 已決不切換主來源，主研究仍用已凍結的 FinMind pilot／已授權資料。
- 詳細查核：`docs/OFFICIAL_DATA_SPIKE.md`、`docs/OPENAPI_EVALUATION.md`、`docs/DATA_TERMS.md`。

## 程式規範
- 型別註記必填；函式 docstring 說明輸入時點與輸出時點。
- 每個資料表有 schema 檢查（欄位、型別、主鍵唯一）。
- 圖表由腳本重現，不手動修圖。
- 控制台所有可執行指令為後端白名單；不接受任意 shell；只綁定 `127.0.0.1`。
- 外部 API 呼叫需遵守頻率限制，走快取與斷點續傳，不得同步阻塞前端。
- commit 訊息：`feat|fix|data|test|docs: 說明`。
- 提交前必須通過：`uv run pytest` 與 `uv run ruff check .`。

## 常用指令
```bash
uv run pytest
uv run ruff check .
./up.sh                                  # 背景啟動控制台（Google OAuth）
./down.sh                                # 停止控制台
./restart.sh                             # 重啟控制台
uv run python -m src.report.demo_bundle --version pilot_v1_method --force
uv run python -m src.web.demo_app        # Tier 1 Demo 127.0.0.1:8788
uv run python -m src.web.app             # 前景啟動控制台（除錯用）
uv run python -m src.export.bi_export    # 重建 Power BI 星型模型匯出
uv run python -m src.export.neo4j_export # 匯出完整 Neo4j Cypher（實體、chunks、MENTIONS）
uv run python -m src.ai.graph_rag_demo   # 重算 Graph RAG 示範評測
uv run python -m src.ingest.full_universe --limit 20
uv run python -m src.research.full      # 一鍵重跑（快取優先）
uv run python -m src.ingest.run
uv run python -m src.ingest.financials --all
uv run python -m src.inference.run_main
```

## 工作流程建議
1. 讀 `TASKS.md`，只做目前階段的未完成項目。
2. 修改方法前，先確認是否影響 SPEC；若影響，先改 SPEC 並說明版本。
3. 每完成一項，更新 `TASKS.md` 勾選與 `docs/open_questions.md`。
4. 任何會改變研究結果的修改，都要重跑並把新舊結果並列。

## 協作原則（若兩人共用）
- 共用：`src/ingest`、`src/clean`、`tests` 中的資料與偏誤測試。
- 各自獨立：因子細節、結論、個股覆盤標的、簡報。
- 共用程式碼修改走 PR，另一人 review。
