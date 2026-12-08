# pilot_v1_method — Frozen Result Manifest

- 版本：`pilot_v1_method`
- 凍結時間：2026-12-08T14:15:43+08:00
- 結果來源 commit：`c564dc8`
- 研究規格：SPEC v3（方法修正版）
- 測試：139 passed; ruff clean
- 宇宙：97 檔（84 現行 + 13 下市）
- 持有：持有至下次再平衡日開盤
- 基準：TAIEX 報酬指數（FinMind TaiwanStockTotalReturnIndex，close-to-close）
- 月數：142
- 多空淨年化：-5.4%
- Q5 淨年化：+12.3%
- Q5 對 TAIEX alpha：+0.2%（t +0.05）

## 核心檔案 SHA-256

| 檔案 | SHA-256 |
|---|---|
| `config_main.yaml` | `d00711aed790b0e2221090c7b59bdac1a4700fbaea3f90c784bfb8a6038f79b4` |
| `pilot_universe.csv` | `11993cf1c4c1a4a6e97de3935a26c694d41255687c6186f523bf75a70158b162` |
| `research_report.md` | `d5239389e123958e8b125766a2940f8a5d7b2db56e81b523d62491ae12227901` |
| `research_summary.json` | `612ad7f26ae82b09d7622c8bc09965bcf842e77642aaad7dadffe19d2bb0157a` |
| `data_quality.md` | `f477262aebccaa32a9b3bd10b2f57215cf6ac29f3c26274f13ec80cf6ee14b5b` |
| `robustness.json` | `7a010e670b64877e0b0f891b990cedb2adbda4e4148945ccc8d98a240375f380` |
| `tables/multiple_testing.csv` | `2bdb40f270947d6196d2991607ae2aad0d2d4195d728db3ec597e536614d803f` |
| `tables/concentration_stocks.csv` | `93216a16c5c5451d87fc68e8b8d1c9bc12fa19ff320c6778cc334f4499ec0ca4` |
| `tables/concentration_industries.csv` | `339c218820c2fbb68da87ce19675921fb32499f35ab407c9de3ad8cb2c0cda6c` |

完整 29 個檔案雜湊見 `MANIFEST.json`。

## 內容

- `research_report.md`：方法修正版完整報告
- `research_summary.json`：網站與 API 使用
- `data_quality.md`、`tables/`、`figures/`：資料品質、表格與圖表
- `config_main.yaml`、`pilot_universe.csv`：凍結時快照

## 重要限制

- 固定 97 檔 TWSE pilot 宇宙，不是完整上市櫃宇宙。
- 無逐檔實際公告日，主版本採次月 11 日保守進場；R5 標 N/A。
- 組合 open-to-open、TAIEX 基準 close-to-close，存在少許日內 alignment 差異。
- 持有至下次再平衡日開盤；最後一個 cohort 因缺下一次再平衡日不評價。
- 此目錄已凍結，不得覆寫；重跑請使用新的版本名稱。
