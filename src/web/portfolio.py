"""量化智研作品集與職能對照資料。

提供 `/api/portfolio` 與總覽頁品牌區塊使用；內容以實際專案完成的功能為準，
不宣稱未驗證的數字或外部獎項。
"""

from __future__ import annotations

from typing import Any

BRAND: dict[str, Any] = {
    "name": "量化智研",
    "english": "Quant Intelligence",
    "mark": "QI",
    "subtitle": "Data Architecture · Graph RAG · Decision Intelligence",
    "headline": "把資料治理、知識圖譜與生成式 AI，做成可驗證的研究平台",
    "summary": "從 ETL、資料契約、風險模型，到 RAG／Graph RAG、Agent 流程與 Power BI 語意層，用工程紀律把不確定的問題拆成可重現、可評測、可交付的系統。",  # noqa: E501
    "focus": "AI Engineer · Data Architect / BI · Full Stack · Frontend / UX",
    "tags": ["GenAI / RAG / Agent", "Knowledge Graph", "Power BI / ETL", "FastAPI / React / Electron"],
    "note": "作品集以三個真實專案串起能力：法律 RAG、醫療研究工作台、金融量化平台。",
}

TRACKS: list[dict[str, Any]] = [
    {
        "id": "ai-engineer",
        "title": "AI Engineer",
        "subtitle": "GenAI · RAG · Agent · LLM",
        "tone": "teal",
        "summary": "把檢索、引用、圖形擴展、工具白名單與評測做成可維運系統，而不是只串 API。",
        "skills": ["RAG / Graph RAG", "Agent workflow", "Evaluation（Recall@K / MRR / nDCG）", "Citation grounding", "本機 LLM 與 fallback"],  # noqa: E501
        "projects": ["Judgment RAG", "量化智研 Graph RAG 沙盒", "MIA 模型治理"],
        "proof": "Judgment RAG 版本化條文索引與引用問答；本平台可重算的 Graph RAG 檢索評測。",
        "href": "#/ai-lab",
        "href_label": "打開 AI 實驗室",
    },
    {
        "id": "data-architect",
        "title": "Data Architect / Knowledge Graph / BI",
        "subtitle": "ETL · Ontology · Data Contract · Power BI",
        "tone": "blue",
        "summary": "從資料源、schema、lineage 到語意層與 Power BI，讓資料能被信任、追溯與重複使用。",
        "skills": ["Parquet / PostgreSQL / Qdrant", "Neo4j / Cypher", "Star schema & DAX", "資料契約與品質檢查", "Point-in-time 設計"],  # noqa: E501
        "projects": ["量化智研資料平台", "Judgment RAG 版本化資料", "Neo4j Graph RAG 圖譜"],
        "proof": "Power BI-ready 星型模型（維度表＋事實表）與 manifest、checksum、資料品質檢查。",
        "href": "#/bi",
        "href_label": "查看 BI 資料模型",
    },
    {
        "id": "full-stack",
        "title": "Full Stack Developer",
        "subtitle": "Pipeline · API · SPA · Desktop",
        "tone": "amber",
        "summary": "從資料管線、FastAPI 白名單 API、背景任務到桌面 App，交付可操作的端到端系統。",
        "skills": ["FastAPI / Pydantic", "Vanilla JS SPA", "Electron + React + TypeScript", "Docker Compose", "任務佇列與狀態輪詢"],  # noqa: E501
        "projects": ["量化智研控制台與選單列 App", "Judgment RAG 控制台", "MIA Workstation"],
        "proof": "本機 8787 控制台：白名單動作、執行紀錄抽屜、Pipeline 狀態與模型工作台。",
        "href": "#/platform",
        "href_label": "查看平台架構",
    },
    {
        "id": "frontend-ux",
        "title": "Frontend / UX",
        "subtitle": "資訊架構 · 互動視覺化 · 無障礙",
        "tone": "purple",
        "summary": "在高資訊密度下仍讓使用者看懂資料狀態、限制與下一步，減少誤讀與操作成本。",
        "skills": ["資訊架構與導覽", "資料視覺化", "狀態／錯誤／空狀態", "鍵盤與無障礙", "研究工作台互動"],
        "projects": ["量化智研功能導向總覽", "MIA 多模組工作台", "Pipeline 流程圖"],
        "proof": "以功能卡重整總覽、模型矩陣互動與可得性標示，讓研究限制可見。",
        "href": "#/overview",
        "href_label": "回到總覽",
    },
]

PROJECTS: list[dict[str, Any]] = [
    {
        "id": "judgment",
        "name": "Judgment RAG",
        "kicker": "LEGAL AI · VERSIONED RAG",
        "domain": "法律",
        "role": "AI Engineer · Data Architect · Full Stack",
        "tone": "teal",
        "summary": "判決檢索與法規引用問答平台：從全國法規資料庫與司法院開放資料下載、版本化儲存，到混合檢索與本機 LLM 回答。",  # noqa: E501
        "problem": "法律資料常更新、格式不穩且需要可追溯引用；不能只做一次性的向量化。",
        "approach": [
            "下載 ZIP 先寫入不可變原始 Parquet，再以原始 SHA-256 與語意雜湊判斷是否有新版本。",
            "PostgreSQL 保存法規、條文快照與 added／modified／removed 變更事件；Qdrant 建立版本化判決與條文索引。",
            "FastAPI + Vanilla JS 控制台提供下載、匯入、品質檢查、題庫與 RAG Benchmark；llama.cpp 提供本機回答與 primary／fallback 健康探測。",  # noqa: E501
        ],
        "highlights": [
            {"label": "版本治理", "value": "原始 ZIP → Parquet → DB snapshot", "note": "舊版本不覆蓋，索引與 DB 版本需一起還原"},  # noqa: E501
            {"label": "檢索架構", "value": "PostgreSQL + Qdrant + 引用", "note": "條文與判決分層，回覆附出處"},
            {"label": "可維運", "value": "健康探測 + 備份還原腳本", "note": "檢查、重試、hash 驗證與 fallback"},
        ],
        "stack": ["Python", "FastAPI", "PostgreSQL", "Qdrant", "Parquet", "Vanilla JS", "llama.cpp", "Docker"],
        "links": [{"label": "對照 AI 實驗室", "href": "#/ai-lab"}, {"label": "平台架構", "href": "#/platform"}],
    },
    {
        "id": "mia",
        "name": "MIA Workstation",
        "kicker": "MEDICAL AI · WORKSTATION",
        "domain": "醫療",
        "role": "Frontend / UX · Full Stack · ML Systems",
        "tone": "blue",
        "summary": "以 Electron + React + TypeScript 打造的醫療影像與 EEG 研究工作台，重視研究治理、可重現分析與清楚的操作邊界。",  # noqa: E501
        "problem": "醫療訊號格式多（DICOM、EDF、BrainVision 等）、分析流程長，且研究用途與臨床用途不能混為一談。",
        "approach": [
            "本機 DICOM 檢視、DICOMweb／DIMSE PACS 連線與多通道 EEG 波形工作台，支援大量資料的 min/max 包封顯示。",
            "PyTorch 模型工作台：AST 白名單訓練、subject-wise 切分、混淆矩陣／AUROC／ECE、模型卡與不可變版本生命週期。",
            "資料治理閘門：manifest／approval／license 檢查與 DICOM privacy inspection；研究方法與限制直接顯示在介面。",
        ],
        "highlights": [
            {"label": "桌面架構", "value": "Electron + React + TypeScript", "note": "嚴格 CSP、主程序 IPC 白名單與跨平台打包"},  # noqa: E501
            {"label": "分析引擎", "value": "MNE + PyTorch + ONNX", "note": "本機或 GPU 後端，研究性結果明確標示"},
            {"label": "治理", "value": "A1 Gate + 隱私檢查", "note": "fail 不可人工放行，稽核紀錄保留"},
        ],
        "stack": ["Electron", "React", "TypeScript", "Python", "FastAPI", "MNE", "PyTorch", "ONNX", "Docker"],
        "links": [{"label": "能力對照", "href": "#/portfolio"}, {"label": "平台架構", "href": "#/platform"}],
    },
    {
        "id": "quant",
        "name": "量化智研 Quant Intelligence",
        "kicker": "FINANCE · RESEARCH PLATFORM",
        "domain": "金融",
        "role": "AI Engineer · Data Architect · Full Stack · Frontend",
        "tone": "amber",
        "summary": "本平台：台股月營收驚喜（SURP）× 法人籌碼研究，從 point-in-time 資料管線、風險模型到 Graph RAG 沙盒與 Power BI 匯出。",  # noqa: E501
        "problem": "研究資料容易有未來資訊洩漏、版本混亂與難以交付；負面結果也必須被保留與理解。",
        "approach": [
            "資料由 FinMind／官方 OpenAPI 混合來源進入 clean Parquet，所有研究參數集中在 config/main.yaml，特徵以 point-in-time 測試保護。",  # noqa: E501
            "報告與結果版本凍結（pilot_v0／pilot_v1_method），樣本內 2013–2019、樣本外 2020 起，2025–2026 holdout 實體隔離。",  # noqa: E501
            "加入 Barra-style 風險模型（prototype、如實標示未通過驗收）、Graph RAG 評測沙盒與 Power BI 星型模型資料契約。",  # noqa: E501
        ],
        "highlights": [
            {"label": "研究紀律", "value": "Point-in-time + 凍結版本", "note": "改未來資料不影響過去特徵；負面結果保留"},  # noqa: E501
            {"label": "資料交付", "value": "Power BI 星型模型 + manifest", "note": "維度表／事實表、checksum 與品質檢查"},  # noqa: E501
            {"label": "AI 實驗", "value": "Graph RAG 可重算評測", "note": "Recall@3／MRR／nDCG@3 與 Neo4j Cypher 匯出"},
        ],
        "stack": ["Python", "FastAPI", "Polars / pandas", "Parquet", "Power BI", "Neo4j / Cypher", "Vanilla JS", "SwiftUI"],  # noqa: E501
        "links": [
            {"label": "Power BI 資料層", "href": "#/bi"},
            {"label": "AI 實驗室", "href": "#/ai-lab"},
            {"label": "研究報告", "href": "#/research"},
        ],
    },
]

PRINCIPLES: list[dict[str, str]] = [
    {
        "title": "可重現",
        "detail": "參數集中在 config、版本凍結、資料快照與 manifest；同一份輸入能重算同一份輸出。",
    },
    {
        "title": "可驗證",
        "detail": "Point-in-time 測試、模型驗收 gate、RAG 固定題庫指標；不過關就標示未通過。",
    },
    {
        "title": "可觀測",
        "detail": "Pipeline 節點燈號、執行紀錄、資料新鮮度與健康探測，讓失敗與阻塞看得見。",
    },
    {
        "title": "可交付",
        "detail": "本機控制台、凍結報告、唯讀 demo 分級與 Power BI 資料模型，讓成果能被別人使用。",
    },
]

INDUSTRY_CASES: list[dict[str, str]] = [
    {
        "domain": "法律",
        "project": "Judgment RAG",
        "takeaway": "先把法規／判決拆成可版本化的實體，再談檢索與回答；引用與變更紀錄是核心需求。",
    },
    {
        "domain": "醫療",
        "project": "MIA Workstation",
        "takeaway": "DICOM／EEG 的格式與研究治理比模型本身更先決；介面要把用途邊界說清楚。",
    },
    {
        "domain": "金融",
        "project": "量化智研",
        "takeaway": "point-in-time、成本、holdout 與負面結果決定研究是否可信，而不是只追求漂亮的回測曲線。",
    },
]

WORK_STYLE: list[dict[str, str]] = [
    {
        "title": "責任與當責",
        "detail": "從需求拆解、資料驗證、實作到文件與測試，對交付結果負責；未通過的驗收不改成通過。",
    },
    {
        "title": "溝通協作",
        "detail": "以規格、決策登錄與可操作 demo 對齊認知；把限制、假設與待決問題寫在大家看得到的地方。",
    },
    {
        "title": "快速學習",
        "detail": "面對陌生領域先建立資料字典、流程圖與最小可驗證 vertical slice，再逐步擴大。",
    },
    {
        "title": "獨立工作",
        "detail": "能自行拆解問題、安排優先序與建立檢查點，也能在需要時明確提出阻塞點。",
    },
]


def portfolio_payload() -> dict[str, Any]:
    """回傳作品集頁所需資料。"""
    return {
        "brand": BRAND,
        "tracks": TRACKS,
        "projects": PROJECTS,
        "principles": PRINCIPLES,
        "industry_cases": INDUSTRY_CASES,
        "work_style": WORK_STYLE,
        "job_alignment_note": "對照東海大學 AI 中心 AI Engineer 職能：GenAI／Agent／LLM／RAG、Data Architect／Knowledge Graph／BI（Power BI／ETL／Neo4j）、Full Stack 與 Frontend／UX；以可操作的作品與可重算的評測呈現。",  # noqa: E501
    }
