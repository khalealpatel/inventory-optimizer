"""Simulation mechanics: seeded randomness, shared demand path, and accounting."""

import pytest

from inventory_optimizer.config import Params
from inventory_optimizer.data import Sku
from inventory_optimizer.model import NaivePolicy, naive_policy, rop_policy
from inventory_optimizer.simulate import demand_path, hash_string, rng, simulate

PARAMS = Params()
SKU = Sku("85123A", "TEST", 2.0, [100, 0, 250, 80, 120, 90] * 8 + [300, 50, 0, 100])


def test_rng_matches_javascript_mulberry32():
    # Reference values from the JavaScript implementation the web version uses.
    r = rng(2011)
    assert [r(), r(), r()] == [0.33547770720906556, 0.08574463287368417, 0.5711667870637029]
    assert hash_string("85123A") == 3900230569


def test_demand_path_is_seeded_and_drawn_near_the_same_week():
    assert demand_path(SKU, 7) == demand_path(SKU, 7)
    assert demand_path(SKU, 7) != demand_path(SKU, 8)
    path = demand_path(SKU, 7)
    n = len(SKU.weekly_demand)
    for t, d in enumerate(path):
        assert d in {SKU.weekly_demand[(t + k) % n] for k in range(-2, 3)}


def test_both_policies_face_the_same_demand():
    a = simulate(SKU, naive_policy(SKU), PARAMS, seed=7)
    b = simulate(SKU, rop_policy(SKU, PARAMS), PARAMS, seed=7)
    assert a.demand == b.demand
    assert len(a.on_hand) == len(b.on_hand) == 52


def test_accounting_on_constant_demand():
    # 10 units a week, no randomness possible. Naive orders 40 when empty, lead time 2.
    sku = Sku("1", "", 1.0, [10] * 52)
    params = Params(order_cost=50, holding_rate=0.52, lead_time_weeks=2, cost_factor=0.5)
    r = simulate(sku, NaivePolicy(order_qty=40), params, weeks=8)
    # Week 3 ends empty -> order (arrives week 5). Week 4 is still empty -> the naive
    # rule looks only at the shelf, so it orders again (arrives week 6).
    assert r.on_hand == [30, 20, 10, 0, 0, 30, 60, 50]
    assert r.stockout == [False, False, False, False, True, False, False, False]
    assert r.orders == 2 and r.ordering_cost == 100
    assert r.demand == 80 and r.filled == 70
    assert r.fill_rate == pytest.approx(0.875)
    # lost margin = 10 units x cost 1.00 x (1/0.5 - 1)
    assert r.lost_margin == pytest.approx(10)
    # carrying = unit-weeks (average of opening and closing) x 0.52 x 1.00 / 52
    unit_weeks = 35 + 25 + 15 + 5 + 0 + 35 + 65 + 55
    assert r.carrying_cost == pytest.approx(unit_weeks * 0.01)


def test_seeded_regression_on_committed_dataset():
    """Pins the default-settings result on the 60 real SKUs so a model change gets noticed."""
    from inventory_optimizer.config import load_config
    from inventory_optimizer.data import load_skus
    from inventory_optimizer.simulate import analyze

    cfg = load_config()
    s = analyze(load_skus(), cfg.params, cfg.seed, cfg.weeks)
    before, after = s.metrics("before"), s.metrics("after")
    assert len(s.rows) == 60
    assert (before["stockout_weeks"], after["stockout_weeks"]) == (605, 32)
    assert before["fill_rate"] == pytest.approx(0.798, abs=5e-4)
    assert after["fill_rate"] == pytest.approx(0.991, abs=5e-4)
    assert round(before["carrying_cost"]) == 15117 and round(after["carrying_cost"]) == 30881
    assert round(before["lost_margin"]) == 135398 and round(after["lost_margin"]) == 6990
    # Carrying cost rises on this data: the policy buys fill rate with inventory.
    assert after["carrying_cost"] > before["carrying_cost"]
    assert after["total_cost"] < before["total_cost"]
