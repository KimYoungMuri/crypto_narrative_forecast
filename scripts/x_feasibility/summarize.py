"""Per-day tables from a sample run: what was read, what matched, and what survives quality filters."""
import argparse
import glob
import json
from collections import defaultdict
from pathlib import Path

import polars as pl

from narrative.config import load_definitions
from narrative.xdata.match import TermMatcher, UniverseLinker, quality_flags, universe_aliases
from narrative.xdata.normalize import dedupe

ap = argparse.ArgumentParser()
ap.add_argument("--sample", type=Path, required=True)
ap.add_argument("--universe", type=Path, required=True)
ap.add_argument("--index", default=None, help="footer index(es) giving full-day row totals")
args = ap.parse_args()

tallies = [json.loads(line) for line in (args.sample / "tallies.jsonl").open()]
per_day = defaultdict(lambda: defaultdict(int))
for t in tallies:
    for key, by_day in t["tallies"].items():
        for day, n in by_day.items():
            per_day[day][key] += n
days = pl.DataFrame([{"day": d, **v} for d, v in sorted(per_day.items())])

files = glob.glob(str(args.sample / "posts_*.parquet"))
posts = pl.concat([pl.read_parquet(f) for f in files]) if files else None
matcher = TermMatcher()
linker = UniverseLinker(universe_aliases(json.load(open(args.universe))["data"]), load_definitions()["ambiguous_symbols"])
if posts is not None:
    # Re-match with the current matcher so every run is judged by the same (latest) patterns.
    hits = [matcher.narrative_hits(t) for t in posts["text"].to_list()]
    posts = posts.with_columns(
        pl.Series("narratives", [sorted(h) for h in hits], dtype=pl.List(pl.Utf8)),
        pl.Series("matched_terms", [sorted({x for v in h.values() for x in v}) for h in hits], dtype=pl.List(pl.Utf8)),
        pl.col("text").map_elements(linker.link, return_dtype=pl.List(pl.Utf8)).alias("coin_ids"),
    ).filter(pl.col("narratives").list.len() > 0)
    flags = [quality_flags(t, matcher, c) for t, c in zip(posts["text"].to_list(), posts["coin_ids"].to_list())]
    posts = posts.with_columns(
        pl.Series("crypto_context", [f["crypto_context"] for f in flags]),
        pl.Series("cashtag_spam", [f["cashtag_spam"] for f in flags]),
        pl.col("timestamp").dt.strftime("%Y-%m-%d").alias("day"),
    )
    raw = posts.height
    posts = dedupe(posts)
    usable = posts.filter(pl.col("crypto_context") & ~pl.col("cashtag_spam"))
    usable = usable.unique(["text_hash", "day"], keep="first")
    agg = []
    for theme in ["restaking", "ai_agents"]:
        sub = usable.filter(pl.col("narratives").list.contains(theme))
        agg.append(sub.group_by("day").agg(pl.len().alias(f"{theme}_usable")))
    for a in agg:
        days = days.join(a, on="day", how="left")
    days = days.fill_null(0)
    posts.write_parquet(args.sample / "normalized_posts.parquet")
    usable.write_parquet(args.sample / "usable_posts.parquet")
    print(f"matched rows {raw}, after id/text dedupe {posts.height}, crypto-context non-spam unique {usable.height}")
    print("dup share", round(1 - posts.height / raw, 4) if raw else None,
          "| non-crypto share of AI hits", round(1 - posts.filter(pl.col('narratives').list.contains('ai_agents'))['crypto_context'].mean(), 3) if raw else None,
          "| cashtag spam share", round(posts['cashtag_spam'].mean(), 3))
if args.index:
    idx = pl.concat([pl.read_parquet(p).select("t_min", "num_rows") for p in args.index.split(",")])
    full = idx.with_columns(pl.col("t_min").str.slice(0, 10).alias("day")).group_by("day").agg(pl.col("num_rows").sum().alias("day_rows_all"))
    days = days.join(full, on="day", how="left").with_columns((pl.col("rows") / pl.col("day_rows_all")).alias("sample_frac"))
with pl.Config(tbl_rows=100, tbl_cols=20, tbl_width_chars=200):
    print(days)
days.write_csv(args.sample / "per_day.csv")
