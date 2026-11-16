"""Exact rows per day for a dataset, reading only its timestamp column (one small column chunk per row group)."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import polars as pl
import pyarrow.compute as pc
import pyarrow.parquet as pq

from narrative.xdata.index import RemoteFile
from narrative.xdata.remote import ByteBudget, RangeFile

ap = argparse.ArgumentParser()
ap.add_argument("--index", type=Path, required=True)
ap.add_argument("--col", default="datetime")
ap.add_argument("--out", type=Path, required=True)
ap.add_argument("--start", default="2023-12-01")
ap.add_argument("--end", default="2026-09-30")
ap.add_argument("--budget-mb", type=float, default=300)
args = ap.parse_args()
index = pl.read_parquet(args.index).filter((pl.col("t_max") >= args.start) & (pl.col("t_min") <= args.end + "T99"))
budget = ByteBudget(args.budget_mb * 1e6)


def one(row):
    remote = RemoteFile(row["repo"], row["revision"], row["path"], row["file_size"])
    col = pq.ParquetFile(RangeFile(remote.url, remote.size, budget)).read_row_group(row["row_group"], columns=[args.col])[args.col]
    days = pc.utf8_slice_codeunits(col.cast("string"), 0, 10)
    vc = pc.value_counts(days).to_pylist()
    return Counter({d["values"]: d["counts"] for d in vc})


total = Counter()
with ThreadPoolExecutor(4) as pool:
    for c in pool.map(one, index.iter_rows(named=True)):
        total.update(c)
frame = pl.DataFrame({"day": list(total), "rows": list(total.values())}).sort("day")
frame = frame.with_columns(pl.lit(index["repo"][0] if index.height else "").alias("repo"))
frame.write_parquet(args.out)
print(args.index.name, "row groups", index.height, "MB", round(budget.used / 1e6, 1))
