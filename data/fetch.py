"""Download UCI Online Retail II and rebuild data/processed/skus_weekly.csv.

    python data/fetch.py            # download (cached) and rebuild the CSV
    python data/fetch.py --download-only

The raw zip and workbook are cached in data/raw/ (git-ignored). The processed
CSV is committed, so `python main.py` never needs the network.

Dataset: Chen, D. (2012). Online Retail II [Dataset]. UCI Machine Learning
Repository. https://doi.org/10.24432/C5CG6D. License: CC BY 4.0.
"""

from __future__ import annotations

import argparse
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from inventory_optimizer.data import (  # noqa: E402
    PROCESSED_CSV,
    build_skus,
    filter_rows,
    read_workbook,
    save_skus,
)

DATA_URL = "https://archive.ics.uci.edu/static/public/502/online+retail+ii.zip"
RAW_DIR = ROOT / "data" / "raw"
ZIP_PATH = RAW_DIR / "online_retail_ii.zip"
XLSX_NAME = "online_retail_II.xlsx"


def download(url: str = DATA_URL, dest: Path = ZIP_PATH) -> Path:
    if dest.exists():
        print(f"Using cached {dest.relative_to(ROOT)}")
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    print(f"Downloading {url}")
    tmp = dest.with_suffix(".part")
    try:
        with urllib.request.urlopen(url, timeout=120) as res, tmp.open("wb") as out:
            while chunk := res.read(1 << 20):
                out.write(chunk)
    except OSError as err:
        tmp.unlink(missing_ok=True)
        sys.exit(f"Download failed. URL tried: {url}\n{err}")
    tmp.rename(dest)
    return dest


def extract(zip_path: Path = ZIP_PATH) -> Path:
    xlsx = zip_path.parent / XLSX_NAME
    if not xlsx.exists():
        with zipfile.ZipFile(zip_path) as z:
            z.extract(XLSX_NAME, zip_path.parent)
    return xlsx


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--download-only", action="store_true", help="fetch and cache the raw file, skip processing")
    args = parser.parse_args(argv)

    xlsx = extract(download())
    if args.download_only:
        return 0

    print("Reading workbook (about 1.07M rows, takes a few minutes)...")
    rows, stats = filter_rows(read_workbook(xlsx))
    print(
        f"Rows read {stats.total:,}. Removed: {stats.non_uk:,} non-UK, {stats.cancelled:,} cancellations, "
        f"{stats.non_positive_qty:,} qty <= 0, {stats.non_merch:,} non-merchandise. Kept {stats.kept:,}."
    )
    skus, start, end = build_skus(rows)
    save_skus(skus, start)
    last_day = (end.toordinal() - 1)
    from datetime import date

    print(f"Window: {start.date()} to {date.fromordinal(last_day)} (52 weeks)")
    total = sum(sum(s.weekly_demand) for s in skus)
    zeros = sum(1 for s in skus for d in s.weekly_demand if d == 0)
    costs = sorted(s.unit_cost for s in skus)
    print(
        f"Wrote {len(skus)} SKUs to {PROCESSED_CSV.relative_to(ROOT)}: {total:,} units, "
        f"unit cost {costs[0]:.2f} to {costs[-1]:.2f}, {zeros} zero-sales SKU-weeks."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
