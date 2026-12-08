"""Load config.toml into typed settings. All cost assumptions live in that one file."""

from __future__ import annotations

import sys
from dataclasses import dataclass, field, replace
from pathlib import Path

if sys.version_info >= (3, 11):
    import tomllib
else:  # pragma: no cover
    import tomli as tomllib

REPO_ROOT = Path(__file__).resolve().parents[2]
CONFIG_PATH = REPO_ROOT / "config.toml"


@dataclass(frozen=True)
class Params:
    """Inputs to the policy math and the simulation."""

    order_cost: float = 50.0  # S, per order
    holding_rate: float = 0.25  # share of unit cost per year
    lead_time_weeks: int = 2  # L
    service_level: float = 0.95
    cost_factor: float = 0.6  # unit cost / selling price

    def with_service_level(self, level: float) -> "Params":
        return replace(self, service_level=level)


@dataclass(frozen=True)
class Config:
    params: Params = field(default_factory=Params)
    sensitivity_levels: tuple[float, ...] = (0.90, 0.95, 0.99)
    seed: int = 2011
    weeks: int = 52
    example_skus: tuple[str, ...] = ()


def load_config(path: Path = CONFIG_PATH) -> Config:
    with Path(path).open("rb") as f:
        raw = tomllib.load(f)
    costs, policy = raw.get("costs", {}), raw.get("policy", {})
    sim, charts = raw.get("simulation", {}), raw.get("charts", {})
    defaults = Params()
    params = Params(
        order_cost=float(costs.get("order_cost", defaults.order_cost)),
        holding_rate=float(costs.get("holding_rate", defaults.holding_rate)),
        cost_factor=float(costs.get("cost_factor", defaults.cost_factor)),
        lead_time_weeks=int(policy.get("lead_time_weeks", defaults.lead_time_weeks)),
        service_level=float(policy.get("service_level", defaults.service_level)),
    )
    for name, value in [("order_cost", params.order_cost), ("holding_rate", params.holding_rate)]:
        if value <= 0:
            raise ValueError(f"{name} must be above 0, got {value}")
    if not 0 < params.service_level < 1:
        raise ValueError(f"service_level must be between 0 and 1, got {params.service_level}")
    if not 0 < params.cost_factor < 1:
        raise ValueError(f"cost_factor must be between 0 and 1, got {params.cost_factor}")
    if params.lead_time_weeks < 0:
        raise ValueError("lead_time_weeks cannot be negative")
    return Config(
        params=params,
        sensitivity_levels=tuple(float(x) for x in policy.get("sensitivity_levels", (0.90, 0.95, 0.99))),
        seed=int(sim.get("seed", 2011)),
        weeks=int(sim.get("weeks", 52)),
        example_skus=tuple(charts.get("example_skus", ())),
    )
