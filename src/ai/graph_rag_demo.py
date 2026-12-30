"""最小 Graph RAG 示範與離線評測。

這個模組刻意不呼叫外部 LLM 或向量資料庫：
- 以專案知識建立小型實體關係圖（可匯出 Cypher 載入 Neo4j）。
- 以 TF-IDF 關鍵字檢索作 baseline，再以 1-hop 圖形擴展重排（Graph RAG 示範）。
- 以標註題目計算 Recall@3、MRR、nDCG@3，所有數字皆由程式即時計算。

輸入時點：模組載入時使用靜態示範語料與關聯；不讀取研究 holdout。
輸出時點：API 呼叫時回傳檢索結果、圖結構與評測指標。
"""

from __future__ import annotations

import argparse
import json
import math
import re
from collections import Counter
from pathlib import Path
from typing import Any

_TOKEN_PATTERN = re.compile(r"[a-z0-9]+|[\u4e00-\u9fff]+")
_CYPHER_IDENTIFIER_PATTERN = re.compile(r"[^A-Za-z0-9_]")

NODES: list[dict[str, Any]] = [
    # 專案
    {
        "id": "project:judgment",
        "label": "Project",
        "name": "Judgment RAG",
        "aliases": ["judgment", "judgment rag", "判決檢索", "法規問答"],
        "description": "法律領域 RAG 平台：法規／判決下載、Parquet 備援、PostgreSQL 版本化、Qdrant 索引與引用式問答。",
    },
    {
        "id": "project:mia",
        "label": "Project",
        "name": "MIA Workstation",
        "aliases": ["mia", "mia workstation", "medical imaging", "eeg 工作站"],
        "description": "醫療影像與 EEG 研究工作站：DICOM、PACS、EEG 分析、PyTorch 模型信任治理。",
    },
    {
        "id": "project:quant",
        "label": "Project",
        "name": "量化智研 Quant Intelligence",
        "aliases": ["量化智研", "quant intelligence", "quant", "tw-surp-flow", "本平台"],
        "description": "台股月營收驚喜 × 法人籌碼研究平台，含 ETL、風險模型、Graph RAG 沙盒與 Power BI 匯出。",
    },
    # 能力／技術
    {
        "id": "capability:rag",
        "label": "Capability",
        "name": "RAG",
        "aliases": ["rag", "retrieval augmented generation", "檢索增強"],
        "description": "檢索、重排、引用與版本化索引。",
    },
    {
        "id": "capability:graphrag",
        "label": "Capability",
        "name": "Graph RAG",
        "aliases": ["graph rag", "graphrag", "知識圖譜", "知識圖譜檢索"],
        "description": "以實體關係擴展檢索，並用 Recall@K／MRR／nDCG 評估。",
    },
    {
        "id": "capability:agent",
        "label": "Capability",
        "name": "Agent Workflow",
        "aliases": ["agent", "agentic", "智慧代理", "代理流程"],
        "description": "工具白名單、狀態檢查、人工確認與可追溯執行紀錄。",
    },
    {
        "id": "capability:eval",
        "label": "Capability",
        "name": "Evaluation",
        "aliases": ["evaluation", "評測", "評估", "benchmark"],
        "description": "以固定題庫與可重算指標驗證系統，而不是只看 demo 畫面。",
    },
    {
        "id": "capability:etl",
        "label": "Capability",
        "name": "ETL / Data Contract",
        "aliases": ["etl", "data contract", "資料契約", "pipeline"],
        "description": "抓取、清洗、schema 檢查、lineage 與可重現匯出。",
    },
    {
        "id": "capability:risk_model",
        "label": "Capability",
        "name": "Risk Model",
        "aliases": ["risk model", "風險模型", "barra", "barra-style"],
        "description": "Reduced Barra-style 因子風險模型與驗收 gate。",
    },
    # 資料資產
    {
        "id": "asset:postgres",
        "label": "DataAsset",
        "name": "PostgreSQL",
        "aliases": ["postgresql", "postgres", "pg"],
        "description": "版本化中繼資料、條文快照與關聯式資料倉儲。",
    },
    {
        "id": "asset:qdrant",
        "label": "DataAsset",
        "name": "Qdrant",
        "aliases": ["qdrant", "向量索引", "vector"],
        "description": "判決與條文向量索引，搭配版本與 alias。",
    },
    {
        "id": "asset:neo4j",
        "label": "DataAsset",
        "name": "Neo4j",
        "aliases": ["neo4j", "cypher", "圖資料庫"],
        "description": "實體與關係圖；本平台可匯出完整 Cypher（含 chunks、MENTIONS 與約束）。",
    },
    {
        "id": "asset:parquet",
        "label": "DataAsset",
        "name": "Parquet",
        "aliases": ["parquet", "parquet 備份", "湖倉"],
        "description": "不可變原始備份與研究特徵表。",
    },
    {
        "id": "asset:powerbi",
        "label": "DataAsset",
        "name": "Power BI",
        "aliases": ["power bi", "powerbi", "bi", "星型模型", "dax"],
        "description": "Power BI-ready 星型模型、CSV 匯出、manifest 與 DAX 指標。",
    },
    # 領域
    {
        "id": "domain:legal",
        "label": "Domain",
        "name": "法律",
        "aliases": ["法律", "法規", "判決", "legal", "law"],
        "description": "法規／命令與金融法規判決資料。",
    },
    {
        "id": "domain:medical",
        "label": "Domain",
        "name": "醫療",
        "aliases": ["醫療", "medical", "臨床", "eeg", "dicom", "pacs"],
        "description": "醫學影像、EEG 訊號與研究治理。",
    },
    {
        "id": "domain:finance",
        "label": "Domain",
        "name": "金融",
        "aliases": ["金融", "finance", "台股", "量化", "月營收", "surp", "籌碼"],
        "description": "台股月營收、法人籌碼與風險模型。",
    },
    # 職能
    {
        "id": "role:ai",
        "label": "Role",
        "name": "AI Engineer (GenAI / RAG / Agent)",
        "aliases": ["ai engineer", "genai", "生成式 ai", "llm"],
        "description": "LLM、RAG、Graph RAG、Agent 編排與評測。",
    },
    {
        "id": "role:data",
        "label": "Role",
        "name": "Data Architect / Knowledge Graph / BI",
        "aliases": ["data architect", "資料架構", "knowledge graph", "bi engineer", "資料工程"],
        "description": "資料模型、ETL、知識圖譜、資料倉儲與 Power BI 語意層。",
    },
    {
        "id": "role:fullstack",
        "label": "Role",
        "name": "Full Stack Developer",
        "aliases": ["full stack", "fullstack", "全端", "fastapi"],
        "description": "FastAPI、SPA、Electron、Docker 與可觀測背景工作。",
    },
    {
        "id": "role:frontend",
        "label": "Role",
        "name": "Frontend / UX",
        "aliases": ["frontend", "ux", "前端", "使用者體驗", "無障礙"],
        "description": "控制台資訊架構、互動視覺化與無障礙操作流程。",
    },
    # 技術棧
    {
        "id": "stack:fastapi",
        "label": "Stack",
        "name": "FastAPI",
        "aliases": ["fastapi", "api 白名單"],
        "description": "本機 API、白名單指令與 SSE／輪詢式任務狀態。",
    },
    {
        "id": "stack:electron",
        "label": "Stack",
        "name": "Electron + React + TypeScript",
        "aliases": ["electron", "react", "typescript"],
        "description": "MIA 跨平台桌面工作站。",
    },
    {
        "id": "stack:ml",
        "label": "Stack",
        "name": "PyTorch + MNE + ONNX",
        "aliases": ["pytorch", "mne", "onnx", "模型工作台"],
        "description": "EEG 分析、訓練、驗收與部署 parity。",
    },
    {
        "id": "stack:docker",
        "label": "Stack",
        "name": "Docker Compose",
        "aliases": ["docker", "compose", "container"],
        "description": "PostgreSQL／Qdrant／後端服務與可重現環境。",
    },
]

EDGES: list[dict[str, str]] = [
    {"source": "project:judgment", "target": "domain:legal", "relation": "IN_DOMAIN"},
    {"source": "project:judgment", "target": "capability:rag", "relation": "IMPLEMENTS"},
    {"source": "project:judgment", "target": "asset:postgres", "relation": "USES"},
    {"source": "project:judgment", "target": "asset:qdrant", "relation": "USES"},
    {"source": "project:judgment", "target": "asset:parquet", "relation": "USES"},
    {"source": "project:judgment", "target": "stack:fastapi", "relation": "USES"},
    {"source": "project:judgment", "target": "role:ai", "relation": "SHOWCASES"},
    {"source": "project:judgment", "target": "role:data", "relation": "SHOWCASES"},
    {"source": "project:judgment", "target": "role:fullstack", "relation": "SHOWCASES"},
    {"source": "project:mia", "target": "domain:medical", "relation": "IN_DOMAIN"},
    {"source": "project:mia", "target": "stack:electron", "relation": "USES"},
    {"source": "project:mia", "target": "stack:ml", "relation": "USES"},
    {"source": "project:mia", "target": "stack:fastapi", "relation": "USES"},
    {"source": "project:mia", "target": "capability:eval", "relation": "IMPLEMENTS"},
    {"source": "project:mia", "target": "role:frontend", "relation": "SHOWCASES"},
    {"source": "project:mia", "target": "role:fullstack", "relation": "SHOWCASES"},
    {"source": "project:mia", "target": "role:ai", "relation": "SHOWCASES"},
    {"source": "project:quant", "target": "domain:finance", "relation": "IN_DOMAIN"},
    {"source": "project:quant", "target": "capability:etl", "relation": "IMPLEMENTS"},
    {"source": "project:quant", "target": "capability:risk_model", "relation": "IMPLEMENTS"},
    {"source": "project:quant", "target": "capability:graphrag", "relation": "IMPLEMENTS"},
    {"source": "project:quant", "target": "capability:eval", "relation": "IMPLEMENTS"},
    {"source": "project:quant", "target": "asset:parquet", "relation": "USES"},
    {"source": "project:quant", "target": "asset:powerbi", "relation": "USES"},
    {"source": "project:quant", "target": "stack:fastapi", "relation": "USES"},
    {"source": "project:quant", "target": "role:ai", "relation": "SHOWCASES"},
    {"source": "project:quant", "target": "role:data", "relation": "SHOWCASES"},
    {"source": "project:quant", "target": "role:fullstack", "relation": "SHOWCASES"},
    {"source": "project:quant", "target": "role:frontend", "relation": "SHOWCASES"},
    {"source": "capability:graphrag", "target": "capability:rag", "relation": "EXTENDS"},
    {"source": "capability:graphrag", "target": "asset:neo4j", "relation": "USES"},
    {"source": "capability:graphrag", "target": "capability:eval", "relation": "EVALUATED_BY"},
    {"source": "capability:agent", "target": "capability:rag", "relation": "USES"},
    {"source": "capability:agent", "target": "capability:graphrag", "relation": "USES"},
    {"source": "capability:agent", "target": "capability:eval", "relation": "EVALUATED_BY"},
    {"source": "asset:powerbi", "target": "asset:parquet", "relation": "CONSUMES"},
    {"source": "role:ai", "target": "capability:rag", "relation": "OWNS"},
    {"source": "role:ai", "target": "capability:graphrag", "relation": "OWNS"},
    {"source": "role:ai", "target": "capability:agent", "relation": "OWNS"},
    {"source": "role:ai", "target": "capability:eval", "relation": "OWNS"},
    {"source": "role:data", "target": "asset:postgres", "relation": "OWNS"},
    {"source": "role:data", "target": "asset:qdrant", "relation": "OWNS"},
    {"source": "role:data", "target": "asset:neo4j", "relation": "OWNS"},
    {"source": "role:data", "target": "asset:powerbi", "relation": "OWNS"},
    {"source": "role:data", "target": "capability:etl", "relation": "OWNS"},
    {"source": "role:fullstack", "target": "stack:fastapi", "relation": "OWNS"},
    {"source": "role:fullstack", "target": "stack:electron", "relation": "OWNS"},
    {"source": "role:fullstack", "target": "stack:docker", "relation": "OWNS"},
    {"source": "role:frontend", "target": "stack:electron", "relation": "OWNS"},
]

CHUNKS: list[dict[str, Any]] = [
    {
        "id": "judgment_overview",
        "title": "Judgment RAG：法律文件版本化與檢索",
        "text": "Judgment RAG 是一套法律領域的判決檢索與法規引用問答系統。它從全國法規資料庫與司法院開放資料下載法規、命令與判決，先寫入不可變原始 Parquet，再將版本與中繼資料寫入 PostgreSQL，並用 Qdrant 建立向量索引。FastAPI + Vanilla JS 控制台提供下載、索引、題庫與 RAG Benchmark；回答由本機 llama.cpp 服務產生並附引用。",  # noqa: E501
        "entities": ["project:judgment", "domain:legal", "capability:rag", "asset:parquet", "asset:postgres", "asset:qdrant", "stack:fastapi"],  # noqa: E501
    },
    {
        "id": "judgment_versioning",
        "title": "Judgment RAG：語意雜湊與不可變備份",
        "text": "法規更新以原始 JSON SHA-256 與語意雜湊雙層比對：欄位順序或空白變動不建立新版本，條文或法規中繼資料變動才寫入新的 law_dataset_versions，保留逐條 snapshot 與 added／modified／removed 變更事件。舊版本不覆蓋，被移除法規只標記 is_current=false；索引版本、PostgreSQL 與 Qdrant collection 必須一起備份還原。",  # noqa: E501
        "entities": ["project:judgment", "domain:legal", "asset:parquet", "asset:postgres", "asset:qdrant"],
    },
    {
        "id": "mia_overview",
        "title": "MIA Workstation：醫療影像與 EEG",
        "text": "MIA 是以 Electron + React + TypeScript 打造的跨平台醫療影像與 EEG 工作站。它提供本機 DICOM 檢視、DICOMweb／DIMSE PACS 連線、完整標籤與序列階層；EEG 工作台以 MNE 子程序讀取 EDF／BDF 等格式，提供多通道波形、min/max 包封、PSD、時頻圖與候選波形搜尋，並注重清楚的狀態、錯誤重試與可及性操作流程。",  # noqa: E501
        "entities": ["project:mia", "domain:medical", "stack:electron", "stack:ml"],
    },
    {
        "id": "mia_model_governance",
        "title": "MIA：PyTorch 模型工作台與研究治理",
        "text": "MIA 的 PyTorch 模型工作台支援 AST 白名單訓練、受試者切分、訓練／驗收／測試隔離、混淆矩陣、AUROC／AUPRC／ECE、模型卡與不可變版本生命週期。A1 Gate、threshold policy 與外部驗證皆明確標示研究狀態；DICOM 匯入前有 manifest／approval／license gate 與 privacy inspection，fail 不可人工放行。研究與臨床用途邊界寫在介面與文件中。",  # noqa: E501
        "entities": ["project:mia", "domain:medical", "stack:ml", "capability:eval"],
    },
    {
        "id": "quant_overview",
        "title": "量化智研：台股 SURP × 法人籌碼",
        "text": "量化智研（tw-surp-flow）以台股月營收公告為事件，研究標準化營收驚喜 SURP 在控制規模、價值、動能與反轉後是否仍有超額報酬，並檢驗外資與投信籌碼增量。平台嚴守 point-in-time：特徵只能用訊號日已公開資料，樣本內 2013–2019、樣本外 2020 起，2025–2026 holdout 實體隔離；研究結果依版本凍結，pilot_v1_method 與 pilot_v0 並列，負面結果同樣保留。",  # noqa: E501
        "entities": ["project:quant", "domain:finance", "capability:etl", "capability:eval"],
    },
    {
        "id": "quant_risk",
        "title": "量化智研：Reduced Barra-style 風險模型",
        "text": "風險模型頁呈現 reduced Barra-style 因子模型：以市場、Beta、動能、殘差波動、流動性、Value、Size 與產業曝露解釋共同風險，特異風險放在 D 對角矩陣。系統提供矩陣實際代入與偏誤驗收，但目前 bias 未通過、model_ready=false，因此明確標為 prototype，不宣稱可上線或作投資建議。",  # noqa: E501
        "entities": ["project:quant", "domain:finance", "capability:risk_model", "capability:eval"],
    },
    {
        "id": "quant_bi",
        "title": "量化智研：Power BI 星型模型與資料契約",
        "text": "資料與 BI 頁把研究資料整理成 Power BI-ready 星型模型：維度表 dim_security、dim_date、dim_factor，事實表 fact_monthly_revenue、fact_surp_events、fact_institutional_monthly、fact_performance、fact_risk_validation。匯出 CSV 時同步產生 manifest，記錄 schema、主鍵、列數、checksum 與品質檢查；Power BI 可用『取得資料 → 文字/CSV』載入並建立關聯，或透過 PostgreSQL 連接器匯入同一契約，再以 DAX 建立營收成長、SURP 分布與風險驗收指標。",  # noqa: E501
        "entities": ["project:quant", "domain:finance", "asset:powerbi", "asset:parquet", "capability:etl"],
    },
    {
        "id": "quant_ai",
        "title": "量化智研：Graph RAG 沙盒與檢索評估",
        "text": "AI 實驗室提供最小 Graph RAG 示範：以專案、資料資產、能力、領域與職務建立知識圖譜，匯出 Cypher 可載入 Neo4j；檢索時先用 TF-IDF 關鍵字取候選，再用 1-hop 實體關係擴展重排。評測以固定題庫計算 Recall@3、MRR、nDCG@3，並同時列出 baseline 與 graph 模式，不呼叫外部 LLM、不假造回答。",  # noqa: E501
        "entities": ["project:quant", "capability:graphrag", "capability:rag", "capability:eval", "asset:neo4j"],
    },
    {
        "id": "platform_architecture",
        "title": "平台架構：從資料源到 Power BI",
        "text": "量化智研採分層架構：資料源與擷取、儲存與湖倉、資料契約與模型、特徵與分析、AI／Graph RAG／Agent、應用與交付。原始資料先落在 Parquet，經 schema 檢查與 point-in-time 特徵管線形成研究資料，再由 FastAPI 提供唯讀 API 與白名單操作；AI 層以可重算評測驗證 RAG 與 Agent；交付層同時提供本機控制台、macOS 選單列 App 與 Power BI 星型模型匯出。",  # noqa: E501
        "entities": ["project:quant", "capability:etl", "capability:graphrag", "capability:agent", "asset:powerbi", "stack:fastapi"],  # noqa: E501
    },
    {
        "id": "role_ai",
        "title": "AI Engineer：GenAI、RAG、Agent 與 LLM",
        "text": "AI Engineer 能力涵蓋 GenAI、LLM 應用、RAG、Graph RAG、Agent 工具編排與評測。代表性作品包含 Judgment RAG（法律引用問答與版本化索引）、量化智研的 Graph RAG 沙盒（Recall@3／MRR／nDCG 評測）與 MIA 的模型治理。重點不是串 API，而是把 retrieval、citation、fallback、評測與可追溯性做成可維運系統。",  # noqa: E501
        "entities": ["role:ai", "capability:rag", "capability:graphrag", "capability:agent", "capability:eval", "project:judgment", "project:quant"],  # noqa: E501
    },
    {
        "id": "role_data",
        "title": "Data Architect：Knowledge Graph 與 BI",
        "text": "Data Architect／Knowledge Graph／BI 能力涵蓋 ETL、資料倉儲、知識圖譜與 Power BI。量化智研提供 CSV／Parquet 星型模型、manifest、主鍵、checksum 與資料品質檢查；Judgment RAG 以 PostgreSQL 版本化法規與條文，並用 Qdrant 索引；Graph RAG 沙盒以 Neo4j Cypher 呈現實體關係。這條路線強調資料契約、lineage 與可重現交付。",  # noqa: E501
        "entities": ["role:data", "capability:etl", "asset:powerbi", "asset:postgres", "asset:neo4j", "asset:parquet", "capability:graphrag", "project:quant"],  # noqa: E501
    },
    {
        "id": "role_fullstack",
        "title": "Full Stack：API、SPA 與桌面應用",
        "text": "Full Stack 能力涵蓋 FastAPI、Vanilla JS SPA、Electron + React + TypeScript、Docker Compose 與背景任務管理。量化智研控制台只綁 loopback，所有可執行指令皆為後端白名單，支援執行紀錄抽屜與狀態輪詢；Judgment RAG 有靜態前端與後端服務；MIA 則有主程序 IPC 白名單、CSP 與跨平台打包更新。",  # noqa: E501
        "entities": ["role:fullstack", "stack:fastapi", "stack:electron", "stack:docker", "project:quant", "project:judgment", "project:mia"],  # noqa: E501
    },
    {
        "id": "role_frontend",
        "title": "Frontend / UX：控制台與研究工作台",
        "text": "Frontend／UX 能力涵蓋資訊架構、互動視覺化、無障礙與高資訊密度工作台。量化智研提供功能導向總覽、研究圖表、Pipeline 與風險模型互動頁；MIA 提供可拖曳版面、鍵盤操作、清楚的錯誤與空狀態，以及 DICOM／EEG 波形檢視。設計原則是讓使用者看懂資料狀態、限制與下一步，而不是堆更多按鈕。",  # noqa: E501
        "entities": ["role:frontend", "stack:electron", "project:quant", "project:mia"],
    },
    {
        "id": "evaluation_rigor",
        "title": "工程紀律：可重現、評測與如實揭露",
        "text": "平台以可重現與可驗證為核心：研究參數集中在 config/main.yaml，主版本與穩健性版本分離，凍結報告不覆寫；point-in-time 測試證明改未來資料不影響過去特徵；模型以資料準備度與驗收 gate 決定是否可上線；RAG 與 Graph RAG 以固定題庫計算 Recall@K、MRR、nDCG；尚未通過的風險模型與未完成項目都明確標示，不寫成已完成。",  # noqa: E501
        "entities": ["project:quant", "capability:eval", "capability:rag", "capability:graphrag"],
    },
]

# 評估題目：expected 為相關文件集合；每題都可由語料直接支持。
EVAL_CASES: list[dict[str, Any]] = [
    {
        "id": "q1",
        "query": "Judgment RAG 如何處理法規更新與版本備份？",
        "expected": ["judgment_overview", "judgment_versioning"],
    },
    {
        "id": "q2",
        "query": "哪個作品在醫療場域處理 DICOM、PACS 與 EEG？",
        "expected": ["mia_overview", "mia_model_governance"],
    },
    {
        "id": "q3",
        "query": "Power BI 星型模型包含哪些維度表與事實表？",
        "expected": ["quant_bi"],
    },
    {
        "id": "q4",
        "query": "Graph RAG 如何評估檢索品質？",
        "expected": ["quant_ai", "evaluation_rigor"],
    },
    {
        "id": "q5",
        "query": "量化智研如何避免特徵偷看未來資料？",
        "expected": ["quant_overview", "evaluation_rigor"],
    },
    {
        "id": "q6",
        "query": "AI Engineer 需要哪些 GenAI、RAG、Agent 與評測能力？",
        "expected": ["role_ai", "judgment_overview", "quant_ai"],
    },
    {
        "id": "q7",
        "query": "Data Architect 與 BI 路線的代表作品和資料資產有哪些？",
        "expected": ["role_data", "quant_bi", "judgment_overview"],
    },
    {
        "id": "q8",
        "query": "MIA 的模型工作台如何處理驗收、模型卡與隱私治理？",
        "expected": ["mia_model_governance"],
    },
    {
        "id": "q9",
        "query": "平台的端到端架構如何從資料源走到應用交付？",
        "expected": ["platform_architecture"],
    },
    {
        "id": "q10",
        "query": "哪些特色能展現 Frontend 與 UX 的使用者體驗設計？",
        "expected": ["role_frontend", "mia_overview"],
    },
    {
        "id": "q11",
        "query": "法規與判決資料為什麼需要 PostgreSQL、Qdrant 與 Parquet 三種儲存？",
        "expected": ["judgment_overview", "judgment_versioning"],
    },
    {
        "id": "q12",
        "query": "風險模型為何目前標示為 prototype、不能作為投資建議？",
        "expected": ["quant_risk"],
    },
]


def tokenize(text: str) -> list[str]:
    """中英文混合斷詞：ASCII 詞彙與中文 bigram。"""
    lowered = str(text).lower()
    tokens: list[str] = []
    for piece in _TOKEN_PATTERN.findall(lowered):
        if piece.isascii():
            tokens.append(piece)
        elif len(piece) == 1:
            tokens.append(piece)
        else:
            tokens.extend(piece[index : index + 2] for index in range(len(piece) - 1))
            # 保留完整短詞有助於精確命中（例如「風險模型」）。
            if len(piece) <= 6:
                tokens.append(piece)
    return tokens


def _tfidf_index() -> dict[str, Any]:
    docs = CHUNKS
    doc_tokens = {doc["id"]: tokenize(f"{doc['title']} {doc['text']}") for doc in docs}
    doc_count = len(docs)
    df: Counter[str] = Counter()
    for tokens in doc_tokens.values():
        df.update(set(tokens))
    idf = {term: math.log((doc_count + 1) / (count + 1)) + 1.0 for term, count in df.items()}
    vectors: dict[str, Counter[str]] = {}
    norms: dict[str, float] = {}
    for doc_id, tokens in doc_tokens.items():
        counts = Counter(tokens)
        weighted = Counter({term: count * idf.get(term, 0.0) for term, count in counts.items()})
        norm = math.sqrt(sum(value * value for value in weighted.values())) or 1.0
        vectors[doc_id] = weighted
        norms[doc_id] = norm
    return {"docs": docs, "vectors": vectors, "norms": norms, "idf": idf}


_INDEX = _tfidf_index()


def _baseline_scores(query: str) -> dict[str, float]:
    query_tokens = Counter(tokenize(query))
    if not query_tokens:
        return {doc["id"]: 0.0 for doc in CHUNKS}
    idf = _INDEX["idf"]
    query_weight = Counter(
        {term: count * idf.get(term, 1.0) for term, count in query_tokens.items()}
    )
    query_norm = math.sqrt(sum(value * value for value in query_weight.values())) or 1.0
    scores: dict[str, float] = {}
    for doc in CHUNKS:
        vector = _INDEX["vectors"][doc["id"]]
        dot = sum(weight * vector.get(term, 0.0) for term, weight in query_weight.items())
        scores[doc["id"]] = dot / (query_norm * _INDEX["norms"][doc["id"]])
    return scores


def _matched_entities(query: str) -> list[dict[str, str]]:
    lowered = str(query).lower()
    matched: list[dict[str, str]] = []
    for node in NODES:
        candidates = [node["name"], *node.get("aliases", [])]
        if any(str(candidate).lower() in lowered for candidate in candidates if candidate):
            matched.append(node)
    return matched


def _neighbors(node_ids: set[str], hops: int = 1) -> set[str]:
    frontier = set(node_ids)
    visited = set(node_ids)
    for _ in range(hops):
        expanded: set[str] = set()
        for edge in EDGES:
            if edge["source"] in frontier:
                expanded.add(edge["target"])
            if edge["target"] in frontier:
                expanded.add(edge["source"])
        frontier = expanded - visited
        visited.update(frontier)
    return visited


def rank_documents(query: str, mode: str = "graph", k: int | None = None) -> dict[str, Any]:
    """回傳指定模式的排序文件與圖形擴展資訊。"""
    baseline = _baseline_scores(query)
    matched_nodes = _matched_entities(query)
    matched_ids = {node["id"] for node in matched_nodes}
    expanded_ids = _neighbors(matched_ids, hops=1) if mode == "graph" else set(matched_ids)
    scores = dict(baseline)
    if mode == "graph" and matched_ids:
        for doc in CHUNKS:
            boost = 0.0
            for entity in doc["entities"]:
                if entity in matched_ids:
                    boost += 0.08
                elif entity in expanded_ids:
                    boost += 0.22
            scores[doc["id"]] = scores.get(doc["id"], 0.0) + min(boost, 0.55)
    ordered = sorted(scores.items(), key=lambda item: (-item[1], item[0]))
    if k is not None:
        ordered = ordered[:k]
    doc_by_id = {doc["id"]: doc for doc in CHUNKS}
    results = [
        {
            "id": doc_id,
            "title": doc_by_id[doc_id]["title"],
            "score": round(score, 4),
            "excerpt": doc_by_id[doc_id]["text"][:120] + "…",
            "entities": doc_by_id[doc_id]["entities"],
        }
        for doc_id, score in ordered
    ]
    node_by_id = {node["id"]: node for node in NODES}
    return {
        "query": query,
        "mode": mode,
        "matched_entities": [
            {"id": node["id"], "name": node["name"], "label": node["label"]}
            for node in matched_nodes
        ],
        "expanded_entities": [
            {
                "id": node_id,
                "name": node_by_id[node_id]["name"],
                "label": node_by_id[node_id]["label"],
            }
            for node_id in sorted(expanded_ids - matched_ids)
            if node_id in node_by_id
        ][:12],
        "results": results,
    }


def _metrics(ranked_ids: list[str], expected: list[str], k: int = 3) -> dict[str, float]:
    top = ranked_ids[:k]
    relevant = set(expected)
    hits = [doc_id for doc_id in top if doc_id in relevant]
    recall = len(hits) / len(relevant) if relevant else 0.0
    reciprocal = 0.0
    for index, doc_id in enumerate(ranked_ids, start=1):
        if doc_id in relevant:
            reciprocal = 1.0 / index
            break
    dcg = sum((1.0 / math.log2(index + 1)) for index, doc_id in enumerate(top, start=1) if doc_id in relevant)
    ideal_hits = min(len(relevant), k)
    idcg = sum(1.0 / math.log2(index + 1) for index in range(1, ideal_hits + 1)) or 1.0
    return {"recall_at_3": recall, "mrr": reciprocal, "ndcg_at_3": dcg / idcg}


def evaluate() -> dict[str, Any]:
    """在固定題庫上計算兩種檢索模式的平均指標。"""
    modes = ("baseline", "graph")
    per_case: list[dict[str, Any]] = []
    totals = {mode: {"recall_at_3": 0.0, "mrr": 0.0, "ndcg_at_3": 0.0} for mode in modes}
    for case in EVAL_CASES:
        entry: dict[str, Any] = {
            "id": case["id"],
            "query": case["query"],
            "expected": case["expected"],
        }
        for mode in modes:
            ranked = rank_documents(case["query"], mode=mode)
            ranked_ids = [item["id"] for item in ranked["results"]]
            score = _metrics(ranked_ids, case["expected"], k=3)
            for key, value in score.items():
                totals[mode][key] += value
            entry[mode] = {
                "top_3": ranked_ids[:3],
                "matched_entities": [item["name"] for item in ranked["matched_entities"]],
                **{key: round(value, 4) for key, value in score.items()},
            }
        per_case.append(entry)
    count = len(EVAL_CASES) or 1
    summary = {
        mode: {key: round(value / count, 4) for key, value in metrics.items()}
        for mode, metrics in totals.items()
    }
    return {
        "k": 3,
        "case_count": len(EVAL_CASES),
        "metrics": summary,
        "cases": per_case,
    }


def cypher_literal(value: Any) -> str:
    """把字串轉成安全 Cypher 字面值（單引號字串並跳脫控制字元）。"""
    parts: list[str] = []
    for char in str(value):
        if char == "\\":
            parts.append("\\\\")
        elif char == "'":
            parts.append("\\'")
        elif char == "\n":
            parts.append("\\n")
        elif char == "\r":
            parts.append("\\r")
        elif char == "\t":
            parts.append("\\t")
        elif char == "\b":
            parts.append("\\b")
        elif char == "\f":
            parts.append("\\f")
        elif ord(char) < 0x20:
            parts.append(f"\\u{ord(char):04x}")
        else:
            parts.append(char)
    return "'" + "".join(parts) + "'"


def cypher_identifier(value: Any) -> str:
    """把標籤／關係名稱正規化為合法 Cypher 識別字。"""
    text = _CYPHER_IDENTIFIER_PATTERN.sub("_", str(value).strip())
    if not text:
        return "_"
    if text[0].isdigit():
        return f"_{text}"
    return text


def _cypher_value(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, (list, tuple)):
        return "[" + ", ".join(cypher_literal(item) for item in value) + "]"
    if value is None:
        return "null"
    return cypher_literal(value)


def _cypher_map(properties: dict[str, Any]) -> str:
    pairs = [f"{cypher_identifier(key)}: {_cypher_value(value)}" for key, value in properties.items()]
    return "{" + ", ".join(pairs) + "}"


def cypher_stats() -> dict[str, int]:
    """回傳匯出圖譜的規模統計。"""
    return {
        "nodes": len(NODES),
        "chunks": len(CHUNKS),
        "edges": len(EDGES),
        "mentions": sum(len(chunk["entities"]) for chunk in CHUNKS),
    }


def to_cypher(*, include_chunks: bool = True, include_constraints: bool = True) -> str:
    """匯出 Neo4j Cypher MERGE 腳本（實體、chunks、關係、MENTIONS 與約束）。"""
    node_by_id = {node["id"]: node for node in NODES}
    chunks = CHUNKS if include_chunks else []
    lines = [
        "// 量化智研 Graph RAG 示範圖譜",
        "// 由 src/ai/graph_rag_demo.py 產生；可在 Neo4j Browser 直接執行（Neo4j 4.4+／5.x）。",
        (
            f"// 規模：{len(NODES)} 實體節點、{len(chunks)} chunk 節點、"
            f"{len(EDGES)} 實體關係、{sum(len(chunk['entities']) for chunk in chunks)} MENTIONS。"
        ),
    ]
    if include_constraints:
        lines.append("")
        lines.append("// 唯一性約束（可重複執行）")
        for label in sorted({node["label"] for node in NODES}):
            safe_label = cypher_identifier(label)
            lines.append(
                f"CREATE CONSTRAINT quant_entity_{safe_label.lower()}_id IF NOT EXISTS "
                f"FOR (n:{safe_label}) REQUIRE n.id IS UNIQUE;"
            )
        if include_chunks:
            lines.append(
                "CREATE CONSTRAINT quant_chunk_id IF NOT EXISTS FOR (n:Chunk) REQUIRE n.id IS UNIQUE;"
            )

    lines.append("")
    lines.append("// 實體節點")
    for node in NODES:
        properties = {
            "id": node["id"],
            "name": node["name"],
            "description": node["description"],
            "aliases": node.get("aliases", []),
        }
        lines.append(
            f"MERGE (n:{cypher_identifier(node['label'])} {{id: {cypher_literal(node['id'])}}}) "
            f"SET n += {_cypher_map(properties)};"
        )

    if include_chunks:
        lines.append("")
        lines.append("// 文件 chunks")
        for chunk in CHUNKS:
            properties = {
                "id": chunk["id"],
                "title": chunk["title"],
                "text": chunk["text"],
            }
            lines.append(
                f"MERGE (c:Chunk {{id: {cypher_literal(chunk['id'])}}}) "
                f"SET c += {_cypher_map(properties)};"
            )

    lines.append("")
    lines.append("// 實體關係")
    for edge in EDGES:
        relation = cypher_identifier(edge["relation"].upper())
        source = node_by_id[edge["source"]]
        target = node_by_id[edge["target"]]
        lines.append(
            f"MATCH (a:{cypher_identifier(source['label'])} {{id: {cypher_literal(edge['source'])}}}), "
            f"(b:{cypher_identifier(target['label'])} {{id: {cypher_literal(edge['target'])}}}) "
            f"MERGE (a)-[:{relation}]->(b);"
        )

    if include_chunks:
        lines.append("")
        lines.append("// Chunk → 實體 MENTIONS")
        for chunk in CHUNKS:
            for entity_id in chunk["entities"]:
                entity = node_by_id[entity_id]
                lines.append(
                    f"MATCH (c:Chunk {{id: {cypher_literal(chunk['id'])}}}), "
                    f"(e:{cypher_identifier(entity['label'])} {{id: {cypher_literal(entity_id)}}}) "
                    "MERGE (c)-[:MENTIONS]->(e);"
                )
    return "\n".join(lines) + "\n"


def export_cypher(path: str | Path) -> Path:
    """把完整 Neo4j Cypher 腳本寫入指定檔案，回傳寫入路徑。"""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(to_cypher(), encoding="utf-8")
    return target


def demo_payload() -> dict[str, Any]:
    """提供 AI Lab 頁面的完整資料（評測、圖結構、範例查詢與 Cypher 預覽）。"""
    evaluation = evaluate()
    sample_queries = [case["query"] for case in EVAL_CASES[:4]]
    node_by_id = {node["id"]: node["name"] for node in NODES}
    edges = [
        {
            "source": edge["source"],
            "source_name": node_by_id.get(edge["source"], edge["source"]),
            "target": edge["target"],
            "target_name": node_by_id.get(edge["target"], edge["target"]),
            "relation": edge["relation"],
        }
        for edge in EDGES
    ]
    cypher = to_cypher()
    preview = cypher[:2400]
    if len(cypher) > len(preview):
        preview += "\n// …（完整腳本請下載）\n"
    return {
        "mode_note": "離線 Graph RAG 沙盒：TF-IDF baseline + 1-hop 圖形擴展重排；不呼叫外部 LLM，不產生未驗證答案。",
        "corpus": {
            "chunks": len(CHUNKS),
            "nodes": len(NODES),
            "edges": len(EDGES),
            "mentions": sum(len(chunk["entities"]) for chunk in CHUNKS),
            "queries": len(EVAL_CASES),
            "domains": ["法律", "醫療", "金融"],
        },
        "metrics": evaluation["metrics"],
        "cases": evaluation["cases"],
        "sample_queries": sample_queries,
        "graph": {
            "nodes": [
                {
                    "id": node["id"],
                    "label": node["label"],
                    "name": node["name"],
                    "description": node["description"],
                }
                for node in NODES
            ],
            "edges": edges,
            "schema": {
                "node_labels": sorted({node["label"] for node in NODES}),
                "relation_types": sorted({edge["relation"] for edge in EDGES}),
                "chunk_label": "Chunk",
                "chunk_relation": "MENTIONS",
            },
        },
        "cypher_stats": cypher_stats(),
        "cypher_preview": preview,
        "cypher_download_url": "/api/ai-lab/graph.cypher",
        "agent_workflow": [
            {"step": "01", "title": "檢索", "detail": "以 baseline 取候選 chunk，再用圖形關係擴展。"},
            {"step": "02", "title": "Grounding（接地）", "detail": "只把有來源片段與實體連結的內容送入後續模型。"},
            {"step": "03", "title": "工具白名單", "detail": "Agent 只能呼叫後端允許的操作，不執行任意 shell。"},
            {"step": "04", "title": "人工確認", "detail": "高風險動作需明確確認，保留執行紀錄。"},
            {"step": "05", "title": "評測回歸", "detail": "以固定題庫檢查 Recall@3／MRR／nDCG@3。"},
        ],
        "governance": [
            "示範為規則式檢索，不假裝是 LLM 生成答案；接上模型時沿用同一份候選與引用。",
            "題庫與語料皆在版控內，可重跑 metrics；未捏造外部 benchmark 分數。",
            "Neo4j 僅作為可選圖資料庫；Cypher 可重現建立節點與關係，不依賴雲端服務。",
            "所有資料邊界沿用平台規則：本機完整資料不上 demo、不進外部 API。",
        ],
    }


def main(argv: list[str] | None = None) -> int:
    """重算 Graph RAG 評測，或匯出 Neo4j Cypher 檔案。"""
    parser = argparse.ArgumentParser(description="Graph RAG 示範：重算評測或匯出 Neo4j Cypher")
    parser.add_argument("--export-cypher", type=Path, default=None, metavar="PATH", help="寫出完整 Neo4j Cypher 腳本")
    args = parser.parse_args(argv)
    if args.export_cypher is not None:
        target = export_cypher(args.export_cypher)
        print(
            json.dumps(
                {"cypher_path": str(target), "stats": cypher_stats()},
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0
    print(
        json.dumps(
            {"metrics": evaluate()["metrics"], "corpus": demo_payload()["corpus"]},
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
