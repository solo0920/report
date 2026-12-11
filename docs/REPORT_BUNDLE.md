# 個股報告 Bundle 與 Diff（P1）

> 目的：讓報告從「每次即時生成」變成「可追溯、可比較、可凍結」的產物。
> 這不是研究結果 freeze；研究結果仍以 `reports/pilot_v1_method/MANIFEST.md` 為準。

## 1. 凍結 bundle

```bash
uv run python -m src.report.stock_bundle \
  --code 2330 \
  --version pilot_v1_method \
  --sections summary,overview,financials,swot,data_quality,disclaimer \
  --output reports/stock/2330_pilot_v1_method
```

輸出：

```text
reports/stock/2330_pilot_v1_method/
├── report.pdf
├── report.json
├── report.md
├── one_pager.pdf
├── one_pager.md
├── report_run.json
└── MANIFEST.json
```

- `one_pager.pdf`：一頁式 memo（六個關鍵數字、資料新鮮度、本次變化、限制）。
  可加 `--previous old/report.json` 顯示與前一版的差異；沒有前一版時明示「第一份凍結版本」。
- `report_run.json`：`report_id`、`snapshot_id`、`config_hash`、`git_commit`、`git_dirty`、
  `git_diff_sha256`、`input_hashes`、`holdout_policy_sha256`、`dataset_as_of`、
  `stale_datasets`、`sections`。
- `MANIFEST.json`：每個檔案的 SHA-256 與 `report_id`。
- 目錄已存在時**拒絕覆寫**；要重跑請換版本名稱。
- 工作區有未提交變更時**預設拒絕凍結**（`report.git_dirty`）；`--allow-dirty` 只能產生本機草稿，manifest 會標 `dirty_override=true`。
- 目前資料是 live，不是研究 snapshot；`snapshot_id=null`。若工作區有未提交變更，
  `git_dirty=true`，封面顯示「live（工作區有未提交變更）」。

## 2. 報告 Diff

```bash
uv run python -m src.report.diff old/report.json new/report.json
```

控制台 `#/research` 也有「報告版本比較」：選兩個 `reports/stock/*` bundle，
呼叫 `GET /api/stocks/reports/diff?old=&new=`，以表格顯示方法／資料／指標變更。

分類：

- **方法變更**：`config_hash`、`git_commit`、`version`、`schema_version`、holdout policy、章節組合。
- **資料變更**：`data_as_of`、`dataset_as_of`、`input_hashes`、`stale_datasets`。
- **指標變更**：以「章節 id / 指標 label」比較；若同時有資料變更，標記
  `caused_by_data_change=true`，不硬說是市場變化。

Diff 只比較 `report.json`，不比較 PDF 文字；PDF 排版變動不會被誤認為研究變化。

## 3. Tier 1 demo card（對外展示用）

```bash
uv run python -m src.report.demo_one_pager \
  --code 2330 --version pilot_v1_method \
  --output reports/demo/stock_cards/2330
```

- 只輸出衍生量：SURP、Q5 入選月數／平均 SURP／Q5 貢獻、TTM 淨利率／ROE、負債比、
  PER／PBR 百分位。
- 不含原始價格、營收金額、法人張數、PER／PBR 原值、個股報酬序列。
- 產生 `demo_card.pdf`、`demo_card.json`、`MANIFEST.json`；JSON 會對
  `config/demo_forbidden_fields.yaml` 做欄位掃描，通過才寫 manifest。
- 這是 Tier 1；8788 demo 仍只讀已凍結 bundle，且要再過一次授權與欄位白名單。

## 4. 對外展示前

- 先查 `docs/DATA_TERMS.md`；FinMind 原始序列不得再散布。
- 8788 demo 只放已凍結、已授權的 bundle；`report.pdf`／`report.json` 是否可公開，
  取決於授權與欄位白名單，不是「有 MANIFEST 就可以」。
