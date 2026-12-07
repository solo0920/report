# AGENTS.md

## 專案目標
台股「月營收意外驚喜（SURP）× 法人籌碼」因子研究，作為買方量化交易研究員求職作品。
完整規格見 `SPEC.md`，進度見 `TASKS.md`。動工前先讀這兩份。

## 技術棧
- Python 3.11+，套件管理用 `uv`（或 `pip` + `requirements.txt`，擇一，不混用）
- 資料處理：`polars` 或 `pandas`（全專案統一一種）
- 統計：`statsmodels`（OLS、Newey-West）、`linearmodels`（Fama-MacBeth）
- 儲存：Parquet（`data/` 底下），不用 CSV 存大表
- 圖表：`matplotlib`
- 測試：`pytest`

## 目錄結構
```
.
├── AGENTS.md
├── SPEC.md
├── TASKS.md
├── config/
│   └── main.yaml          # 所有參數集中於此，程式內不得寫死
├── data/                  # gitignore，不進版控
│   ├── raw/
│   ├── clean/
│   └── features/
├── src/
│   ├── ingest/            # 資料抓取
│   ├── clean/             # 清洗、還原價、下市櫃宇宙
│   ├── signals/           # SURP、籌碼變數
│   ├── backtest/          # 組合建構、成本、績效
│   ├── inference/         # 分組排序、IC、Fama-MacBeth
│   └── report/            # 圖表與輸出
├── tests/
├── notebooks/             # 僅用於探索，結論要回寫到 src/
└── reports/               # 最終圖表與簡報
```

## 硬性規則（違反會讓整個研究無效）
1. **Point-in-time：** 任何特徵只能使用「訊號日當天收盤前已公開」的資料。每個特徵函式要有測試，證明改動未來資料不會改變過去的特徵值。
2. **進場時點：** 訊號確認後，下一個交易日開盤進場。開盤鎖漲停視為無法成交。
3. **宇宙：** 必須包含歷史下市櫃股票。任何以「目前仍上市」為篩選條件的程式碼都是 bug。
4. **參數：** 全部放 `config/main.yaml`。主版本只有一組參數，其餘為預先登記的穩健性版本（見 `SPEC.md` 第 6 節）。**不得因為結果不好而新增或調整版本**。
5. **樣本切分：** 樣本內 2013–2019，樣本外 2020 起。樣本外只驗證，不得用來調參。
6. **成本：** 所有績效預設扣除成本，淨報酬為主要結果，毛報酬僅供參考。
7. **不確定就標記：** 資料欄位、公告日、除權息處理有疑問時，寫入 `docs/open_questions.md`，不要自行假設後悄悄繼續。
8. **不捏造引用：** 文件與報告中不得宣稱「某學術論文或業界做法採用 X」，除非已有可查證的來源。

## 程式規範
- 型別註記必填，函式要有簡短 docstring，說明輸入時點與輸出時點。
- 每個資料表要有 schema 檢查（欄位、型別、主鍵唯一性）。
- 隨機性（若有）固定 seed 並寫入 config。
- 每個產出圖表由腳本重現，不手動修圖。
- commit 訊息格式：`feat|fix|data|test|docs: 說明`。

## 常用指令
```bash
uv run pytest                              # 跑測試
uv run python -m src.ingest.run            # 抓資料
uv run python -m src.signals.build         # 建特徵
uv run python -m src.inference.run_main    # 主版本檢定
uv run python -m src.inference.run_robust  # 穩健性表
uv run python -m src.research.full         # 一鍵重跑（快取優先）
uv run python -m src.web.app               # 本機研究控制台
```

## 協作原則（若兩人共用）
- 共用：`src/ingest`、`src/clean`、`tests` 中的資料與偏誤測試。
- 各自獨立：`config` 中的因子細節（若有差異）、結論、個股覆盤標的、簡報。
- 共用程式碼修改需走 PR，另一人 review。
