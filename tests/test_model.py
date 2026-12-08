"""Policy math: EOQ, safety stock, reorder point, z values and the forecast."""

import math

import pytest

from inventory_optimizer.config import Params
from inventory_optimizer.data import Sku
from inventory_optimizer.model import (
    eoq,
    forecast,
    naive_policy,
    reorder_point,
    rop_policy,
    safety_stock,
    seasonal_index,
    std_dev,
    z_for_service_level,
)


def test_eoq_hand_computed():
    # D = 10,000/yr, S = 50, H = 25% x 4.00 = 1.00 -> sqrt(2 x 10,000 x 50 / 1) = 1,000
    assert eoq(10_000, 50, 1) == 1000
    # D = 5,200, S = 50, H = 0.25 x 2.00 = 0.50 -> sqrt(1,040,000) = 1,019.80
    assert eoq(5200, 50, 0.5) == pytest.approx(1019.8039, abs=1e-3)


def test_eoq_scales_with_square_root_of_demand():
    assert eoq(40_000, 50, 1) == pytest.approx(2 * eoq(10_000, 50, 1))
    assert eoq(10_000, 50, 4) == pytest.approx(eoq(10_000, 50, 1) / 2)


def test_eoq_rejects_zero_holding_cost():
    with pytest.raises(ValueError):
        eoq(100, 50, 0)


def test_safety_stock_is_z_sigma_root_lead_time():
    assert safety_stock(100, 4, 1.65) == pytest.approx(330)
    assert safety_stock(80, 2, 1.65) == pytest.approx(186.676, abs=1e-3)
    assert safety_stock(80, 0, 1.65) == 0


def test_reorder_point_is_lead_time_demand_plus_safety_stock():
    assert reorder_point(250, 2, 186.68) == pytest.approx(686.68)
    assert reorder_point(0, 2, 50) == 50


@pytest.mark.parametrize("level,z", [(0.85, 1.04), (0.90, 1.29), (0.95, 1.65), (0.99, 2.33)])
def test_z_reads_like_a_z_table(level, z):
    assert z_for_service_level(level) == z


def test_sample_standard_deviation():
    assert std_dev([2, 4, 4, 4, 5, 5, 7, 9]) == pytest.approx(2.13809, abs=1e-5)
    assert std_dev([5]) == 0


def test_flat_demand_forecasts_itself():
    flat = [100] * 52
    assert seasonal_index(flat) == [1.0] * 52
    assert all(abs(f - 100) < 1e-9 for f in forecast(flat))


def test_seasonal_index_averages_to_one():
    weekly = [10 * (1 + (w % 13)) for w in range(52)]
    idx = seasonal_index(weekly)
    assert sum(idx) / 52 == pytest.approx(1.0)


def test_rop_policy_combines_the_pieces():
    weekly = [100, 140, 60, 100] * 13  # mean 100, annual 5,200
    sku = Sku("11111", "TEST", 2.0, weekly)
    p = rop_policy(sku, Params(order_cost=50, holding_rate=0.25, lead_time_weeks=2, service_level=0.95))
    assert p.order_qty == math.ceil(eoq(5200, 50, 0.5)) == 1020
    assert p.z == 1.65
    assert p.safety_stock == pytest.approx(1.65 * std_dev(weekly) * math.sqrt(2))
    f = forecast(weekly)
    assert p.reorder_points == pytest.approx([d * 2 + p.safety_stock for d in f])


def test_naive_policy_orders_four_weeks_of_demand():
    assert naive_policy(Sku("1", "", 1.0, [10, 20, 30, 40])).order_qty == 100
    assert naive_policy(Sku("1", "", 1.0, [0, 0, 0, 0])).order_qty == 1
