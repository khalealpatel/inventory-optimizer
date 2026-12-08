"""52-week simulation of the naive and reorder-point policies, per SKU and for the portfolio.

Each week: receive arrivals, ship min(on hand, demand), record unmet demand as
lost (no backorders), then review and maybe order. Orders arrive L weeks later.
Demand for simulated week t is one historical week drawn at random from weeks
t-2 to t+2 (wrapping), so the season is kept but the exact sequence varies.
The draw is seeded per SKU, so both policies face the same demand.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .config import Params
from .data import Sku
from .model import NaivePolicy, RopPolicy, mean, naive_policy, rop_policy, round_half_up

DEFAULT_SEED = 2011
WEEKS = 52
_MASK = 0xFFFFFFFF


def _imul(a: int, b: int) -> int:
    return (a * b) & _MASK


def rng(seed: int):
    """mulberry32: a small seedable PRNG returning floats in [0, 1).

    Same bit-for-bit output as the common JavaScript implementation, so runs
    match the web version of this model for the same seed.
    """
    a = seed & _MASK

    def next_float() -> float:
        nonlocal a
        a = (a + 0x6D2B79F5) & _MASK
        t = _imul(a ^ (a >> 15), a | 1)
        t ^= (t + _imul(t ^ (t >> 7), t | 61)) & _MASK
        return ((t ^ (t >> 14)) & _MASK) / 4294967296

    return next_float


def hash_string(s: str) -> int:
    """32-bit FNV-1a hash, used to give each SKU its own random stream."""
    h = 2166136261
    for ch in s:
        h = _imul(h ^ ord(ch), 16777619)
    return h


def demand_path(sku: Sku, seed: int = DEFAULT_SEED, weeks: int = WEEKS) -> list[int]:
    nxt = rng(seed ^ hash_string(sku.sku))
    n = len(sku.weekly_demand)
    out = []
    for t in range(weeks):
        offset = int(nxt() * 5) - 2
        out.append(sku.weekly_demand[(t + offset) % n])
    return out


@dataclass
class SimResult:
    on_hand: list[int]  # closing on hand each week
    stockout: list[bool]  # True in weeks with unmet demand
    orders: int
    demand: int
    filled: int
    carrying_cost: float
    ordering_cost: float
    lost_margin: float
    avg_on_hand: float

    @property
    def stockout_weeks(self) -> int:
        return sum(self.stockout)

    @property
    def fill_rate(self) -> float:
        return self.filled / self.demand if self.demand else 1.0

    @property
    def total_cost(self) -> float:
        return self.carrying_cost + self.ordering_cost + self.lost_margin


def simulate(
    sku: Sku,
    policy: NaivePolicy | RopPolicy,
    params: Params,
    seed: int = DEFAULT_SEED,
    weeks: int = WEEKS,
) -> SimResult:
    L = params.lead_time_weeks
    demand = demand_path(sku, seed, weeks)
    arrivals = [0] * (weeks + L + 1)
    weekly_holding = params.holding_rate * sku.unit_cost / 52

    # Both policies open with the same stock: 4 weeks of average demand.
    on_hand = round_half_up(4 * mean(sku.weekly_demand))
    on_order = 0
    series: list[int] = []
    stockout: list[bool] = []
    orders = total_demand = filled = 0
    unit_weeks = 0.0

    for t in range(weeks):
        on_hand += arrivals[t]
        on_order -= arrivals[t]
        opening = on_hand

        d = demand[t]
        shipped = min(on_hand, d)
        on_hand -= shipped
        total_demand += d
        filled += shipped
        stockout.append(shipped < d)  # unmet demand is lost, not backordered

        if isinstance(policy, NaivePolicy):
            reorder = on_hand <= 0
        else:
            reorder = on_hand + on_order <= policy.reorder_points[t % len(policy.reorder_points)]
        if reorder:
            orders += 1
            on_order += policy.order_qty
            arrivals[t + L] += policy.order_qty

        unit_weeks += (opening + on_hand) / 2
        series.append(on_hand)

    return SimResult(
        on_hand=series,
        stockout=stockout,
        orders=orders,
        demand=total_demand,
        filled=filled,
        carrying_cost=unit_weeks * weekly_holding,
        ordering_cost=orders * params.order_cost,
        lost_margin=(total_demand - filled) * sku.unit_cost * (1 / params.cost_factor - 1),
        avg_on_hand=unit_weeks / weeks,
    )


@dataclass
class SkuResult:
    sku: Sku
    policy: RopPolicy
    naive: NaivePolicy
    before: SimResult
    after: SimResult

    @property
    def annual_demand(self) -> int:
        return sum(self.sku.weekly_demand)


@dataclass
class Summary:
    params: Params
    rows: list[SkuResult] = field(default_factory=list)

    def _total(self, side: str, attr: str) -> float:
        return sum(getattr(getattr(r, side), attr) for r in self.rows)

    def metrics(self, side: str) -> dict[str, float]:
        """Portfolio totals for side 'before' or 'after'."""
        demand = self._total(side, "demand")
        return {
            "stockout_weeks": self._total(side, "stockout_weeks"),
            "fill_rate": self._total(side, "filled") / demand if demand else 1.0,
            "carrying_cost": self._total(side, "carrying_cost"),
            "ordering_cost": self._total(side, "ordering_cost"),
            "lost_margin": self._total(side, "lost_margin"),
            "total_cost": self._total(side, "total_cost"),
            "orders": self._total(side, "orders"),
            "avg_on_hand_units": self._total(side, "avg_on_hand"),
        }

    def stockouts_by_week(self, side: str) -> list[int]:
        """Number of SKUs with unmet demand in each simulated week."""
        weeks = len(self.rows[0].before.stockout) if self.rows else 0
        return [sum(getattr(r, side).stockout[t] for r in self.rows) for t in range(weeks)]


def analyze(skus: list[Sku], params: Params, seed: int = DEFAULT_SEED, weeks: int = WEEKS) -> Summary:
    summary = Summary(params=params)
    for sku in skus:
        naive = naive_policy(sku)
        rop = rop_policy(sku, params)
        summary.rows.append(
            SkuResult(
                sku=sku,
                policy=rop,
                naive=naive,
                before=simulate(sku, naive, params, seed, weeks),
                after=simulate(sku, rop, params, seed, weeks),
            )
        )
    return summary
