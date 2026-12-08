"""Rerun the policy at several service levels to show the carrying-cost vs lost-margin tradeoff."""

from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path

from .config import Params
from .data import Sku
from .model import z_for_service_level
from .report import format_table, money, pct
from .simulate import Summary, analyze


@dataclass
class SensitivityRow:
    service_level: float
    z: float
    safety_stock_units: float
    stockout_weeks: int
    fill_rate: float
    carrying_cost: float
    ordering_cost: float
    lost_margin: float

    @property
    def total_cost(self) -> float:
        return self.carrying_cost + self.ordering_cost + self.lost_margin


def run_sensitivity(
    skus: list[Sku], params: Params, levels: tuple[float, ...], seed: int, weeks: int
) -> tuple[list[SensitivityRow], Summary]:
    """Returns one row per service level, plus a summary for the baseline (it does not depend on the level)."""
    rows = []
    summary = None
    for level in levels:
        summary = analyze(skus, params.with_service_level(level), seed, weeks)
        m = summary.metrics("after")
        rows.append(
            SensitivityRow(
                service_level=level,
                z=z_for_service_level(level),
                safety_stock_units=sum(r.policy.safety_stock for r in summary.rows),
                stockout_weeks=int(m["stockout_weeks"]),
                fill_rate=m["fill_rate"],
                carrying_cost=m["carrying_cost"],
                ordering_cost=m["ordering_cost"],
                lost_margin=m["lost_margin"],
            )
        )
    return rows, summary


SENSITIVITY_HEADER = ["Service level", "z", "Safety stock (units)", "Stockout SKU-weeks", "Fill rate", "Carrying", "Ordering", "Lost margin", "Total"]


def sensitivity_table(rows: list[SensitivityRow]) -> str:
    return format_table(
        SENSITIVITY_HEADER,
        [
            [
                f"{r.service_level:.0%}", f"{r.z:.2f}", f"{r.safety_stock_units:,.0f}", f"{r.stockout_weeks:,}",
                pct(r.fill_rate), money(r.carrying_cost), money(r.ordering_cost), money(r.lost_margin), money(r.total_cost),
            ]
            for r in rows
        ],
    )


def write_sensitivity_csv(rows: list[SensitivityRow], path: Path) -> None:
    with path.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["service_level", "z", "safety_stock_units", "stockout_weeks", "fill_rate", "carrying_cost", "ordering_cost", "lost_margin", "total_cost"])
        for r in rows:
            w.writerow(
                [r.service_level, r.z, round(r.safety_stock_units, 1), r.stockout_weeks, round(r.fill_rate, 4),
                 round(r.carrying_cost, 2), round(r.ordering_cost, 2), round(r.lost_margin, 2), round(r.total_cost, 2)]
            )
