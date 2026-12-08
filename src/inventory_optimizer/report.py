"""Plain-text tables for the terminal and CSV files for outputs/."""

from __future__ import annotations

import csv
from pathlib import Path

from .simulate import Summary


def money(x: float) -> str:
    return f"${x:,.0f}"


def signed_money(x: float) -> str:
    return f"{'+' if x >= 0 else '-'}${abs(x):,.0f}"


def pct(x: float) -> str:
    return f"{x * 100:.1f}%"


def format_table(header: list[str], rows: list[list[str]], align: str | None = None) -> str:
    """Fixed-width table. `align` is one char per column: 'l' or 'r' (default: first l, rest r)."""
    align = align or "l" + "r" * (len(header) - 1)
    widths = [max(len(str(r[i])) for r in [header, *rows]) for i in range(len(header))]

    def line(cells):
        return "  ".join(str(c).ljust(w) if a == "l" else str(c).rjust(w) for c, w, a in zip(cells, widths, align))

    rule = "  ".join("-" * w for w in widths)
    return "\n".join([line(header), rule, *(line(r) for r in rows)])


def comparison_rows(summary: Summary) -> list[list[str]]:
    b, a = summary.metrics("before"), summary.metrics("after")
    return [
        ["Stockout SKU-weeks", f"{b['stockout_weeks']:,}", f"{a['stockout_weeks']:,}", f"{a['stockout_weeks'] - b['stockout_weeks']:+,}"],
        ["Fill rate", pct(b["fill_rate"]), pct(a["fill_rate"]), f"{(a['fill_rate'] - b['fill_rate']) * 100:+.1f} pts"],
        ["Carrying cost / yr", money(b["carrying_cost"]), money(a["carrying_cost"]), signed_money(a["carrying_cost"] - b["carrying_cost"])],
        ["Ordering cost / yr", money(b["ordering_cost"]), money(a["ordering_cost"]), signed_money(a["ordering_cost"] - b["ordering_cost"])],
        ["Lost margin / yr", money(b["lost_margin"]), money(a["lost_margin"]), signed_money(a["lost_margin"] - b["lost_margin"])],
        ["Total cost / yr", money(b["total_cost"]), money(a["total_cost"]), signed_money(a["total_cost"] - b["total_cost"])],
        ["Orders placed", f"{b['orders']:,}", f"{a['orders']:,}", f"{a['orders'] - b['orders']:+,}"],
    ]


COMPARISON_HEADER = ["Measure", "Before: reorder when empty", "After: ROP + EOQ", "Change"]


def comparison_table(summary: Summary) -> str:
    return format_table(COMPARISON_HEADER, comparison_rows(summary))


def write_comparison_csv(summary: Summary, path: Path) -> None:
    b, a = summary.metrics("before"), summary.metrics("after")
    with path.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["measure", "before", "after"])
        for key in b:
            w.writerow([key, round(b[key], 4), round(a[key], 4)])


def write_policy_csv(summary: Summary, path: Path) -> None:
    """One row per SKU: inputs, policy parameters, and both simulation results."""
    with path.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(
            [
                "sku", "description", "unit_cost", "annual_demand", "weekly_mean", "weekly_std",
                "eoq", "safety_stock", "reorder_point_avg", "z", "naive_order_qty",
                "stockout_weeks_before", "stockout_weeks_after", "fill_rate_before", "fill_rate_after",
                "carrying_cost_before", "carrying_cost_after", "lost_margin_before", "lost_margin_after",
            ]
        )
        for r in summary.rows:
            p = r.policy
            w.writerow(
                [
                    r.sku.sku, r.sku.description, f"{r.sku.unit_cost:.2f}", r.annual_demand,
                    round(p.demand_mean, 2), round(p.demand_std, 2), p.order_qty, round(p.safety_stock, 1),
                    round(p.reorder_point_avg, 1), p.z, r.naive.order_qty,
                    r.before.stockout_weeks, r.after.stockout_weeks,
                    round(r.before.fill_rate, 4), round(r.after.fill_rate, 4),
                    round(r.before.carrying_cost, 2), round(r.after.carrying_cost, 2),
                    round(r.before.lost_margin, 2), round(r.after.lost_margin, 2),
                ]
            )
