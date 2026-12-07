# Reports

此目錄由 `src/research/runner.py` 自動產生，請勿手動修改數字或圖表。

| 檔案 | 內容 |
|---|---|
| `research_report.md` | 完整 pilot 研究報告（方法、績效、FM、籌碼、穩健性、容量、個股覆盤、限制） |
| `research_summary.json` | 網站與後續程式使用的結構化摘要（headline、tables、figures、cases） |
| `data_quality.md` | 資料覆蓋、價格連續性、抓取失敗與已知限制 |
| `robustness.json` | R1–R8 穩健性表（由 `run_robust` 更新） |
| `figures/` | 報告與網站圖表（PNG，深色底） |
| `tables/` | 可下載的 CSV 表格 |

## 重現

```bash
uv run python -m src.ingest.run
uv run python -m src.inference.run_main
uv run python -m src.inference.run_robust
```

網站：

```bash
uv run python -m src.web.app
# http://127.0.0.1:8787
```

## 注意

- 這是 **pilot**，樣本與公告日處理有已知限制；請先讀 `research_report.md` 的「限制與下一步」。
- 圖表由腳本重現，不手動修圖。
- 若資料抓取被 FinMind 免費額度中斷，重跑時會從 `data/raw/finmind/` 快取續傳。
