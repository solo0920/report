"""Compare two exported stock-report JSON files.

The diff separates provenance changes (method/data) from metric changes
(market or data).  It is intentionally semantic: compare metric labels, not
raw paragraphs.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

DATA_KEYS = ("data_as_of", "dataset_as_of", "input_hashes", "stale_datasets")
METHOD_KEYS = (
    "schema_version",
    "version",
    "config_hash",
    "git_commit",
    "git_dirty",
    "git_diff_sha256",
    "holdout_policy_sha256",
)
METHOD_LABELS = {
    "schema_version": "JSON schema",
    "version": "結果版本",
    "config_hash": "設定檔",
    "git_commit": "程式 commit",
    "git_dirty": "工作區狀態",
    "git_diff_sha256": "未提交變更",
    "holdout_policy_sha256": "holdout policy",
}


def _metric_map(payload: dict[str, Any]) -> dict[tuple[str, str], str]:
    values: dict[tuple[str, str], str] = {}
    for section in payload.get("sections") or []:
        section_id = str(section.get("id") or section.get("title") or "?")
        for metric in section.get("metrics") or []:
            label = str(metric.get("label") or "?")
            values[(section_id, label)] = str(metric.get("value") or "—")
    return values


def _changed(old: Any, new: Any) -> bool:
    return json.dumps(old, ensure_ascii=False, sort_keys=True, default=str) != json.dumps(
        new, ensure_ascii=False, sort_keys=True, default=str
    )


def diff_reports(old: dict[str, Any], new: dict[str, Any]) -> dict[str, Any]:
    """Return a semantic diff with method/data/metric classification."""
    changes: list[dict[str, Any]] = []
    old_sections = [item.get("id") for item in old.get("sections") or []]
    new_sections = [item.get("id") for item in new.get("sections") or []]
    data_changed = any(_changed(old.get(key), new.get(key)) for key in DATA_KEYS)
    method_changed = any(_changed(old.get(key), new.get(key)) for key in METHOD_KEYS)
    if old_sections != new_sections:
        method_changed = True

    for key in DATA_KEYS:
        if _changed(old.get(key), new.get(key)):
            changes.append(
                {"kind": "data", "label": key, "old": old.get(key), "new": new.get(key)}
            )
    for key in METHOD_KEYS:
        if _changed(old.get(key), new.get(key)):
            changes.append(
                {
                    "kind": "method",
                    "label": METHOD_LABELS.get(key, key),
                    "old": old.get(key),
                    "new": new.get(key),
                }
            )
    if old_sections != new_sections:
        changes.append(
            {
                "kind": "method",
                "label": "章節組合",
                "old": old_sections,
                "new": new_sections,
            }
        )

    old_metrics = _metric_map(old)
    new_metrics = _metric_map(new)
    for key in sorted(set(old_metrics) & set(new_metrics)):
        before = old_metrics.get(key)
        after = new_metrics.get(key)
        if before == after:
            continue
        changes.append(
            {
                "kind": "metric",
                "label": f"{key[0]} / {key[1]}",
                "old": before,
                "new": after,
                "caused_by_data_change": data_changed,
                "cause": "data_or_market" if data_changed else "market",
            }
        )

    by_kind: dict[str, int] = {}
    for change in changes:
        by_kind[change["kind"]] = by_kind.get(change["kind"], 0) + 1
    return {
        "old_report_id": old.get("report_id"),
        "new_report_id": new.get("report_id"),
        "data_changed": data_changed,
        "method_changed": method_changed,
        "changes": changes,
        "summary": {"n_changes": len(changes), "by_kind": by_kind},
    }


def render_markdown(payload: dict[str, Any]) -> str:
    lines = [
        "# 報告 Diff",
        "",
        f"- 舊報告：`{payload.get('old_report_id') or '—'}`",
        f"- 新報告：`{payload.get('new_report_id') or '—'}`",
        f"- 資料變更：{'是' if payload.get('data_changed') else '否'}",
        f"- 方法變更：{'是' if payload.get('method_changed') else '否'}",
        "",
    ]
    labels = {"method": "方法變更", "data": "資料變更", "metric": "指標變更"}
    for kind in ("method", "data", "metric"):
        items = [item for item in payload.get("changes") or [] if item.get("kind") == kind]
        if not items:
            continue
        lines.extend([f"## {labels[kind]}", "", "| 項目 | 舊 | 新 |", "|---|---|---|"])
        for item in items:
            old = json.dumps(item.get("old"), ensure_ascii=False, default=str)
            new = json.dumps(item.get("new"), ensure_ascii=False, default=str)
            suffix = "（同時有資料變更）" if item.get("caused_by_data_change") else ""
            lines.append(f"| {item.get('label')}{suffix} | `{old}` | `{new}` |")
        lines.append("")
    if not payload.get("changes"):
        lines.append("沒有語意差異。")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="比較兩份個股報告 JSON")
    parser.add_argument("old")
    parser.add_argument("new")
    parser.add_argument("--format", choices=("markdown", "json"), default="markdown")
    args = parser.parse_args()
    old = json.loads(Path(args.old).read_text(encoding="utf-8"))
    new = json.loads(Path(args.new).read_text(encoding="utf-8"))
    payload = diff_reports(old, new)
    if args.format == "json":
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(render_markdown(payload))


if __name__ == "__main__":
    main()
