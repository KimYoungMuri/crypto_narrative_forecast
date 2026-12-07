"""Rebuild candidate sets for the two accepted themes from contemporaneous public text."""
import argparse
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import polars as pl

from narrative.backtest import classify_assets
from narrative.config import definitions_hash, load_definitions
from narrative.link_tickers import link_posts
from narrative.pilot import bars_by_coin
from narrative.sources.adapter import aliases_as_of, to_posts
from narrative.sources.clean import clean

CASES = {
    "restaking-2024-03:108": (
        date(2024, 3, 4), date(2024, 3, 7), "meme-coin rally",
        r"(?i)\bmeme[ -]?coins?\b",
    ),
    "ai-agents-2024-11:142": (
        date(2024, 11, 6), date(2024, 11, 9), "US election crypto rally",
        r"(?i)(?:\b(?:trump|election)\b.*\b(?:crypto|bitcoin|btc|altcoins?)\b|"
        r"\b(?:crypto|bitcoin|btc|altcoins?)\b.*\b(?:trump|election)\b)",
    ),
}

parser = argparse.ArgumentParser()
parser.add_argument("--data-dir", type=Path, required=True)
parser.add_argument("--raw-dir", type=Path, required=True)
parser.add_argument("--reviewed", action="store_true",
                    help="reuse the evidence snapshot, deduplicate titles and require tickers for ambiguous names")
parser.add_argument("--event", action="append", choices=CASES, help="build the selected case only")
args = parser.parse_args()
frozen = load_definitions()
rules = frozen["event"]
root = args.data_dir
tag = "_fixed_reviewed" if args.reviewed else "_fixed"
output = root / f"events{tag}.parquet"
signed_output = root / f"events{tag}_signed.parquet"
selected = args.event or list(CASES)
rows = [
    row for row in pl.read_parquet(output).iter_rows(named=True) if row["event_id"] not in selected
] if output.exists() else []
if not args.reviewed:
    paths = [
        path for pattern in ("reddit/*/*.parquet", "gdelt/*.parquet", "github/releases/*.parquet")
        for path in sorted(args.raw_dir.glob(pattern))
    ]
    if not paths:
        parser.error("no raw text archives found")
    raw = pl.scan_parquet(paths)
    from sentence_transformers import SentenceTransformer

    encoder = SentenceTransformer(frozen["embedder"]["production"], device="cpu")
corpus = root / "fixed_corpus"
corpus.mkdir(parents=True, exist_ok=True)
signed_rows = [
    row for row in pl.read_parquet(signed_output).iter_rows(named=True) if row["event_id"] not in selected
] if signed_output.exists() else []
for event_id in selected:
    t0, td, theme, anchor = CASES[event_id]
    window = event_id.split(":")[0]
    if args.reviewed:
        posts = pl.read_parquet(corpus / f"posts_{window}.parquet")
    else:
        first_day = t0 - timedelta(days=rules["spike_lookback_days"])
        docs = raw.filter(pl.col("published_at").dt.date().is_between(first_day, td)).collect()
        cleaned, _ = clean(docs.unique("doc_id", keep="first"))
        posts = to_posts(cleaned).filter(pl.col("text").str.contains(anchor))
        if posts.is_empty():
            raise SystemExit(f"{event_id}: no pre-decision thematic evidence")
        vectors = encoder.encode(posts["text"].to_list(), batch_size=32, normalize_embeddings=True)
        np.save(corpus / f"emb_{window}.npy", vectors.astype(np.float32))
        posts.write_parquet(corpus / f"posts_{window}.parquet")
    print("Evidence by source:", posts.group_by("source").len().to_dicts(), flush=True)
    theme_posts = posts.filter(
        pl.col("published_at").dt.date().is_between(t0, td)
        & pl.col("text").str.split("\n").list.first().str.contains(anchor)
    )
    aliases = aliases_as_of(td, root / "universe_volume_top200.parquet", root / "symbol_map.json")
    ticker_only = ["optimism", "turbo"] if args.reviewed else []
    if args.reviewed:
        theme_posts = theme_posts.with_columns(
            pl.col("text").str.split("\n").list.first().str.to_lowercase().alias("headline")
        ).unique("headline", keep="first", maintain_order=True)
        aliases = aliases.with_columns(
            pl.when(pl.col("coin_id").is_in(ticker_only)).then(pl.lit("")).otherwise(pl.col("name")).alias("name")
        )
    bars = bars_by_coin(td, bars_path=root / "binance_usdt_1d.parquet", symbol_map=root / "symbol_map.json")
    active = bars.filter(pl.col("session_date").is_between(t0, td)).group_by("symbol").len().filter(
        pl.col("len") == (td - t0).days + 1
    )
    aliases = aliases.filter(pl.col("coin_id").is_in(active["symbol"].implode()))
    mentions = link_posts(theme_posts, aliases, frozen["ambiguous_symbols"], cased=True)
    support = Counter(coin for coins in mentions["coin_ids"] for coin in coins)
    coins = sorted(coin for coin, count in support.items() if count >= 2)
    sets = classify_assets(
        coins, bars, t0, td, leader_count=rules["leader_count"],
        min_median_quote_volume_usd=rules["min_median_quote_volume_usd"], use_valuation_screen=False,
    )
    rows.append({
        "event_id": event_id, "window": window, "t0": t0, "td": td,
        "terms": [theme], "anchor": anchor, "matched_posts": theme_posts.height, "coin_ids": coins,
        "ticker_only": ticker_only,
        "leaders": sets["leaders"], "laggards": sets["laggards"],
        "definitions_sha256": definitions_hash() + "+cased+fixed-case" + ("+reviewed-aliases" if args.reviewed else ""),
    })
    print(event_id, theme_posts.height, "theme posts", dict(sorted(support.items())))
    print("Leaders:", sets["leaders"], "Laggards:", sets["laggards"])
    signed = classify_assets(
        coins, bars, t0, td, leader_count=rules["leader_count"],
        min_median_quote_volume_usd=rules["min_median_quote_volume_usd"], use_valuation_screen=False,
        signed_returns=True,
    )
    signed_rows.append({**rows[-1], "leaders": signed["leaders"], "laggards": signed["laggards"],
                        "definitions_sha256": rows[-1]["definitions_sha256"] + "+signed"})
    print("Signed leaders:", signed["leaders"], "Signed laggards:", signed["laggards"])
schema = {column: pl.List(pl.String) for column in ("leaders", "laggards", "coin_ids", "ticker_only")}
for records, path in ((rows, output), (signed_rows, signed_output)):
    pl.from_dicts(records, schema_overrides=schema).sort("t0").write_parquet(path)
