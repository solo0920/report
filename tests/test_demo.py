"""Tier 1 demo bundle 與唯讀 Demo app 測試。"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
import yaml
from fastapi.testclient import TestClient

from src.config import PROJECT_ROOT, Config
from src.report.demo_bundle import build_bundle, verify_bundle
from src.web.demo_app import create_demo_app


@pytest.fixture(scope="module")
def bundle_dir(tmp_path_factory: pytest.TempPathFactory, base_config: Config) -> Path:
    root = tmp_path_factory.mktemp("demo_bundles")
    build_bundle(base_config, "pilot_v1_method", output_root=root, force=True)
    return root / "pilot_v1_method"


@pytest.fixture(scope="module")
def demo_client(bundle_dir: Path) -> TestClient:
    return TestClient(create_demo_app(bundle_dir))


def _policy(name: str, key: str) -> list[str]:
    payload = yaml.safe_load((PROJECT_ROOT / "config" / name).read_text(encoding="utf-8"))
    return [str(item) for item in payload.get(key, [])]


def _walk(value: Any, path: str = "root") -> list[tuple[str, str]]:
    items: list[tuple[str, str]] = []
    if isinstance(value, dict):
        for key, item in value.items():
            items.append((path, str(key)))
            items.extend(_walk(item, f"{path}.{key}"))
    elif isinstance(value, list):
        for index, item in enumerate(value):
            items.extend(_walk(item, f"{path}[{index}]"))
    elif isinstance(value, str):
        items.append((path, value))
    return items


def test_demo_bundle_has_manifest_and_no_forbidden_fields(bundle_dir: Path) -> None:
    manifest = verify_bundle(bundle_dir)
    assert manifest["n_files"] >= 10
    forbidden = set(_policy("demo_forbidden_fields.yaml", "fields"))
    terms = _policy("forbidden_terms.yaml", "terms")
    for name in ("headline", "universe", "cases", "monthly_series", "concentration"):
        payload = json.loads((bundle_dir / f"{name}.json").read_text(encoding="utf-8"))
        pairs = _walk(payload)
        assert not [key for _, key in pairs if key in forbidden]
        assert not [
            text for _, text in pairs if any(term in text for term in terms)
        ]
    report = (bundle_dir / "demo_report.md").read_text(encoding="utf-8")
    assert not any(term in report for term in terms)


def test_demo_bundle_tamper_is_rejected(bundle_dir: Path) -> None:
    target = bundle_dir / "headline.json"
    original = target.read_text(encoding="utf-8")
    target.write_text(original + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="雜湊不符"):
        verify_bundle(bundle_dir)
    target.write_text(original, encoding="utf-8")


def test_demo_app_is_read_only_and_tier1(demo_client: TestClient) -> None:
    assert demo_client.get("/healthz").json()["tier"] == "Tier 1"
    meta = demo_client.get("/api/meta").json()
    assert meta["tier"] == "Tier 1"
    assert meta["version"] == "pilot_v1_method"

    summary = demo_client.get("/api/summary").json()
    assert "q5_alpha_ann" in summary["headline"]
    assert "q5_alpha_vs_universe_ann" in summary["headline"]
    universe = demo_client.get("/api/universe").json()
    assert universe["count"] == 97
    assert "price_start" not in universe["items"][0]
    assert "avg_surp" in universe["items"][0]
    cases = demo_client.get("/api/cases").json()["items"]
    assert len(cases) <= 4
    assert "event_excess_vs_taiex" in cases[0]
    assert "entry_price" not in cases[0]

    page = demo_client.get("/")
    assert page.status_code == 200
    assert "Tier 1" in page.text
    assert "TAIEX" in page.text
    report = demo_client.get("/report")
    assert report.status_code == 200
    assert "非投資建議" in report.text or "不構成投資建議" in report.text


def test_demo_app_serves_stock_cards(demo_client: TestClient, bundle_dir: Path) -> None:
    cards = demo_client.get("/api/stock_cards").json()["items"]
    assert cards
    code = str(cards[0]["stock_id"])
    page = demo_client.get(f"/stock_cards/{code}")
    assert page.status_code == 200
    assert "Tier 1" in page.text
    assert "原始價格" in page.text
    pdf = demo_client.get(f"/stock_cards/{code}/pdf")
    assert pdf.status_code == 200
    assert pdf.headers["content-type"] == "application/pdf"
    assert pdf.content.startswith(b"%PDF")
    assert demo_client.get("/stock_cards/9999").status_code == 404
    assert demo_client.get("/stock_cards/9999/pdf").status_code == 404

    forbidden = set(_policy("demo_forbidden_fields.yaml", "fields"))
    for card in cards:
        payload = json.loads((bundle_dir / str(card["json"])).read_text(encoding="utf-8"))
        assert not [key for _, key in _walk(payload) if key in forbidden]


def test_demo_app_rejects_missing_bundle(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="MANIFEST"):
        create_demo_app(tmp_path)
