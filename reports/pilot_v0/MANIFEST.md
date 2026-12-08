# Pilot v0 — Frozen Result Manifest

- 版本：`pilot_v0`
- 凍結時間：2026-12-08T07:47:19+08:00
- 結果來源 commit：`b1b305a`（reports/ 產生時的最新 commit）
- 研究規格：SPEC v3（Pilot v0 凍結）
- 結果產生時間：2026-12-08T02:09:27+08:00
- 資料抓取完成時間：2026-12-08T02:04:43+08:00
- 宇宙：97 檔（84 現行 + 13 下市）
- 測試：89 passed；`ruff check` clean

## 快照與雜湊（SHA-256）

| 檔案 | SHA-256 |
|---|---|
| `config/main.yaml` | `de5ec22f00b81b696c59256537214d66a04fdd56387b51388c9a29dd1b2a3254` |
| `config/pilot_universe.csv` | `11993cf1c4c1a4a6e97de3935a26c694d41255687c6186f523bf75a70158b162` |
| `reports/pilot_v0/research_report.md` | `81b14cda09ee9ecdbfef795914ce4217e8a8de50af77b81ab90dbef4b2ce48d1` |
| `reports/pilot_v0/research_summary.json` | `f0df344c5f17de5dd40e2770e93ba65d8706afc04a08713c19339314f6324584` |
| `reports/pilot_v0/data_quality.md` | `f9cd7e2937e83f6fd607fceab7fe4b1208ffe298c2b36fccf05283702af4dc6d` |


> 註：`pilot_universe.csv` 快照已補上 v3 的 `selection_reason` / `selected_as_of` metadata；股票集合與結果來源 commit `b1b305a` 相同（97 檔），僅欄位擴充，未改選股。


> 註：`config_main.yaml` 與結果來源 commit `b1b305a` 的差異僅為 `research.output_version` 與 `research.default_result_version` 兩個版本管理欄位；研究參數未變。

## 內容

- `research_report.md`：完整 Pilot 報告（僅供 pilot 參考，不作結論）
- `research_summary.json`：網站與 API 使用
- `data_quality.md`：資料覆蓋與已知限制
- `robustness.json`、`tables/`：R1–R8、IC、FM、環境、容量等表
- `figures/`：報告圖表
- `universe_stats.csv`：每檔資料覆蓋、平均 SURP、Q5 入選與貢獻
- `q5_contributions.csv`：Q5 每月每檔權重與報酬貢獻
- `config_main.yaml`、`pilot_universe.csv`：凍結時快照

## 重現

此目錄已凍結，**不得覆寫**。重跑請使用新的 `research.output_version`，例如：

```bash
uv run python -m src.inference.run_main --version pilot_v1_method
```

網站預設讀取 `pilot_v0`，可切換其他版本。

## 重要限制

- Pilot 宇宙以 2026 年市值／產業挑選後回測 2013–2024，存在選擇與前視偏誤。
- 僅 TWSE，偏大型股；不是完整上市櫃宇宙。
- 無逐檔實際公告日，採次月 11 日保守進場。
- 無可靠歷史市值，滑價以 60 日 ADV 分級代理。
- 固定 20 日持有與月度再平衡可能有 0–2 日 cohort 重疊（Q11）。
