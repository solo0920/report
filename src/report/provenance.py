"""Report-level provenance helpers.

The research pipeline already records run metadata and snapshot hashes.  This
module connects a stock report to that metadata so a PDF/JSON can answer:
which code, config, data slices and holdout policy produced it?

The hashes are fingerprints, not a substitute for a frozen snapshot.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path
from typing import Any

import pandas as pd

from src.config import PROJECT_ROOT

SCHEMA_VERSION = 1
CONFIG_FILES = ("config/main.yaml", "config/report.yaml", "config/model_readiness.yaml")
HOLDOUT_POLICY = "docs/HOLDOUT_PROTOCOL.md"


def file_sha256(path: Path) -> str | None:
    """Return a file SHA-256, or None when the file is absent."""
    if not path.is_file():
        return None
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def config_hash() -> str:
    """Hash the report-relevant config files in a stable order."""
    digest = hashlib.sha256()
    for relative in CONFIG_FILES:
        digest.update(relative.encode("utf-8"))
        digest.update((file_sha256(PROJECT_ROOT / relative) or "missing").encode("ascii"))
    return digest.hexdigest()


def git_commit() -> str | None:
    """Return the short git commit, or None outside a git checkout."""
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=PROJECT_ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError:
        return None
    return result.stdout.strip() or None


def git_dirty() -> bool:
    """True when the working tree has staged, unstaged or untracked changes."""
    try:
        result = subprocess.run(
            ["git", "status", "--porcelain"],
            cwd=PROJECT_ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError:
        return False
    return bool(result.stdout.strip())


def git_diff_sha256() -> str | None:
    """Fingerprint the dirty working tree (tracked diff + status listing)."""
    try:
        status = subprocess.run(
            ["git", "status", "--porcelain"],
            cwd=PROJECT_ROOT,
            capture_output=True,
            text=True,
            check=False,
        ).stdout
        diff = subprocess.run(
            ["git", "diff", "HEAD"],
            cwd=PROJECT_ROOT,
            capture_output=True,
            text=True,
            check=False,
        ).stdout
    except OSError:
        return None
    payload = status + "\n" + diff
    return hashlib.sha256(payload.encode("utf-8")).hexdigest() if payload.strip() else None


def _json_fingerprint(value: Any) -> str:
    payload = json.dumps(value, ensure_ascii=False, sort_keys=True, default=str)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def frame_hash(frame: pd.DataFrame | None) -> str | None:
    """Fingerprint a dataframe's values (stable across index resets)."""
    if frame is None or frame.empty:
        return None
    try:
        hashed = pd.util.hash_pandas_object(frame.reset_index(drop=True), index=False)
        return hashlib.sha256(hashed.to_numpy().tobytes()).hexdigest()
    except (TypeError, ValueError):
        return _json_fingerprint(frame.astype(str).to_dict(orient="records"))


def input_hashes(
    *,
    prices: pd.DataFrame | None = None,
    revenue: pd.DataFrame | None = None,
    flows: pd.DataFrame | None = None,
    valuation: pd.DataFrame | None = None,
    financial: dict[str, Any] | None = None,
) -> dict[str, str]:
    """Build the per-input fingerprint map stored on a report."""
    values: dict[str, str | None] = {
        "prices": frame_hash(prices),
        "revenue": frame_hash(revenue),
        "flows": frame_hash(flows),
        "valuation": frame_hash(valuation),
        "financial": _json_fingerprint(financial) if financial else None,
    }
    return {key: value for key, value in values.items() if value}


def holdout_policy_sha256() -> str | None:
    """Fingerprint the holdout protocol so policy changes are visible."""
    return file_sha256(PROJECT_ROOT / HOLDOUT_POLICY)


def make_report_id(payload: dict[str, Any]) -> str:
    """Create a stable report id from the provenance payload."""
    return _json_fingerprint(payload)
