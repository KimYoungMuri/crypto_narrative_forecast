"""Shape the collected corpus for the pipeline: posts for discover and score, aliases for the ticker linker."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import polars as pl

from narrative.config import PACKAGE_ROOT
from narrative.sources.github_releases import base_asset

MAX_CHARS = 1000


def to_posts(docs: pl.DataFrame, max_chars: int = MAX_CHARS) -> pl.DataFrame:
    """Columns discover_events, score_cluster and retrieve read: post_id, timestamp, published_at, source, text.

    Text is the title plus the start of the body. Rows are sorted by time, because the clustering walks in input order.
    """
    text = (pl.col("title").fill_null("") + "\n" + pl.col("text").fill_null("")).str.strip_chars().str.slice(0, max_chars)
    return (
        docs.sort("published_at", "doc_id")
        .select(
            pl.col("doc_id").alias("post_id"),
            pl.col("published_at").alias("timestamp"),
            "published_at",
            "source",
            "subsource",
            text.alias("text"),
            "url",
        )
        .filter(pl.col("text").str.len_chars() > 0)
    )


def aliases_as_of(day: date, universe: Path | None = None, symbol_map: Path | None = None) -> pl.DataFrame:
    """coin_id, symbol, name for tokens in the universe on `day`. A token that enters later is not linkable yet."""
    universe = universe or PACKAGE_ROOT / "data" / "processed" / "universe_volume_top200.parquet"
    symbol_map = symbol_map or PACKAGE_ROOT / "data" / "raw" / "github" / "symbol_map.json"
    mapping = json.loads(symbol_map.read_text())
    symbols = pl.read_parquet(universe).filter(pl.col("as_of") == day)["symbol"].to_list()
    rows = []
    for symbol in symbols:
        base = base_asset(symbol)
        ident = mapping.get(base)
        if ident and ident.get("name"):
            rows.append({"coin_id": ident["coin_id"], "symbol": base, "name": ident["name"]})
    return pl.DataFrame(rows, schema={"coin_id": pl.Utf8, "symbol": pl.Utf8, "name": pl.Utf8}).unique("coin_id", keep="first")
