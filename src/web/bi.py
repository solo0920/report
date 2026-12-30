"""Power BI 資料層頁面的 payload 組裝。"""

from __future__ import annotations

from typing import Any

from src.export.bi_export import ensure_export


def bi_payload() -> dict[str, Any]:
    """回傳 BI manifest 摘要、表格預覽、Power BI 載入指南與 DAX 指標。"""
    manifest = ensure_export()
    tables = manifest.get("tables") or {}
    table_list: list[dict[str, Any]] = []
    total_rows = 0
    for name, meta in tables.items():
        rows = int(meta.get("row_count") or 0)
        total_rows += rows
        table_list.append(
            {
                "name": name,
                "kind": "dimension" if name.startswith("dim_") else "fact",
                "file": meta.get("file"),
                "description": meta.get("description"),
                "grain": meta.get("grain"),
                "primary_key": meta.get("primary_key"),
                "source": meta.get("source"),
                "row_count": rows,
                "columns": meta.get("columns") or [],
                "checksum_sha256": meta.get("checksum_sha256"),
                "preview": meta.get("preview") or [],
                "download_url": f"/api/bi/download/{name}",
            }
        )
    checks = manifest.get("checks") or []
    return {
        "contract_version": manifest.get("contract_version"),
        "generated_at": manifest.get("generated_at"),
        "period": manifest.get("period") or {},
        "star_schema": manifest.get("star_schema") or {},
        "tables": table_list,
        "totals": {
            "tables": len(table_list),
            "dimensions": sum(1 for item in table_list if item["kind"] == "dimension"),
            "facts": sum(1 for item in table_list if item["kind"] == "fact"),
            "rows": total_rows,
            "checks": len(checks),
            "checks_passed": sum(1 for item in checks if item.get("passed")),
        },
        "checks": checks,
        "all_checks_passed": bool(manifest.get("all_checks_passed")),
        "load_steps": [
            {
                "step": "01",
                "title": "取得資料",
                "detail": "Power BI Desktop → 取得資料 → 文字/CSV（或 PostgreSQL 連接器）。先載入 dim_security、dim_date、dim_factor。",  # noqa: E501
            },
            {
                "step": "02",
                "title": "載入事實表",
                "detail": "載入 fact_monthly_revenue、fact_surp_events、fact_institutional_monthly、fact_performance、fact_risk_validation。",  # noqa: E501
            },
            {
                "step": "03",
                "title": "建立關聯",
                "detail": "fact_*.stock_id → dim_security.stock_id；日期欄位對應 dim_date.date_key；dim_factor.factor_name 對應風險模型因子。",  # noqa: E501
            },
            {
                "step": "04",
                "title": "設定日期表與 DAX",
                "detail": "在 Power BI 將 dim_date 標記為日期表，建立營收、SURP、籌碼與風險驗收量值。",
            },
            {
                "step": "05",
                "title": "對帳",
                "detail": "以 manifest 的 row_count／checksum／checks 對照 Power BI 列數；重新匯出時重跑同一支 CLI。",
            },
        ],
        "connection_options": [
            {
                "name": "CSV 資料夾（最快）",
                "detail": "reports/bi_export/ 內含 CSV 與 manifest.json；適合單機展示與每次重跑覆蓋。",
                "tag": "Power BI Desktop",
            },
            {
                "name": "PostgreSQL 連接器",
                "detail": "將同一份星型模型載入 PostgreSQL schema 後，Power BI 可用 PostgreSQL 連接器與排程重新整理。",
                "tag": "團隊／排程",
            },
            {
                "name": "Parquet（進階）",
                "detail": "同契約可從 data/clean 與 data/features 的 Parquet 重建，適合較大量或 DuckDB 查詢。",
                "tag": "Lakehouse",
            },
        ],
        "dax_measures": [
            {
                "name": "營收總額",
                "expression": "SUM(fact_monthly_revenue[revenue])",
                "description": "研究期間月營收合計（TWD）。",
            },
            {
                "name": "SURP 事件數",
                "expression": "COUNTROWS(fact_surp_events)",
                "description": "研究期間有效 SURP 事件列數。",
            },
            {
                "name": "平均 SURP",
                "expression": "AVERAGE(fact_surp_events[surp])",
                "description": "事件層級標準化營收驚喜平均。",
            },
            {
                "name": "外資淨買超（月）",
                "expression": "SUM(fact_institutional_monthly[foreign_net_shares])",
                "description": "依 stock_id × year_month 彙總的外資買賣超股數。",
            },
            {
                "name": "風險模型通過數",
                "expression": "CALCULATE(COUNTROWS(fact_risk_validation), fact_risk_validation[passed] = TRUE())",
                "description": "bias 落在驗收區間的模型數；prototype 仍不宣稱可上線。",
            },
            {
                "name": "主版本 Sharpe",
                "expression": "CALCULATE(MAX(fact_performance[value]), fact_performance[portfolio] = \"long_short_net\", fact_performance[metric] = \"sharpe\")",  # noqa: E501
                "description": "Pilot 主版本多空淨 Sharpe（研究樣本）。",
            },
        ],
        "notes": [
            "匯出期間預設為 config/main.yaml 的 2013–2024 研究樣本；holdout 2025–2026 不進 BI 匯出，避免展示層洩漏。",
            "所有數字來自現有資料檔；若資料更新，請執行 `uv run python -m src.export.bi_export` 重建 manifest 與 CSV。",
            "Power BI 範例量值放在本頁供講解；實際 .pbix 檔由使用者在 Power BI Desktop 建立。",
        ],
    }
