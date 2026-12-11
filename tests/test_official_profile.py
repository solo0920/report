"""Official profile cache freshness."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from src.ingest import official_profile


def test_is_stale_with_missing_and_fresh_manifest(tmp_path: Path, monkeypatch) -> None:
    manifest = tmp_path / "manifest.json"
    monkeypatch.setattr(official_profile, "manifest_path", lambda: manifest)
    assert official_profile.is_stale(7) is True

    manifest.write_text(
        json.dumps({"fetched_at": datetime.now().astimezone().isoformat(timespec="seconds")}),
        encoding="utf-8",
    )
    assert official_profile.is_stale(7) is False
