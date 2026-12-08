"""Command line: run the model, print the comparison and sensitivity tables, write outputs/."""

from __future__ import annotations

import argparse
from pathlib import Path

from .config import CONFIG_PATH, REPO_ROOT, load_config
from .data import PROCESSED_CSV, load_skus
from .report import comparison_table, money, write_comparison_csv, write_policy_csv
from .sensitivity import run_sensitivity, sensitivity_table, write_sensitivity_csv
from .simulate import analyze

OUTPUTS = REPO_ROOT / "outputs"


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="python main.py", description="Compare reorder-when-empty with EOQ + safety stock + reorder point.")
    p.add_argument("--config", type=Path, default=CONFIG_PATH, help="cost and policy assumptions (default: config.toml)")
    p.add_argument("--data", type=Path, default=PROCESSED_CSV, help="weekly demand CSV (default: data/processed/skus_weekly.csv)")
    p.add_argument("--outputs", type=Path, default=OUTPUTS, help="folder for charts and CSVs (default: outputs/)")
    p.add_argument("--no-charts", action="store_true", help="skip the PNG charts")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    cfg = load_config(args.config)
    p = cfg.params
    skus = load_skus(args.data)
    if not skus:
        raise SystemExit(f"No SKUs found in {args.data}")
    args.outputs.mkdir(parents=True, exist_ok=True)

    summary = analyze(skus, p, cfg.seed, cfg.weeks)
    before, after = summary.metrics("before"), summary.metrics("after")

    print(f"Inventory optimizer: {len(skus)} SKUs, {cfg.weeks}-week simulation, seed {cfg.seed}")
    print(
        f"Assumptions: order cost {money(p.order_cost)}, holding {p.holding_rate:.0%} of unit cost per year, "
        f"lead time {p.lead_time_weeks} weeks, service level {p.service_level:.0%}, "
        f"unit cost = {p.cost_factor} x median price\n"
    )
    print(comparison_table(summary))
    extra_carry = after["carrying_cost"] - before["carrying_cost"]
    margin_back = before["lost_margin"] - after["lost_margin"]
    verb = "more" if extra_carry >= 0 else "less"
    print(f"\n{money(abs(extra_carry))} {verb} carrying cost per year buys back {money(margin_back)} of lost margin.\n")

    levels = cfg.sensitivity_levels
    sens_rows, _ = run_sensitivity(skus, p, levels, cfg.seed, cfg.weeks)
    print("Service level sensitivity (after policy):")
    print(sensitivity_table(sens_rows))

    write_comparison_csv(summary, args.outputs / "comparison.csv")
    write_policy_csv(summary, args.outputs / "policy_by_sku.csv")
    write_sensitivity_csv(sens_rows, args.outputs / "sensitivity.csv")
    written = ["comparison.csv", "policy_by_sku.csv", "sensitivity.csv"]

    if not args.no_charts:
        from .charts import on_hand_chart, stockouts_chart, tradeoff_chart

        by_code = {r.sku.sku: r for r in summary.rows}
        examples = [by_code[c] for c in cfg.example_skus if c in by_code] or summary.rows[:3]
        stockouts_chart(summary, args.outputs / "stockouts_before_after.png")
        on_hand_chart(examples[:3], args.outputs / "on_hand_examples.png")
        tradeoff_chart(sens_rows, before, len(skus), args.outputs / "service_level_tradeoff.png")
        written += ["stockouts_before_after.png", "on_hand_examples.png", "service_level_tradeoff.png"]

    print(f"\nWrote {', '.join(written)} to {args.outputs}")
    return 0
