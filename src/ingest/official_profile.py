"""TWSE listed-company profile collector.

Source: TWSE OpenAPI ``t187ap03_L`` (上市公司基本資料), OGDL 1.0.
This endpoint provides verified 成立日期 and 上市日期, unlike the FinMind
security master whose listing_date is approximated by the first price date.

Only TWSE-listed companies are covered.  TPEx companies remain "unknown until
an official source is added"; the report must not guess.
"""

from __future__ import annotations

import argparse
import json
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd

from src.config import PROJECT_ROOT

SOURCE = "https://openapi.twse.com.tw/v1/opendata/t187ap03_L"
SOURCE_NAME = "TWSE_OpenAPI_t187ap03_L"
USER_AGENT = "surp-flow-official/1.0"


def _fetch_json(url: str) -> list[dict[str, Any]]:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    with urllib.request.urlopen(request, timeout=30) as response:
        payload = json.loads(response.read().decode("utf-8"))
    if not isinstance(payload, list):
        raise ValueError(f"官方回應不是 list：{url}")
    return [row for row in payload if isinstance(row, dict)]


def _roc_date(value: Any) -> str | None:
    text = str(value or "").strip()
    if len(text) == 8 and text.isdigit():
        return f"{text[:4]}-{text[4:6]}-{text[6:8]}"
    if len(text) == 7 and text.isdigit():
        year = int(text[:3]) + 1911
        return f"{year:04d}-{text[3:5]}-{text[5:7]}"
    if len(text) == 6 and text.isdigit():
        year = int(text[:2]) + 1911
        return f"{year:04d}-{text[2:4]}-{text[4:6]}"
    return None


def _number(value: Any) -> int | None:
    text = str(value or "").replace(",", "").strip()
    try:
        return int(float(text)) if text else None
    except ValueError:
        return None


def normalize(rows: list[dict[str, Any]], *, fetched_at: str) -> pd.DataFrame:
    """Normalize the official profile rows into the report lookup table."""
    records: list[dict[str, Any]] = []
    for row in rows:
        stock_id = str(row.get("公司代號") or "").strip()
        if not stock_id:
            continue
        records.append(
            {
                "stock_id": stock_id,
                "name": str(row.get("公司名稱") or "").strip(),
                "short_name": str(row.get("公司簡稱") or "").strip(),
                "founded_date": _roc_date(row.get("成立日期")),
                "listing_date": _roc_date(row.get("上市日期")),
                "shares_issued": _number(row.get("已發行普通股數或TDR原股發行股數")),
                "source": SOURCE_NAME,
                "source_url": SOURCE,
                "license": "OGDL 1.0",
                "fetched_at": fetched_at,
            }
        )
    frame = pd.DataFrame(records)
    if frame.empty:
        return frame
    return frame.drop_duplicates(subset=["stock_id"], keep="last").sort_values("stock_id").reset_index(drop=True)


def output_dir() -> Path:
    return PROJECT_ROOT / "data" / "official" / "company_profile"


def manifest_path() -> Path:
    return output_dir() / "manifest.json"


def last_fetch() -> datetime | None:
    """Read the cached manifest timestamp; None when unavailable."""
    path = manifest_path()
    if not path.is_file():
        return None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        return datetime.fromisoformat(str(payload.get("fetched_at")))
    except (json.JSONDecodeError, OSError, ValueError):
        return None


def is_stale(days: int = 7) -> bool:
    """True when the profile cache is missing or older than ``days``."""
    fetched = last_fetch()
    if fetched is None:
        return True
    now = datetime.now().astimezone()
    if fetched.tzinfo is None:
        fetched = fetched.replace(tzinfo=now.tzinfo)
    return (now - fetched).days >= max(1, int(days))


def fetch_and_save() -> dict[str, Any]:
    """Fetch, normalize and cache the official company profile."""
    fetched_at = datetime.now().astimezone().isoformat(timespec="seconds")
    rows = _fetch_json(SOURCE)
    frame = normalize(rows, fetched_at=fetched_at)
    target = output_dir()
    target.mkdir(parents=True, exist_ok=True)
    path = target / "twse_listed.parquet"
    from src.data.io import atomic_to_parquet

    atomic_to_parquet(frame, path)
    manifest = {
        "source": SOURCE,
        "source_name": SOURCE_NAME,
        "license": "OGDL 1.0",
        "fetched_at": fetched_at,
        "rows": len(frame),
        "columns": frame.columns.tolist(),
        "path": str(path.relative_to(PROJECT_ROOT)),
    }
    (target / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return manifest


def load_profile() -> pd.DataFrame:
    """Read the cached official profile; empty frame when unavailable."""
    path = output_dir() / "twse_listed.parquet"
    if not path.is_file():
        return pd.DataFrame()
    return pd.read_parquet(path)


def main() -> None:
    parser = argparse.ArgumentParser(description="抓取 TWSE 上市公司基本資料（成立日／上市日）")
    parser.add_argument(
        "--if-stale-days",
        type=int,
        default=0,
        help="只在快取超過 N 天時抓取；0 表示每次都抓",
    )
    parser.add_argument("--force", action="store_true", help="忽略 --if-stale-days")
    args = parser.parse_args()
    if args.if_stale_days and not args.force and not is_stale(args.if_stale_days):
        print(f"official_profile 快取仍新鮮（< {args.if_stale_days} 天），跳過。")
        return
    from src.obs.runlog import run as run_log

    with run_log("official_profile", trigger="schedule") as logger:
        with logger.step("fetch_twse_profile", "fetch"):
            manifest = fetch_and_save()
        logger.finish(counts={"rows": manifest.get("rows")})
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
