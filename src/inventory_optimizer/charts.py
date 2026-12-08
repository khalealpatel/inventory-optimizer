"""Static PNG charts for outputs/ and the README.

Colors come from a validated colorblind-safe categorical palette (blue, orange,
aqua; adjacent-pair CVD Delta E >= 12.6). Every series is also named in a legend
and with a direct label, and every chart has a CSV table beside it in outputs/.
"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from .sensitivity import SensitivityRow  # noqa: E402
from .simulate import SkuResult, Summary  # noqa: E402

AFTER = "#257de0"  # blue: reorder point + EOQ policy
BEFORE = "#f47230"  # orange: reorder-when-empty habit
THIRD = "#00b894"  # aqua
NEUTRAL = "#8a8a8a"
TEXT = "#191919"
TEXT_2 = "#666666"
GRID = "#e6e6e6"

LABEL_BEFORE = "Before: reorder when empty"
LABEL_AFTER = "After: reorder point + EOQ"


def _style(ax) -> None:
    ax.spines[["top", "right"]].set_visible(False)
    ax.spines[["left", "bottom"]].set_color(GRID)
    ax.tick_params(colors=TEXT_2, labelsize=9, length=0)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)


def _title(fig, title: str, subtitle: str) -> None:
    fig.text(0.01, 0.985, title, ha="left", va="top", fontsize=13, fontweight="bold", color=TEXT)
    fig.text(0.01, 0.935, subtitle, ha="left", va="top", fontsize=9.5, color=TEXT_2)


def stockouts_chart(summary: Summary, path: Path) -> None:
    """SKUs out of stock in each simulated week, before vs after."""
    before, after = summary.stockouts_by_week("before"), summary.stockouts_by_week("after")
    weeks = range(1, len(before) + 1)
    tb, ta = sum(before), sum(after)
    fb, fa = summary.metrics("before")["fill_rate"], summary.metrics("after")["fill_rate"]

    fig, ax = plt.subplots(figsize=(10, 4.6), dpi=150)
    fig.subplots_adjust(left=0.07, right=0.80, top=0.80, bottom=0.13)
    ax.step(weeks, before, where="mid", color=BEFORE, linewidth=2, label=LABEL_BEFORE)
    ax.step(weeks, after, where="mid", color=AFTER, linewidth=2, label=LABEL_AFTER)
    _style(ax)
    ax.set_xlim(0.5, len(before) + 0.5)
    ax.set_ylim(0, max(max(before), 1) * 1.15)
    ax.set_xlabel("Simulated week (week 1 = first week of December)", color=TEXT_2, fontsize=9)
    ax.set_ylabel("SKUs with unmet demand", color=TEXT_2, fontsize=9)
    n = len(before)
    ax.annotate(f"Before: {tb:,} stockout weeks\nfill rate {fb:.1%}", (n, before[-1]), xytext=(10, 6),
                textcoords="offset points", color=TEXT, fontsize=9, va="center", annotation_clip=False)
    ax.annotate(f"After: {ta:,} stockout weeks\nfill rate {fa:.1%}", (n, after[-1]), xytext=(10, -4),
                textcoords="offset points", color=TEXT, fontsize=9, va="center", annotation_clip=False)
    ax.legend(loc="upper left", frameon=False, fontsize=9, labelcolor=TEXT, ncol=2)
    _title(
        fig,
        f"Stockout weeks fall from {tb:,} to {ta:,} across {len(summary.rows)} SKUs",
        "UCI Online Retail II, 52 weeks of UK demand resampled with a fixed seed. Both policies see the same demand.",
    )
    fig.savefig(path)
    plt.close(fig)


def on_hand_chart(rows: list[SkuResult], path: Path) -> None:
    """On-hand inventory by week for a few SKUs, one panel each."""
    fig, axes = plt.subplots(len(rows), 1, figsize=(10, 2.7 * len(rows) + 0.9), dpi=150, sharex=True, squeeze=False)
    fig.subplots_adjust(left=0.08, right=0.97, top=1 - 0.95 / fig.get_figheight(), bottom=0.6 / fig.get_figheight(), hspace=0.42)
    for ax, r in zip(axes[:, 0], rows):
        weeks = range(1, len(r.before.on_hand) + 1)
        rop = [r.policy.reorder_points[(t - 1) % len(r.policy.reorder_points)] for t in weeks]
        ax.plot(weeks, rop, color=NEUTRAL, linewidth=1.2, linestyle=(0, (4, 3)), label="Reorder point (after)")
        ax.plot(weeks, r.before.on_hand, color=BEFORE, linewidth=2, label=LABEL_BEFORE)
        ax.plot(weeks, r.after.on_hand, color=AFTER, linewidth=2, label=LABEL_AFTER)
        _style(ax)
        ax.set_xlim(1, len(weeks))
        ax.set_ylim(bottom=0)
        ax.set_title(
            f"{r.sku.sku}  {r.sku.description.title()}   ·   EOQ {r.policy.order_qty:,} · safety stock "
            f"{r.policy.safety_stock:,.0f} · stockout weeks {r.before.stockout_weeks} → {r.after.stockout_weeks}",
            loc="left", fontsize=9.5, color=TEXT,
        )
        ax.set_ylabel("Units on hand", color=TEXT_2, fontsize=9)
        ax.yaxis.set_major_formatter(lambda v, _: f"{v:,.0f}")
    axes[0, 0].legend(loc="upper right", frameon=False, fontsize=8.5, labelcolor=TEXT, ncol=3, bbox_to_anchor=(1, 1.32))
    axes[-1, 0].set_xlabel("Simulated week", color=TEXT_2, fontsize=9)
    fig.text(0.01, 1 - 0.12 / fig.get_figheight(), "On-hand inventory by week: closing stock after demand ships",
             ha="left", va="top", fontsize=13, fontweight="bold", color=TEXT)
    fig.savefig(path)
    plt.close(fig)


def tradeoff_chart(rows: list[SensitivityRow], baseline: dict[str, float], n_skus: int, path: Path) -> None:
    """Stacked annual cost of the after policy at each service level. The baseline is cited, not drawn,
    because its lost margin is large enough to flatten the differences between levels."""
    labels = [f"{r.service_level:.0%} service level\nz = {r.z:.2f}" for r in rows]
    carrying = [r.carrying_cost for r in rows]
    ordering = [r.ordering_cost for r in rows]
    lost = [r.lost_margin for r in rows]
    x = range(len(rows))

    fig, ax = plt.subplots(figsize=(10, 5.2), dpi=150)
    fig.subplots_adjust(left=0.09, right=0.97, top=0.80, bottom=0.14)
    kw = dict(width=0.5, edgecolor="white", linewidth=2)
    ax.bar(x, carrying, color=AFTER, label="Carrying cost", **kw)
    ax.bar(x, ordering, bottom=carrying, color=THIRD, label="Ordering cost", **kw)
    bottoms = [c + o for c, o in zip(carrying, ordering)]
    ax.bar(x, lost, bottom=bottoms, color=BEFORE, label="Lost margin", **kw)
    _style(ax)
    top = max(b + l for b, l in zip(bottoms, lost))
    for i, r in zip(x, rows):
        ax.text(i, r.total_cost + top * 0.015, f"${r.total_cost:,.0f}\nfill {r.fill_rate:.1%} · {r.stockout_weeks} stockout wks",
                ha="center", va="bottom", fontsize=9, color=TEXT)
        for y0, h in [(0, carrying[i]), (carrying[i], ordering[i]), (bottoms[i], lost[i])]:
            ax.text(i, y0 + h / 2, f"${h / 1000:,.1f}k", ha="center", va="center", fontsize=8.5, color="white", fontweight="bold")
    ax.set_xticks(list(x), labels, fontsize=9, color=TEXT)
    ax.set_ylim(0, top * 1.25)
    ax.yaxis.set_major_formatter(lambda v, _: f"${v / 1000:,.0f}k")
    ax.legend(loc="upper left", frameon=False, fontsize=9, labelcolor=TEXT, ncol=3)
    _title(
        fig,
        "Higher service levels trade carrying cost for lost margin",
        f"Annual cost of the reorder point policy across {n_skus} SKUs. "
        f"Baseline (reorder when empty): ${baseline['total_cost']:,.0f}, fill {baseline['fill_rate']:.1%}.",
    )
    fig.savefig(path)
    plt.close(fig)
