"""專案結構與凍結結果的基本檢查。"""

from __future__ import annotations

from src.config import PROJECT_ROOT


def test_agents_md_is_at_project_root() -> None:
    assert (PROJECT_ROOT / "AGENTS.md").is_file()
    assert not (PROJECT_ROOT / "docs" / "AGENTS.md").exists()


def test_data_policy_docs_exist() -> None:
    """v3.1 資料條款、Demo 與個股頁規格、官方資料查核需存在。"""
    for name in (
        "DATA_TERMS.md",
        "DEMO_MODE_SPEC.md",
        "STOCK_PROFILE_SPEC.md",
        "OFFICIAL_DATA_SPIKE.md",
    ):
        assert (PROJECT_ROOT / "docs" / name).is_file(), name



def test_pilot_v0_manifest_and_versioned_reports() -> None:
    frozen = PROJECT_ROOT / "reports" / "pilot_v0"
    manifest = (frozen / "MANIFEST.md").read_text(encoding="utf-8")
    assert "pilot_v0" in manifest
    assert "b1b305a" in manifest
    assert (frozen / "research_report.md").is_file()
    assert (frozen / "research_summary.json").is_file()
    assert (frozen / "tables" / "universe_stats.csv").is_file()
    assert (frozen / "tables" / "q5_contributions.csv").is_file()
    # 根目錄不應再直接放研究結果，避免與版本目錄混淆。
    assert not (PROJECT_ROOT / "reports" / "research_report.md").exists()
