"""Neo4j Cypher 匯出。

把 Graph RAG 示範語料的完整圖譜寫成 Neo4j Cypher 腳本：
實體節點（Project／Capability／DataAsset／Domain／Role／Stack）、
文件 Chunk 節點、實體關係、Chunk 對實體的 MENTIONS 關係與唯一性約束。

輸入時點：模組內靜態示範語料；不讀取研究資料或 holdout。
輸出時點：執行 CLI 時寫出 `.cypher` 檔；API 下載走 `src.ai.graph_rag_demo.to_cypher()`。
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

from src.ai import graph_rag_demo
from src.config import PROJECT_ROOT

EXPORT_VERSION = "1.0"
DEFAULT_EXPORT_DIR = PROJECT_ROOT / "reports" / "neo4j_export"
DEFAULT_FILENAME = "quant_graph.cypher"


def build_export(
    output_dir: Path | None = None,
    *,
    filename: str = DEFAULT_FILENAME,
    include_chunks: bool = True,
    include_constraints: bool = True,
) -> dict[str, Any]:
    """建立 Neo4j Cypher 匯出檔，回傳路徑、checksum 與圖譜規模。"""
    target_dir = Path(output_dir) if output_dir is not None else DEFAULT_EXPORT_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    text = graph_rag_demo.to_cypher(
        include_chunks=include_chunks,
        include_constraints=include_constraints,
    )
    path = target_dir / filename
    path.write_text(text, encoding="utf-8")
    return {
        "export_version": EXPORT_VERSION,
        "file": path.name,
        "path": str(path),
        "bytes": len(text.encode("utf-8")),
        "lines": len(text.splitlines()),
        "checksum_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
        "stats": {
            **graph_rag_demo.cypher_stats(),
            "chunks_exported": include_chunks,
            "constraints": include_constraints,
        },
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="匯出 Graph RAG 圖譜的 Neo4j Cypher 腳本")
    parser.add_argument("--output-dir", type=Path, default=None, help="輸出目錄（預設 reports/neo4j_export）")
    parser.add_argument("--filename", default=DEFAULT_FILENAME, help="輸出檔名（預設 quant_graph.cypher）")
    parser.add_argument("--no-chunks", action="store_true", help="不匯出 Chunk 節點與 MENTIONS 關係")
    parser.add_argument("--no-constraints", action="store_true", help="不匯出唯一性約束")
    args = parser.parse_args(argv)
    result = build_export(
        args.output_dir,
        filename=args.filename,
        include_chunks=not args.no_chunks,
        include_constraints=not args.no_constraints,
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
