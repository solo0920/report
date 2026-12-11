"""Freeze a stock report bundle with report-level provenance.

The web API generates reports on demand.  A frozen bundle is for the portfolio
demo and for diffing: stable filenames, ``report_run.json`` and a file-hash
``MANIFEST.json``.  It refuses to overwrite an existing directory.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from collections.abc import Iterable
from datetime import datetime
from pathlib import Path
from typing import Any

from src.config import PROJECT_ROOT
from src.report.one_pager import write_one_pager
from src.report.stock_report import (
    DEFAULT_SECTION_IDS,
    StockReport,
    render,
)

DEFAULT_FORMATS: tuple[str, ...] = ("pdf", "json", "markdown")


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _run_payload(report: StockReport) -> dict[str, Any]:
    """The stable provenance payload stored next to every frozen report."""
    return {
        "schema_version": report.schema_version,
        "report_id": report.report_id,
        "stock_id": report.stock_id,
        "name": report.name,
        "title": report.title,
        "version": report.version,
        "snapshot_id": report.snapshot_id,
        "config_hash": report.config_hash,
        "git_commit": report.git_commit,
        "git_dirty": report.git_dirty,
        "git_diff_sha256": report.git_diff_sha256,
        "input_hashes": report.input_hashes,
        "holdout_policy_sha256": report.holdout_policy_sha256,
        "generated_at": report.generated_at,
        "data_as_of": report.data_as_of,
        "dataset_as_of": report.dataset_as_of,
        "stale_datasets": report.stale_datasets,
        "freshness_as_of": report.freshness_as_of,
        "sections": [section.id for section in report.sections],
    }


def freeze_report(
    report: StockReport,
    output_dir: Path,
    *,
    formats: Iterable[str] = DEFAULT_FORMATS,
    previous: dict[str, Any] | None = None,
    allow_dirty: bool = False,
) -> dict[str, Any]:
    """Write the bundle; refuse a dirty working tree unless explicitly allowed."""
    if report.git_dirty and not allow_dirty:
        raise ValueError(
            "工作區有未提交變更，拒絕凍結報告；請先 commit，"
            "或使用 --allow-dirty 僅產生本機草稿（manifest 會標記）。"
        )
    target = output_dir.expanduser().resolve()
    if target.exists():
        raise FileExistsError(f"報告 bundle 已存在，拒絕覆寫：{target}")
    target.mkdir(parents=True)

    files: dict[str, str] = {}
    for fmt in formats:
        content, _, extension = render(report, fmt)
        path = target / f"report.{extension}"
        path.write_bytes(content)
        files[path.name] = _sha256(path)

    one_pager = write_one_pager(report, target, previous=previous)
    for path in one_pager.values():
        file_path = Path(path)
        files[file_path.name] = _sha256(file_path)

    run = _run_payload(report)
    run_path = target / "report_run.json"
    run_path.write_text(json.dumps(run, ensure_ascii=False, indent=2), encoding="utf-8")
    files[run_path.name] = _sha256(run_path)

    manifest = {
        "schema_version": 1,
        "report_id": report.report_id,
        "frozen_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "files": files,
        "n_files": len(files),
        "git_dirty": report.git_dirty,
        "dirty_override": bool(report.git_dirty and allow_dirty),
        "note": (
            "Stock report bundle；資料為 live，非研究 snapshot。"
            + ("工作區有未提交變更（dirty override）。" if report.git_dirty else "")
            + "對外展示前先確認授權。"
        ),
    }
    (target / "MANIFEST.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description="凍結個股報告 bundle（PDF／JSON／Markdown）")
    parser.add_argument("--code", required=True)
    parser.add_argument("--version", default=None)
    parser.add_argument("--sections", default="", help="逗號分隔；預設 DEFAULT_SECTION_IDS")
    parser.add_argument("--output", default="", help="預設 reports/stock/<code>_<version>")
    parser.add_argument("--previous", default="", help="前一版 report.json，用於一頁式變化")
    parser.add_argument("--allow-dirty", action="store_true", help="允許 dirty 工作區（僅本機草稿）")
    args = parser.parse_args()

    from src.web.stock_report import build_stock_document

    sections = [item.strip() for item in args.sections.split(",") if item.strip()] or list(DEFAULT_SECTION_IDS)
    version = args.version or "pilot_v1_method"
    report = build_stock_document(
        args.code,
        sections,
        title=None,
        version=version,
        include_charts=True,
    )
    output = (
        Path(args.output)
        if args.output
        else PROJECT_ROOT / "reports" / "stock" / f"{args.code}_{version}"
    )
    previous = json.loads(Path(args.previous).read_text(encoding="utf-8")) if args.previous else None
    manifest = freeze_report(report, output, previous=previous, allow_dirty=args.allow_dirty)
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
