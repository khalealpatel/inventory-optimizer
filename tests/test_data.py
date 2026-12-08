"""Data layer: row filters, the 52-week window, top-N ranking and unit cost."""

from datetime import datetime, timedelta

from inventory_optimizer.data import (
    build_skus,
    demand_window,
    filter_rows,
    is_merchandise_code,
    load_skus,
    round_cents,
    save_skus,
    week_start,
)


def rec(invoice, code, qty, price, when, country="United Kingdom", desc="ITEM"):
    return {
        "Invoice": invoice,
        "StockCode": code,
        "Description": desc,
        "Quantity": qty,
        "InvoiceDate": when,
        "Price": price,
        "Customer ID": 1.0,
        "Country": country,
    }


def test_merchandise_codes():
    assert is_merchandise_code("85123A")
    assert is_merchandise_code("22423")
    for code in ["POST", "DOT", "M", "C2", "BANK CHARGES", "AMAZONFEE", "ADJUST", "1234"]:
        assert not is_merchandise_code(code)


def test_week_start_is_monday():
    assert week_start(datetime(2011, 12, 9, 12, 50)) == datetime(2011, 12, 5)
    assert week_start(datetime(2011, 12, 5, 0, 0)) == datetime(2011, 12, 5)
    assert week_start(datetime(2011, 12, 4, 23, 59)) == datetime(2011, 11, 28)


def test_filters_count_each_reason_once():
    t = datetime(2011, 6, 1)
    records = [
        rec("1", "22423", 5, 1.0, t),
        rec("2", "22423", 5, 1.0, t, country="France"),
        rec("C3", "22423", 5, 1.0, t),
        rec("4", "22423", 0, 1.0, t),
        rec("5", "22423", -2, 1.0, t),
        rec("6", "POST", 1, 18.0, t),
        rec(7, 85123, 3, 2.0, t),  # numeric cells are read as text
    ]
    rows, stats = filter_rows(records)
    assert (stats.total, stats.non_uk, stats.cancelled, stats.non_positive_qty, stats.non_merch, stats.kept) == (7, 1, 1, 2, 1, 2)
    assert [r.invoice for r in rows] == ["1", "7"]
    assert rows[1].sku == "85123"


def test_window_drops_partial_final_week():
    # Data ends Friday 2011-12-09: that week is partial, so the window ends Sunday 2011-12-04.
    rows, _ = filter_rows([rec("1", "22423", 1, 1.0, datetime(2011, 12, 9, 12, 50))])
    start, end = demand_window(rows)
    assert start == datetime(2010, 12, 6)
    assert end == datetime(2011, 12, 5)


def test_top_n_by_distinct_invoices_and_unit_cost():
    start = datetime(2011, 1, 3)  # a Monday
    records = []
    # SKU A: 3 invoices; SKU B: 2 invoices (but more units); SKU C: 1 invoice.
    for i, p in enumerate([2.00, 2.50, 3.00]):
        records.append(rec(f"A{i}", "11111", 1, p, start + timedelta(days=i), desc="ALPHA"))
    records.append(rec("B0", "22222", 50, 1.00, start, desc="BETA"))
    records.append(rec("B0", "22222", 50, 1.00, start, desc="BETA"))  # same invoice twice
    records.append(rec("B1", "22222", 50, 1.00, start + timedelta(days=8), desc="BETA"))
    records.append(rec("C0", "33333", 999, 1.00, start, desc="GAMMA"))
    # A record on the last Sunday so the window is weeks of 2011-01-03 .. 2011-01-16.
    records.append(rec("Z", "33333", 1, 1.00, datetime(2011, 1, 16, 23, 59, 59)))
    rows, _ = filter_rows(records)
    skus, w_start, _ = build_skus(rows, top_n=2, weeks=2)
    assert w_start == start
    # A has 3 invoices. B and C have 2 each; the tie breaks on stock code, so B is kept.
    assert [s.sku for s in skus] == ["11111", "22222"]
    by = {s.sku: s for s in skus}
    assert by["11111"].weekly_demand == [3, 0]
    assert by["22222"].weekly_demand == [100, 50]
    assert by["11111"].unit_cost == round_cents(2.50 * 0.6) == 1.50
    assert by["22222"].description == "BETA"


def test_round_cents_is_half_up():
    assert round_cents(0.125) == 0.13
    assert round_cents(1.774) == 1.77


def test_csv_round_trip(tmp_path):
    from inventory_optimizer.data import Sku

    skus = [Sku("11111", "A, with comma", 1.5, [1, 2, 3]), Sku("22222", "B", 0.33, [0, 0, 7])]
    path = tmp_path / "skus.csv"
    save_skus(skus, datetime(2011, 1, 3), path)
    assert load_skus(path) == skus


def test_committed_csv_matches_documented_totals():
    skus = load_skus()
    assert len(skus) == 60
    assert all(len(s.weekly_demand) == 52 for s in skus)
    assert sum(sum(s.weekly_demand) for s in skus) == 776_090
    assert sum(1 for s in skus for d in s.weekly_demand if d == 0) == 296
    costs = sorted(s.unit_cost for s in skus)
    assert (costs[0], costs[-1]) == (0.33, 7.65)
