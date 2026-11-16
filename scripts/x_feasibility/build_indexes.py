"""Footer-only indexes for the candidate X datasets. Network use is capped by --budget-mb."""
import argparse
from pathlib import Path

import polars as pl

from narrative.xdata.index import build_index, list_parquet
from narrative.xdata.remote import ByteBudget

TARGETS = {
    "Exorde/exorde-social-media-one-month-2024": "date",
    "Exorde/exorde-social-media-december-2024-week1": "date",
    "arrmlet/x_dataset_218": "datetime",
    "arrmlet/x_dataset_44": "datetime",
    "arrmlet/x_dataset_36": "datetime",
    "arrmlet/x_dataset_1234": "datetime",
    "chz1001/x_dataset_118": "datetime",
    "suul999922/x_dataset_test": "datetime",
    "suul999922/x_dataset_71": "datetime",
    "kimbuja/x_dataset_49": "datetime",
    "gk4u/x_dataset_104": "datetime",
    "goldentraversy07/x_dataset_2025": "datetime",
    "williamlewis0620/x_dataset_245": "datetime",
    "qr12138/x_dataset_178": "datetime",
}

ap = argparse.ArgumentParser()
ap.add_argument("--out", type=Path, required=True)
ap.add_argument("--budget-mb", type=float, default=400)
args = ap.parse_args()
args.out.mkdir(parents=True, exist_ok=True)
budget = ByteBudget(args.budget_mb * 1e6)
for repo, col in TARGETS.items():
    dest = args.out / f"index__{repo.replace('/', '__')}.parquet"
    if dest.exists():
        continue
    try:
        files = list_parquet(repo)
        frame = build_index(files, col, budget)
        frame.write_parquet(dest)
        print(repo, len(files), "files", frame["num_rows"].sum(), "rows", f"{budget.used/1e6:.1f} MB used")
    except Exception as exc:  # recorded, not hidden
        print(repo, "ERROR", type(exc).__name__, str(exc)[:200])
print("total MB", round(budget.used / 1e6, 1), "requests", budget.requests)
