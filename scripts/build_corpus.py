"""Merge every text source into data/processed/corpus/docs.parquet, cleaned, and write a per-day coverage table.

Cleaning rules are in narrative.sources.clean; cleaning_report.csv counts what each rule dropped.

Coverage counts all documents per source per day, and the subset that mentions each pilot theme
(text match from configs/x_probe_terms.yaml with a crypto-context check). This is a data check,
not the frozen spike rule, which runs on clusters in narrative.discover.
"""
import argparse
import json
from pathlib import Path

import polars as pl

from narrative.config import PACKAGE_ROOT
from narrative.sources.clean import clean
from narrative.sources.common import docs_frame
from narrative.xdata.match import TermMatcher

ap = argparse.ArgumentParser()
ap.add_argument("--with", dest="extra", action="append", default=[], choices=["farcaster"],
                help="merge an optional source into docs.parquet (Farcaster is written to its own file by default)")
args = ap.parse_args()
raw = PACKAGE_ROOT / "data" / "raw"
out = PACKAGE_ROOT / "data" / "processed" / "corpus"
out.mkdir(parents=True, exist_ok=True)
parts = []
for pattern in ["reddit/*/*.parquet", "gdelt/*.parquet", "github/releases/*.parquet", "wayback_x/*.parquet", "farcaster/parts/*.parquet"]:
    files = sorted(raw.glob(pattern))
    if files:
        parts.append(pl.concat([pl.read_parquet(f) for f in files]))
docs = pl.concat(parts) if parts else docs_frame([])
docs, report = clean(docs.unique("doc_id", keep="first"))
print(report)
report.write_csv(out / "cleaning_report.csv")
# Farcaster is several times larger than everything else together, so it gets its own file unless asked for.
farcaster = docs.filter(pl.col("source") == "farcaster").sort("published_at")
if farcaster.height:
    farcaster.write_parquet(out / "farcaster.parquet")
if "farcaster" not in args.extra:
    docs = docs.filter(pl.col("source") != "farcaster")
docs = docs.sort("published_at")
docs.write_parquet(out / "docs.parquet")

matcher = TermMatcher()
blob = (docs["title"].fill_null("") + "\n" + docs["text"].fill_null("")).to_list()
hits = [matcher.narrative_hits(t) for t in blob]
docs = docs.with_columns(
    pl.Series("restaking", [("restaking" in h) for h in hits]),
    pl.Series("ai_agents", [("ai_agents" in h) and matcher.is_generic_crypto(t) for h, t in zip(hits, blob)]),
    pl.col("published_at").dt.date().alias("day"),
)
coverage = (
    docs.group_by("day", "source")
    .agg(pl.len().alias("docs"), pl.col("restaking").sum(), pl.col("ai_agents").sum())
    .sort("day", "source")
)
coverage.write_csv(out / "coverage_by_day.csv")
summary = docs.group_by("source").agg(
    pl.len().alias("docs"), pl.col("day").min().alias("first"), pl.col("day").max().alias("last"),
    pl.col("day").n_unique().alias("days"), pl.col("restaking").sum(), pl.col("ai_agents").sum(),
)
print(summary)
(out / "summary.json").write_text(json.dumps(summary.to_dicts(), default=str, indent=1))
