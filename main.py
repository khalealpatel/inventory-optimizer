"""Entry point: `python main.py`. Runs from a fresh clone without installing the package."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))


def main() -> int:
    print("inventory-optimizer: model not built yet.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
