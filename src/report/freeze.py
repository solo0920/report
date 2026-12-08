"""凍結研究結果版本：快照、SHA-256 manifest 與摘要。

使用方式：
    uv run python -m src.report.freeze --version pilot_v1_method --tests 139

凍結後 `reports/<version>/MANIFEST.md` 存在，`versions.output_dir` 會拒絕再寫入。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Any

from src.config import PROJECT_ROOT, Config, load_config
from src.report import versions

CORE_FILES = (
    "config_main.yaml",
    "pilot_universe.csv",
    "research_report.md",
    "research_summary.json",
    "data_quality.md",
    "robustness.json",
    "tables/multiple_testing.csv",
    "tables/concentration_stocks.csv",
    "tables/concentration_industries.csv",
)


def sha256(path: Path) -> str:
    """計算檔案 SHA-256。"""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def freeze_version(
    cfg: Config,
    version: str,
    *,
    tests: str | None = None,
) -> dict[str, Any]:
    """凍結指定版本，回傳 manifest payload。"""
    directory = versions.version_dir(cfg, version, must_exist=True)
    manifest_md = directory / "MANIFEST.md"
    if manifest_md.exists():
        raise versions.VersionError(f"{version} 已有 MANIFEST.md，不得重複凍結")

    shutil.copyfile(PROJECT_ROOT / "config" / "main.yaml", directory / "config_main.yaml")
    universe = cfg.resolve_path("data.universe_file")
    shutil.copyfile(universe, directory / "pilot_universe.csv")

    files: dict[str, str] = {}
    for path in sorted(directory.rglob("*")):
        if not path.is_file() or path.name in {"MANIFEST.md", "MANIFEST.json"}:
            continue
        files[str(path.relative_to(directory))] = sha256(path)

    commit = subprocess.run(
        ["git", "rev-parse", "--short", "HEAD"],
        cwd=PROJECT_ROOT,
        capture_output=True,
        text=True,
        check=False,
    ).stdout.strip()
    payload: dict[str, Any] = {
        "version": version,
        "frozen_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "git_commit": commit or None,
        "spec_version": "v3",
        "tests": tests,
        "files": files,
        "n_files": len(files),
    }
    (directory / "MANIFEST.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    summary = json.loads((directory / "research_summary.json").read_text(encoding="utf-8"))
    headline = summary.get("headline", {})
    pilot = summary.get("pilot", {})
    core_rows = "\n".join(
        f"| `{name}` | `{files[name]}` |" for name in CORE_FILES if name in files
    )
    manifest_md.write_text(
        "\n".join(
            [
                f"# {version} — Frozen Result Manifest",
                "",
                f"- 版本：`{version}`",
                f"- 凍結時間：{payload['frozen_at']}",
                f"- 結果來源 commit：`{payload['git_commit'] or '—'}`",
                "- 研究規格：SPEC v3（方法修正版）",
                f"- 測試：{tests or '未記錄'}",
                f"- 宇宙：{pilot.get('universe', '—')} 檔"
                f"（{pilot.get('current', '—')} 現行 + {pilot.get('delisted', '—')} 下市）",
                f"- 持有：{pilot.get('holding_label', '—')}",
                f"- 基準：{pilot.get('benchmark', '—')}",
                f"- 月數：{headline.get('n_months', '—')}",
                f"- 多空淨年化：{_pct(headline.get('long_short_net_ann'))}",
                f"- Q5 淨年化：{_pct(headline.get('q5_net_ann'))}",
                f"- Q5 對 TAIEX alpha：{_pct(headline.get('q5_alpha_ann'))}"
                f"（t {_num(headline.get('q5_alpha_t'))}）",
                "",
                "## 核心檔案 SHA-256",
                "",
                "| 檔案 | SHA-256 |",
                "|---|---|",
                core_rows,
                "",
                f"完整 {len(files)} 個檔案雜湊見 `MANIFEST.json`。",
                "",
                "## 內容",
                "",
                "- `research_report.md`：方法修正版完整報告",
                "- `research_summary.json`：網站與 API 使用",
                "- `data_quality.md`、`tables/`、`figures/`：資料品質、表格與圖表",
                "- `config_main.yaml`、`pilot_universe.csv`：凍結時快照",
                "",
                "## 重要限制",
                "",
                "- 固定 97 檔 TWSE pilot 宇宙，不是完整上市櫃宇宙。",
                "- 無逐檔實際公告日，主版本採次月 11 日保守進場；R5 標 N/A。",
                "- 組合 open-to-open、TAIEX 基準 close-to-close，存在少許日內 alignment 差異。",
                "- 持有至下次再平衡日開盤；最後一個 cohort 因缺下一次再平衡日不評價。",
                "- 此目錄已凍結，不得覆寫；重跑請使用新的版本名稱。",
                "",
            ]
        ),
        encoding="utf-8",
    )
    return payload


def _pct(value: Any) -> str:
    try:
        return f"{float(value) * 100:+.1f}%"
    except (TypeError, ValueError):
        return "—"


def _num(value: Any) -> str:
    try:
        return f"{float(value):+.2f}"
    except (TypeError, ValueError):
        return "—"


def main() -> None:
    """CLI 入口。"""
    parser = argparse.ArgumentParser(description="凍結研究結果版本")
    parser.add_argument("--version", required=True, help="版本目錄，例如 pilot_v1_method")
    parser.add_argument("--tests", default=None, help="測試結果摘要，例如 139 passed")
    args = parser.parse_args()
    cfg = load_config()
    payload = freeze_version(cfg, args.version, tests=args.tests)
    print(
        f"已凍結 {payload['version']}：{payload['n_files']} 個檔案、"
        f"commit {payload['git_commit']}"
    )


if __name__ == "__main__":
    main()
