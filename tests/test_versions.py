"""結果版本管理測試。"""

from __future__ import annotations

import pytest

from src.config import Config
from src.report import versions


def test_default_and_output_versions(base_config: Config) -> None:
    assert versions.default_version(base_config) == "pilot_v1_method"
    assert versions.output_version(base_config) == "dev"
    version, path = versions.resolve_for_read(base_config)
    assert version == "pilot_v1_method"
    assert (path / "research_summary.json").is_file()
    assert (path / "MANIFEST.md").is_file()


def test_frozen_version_cannot_be_output(base_config: Config) -> None:
    with pytest.raises(versions.VersionError, match="凍結"):
        versions.output_dir(base_config, "pilot_v0", create=False)


def test_invalid_version_names_are_rejected(base_config: Config) -> None:
    for version in ("../evil", "a/b", "", ".hidden"):
        with pytest.raises(versions.VersionError):
            versions.validate_version(version)


def test_list_versions_includes_frozen_pilot(base_config: Config) -> None:
    items = versions.list_versions(base_config)
    pilot = next(item for item in items if item["version"] == "pilot_v0")
    assert pilot["frozen"] is True
    assert pilot["universe"] == 97
