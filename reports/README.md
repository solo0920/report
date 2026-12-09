# Reports

`reports/` 是**結果版本容器**；每個研究版本一個子目錄。網站與 API 以版本名稱讀取，
不再假設結果在 `reports/` 根目錄。

| 目錄 | 內容 |
|---|---|
| `pilot_v0/` | **已凍結**的 Pilot v0（97 檔、SPEC v2 方法）；不得覆寫 |
| `pilot_v1_method/` | **已凍結**的方法修正版：持有至下次再平衡日開盤、TAIEX 報酬指數基準；tag `pilot-v1-method` |
| `pilot_v1_adjusted/` | 公司行動參考價修正後重跑；未凍結，與 `pilot_v1_method` 並列比較 |
| `risk_v1/` | Reduced Barra-style 風險模型 live 診斷（資料移動中；最新為 306 檔） |
| `risk_v1_pilot/` | Pilot 97 檔 + Size 的風險模型輸出（等權 bias 1.190） |
| `risk_v1_snapshot_306/` | 以 08:55 pre-fix incomplete snapshot 重跑（等權 bias 1.509；不可作基準） |
| `risk_v1_snapshot_306_fixed/` | 以 10:03 zero-price/1529 修正後 incomplete snapshot 重跑（等權 bias 1.504；不可作基準） |
| `risk_v1_snapshot_306_complete/` | 以 10:43 complete snapshot 重跑；預設排除 open/data-error flags（等權 bias 1.219；`model_ready=false`） |
| `risk_v1_snapshot_306_complete_g12/` | g12 產業候選（排除 flags；等權 bias 1.214；2019–22 1.287；未通過） |
| `risk_v1_snapshot_306_complete_nosize/` | 無 Size 對照（平均檔數 197.4；bias 1.171；生存者偏誤診斷） |
| `risk_ablation/` | 固定 306 檔的資料處理 ablation（zero-price／actions／shares） |
| `risk_diagnostics/` | 月度／年度 bias、半衰期敏感度、產業分布與 flags 對照 |
| `checkpoints/` | 500／1,000／2,218 檔檢查點診斷 |
| `holdout/` | 一次性 holdout claim 紀錄（`run_record.json`） |
| `data_quality/` | True-gap classifier v0：`gap_classification.csv`、`gap_summary.json`、`GAP_REVIEW.md` |
| `dev/` | 預設開發輸出（`research.output_version = dev`） |
| 其他版本 | 例如後續完整宇宙版本 |

每個版本目錄應包含：

```
<version>/
├── MANIFEST.md             # 凍結版本才有：commit、設定快照、雜湊、抓取日、測試數
├── research_report.md
├── research_summary.json
├── data_quality.md
├── robustness.json
├── config_main.yaml        # 設定快照（凍結版本）
├── pilot_universe.csv      # 宇宙快照（凍結版本）
├── figures/*.png
└── tables/
    ├── universe_stats.csv
    ├── q5_contributions.csv
    └── ...（IC、FM、環境、容量等）
```

## 重現

```bash
# 寫入預設版本 dev（不得寫入 pilot_v0）
uv run python -m src.inference.run_main

# 指定新版本
uv run python -m src.inference.run_main --version pilot_v1_method

# 資料抓取（快取優先）
uv run python -m src.ingest.run
```

## 網站

```bash
uv run python -m src.web.app
# http://127.0.0.1:8787
```

研究報告頁與宇宙頁都有版本選擇器；預設讀取 `research.default_result_version`
（`pilot_v1_method`）。

## 注意

- **`pilot_v0/` 不得覆寫**；`src/report/versions.py` 會拒絕寫入含 `MANIFEST.md` 的版本。
- 圖表由腳本重現，不手動修圖。
- Pilot 的限制見 `pilot_v0/MANIFEST.md` 與 `pilot_v0/research_report.md`。
- 若資料抓取被 FinMind 免費額度中斷，重跑時會從 `data/raw/finmind/` 快取續傳。
