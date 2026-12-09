"""2025–2026 holdout 隔離測試。"""

from __future__ import annotations

import pandas as pd
import pytest

from src.config import PROJECT_ROOT
from src.data.holdout import (
    HoldoutAccessError,
    HoldoutAlreadyRunError,
    HoldoutClaimError,
    assert_research_window,
    claim_holdout_run,
    decide_holdout,
    holdout_dir,
    mark_holdout_status,
    split_frame,
    verify_holdout_claim,
    void_holdout_run,
    window,
)
from src.risk.data import load_risk_data


def test_research_window_stops_before_holdout() -> None:
    assert_research_window("2013-01-01", "2024-12-31")
    with pytest.raises(HoldoutAccessError):
        assert_research_window("2013-01-01", "2025-01-01")
    with pytest.raises(HoldoutAccessError):
        assert_research_window("2025-01-02", "2025-12-31")


def test_risk_loader_rejects_holdout_before_reading() -> None:
    with pytest.raises(HoldoutAccessError):
        load_risk_data(
            PROJECT_ROOT / "data" / "clean_full",
            start="2013-01-01",
            end="2025-12-31",
        )


def test_split_frame_routes_2025_rows() -> None:
    start, _ = window()
    frame = pd.DataFrame(
        {
            "stock_id": ["1101", "1101", "1101"],
            "date": pd.to_datetime(["2024-12-31", "2025-01-02", "2025-02-03"]),
            "close": [1.0, 2.0, 3.0],
        }
    )
    research, holdout = split_frame(frame)
    assert research["date"].max() < start
    assert holdout["date"].min() >= start
    assert len(research) == 1
    assert len(holdout) == 2


def test_clean_full_has_no_holdout_rows() -> None:
    path = PROJECT_ROOT / "data" / "clean_full" / "daily_prices.parquet"
    if not path.is_file():
        pytest.skip("本機沒有 clean_full")
    dates = pd.read_parquet(path, columns=["date"])["date"]
    _, holdout_start = window()
    assert pd.to_datetime(dates).max() < holdout_start


def test_holdout_dir_contains_2025_rows_when_migrated() -> None:
    path = holdout_dir() / "clean_full" / "daily_prices.parquet"
    if not path.is_file():
        pytest.skip("尚未執行 holdout split")
    dates = pd.to_datetime(pd.read_parquet(path, columns=["date"])["date"])
    start, _ = window()
    assert dates.min() >= start


def test_holdout_claim_is_one_shot(tmp_path) -> None:
    record = tmp_path / "run_record.json"
    claim = claim_holdout_run(
        snapshot_id="clean_full-test",
        record_path=record,
        allow_dirty=True,
    )
    assert record.is_file()
    assert claim["model_config_sha256"]
    with pytest.raises(HoldoutAlreadyRunError):
        claim_holdout_run(
            snapshot_id="clean_full-test",
            record_path=record,
            allow_dirty=True,
        )
    assert_research_window(
        "2025-01-01",
        "2026-12-31",
        allow_holdout=True,
        holdout_run_id=claim["run_id"],
        record_path=record,
    )
    with pytest.raises(HoldoutAccessError):
        assert_research_window(
            "2025-01-01",
            "2026-12-31",
            allow_holdout=True,
            record_path=record,
        )
    with pytest.raises(HoldoutAccessError):
        assert_research_window(
            "2025-01-01",
            "2027-01-31",
            allow_holdout=True,
            holdout_run_id=claim["run_id"],
            record_path=record,
        )
    mark_holdout_status(claim["run_id"], "completed", record_path=record)
    with pytest.raises(HoldoutAlreadyRunError):
        verify_holdout_claim(claim["run_id"], record_path=record)


def test_holdout_decision_rule_is_pre_registered() -> None:
    good = decide_holdout(
        months=23,
        bias=1.0,
        ledoit_bias=1.02,
        mae=0.010,
        ledoit_mae=0.011,
        male=0.10,
        ledoit_male=0.11,
    )
    assert good["passed"] is True
    assert good["verdict"] == "holdout_no_obvious_bias"

    wide_bias = decide_holdout(
        months=23,
        bias=1.35,
        ledoit_bias=1.02,
        mae=0.010,
        ledoit_mae=0.011,
        male=0.10,
        ledoit_male=0.11,
    )
    assert wide_bias["passed"] is False
    assert wide_bias["next_step"].startswith("保留現行 baseline")

    direction = decide_holdout(
        months=23,
        bias=1.25,
        ledoit_bias=0.80,
        mae=0.010,
        ledoit_mae=0.011,
        male=0.10,
        ledoit_male=0.11,
    )
    assert direction["passed"] is True

    worse_vol = decide_holdout(
        months=23,
        bias=1.0,
        ledoit_bias=1.02,
        mae=0.020,
        ledoit_mae=0.011,
        male=0.10,
        ledoit_male=0.11,
    )
    assert worse_vol["passed"] is False


def test_void_allows_new_claim_only_without_results(tmp_path) -> None:
    record = tmp_path / "run_record.json"
    claim = claim_holdout_run(
        snapshot_id="clean_full-test",
        record_path=record,
        allow_dirty=True,
    )
    with pytest.raises(HoldoutClaimError):
        void_holdout_run(
            claim["run_id"],
            reason="laptop crashed",
            approved_by="owner",
            no_results_confirmed=False,
            record_path=record,
        )
    voided = void_holdout_run(
        claim["run_id"],
        reason="laptop crashed before load",
        approved_by="owner",
        no_results_confirmed=True,
        record_path=record,
    )
    assert voided["status"] == "void"
    replacement = claim_holdout_run(
        snapshot_id="clean_full-test",
        record_path=record,
        allow_dirty=True,
    )
    assert replacement["run_id"] != claim["run_id"]
    assert (tmp_path / f"run_record.{claim['run_id']}.void.json").is_file()
    log = (tmp_path / "void_log.json").read_text(encoding="utf-8")
    assert "laptop crashed before load" in log


def test_bias_vs_ledoit_boundary_is_inclusive() -> None:
    at_threshold = decide_holdout(
        months=23,
        bias=1.25,
        ledoit_bias=0.80,
        mae=0.010,
        ledoit_mae=0.011,
        male=0.10,
        ledoit_male=0.11,
    )
    check = next(item for item in at_threshold["checks"] if item["id"] == "bias_vs_ledoit")
    assert check["value"] == pytest.approx(0.05)
    assert check["pass"] is True
    assert at_threshold["passed"] is True

    just_over = decide_holdout(
        months=23,
        bias=1.2501,
        ledoit_bias=0.80,
        mae=0.010,
        ledoit_mae=0.011,
        male=0.10,
        ledoit_male=0.11,
    )
    over_check = next(item for item in just_over["checks"] if item["id"] == "bias_vs_ledoit")
    assert over_check["pass"] is False
    assert just_over["passed"] is False
