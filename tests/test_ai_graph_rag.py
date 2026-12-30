"""Graph RAG 示範與離線評測測試。"""

from __future__ import annotations

from pathlib import Path

from src.ai import graph_rag_demo
from src.export import neo4j_export


def test_fixed_eval_is_deterministic_and_in_range() -> None:
    first = graph_rag_demo.evaluate()
    second = graph_rag_demo.evaluate()
    assert first == second
    assert first["case_count"] == len(graph_rag_demo.EVAL_CASES)
    for mode in ("baseline", "graph"):
        metrics = first["metrics"][mode]
        for key in ("recall_at_3", "mrr", "ndcg_at_3"):
            assert 0.0 <= metrics[key] <= 1.0
    # 1-hop 圖形擴展在固定題庫上應維持或提升平均 Recall@3（目前為提升）。
    assert first["metrics"]["graph"]["recall_at_3"] >= first["metrics"]["baseline"]["recall_at_3"]
    assert len(first["cases"]) == first["case_count"]


def test_eval_cases_reference_existing_chunks() -> None:
    chunk_ids = {chunk["id"] for chunk in graph_rag_demo.CHUNKS}
    for case in graph_rag_demo.EVAL_CASES:
        assert case["expected"]
        assert set(case["expected"]) <= chunk_ids


def test_graph_edges_reference_existing_nodes() -> None:
    node_ids = {node["id"] for node in graph_rag_demo.NODES}
    for edge in graph_rag_demo.EDGES:
        assert edge["source"] in node_ids
        assert edge["target"] in node_ids
    doc_entities = {entity for chunk in graph_rag_demo.CHUNKS for entity in chunk["entities"]}
    assert doc_entities <= node_ids


def test_rank_documents_exposes_graph_expansion() -> None:
    baseline = graph_rag_demo.rank_documents(
        "Power BI 星型模型包含哪些維度表與事實表？", mode="baseline", k=3
    )
    graph = graph_rag_demo.rank_documents(
        "Power BI 星型模型包含哪些維度表與事實表？", mode="graph", k=3
    )
    assert baseline["results"][0]["id"] == "quant_bi"
    assert graph["results"][0]["id"] == "quant_bi"
    assert graph["matched_entities"]
    assert graph["expanded_entities"]
    assert len(graph["results"]) == 3
    assert all(item["score"] >= 0 for item in graph["results"])


def test_cypher_export_is_downloadable_seed() -> None:
    cypher = graph_rag_demo.to_cypher()
    for node in graph_rag_demo.NODES:
        assert f"id: '{node['id']}'" in cypher
    assert "MERGE (n:Project" in cypher
    assert "-[:IMPLEMENTS]->" in cypher
    assert cypher.endswith("\n")
    assert "'; DROP" not in cypher


def test_demo_payload_shape() -> None:
    payload = graph_rag_demo.demo_payload()
    assert payload["corpus"]["chunks"] == len(graph_rag_demo.CHUNKS)
    assert payload["corpus"]["nodes"] == len(graph_rag_demo.NODES)
    assert payload["corpus"]["edges"] == len(graph_rag_demo.EDGES)
    assert payload["corpus"]["mentions"] == sum(len(chunk["entities"]) for chunk in graph_rag_demo.CHUNKS)
    assert payload["corpus"]["queries"] == len(graph_rag_demo.EVAL_CASES)
    assert set(payload["metrics"]) == {"baseline", "graph"}
    assert payload["sample_queries"]
    assert payload["graph"]["schema"]["node_labels"]
    assert payload["graph"]["schema"]["relation_types"]
    assert payload["graph"]["schema"]["chunk_label"] == "Chunk"
    assert payload["graph"]["schema"]["chunk_relation"] == "MENTIONS"
    assert payload["cypher_stats"]["chunks"] == len(graph_rag_demo.CHUNKS)
    assert payload["cypher_stats"]["mentions"] == payload["corpus"]["mentions"]
    assert "MERGE" in payload["cypher_preview"]
    assert payload["cypher_download_url"].endswith("graph.cypher")
    assert "不呼叫外部 LLM" in payload["mode_note"]


def test_cypher_export_includes_chunks_mentions_and_constraints() -> None:
    cypher = graph_rag_demo.to_cypher()
    assert "CREATE CONSTRAINT quant_entity_project_id IF NOT EXISTS" in cypher
    assert "CREATE CONSTRAINT quant_chunk_id IF NOT EXISTS" in cypher
    assert cypher.count("MERGE (n:") == len(graph_rag_demo.NODES)
    for chunk in graph_rag_demo.CHUNKS:
        assert f"MERGE (c:Chunk {{id: '{chunk['id']}'}})" in cypher
    mention_count = sum(len(chunk["entities"]) for chunk in graph_rag_demo.CHUNKS)
    assert cypher.count("MERGE (c)-[:MENTIONS]->(e);") == mention_count
    assert "MERGE (a)-[:IMPLEMENTS]->(b);" in cypher


def test_cypher_export_can_omit_chunks_and_constraints() -> None:
    cypher = graph_rag_demo.to_cypher(include_chunks=False, include_constraints=False)
    assert "MERGE (c:Chunk" not in cypher
    assert "CREATE CONSTRAINT" not in cypher
    assert "-[:MENTIONS]->" not in cypher
    assert "MERGE (n:Project" in cypher
    assert "-[:IMPLEMENTS]->" in cypher


def test_cypher_escaping_and_identifier_sanitization() -> None:
    literal = graph_rag_demo.cypher_literal("a'b\\c\nd\r\t")
    assert literal == "'a\\'b\\\\c\\nd\\r\\t'"
    assert "\n" not in literal
    assert graph_rag_demo.cypher_identifier("bad relation!") == "bad_relation_"
    assert graph_rag_demo.cypher_identifier("1st") == "_1st"
    assert graph_rag_demo.cypher_identifier("") == "_"


def test_cypher_export_file_and_cli(tmp_path: Path) -> None:
    target = tmp_path / "nested" / "graph.cypher"
    written = graph_rag_demo.export_cypher(target)
    assert written == target
    assert target.read_text(encoding="utf-8") == graph_rag_demo.to_cypher()
    assert graph_rag_demo.main(["--export-cypher", str(target)]) == 0

    result = neo4j_export.build_export(tmp_path / "export")
    export_path = tmp_path / "export" / "quant_graph.cypher"
    assert result["file"] == "quant_graph.cypher"
    assert result["stats"]["chunks_exported"] is True
    assert result["stats"]["mentions"] == graph_rag_demo.cypher_stats()["mentions"]
    assert len(result["checksum_sha256"]) == 64
    assert export_path.read_text(encoding="utf-8") == graph_rag_demo.to_cypher()
    assert neo4j_export.main(["--output-dir", str(tmp_path / "cli"), "--no-chunks"]) == 0
    cli_text = (tmp_path / "cli" / "quant_graph.cypher").read_text(encoding="utf-8")
    assert "MERGE (c:Chunk" not in cli_text
