"""End-to-end: run the CLI on a 3-SKU fixture and check the tables and output files."""

from pathlib import Path

import pytest

from inventory_optimizer.cli import main
from inventory_optimizer.config import load_config
from inventory_optimizer.data import load_skus
from inventory_optimizer.sensitivity import run_sensitivity
from inventory_optimizer.simulate import analyze

FIXTURE = Path(__file__).parent / "fixtures" / "tiny_skus.csv"


def test_cli_runs_on_tiny_fixture(tmp_path, capsys):
    assert main(["--data", str(FIXTURE), "--outputs", str(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert "3 SKUs" in out
    for row in ["Stockout SKU-weeks", "Fill rate", "Carrying cost / yr", "Lost margin / yr", "Service level sensitivity"]:
        assert row in out
    for name in ["comparison.csv", "policy_by_sku.csv", "sensitivity.csv",
                 "stockouts_before_after.png", "on_hand_examples.png", "service_level_tradeoff.png"]:
        assert (tmp_path / name).stat().st_size > 0
    assert len((tmp_path / "policy_by_sku.csv").read_text().strip().splitlines()) == 1 + 3


def test_fixture_results_make_sense():
    cfg = load_config()
    skus = load_skus(FIXTURE)
    s = analyze(skus, cfg.params, cfg.seed, cfg.weeks)
    before, after = s.metrics("before"), s.metrics("after")
    assert after["stockout_weeks"] <= before["stockout_weeks"]
    assert after["fill_rate"] > before["fill_rate"]
    assert 0 < before["fill_rate"] < 1 and 0 < after["fill_rate"] <= 1
    # Same demand on both sides, units are conserved.
    for r in s.rows:
        assert r.before.demand == r.after.demand
        assert r.after.filled <= r.after.demand


def test_sensitivity_safety_stock_rises_with_service_level():
    cfg = load_config()
    rows, _ = run_sensitivity(load_skus(FIXTURE), cfg.params, (0.90, 0.95, 0.99), cfg.seed, cfg.weeks)
    ss = [r.safety_stock_units for r in rows]
    assert ss == sorted(ss) and ss[0] < ss[-1]
    assert rows[0].z == pytest.approx(1.29) and rows[-1].z == pytest.approx(2.33)
    assert rows[-1].carrying_cost > rows[0].carrying_cost
