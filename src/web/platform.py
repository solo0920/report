"""平台架構頁資料：端到端分層、資料流、BI 與 AI 證據摘要。"""

from __future__ import annotations

from typing import Any

from src.ai.graph_rag_demo import demo_payload
from src.export.bi_export import ensure_export
from src.web.portfolio import BRAND, PRINCIPLES, TRACKS


def _bi_summary() -> dict[str, Any]:
    manifest = ensure_export()
    tables = manifest.get("tables") or {}
    total_rows = sum(int(meta.get("row_count") or 0) for meta in tables.values())
    return {
        "available": bool(tables),
        "contract_version": manifest.get("contract_version"),
        "generated_at": manifest.get("generated_at"),
        "period": manifest.get("period") or {},
        "tables": len(tables),
        "rows": total_rows,
        "all_checks_passed": bool(manifest.get("all_checks_passed")),
        "dimensions": len((manifest.get("star_schema") or {}).get("dimensions") or []),
        "facts": len((manifest.get("star_schema") or {}).get("facts") or []),
        "href": "#/bi",
    }


def _ai_summary() -> dict[str, Any]:
    demo = demo_payload()
    return {
        "available": True,
        "chunks": (demo.get("corpus") or {}).get("chunks"),
        "nodes": (demo.get("corpus") or {}).get("nodes"),
        "edges": (demo.get("corpus") or {}).get("edges"),
        "queries": (demo.get("corpus") or {}).get("queries"),
        "metrics": demo.get("metrics") or {},
        "href": "#/ai-lab",
    }


def platform_payload() -> dict[str, Any]:
    """回傳平台架構頁 payload。"""
    bi = _bi_summary()
    ai = _ai_summary()
    layers: list[dict[str, Any]] = [
        {
            "id": "sources",
            "index": "01",
            "title": "資料源與擷取",
            "eyebrow": "INGESTION",
            "summary": "官方 OpenAPI、開放資料與授權資料源；快取、頻率限制與斷點續傳是基本要求。",
            "tone": "teal",
            "components": [
                {"name": "TWSE／TPEx／TAIFEX OpenAPI", "detail": "最新快照與短期窗口；用於驗證與 metadata，不假裝可重建全部歷史。", "tag": "官方"},  # noqa: E501
                {"name": "FinMind（已凍結）", "detail": "pilot 主研究資料源；維持快取與額度控管。", "tag": "授權資料"},
                {"name": "全國法規／司法院開放資料", "detail": "Judgment RAG：ZIP 下載、SHA-256、原始 Parquet 備份。", "tag": "開放資料"},  # noqa: E501
                {"name": "PhysioNet／IDC", "detail": "MIA：manifest、approval、license gate 與 privacy inspection。", "tag": "研究治理"},  # noqa: E501
            ],
        },
        {
            "id": "storage",
            "index": "02",
            "title": "儲存與湖倉",
            "eyebrow": "STORAGE & LAKEHOUSE",
            "summary": "依查詢型態分工：Parquet 保存不可變事實，PostgreSQL 管版本與關聯，Qdrant 做向量檢索，Neo4j 表示實體關係。",  # noqa: E501
            "tone": "blue",
            "components": [
                {"name": "Parquet", "detail": "原始備份、clean／features、研究快照；schema 檢查與 holdout 隔離。", "tag": "湖倉"},  # noqa: E501
                {"name": "PostgreSQL", "detail": "Judgment RAG 法規版本、條文快照與判決 metadata；BI 可選 PostgreSQL 連接器。", "tag": "OLTP／DW"},  # noqa: E501
                {"name": "Qdrant", "detail": "判決與條文向量索引，與 PostgreSQL 索引版本一起還原。", "tag": "Vector DB"},  # noqa: E501
                {"name": "Neo4j（可選）", "detail": "Graph RAG 沙盒可匯出完整 Cypher（實體、chunks、MENTIONS、約束）；未啟動 Neo4j 也能重算評測。", "tag": "Graph DB"},  # noqa: E501
            ],
        },
        {
            "id": "contracts",
            "index": "03",
            "title": "資料契約與模型",
            "eyebrow": "DATA CONTRACT & ONTOLOGY",
            "summary": "把欄位、型別、主鍵、時間邊界與實體關係寫成可檢查的契約，讓研究、AI 與 BI 共用同一套語言。",
            "tone": "purple",
            "components": [
                {"name": "Star schema", "detail": "dim_security／dim_date／dim_factor 與事實表；manifest 記錄主鍵、列數與 checksum。", "tag": "Power BI"},  # noqa: E501
                {"name": "Point-in-time 特徵", "detail": "特徵只用訊號日已公開資料；測試改未來資料不改變過去特徵。", "tag": "研究契約"},  # noqa: E501
                {"name": "Ontology／Knowledge Graph", "detail": "Project、Capability、DataAsset、Domain、Role、Stack 節點與 49 條關係。", "tag": "圖譜"},  # noqa: E501
                {"name": "版本與 lineage", "detail": "config hash、git commit、snapshot id、報告版本與資料來源路徑。", "tag": "治理"},  # noqa: E501
            ],
        },
        {
            "id": "analytics",
            "index": "04",
            "title": "特徵與分析",
            "eyebrow": "FEATURE & ANALYTICS",
            "summary": "研究訊號、法人籌碼、成本與風險模型；結論保守，未通過驗收的模型保持 prototype。",
            "tone": "amber",
            "components": [
                {"name": "SURP 事件研究", "detail": "YoY 驚喜標準化、五分組、IC／Fama-MacBeth、雙重排序與成本後報酬。", "tag": "研究"},  # noqa: E501
                {"name": "Barra-style 風險模型", "detail": "市場、Beta、動能、殘差波動、流動性、Value、Size 與產業；bias 未通過前標 prototype。", "tag": "原型"},  # noqa: E501
                {"name": "可重現報告", "detail": "pilot_v0／pilot_v1_method 凍結，報告含資料品質、限制與版本。", "tag": "交付"},  # noqa: E501
            ],
        },
        {
            "id": "ai",
            "index": "05",
            "title": "AI／Graph RAG／Agent",
            "eyebrow": "GENAI LAYER",
            "summary": "檢索、引用、圖形擴展與評測分開處理；沒有評測就不說模型有效。",
            "tone": "teal",
            "components": [
                {"name": "Judgment RAG", "detail": "混合檢索（關鍵字／向量）＋引用與版本化索引；本機 LLM 與 fallback。", "tag": "RAG"},  # noqa: E501
                {"name": "Graph RAG 沙盒", "detail": f"{ai['chunks']} 個 chunk、{ai['nodes']} 節點、{ai['edges']} 邊；baseline vs 1-hop graph 重排。", "tag": "Graph RAG"},  # noqa: E501
                {"name": "Agent workflow", "detail": "工具白名單、人工確認、狀態檢查與可追溯紀錄；不在前端執行任意 shell。", "tag": "Agent"},  # noqa: E501
                {"name": "評測", "detail": f"{ai['queries']} 題固定題庫，Recall@3／MRR／nDCG@3 由程式計算。", "tag": "Evaluation"},  # noqa: E501
            ],
        },
        {
            "id": "delivery",
            "index": "06",
            "title": "應用與交付",
            "eyebrow": "APPLICATION & DELIVERY",
            "summary": "本機研究控制台、macOS 選單列 App、凍結報告與 Power BI 資料模型，全部走同一份資料契約。",
            "tone": "blue",
            "components": [
                {"name": "FastAPI + Vanilla JS 控制台", "detail": "只綁 127.0.0.1，Google OAuth allowlist，白名單動作與執行紀錄。", "tag": "8787"},  # noqa: E501
                {"name": "macOS 選單列 App", "detail": "reportctl schema 1.0 管理 web／demo phase、logs 與 diagnostics。", "tag": "MenuBar"},  # noqa: E501
                {"name": "Demo 8788", "detail": "唯讀凍結 bundle、授權檢查、無外部金鑰與外呼。", "tag": "對外展示"},
                {"name": "Power BI 資料模型", "detail": f"{bi['tables']} 張表、{bi['rows']:,} 列、{bi['dimensions']} 維度＋{bi['facts']} 事實表；manifest 與品質檢查。", "tag": "BI"},  # noqa: E501
                {"name": "MIA Workstation", "detail": "Electron 桌面 App；DICOM／EEG／PyTorch 模型工作台。", "tag": "Desktop"},  # noqa: E501
            ],
        },
    ]
    flow = [
        {"label": "Sources", "detail": "官方 API／開放資料／授權資料", "tone": "teal"},
        {"label": "Parquet Lake", "detail": "不可變備份・clean・features", "tone": "blue"},
        {"label": "Data Contract", "detail": "schema・主鍵・lineage・ontology", "tone": "purple"},
        {"label": "Analytics", "detail": "SURP・籌碼・風險模型", "tone": "amber"},
        {"label": "AI / Graph RAG", "detail": "retrieval・citation・eval", "tone": "teal"},
        {"label": "Delivery", "detail": "Console・MenuBar・Power BI・Demo", "tone": "blue"},
    ]
    return {
        "brand": BRAND,
        "layers": layers,
        "flow": flow,
        "bi": bi,
        "ai": ai,
        "tracks": TRACKS,
        "principles": PRINCIPLES,
        "note": "這是一份可操作的架構現況，不是概念圖：每個元件都連到本機程式、文件或可重算報表；未完成或未通過驗收的項目會明確標示。",  # noqa: E501
    }
