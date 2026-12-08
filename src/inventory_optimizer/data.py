"""Data layer: turn UCI Online Retail II transactions into weekly demand per SKU.

The steps match the portfolio site's `scripts/prep-inventory.ts` one for one:

1. Keep rows where Country is "United Kingdom".
2. Drop cancellations (invoice number starts with "C").
3. Drop rows with quantity of 0 or less.
4. Drop non-merchandise stock codes (postage, carriage, bank charges, fees):
   anything that does not start with five digits.
5. Window: the last 52 complete Monday-to-Sunday weeks in the data.
6. Rank stock codes by distinct invoice count inside the window; keep the top 60.
7. Sum units per SKU per week (52 buckets, empty weeks are 0).
8. Description = most common description text in the window.
9. Unit cost = median unit price (prices above 0 only) x 0.6, rounded to cents.

Timestamps carry no time zone in the workbook. Only the week matters here.
"""

from __future__ import annotations

import csv
import math
import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from statistics import median
from typing import Iterable, Iterator

TOP_N = 60
WEEKS = 52
#: Unit cost is the median selling price times this factor (a 40% gross margin assumption).
COST_FACTOR = 0.6
WEEK = timedelta(days=7)

REPO_ROOT = Path(__file__).resolve().parents[2]
PROCESSED_CSV = REPO_ROOT / "data" / "processed" / "skus_weekly.csv"

_MERCH = re.compile(r"^\d{5}")


@dataclass
class Sku:
    sku: str
    description: str
    unit_cost: float
    weekly_demand: list[int] = field(default_factory=list)


@dataclass
class Row:
    invoice: str
    sku: str
    description: str
    qty: float
    price: float
    time: datetime


@dataclass
class FilterStats:
    total: int = 0
    non_uk: int = 0
    cancelled: int = 0
    non_positive_qty: int = 0
    non_merch: int = 0
    kept: int = 0


def is_merchandise_code(code: str) -> bool:
    """Merchandise codes start with five digits (85123A, 22423). POST, DOT, M, BANK CHARGES... do not."""
    return bool(_MERCH.match(code))


def week_start(t: datetime) -> datetime:
    """Monday 00:00 of the week containing t."""
    midnight = datetime(t.year, t.month, t.day)
    return midnight - timedelta(days=midnight.weekday())


def round_cents(x: float) -> float:
    """Round half up to cents, the way JavaScript's Math.round does for positive values."""
    return math.floor(x * 100 + 0.5) / 100


def _text(v: object) -> str:
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v)


def _number(v: object) -> float:
    if v is None or v == "":
        return 0.0
    try:
        return float(v)
    except (TypeError, ValueError):
        return float("nan")


def filter_rows(records: Iterable[dict], stats: FilterStats | None = None) -> tuple[list[Row], FilterStats]:
    """Apply steps 1-4 to raw records (dicts keyed by the workbook's column names)."""
    stats = stats or FilterStats()
    rows: list[Row] = []
    for rec in records:
        stats.total += 1
        if _text(rec.get("Country")) != "United Kingdom":
            stats.non_uk += 1
            continue
        invoice = _text(rec.get("Invoice"))
        if invoice.startswith("C"):
            stats.cancelled += 1
            continue
        qty = _number(rec.get("Quantity"))
        if not qty > 0:
            stats.non_positive_qty += 1
            continue
        sku = _text(rec.get("StockCode")).strip().upper()
        if not is_merchandise_code(sku):
            stats.non_merch += 1
            continue
        rows.append(
            Row(
                invoice=invoice,
                sku=sku,
                description=_text(rec.get("Description")).strip(),
                qty=qty,
                price=_number(rec.get("Price")),
                time=rec["InvoiceDate"],
            )
        )
        stats.kept += 1
    return rows, stats


def demand_window(rows: list[Row], weeks: int = WEEKS) -> tuple[datetime, datetime]:
    """Start (inclusive) and end (exclusive) of the last `weeks` complete Monday-Sunday weeks."""
    last = max(r.time for r in rows)
    end = week_start(last)
    # The week holding the last timestamp only counts if it runs to the end of Sunday.
    if last >= end + WEEK - timedelta(seconds=1):
        end += WEEK
    return end - weeks * WEEK, end


def build_skus(rows: list[Row], top_n: int = TOP_N, weeks: int = WEEKS) -> tuple[list[Sku], datetime, datetime]:
    """Steps 5-9: window, top-N by distinct invoices, weekly buckets, description, unit cost."""
    start, end = demand_window(rows, weeks)
    in_window = [r for r in rows if start <= r.time < end]

    invoices: dict[str, set[str]] = {}
    for r in in_window:
        invoices.setdefault(r.sku, set()).add(r.invoice)
    top = sorted(invoices, key=lambda s: (-len(invoices[s]), s))[:top_n]

    by_sku: dict[str, list[Row]] = {s: [] for s in top}
    for r in in_window:
        if r.sku in by_sku:
            by_sku[r.sku].append(r)

    skus = []
    for code in top:
        sku_rows = by_sku[code]
        demand = [0] * weeks
        for r in sku_rows:
            demand[(r.time - start) // WEEK] += int(r.qty)
        descs = Counter(r.description for r in sku_rows if r.description)
        description = descs.most_common(1)[0][0] if descs else ""
        prices = [r.price for r in sku_rows if r.price > 0]
        unit_cost = round_cents(median(prices) * COST_FACTOR) if prices else 0.0
        skus.append(Sku(code, description, unit_cost, demand))
    return skus, start, end


def read_workbook(path: Path) -> Iterator[dict]:
    """Stream every data row of every sheet as a dict keyed by header name."""
    from openpyxl import load_workbook  # imported here so the demo never needs it

    wb = load_workbook(path, read_only=True, data_only=True)
    try:
        for ws in wb.worksheets:
            rows = ws.iter_rows(values_only=True)
            header = [_text(h).strip() for h in next(rows)]
            for values in rows:
                yield dict(zip(header, values))
    finally:
        wb.close()


def save_skus(skus: list[Sku], start: datetime, path: Path = PROCESSED_CSV) -> None:
    """Write the long-format CSV: one row per SKU per week, SKUs in rank order."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["sku", "description", "unit_cost", "week", "week_start", "units"])
        for s in skus:
            for i, units in enumerate(s.weekly_demand):
                w.writerow([s.sku, s.description, f"{s.unit_cost:.2f}", i + 1, (start + i * WEEK).date().isoformat(), units])


def load_skus(path: Path = PROCESSED_CSV) -> list[Sku]:
    """Read the processed CSV back into Sku records, keeping file order."""
    skus: dict[str, Sku] = {}
    with Path(path).open(newline="") as f:
        for rec in csv.DictReader(f):
            code = rec["sku"]
            if code not in skus:
                skus[code] = Sku(code, rec["description"], float(rec["unit_cost"]), [])
            skus[code].weekly_demand.append(int(rec["units"]))
    return list(skus.values())
