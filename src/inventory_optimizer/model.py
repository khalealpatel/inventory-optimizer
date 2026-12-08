"""Policy math: demand statistics, forecast, EOQ, safety stock, reorder point.

Units: demand in units per week, money in dataset currency, holding rate per year.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from statistics import NormalDist

from .config import Params
from .data import Sku

WEEKS_PER_YEAR = 52


# ---------- statistics ----------


def _sum(xs) -> float:
    """Left-to-right sum, so results do not depend on the Python version's float summation."""
    total = 0
    for x in xs:
        total += x
    return total


def mean(xs: list[float]) -> float:
    return _sum(xs) / len(xs) if xs else 0.0


def std_dev(xs: list[float]) -> float:
    """Sample standard deviation (n - 1)."""
    if len(xs) < 2:
        return 0.0
    m = mean(xs)
    return math.sqrt(_sum((x - m) ** 2 for x in xs) / (len(xs) - 1))


def z_for_service_level(service_level: float) -> float:
    """z for a cycle service level, rounded up to two decimals like a printed z table.

    90% -> 1.29, 95% -> 1.65, 99% -> 2.33.
    """
    if not 0 < service_level < 1:
        raise ValueError("service level must be between 0 and 1")
    return math.ceil(NormalDist().inv_cdf(service_level) * 100 - 1e-9) / 100


# ---------- forecast ----------


def seasonal_index(weekly: list[float]) -> list[float]:
    """Week-of-year mean over the overall mean, from a centered 5-week window that wraps.

    With one year of history, the 5-week window stops a single spike from
    defining a season. The index averages to 1.
    """
    n = len(weekly)
    overall = mean(weekly)
    if overall == 0:
        return [1.0] * n
    return [_sum(weekly[(w + k) % n] for k in range(-2, 3)) / 5 / overall for w in range(n)]


def forecast(weekly: list[float]) -> list[float]:
    """Forecast for each week of the coming year.

    Level = 8-week moving average of the latest weeks, deseasonalized so a peak
    season does not inflate it. Forecast for week w = level x seasonal index[w].
    """
    n = len(weekly)
    index = seasonal_index(weekly)
    recent = [weekly[i] / index[i] for i in range(max(0, n - 8), n) if index[i] > 0]
    level = mean(recent) if recent else mean(weekly)
    return [level * s for s in index]


# ---------- policy math ----------


def eoq(annual_demand: float, order_cost: float, holding_cost: float) -> float:
    """Economic order quantity: sqrt(2 D S / H).

    D = annual demand in units, S = cost per order, H = holding cost per unit per year.
    """
    if holding_cost <= 0:
        raise ValueError("holding cost must be above 0")
    return math.sqrt((2 * annual_demand * order_cost) / holding_cost)


def safety_stock(sigma_weekly: float, lead_time_weeks: float, z: float) -> float:
    """Safety stock: z x sigma_d x sqrt(L), with sigma_d the weekly demand standard deviation."""
    return z * sigma_weekly * math.sqrt(lead_time_weeks)


def reorder_point(weekly_demand: float, lead_time_weeks: float, ss: float) -> float:
    """Reorder point: expected demand over the lead time plus safety stock, d x L + SS."""
    return weekly_demand * lead_time_weeks + ss


def round_half_up(x: float) -> int:
    return math.floor(x + 0.5)


@dataclass(frozen=True)
class NaivePolicy:
    """The "before": order a fixed lot only when the shelf is empty."""

    order_qty: int
    kind: str = "naive"


@dataclass(frozen=True)
class RopPolicy:
    """The "after": order the EOQ whenever inventory position falls to the reorder point."""

    order_qty: int
    safety_stock: float
    reorder_points: tuple[float, ...]  # one per simulated week, from that week's forecast
    z: float
    demand_mean: float
    demand_std: float
    kind: str = "rop"

    @property
    def reorder_point_avg(self) -> float:
        return mean(list(self.reorder_points))


def naive_policy(sku: Sku) -> NaivePolicy:
    """Order 4 weeks of average demand in any week that ends with nothing on hand."""
    return NaivePolicy(order_qty=max(1, round_half_up(4 * mean(sku.weekly_demand))))


def rop_policy(sku: Sku, params: Params) -> RopPolicy:
    annual_demand = _sum(sku.weekly_demand)
    holding = params.holding_rate * sku.unit_cost
    order_qty = max(1, math.ceil(eoq(annual_demand, params.order_cost, holding)))
    z = z_for_service_level(params.service_level)
    sigma = std_dev(sku.weekly_demand)
    ss = safety_stock(sigma, params.lead_time_weeks, z)
    points = tuple(reorder_point(d, params.lead_time_weeks, ss) for d in forecast(sku.weekly_demand))
    return RopPolicy(order_qty, ss, points, z, mean(sku.weekly_demand), sigma)
