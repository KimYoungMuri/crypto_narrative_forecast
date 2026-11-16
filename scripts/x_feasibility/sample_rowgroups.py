"""Scan selected row groups from a footer index, under a byte budget. Writes posts and per-day tallies.

Selection: per UTC day, the row group whose first timestamp is nearest --hour (same clock slot every day,
so day-to-day comparisons are not driven by time of day). Or --all-in to scan every row group in a date range.
"""
import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

import polars as pl

from narrative.config import load_definitions
from narrative.xdata.index import RemoteFile
from narrative.xdata.match import TermMatcher, UniverseLinker, universe_aliases
from narrative.xdata.normalize import to_frame
from narrative.xdata.remote import BudgetExceeded, ByteBudget
from narrative.xdata.sample import scan_row_group

ap = argparse.ArgumentParser()
ap.add_argument("--index", required=True, help="one or more index parquet paths, comma separated")
ap.add_argument("--family", choices=["exorde", "sn13"], required=True)
ap.add_argument("--out", type=Path, required=True)
ap.add_argument("--universe", type=Path, required=True, help="point-in-time listing JSON")
ap.add_argument("--start", required=True)
ap.add_argument("--end", required=True)
ap.add_argument("--hour", type=int, default=14)
ap.add_argument("--per-day", type=int, default=1)
ap.add_argument("--all-in", action="store_true")
ap.add_argument("--every", type=int, default=1, help="keep every Nth selected day")
ap.add_argument("--single-day-only", action="store_true", help="skip row groups that span several days")
ap.add_argument("--budget-mb", type=float, default=500)
args = ap.parse_args()
args.out.mkdir(parents=True, exist_ok=True)

index = pl.concat([pl.read_parquet(p).select("repo", "revision", "path", "file_size", "row_group", "num_rows", "t_min", "t_max") for p in str(args.index).split(",")])
index = index.with_columns(pl.col("t_min").str.slice(0, 10).alias("day"))
if args.single_day_only:
    index = index.filter(pl.col("t_min").str.slice(0, 10) == pl.col("t_max").str.slice(0, 10))
index = index.filter((pl.col("day") >= args.start) & (pl.col("day") <= args.end) & pl.col("t_min").is_not_null())
if args.all_in:
    chosen = index
else:
    def hour_of(t):
        return int(t[11:13]) + int(t[14:16]) / 60 if len(t) > 10 else 0.0
    index = index.with_columns(pl.col("t_min").map_elements(lambda t: abs(hour_of(t) - args.hour), return_dtype=pl.Float64).alias("dist"))
    chosen = index.sort("dist").group_by("day", maintain_order=True).head(args.per_day).sort("day")
    keep_days = chosen["day"].unique().sort().to_list()[:: args.every]
    chosen = chosen.filter(pl.col("day").is_in(keep_days))

defs = load_definitions()
linker = UniverseLinker(universe_aliases(json.load(open(args.universe))["data"]), defs["ambiguous_symbols"])
matcher = TermMatcher()
budget = ByteBudget(args.budget_mb * 1e6)
done_path = args.out / "tallies.jsonl"
done = set()
if done_path.exists():
    done = {(r["path"], r["row_group"]) for r in map(json.loads, done_path.open())}
for row in chosen.iter_rows(named=True):
    key = (row["path"], row["row_group"])
    if key in done:
        continue
    remote = RemoteFile(row["repo"], row["revision"], row["path"], row["file_size"])
    try:
        posts, tallies = scan_row_group(remote, row["row_group"], args.family, budget, matcher, linker, keep_generic=False)
    except BudgetExceeded as exc:
        print("STOP", exc)
        break
    stem = f"{Path(row['path']).stem}_rg{row['row_group']}"
    if posts:
        to_frame(posts).write_parquet(args.out / f"posts_{stem}.parquet")
    with done_path.open("a") as fh:
        fh.write(json.dumps({"path": row["path"], "row_group": row["row_group"], "t_min": row["t_min"], "t_max": row["t_max"],
                             "num_rows": row["num_rows"], "tallies": tallies, "matches": len(posts),
                             "at": datetime.now(timezone.utc).isoformat()}) + "\n")
    print(row["day"], stem, row["num_rows"], "x_rows", sum(tallies["x_rows"].values()), "matches", len(posts), f"{budget.used/1e6:.0f} MB", flush=True)
print("done MB", round(budget.used / 1e6), "requests", budget.requests)
