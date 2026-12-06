"""Pilot run on the real corpus: discover events, then build the leader and laggard sets.

Nothing in this file reads a bar after an event's decision date. Forward returns live in scripts/run_evaluation.py,
which refuses to run until an event is accepted.
"""

from __future__ import annotations

import json
import math
import re
from collections import Counter
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path

import numpy as np
import polars as pl

from narrative.backtest import classify_assets
from narrative.config import PACKAGE_ROOT, load_yaml
from narrative.discover import cluster_embeddings, discover_events
from narrative.sources.adapter import aliases_as_of
from narrative.sources.github_releases import base_asset

CORPUS = PACKAGE_ROOT / "data" / "processed" / "corpus"
OUT = PACKAGE_ROOT / "data" / "processed" / "pilot"
WORD = re.compile(r"[a-z][a-z0-9.]{2,}")
STOP = set(
    "the and for with that this from are you your not but has have was will can its all what how why who when out new more "
    "now just about into they their our his her any get been over some than then there here would could should does did one "
    "two use using like may per via price market crypto cryptocurrency token tokens coin coins says said today week day year "
    "also make made much many most very still only after before because where which were them these those being own off too".split()
)


def load_window(window: str) -> tuple[pl.DataFrame, np.ndarray]:
    """Discovery input. Archived tweets are left out: their account list was chosen with hindsight."""
    posts = pl.read_parquet(CORPUS / f"posts_{window}.parquet")
    vectors = np.load(CORPUS / f"emb_{window}.npy")
    keep = (posts["source"] != "x").to_numpy()
    return posts.filter(pl.Series(keep)), vectors[keep]


def window_aliases(start: date, end: date) -> pl.DataFrame:
    """Every token that was in the universe on any day of the window. Events are cut to their own day afterwards."""
    parts, day = [], start
    while day <= end:
        parts.append(aliases_as_of(day))
        day += timedelta(days=1)
    return pl.concat(parts).unique("coin_id", keep="first", maintain_order=True)


def cut_to_universe(events: pl.DataFrame, min_linked_tokens: int) -> pl.DataFrame:
    """Keep only tokens in the universe on the decision date, then apply the minimum again."""
    rows = []
    for event in events.iter_rows(named=True):
        allowed = set(aliases_as_of(event["td"])["coin_id"].to_list())
        coins = [c for c in event["coin_ids"] if c in allowed]
        if len(coins) >= min_linked_tokens:
            rows.append({**event, "coin_ids": coins})
    return pl.DataFrame(rows, schema=events.schema)


def top_terms(texts: list[str], background: Counter, n_background: int, k: int = 8) -> list[str]:
    """Words more common in the cluster than in the window, by smoothed log odds times frequency."""
    inside: Counter = Counter()
    for text in texts:
        inside.update(set(WORD.findall(text.lower())) - STOP)
    scored = {
        w: c * math.log((c / len(texts)) / ((background[w] + 1) / n_background))
        for w, c in inside.items()
        if c >= max(2, len(texts) * 0.05)
    }
    return [w for w, _ in sorted(scored.items(), key=lambda item: -item[1])[:k]]


def discover_window(window: str, frozen: dict) -> tuple[pl.DataFrame, pl.DataFrame, np.ndarray]:
    """(events, posts with a cluster_id, vectors)."""
    spec = {w["id"]: w for w in load_yaml(PACKAGE_ROOT / "configs" / "sources.yaml")["windows"]}[window]
    start, end = date.fromisoformat(spec["start"]), date.fromisoformat(spec["end"])
    posts, vectors = load_window(window)
    ev = frozen["event"]
    as_of = datetime.combine(end, time(23, 59, 59), tzinfo=timezone.utc)
    events = discover_events(
        posts, vectors, window_aliases(start, end), as_of, frozen["ambiguous_symbols"],
        spike_sigma=ev["spike_sigma"], spike_lookback_days=ev["spike_lookback_days"], min_linked_tokens=ev["min_linked_tokens"],
        decision_lag_days=ev["decision_lag_days"], cluster_cosine_threshold=ev["cluster_cosine_threshold"],
        **frozen.get("variant", {}),
    )
    labels = cluster_embeddings(vectors, threshold=ev["cluster_cosine_threshold"])
    posts = posts.with_columns(pl.Series("cluster_id", labels))
    return cut_to_universe(events, ev["min_linked_tokens"]), posts, vectors


def bars_by_coin(last_day: date) -> pl.DataFrame:
    """Daily bars up to and including last_day, with the CoinGecko id in the symbol column."""
    mapping = json.loads((PACKAGE_ROOT / "data" / "raw" / "github" / "symbol_map.json").read_text())
    bars = pl.read_parquet(PACKAGE_ROOT / "data" / "raw" / "binance_usdt_1d.parquet").filter(pl.col("session_date") <= last_day)
    # A hard-coded dictionary join: a pair with no known coin drops out.
    table = {}
    for symbol in bars["symbol"].unique().to_list():
        ident = mapping.get(base_asset(symbol))
        if ident:
            table.setdefault(ident["coin_id"], symbol)
    inverse = pl.DataFrame({"coin_id": list(table), "symbol": list(table.values())})
    return bars.join(inverse, on="symbol").drop("symbol").rename({"coin_id": "symbol"})


def candidate_sets(event: dict, frozen: dict) -> dict:
    ev = frozen["event"]
    return classify_assets(
        event["coin_ids"], bars_by_coin(event["td"]), event["t0"], event["td"], leader_count=ev["leader_count"],
        min_median_quote_volume_usd=ev["min_median_quote_volume_usd"], use_valuation_screen=False,
    )


def evaluate(events: dict, ranking: dict, accepted: set[str], bars: pl.DataFrame, frozen: dict, seed: int = 0) -> pl.DataFrame:
    """One row per accepted event and horizon. Reads returns after td, so call it only for accepted events.

    book: the model's top k laggards, equal weight, net of cost. random_baseline: k laggards drawn from the same pool.
    leaders_book: the event's leaders (the momentum baseline). btc: bitcoin over the same days. All are log returns.
    hit_rate is the share of top-k picks with a positive net return. rank_correlation is Spearman's rho over
    all ranked laggards, with rank 1 corresponding to the highest predicted return."""
    from narrative.backtest import _book_return, excess_vs_random
    from narrative.prices import holding_return

    ex, rows = frozen["execution"], []
    for item in ranking["events"]:
        if item["event_id"] not in accepted:
            continue
        event = events[item["event_id"]]
        picks = [p["coin_id"] for p in sorted(item["picks"], key=lambda p: p["rank"]) if p["coin_id"] in event["laggards"]]
        k = min(ex["top_k"], len(picks))  # a short list is compared with a random list of the same length
        for h in ex["reported_horizons_days"]:
            res = excess_vs_random(bars, picks, event["laggards"], event["td"], h, k, ex["random_baseline_draws"],
                                   ex["cost_bps_round_trip"], np.random.default_rng(seed)) if k else None
            returns = [
                holding_return(bars, coin, event["td"], h, ex["cost_bps_round_trip"]) for coin in picks
            ]
            hit_rate = None
            if k and None not in returns[:k]:
                hit_rate = sum(value > 0 for value in returns[:k]) / k
            rank_correlation = None
            if len(returns) > 1 and None not in returns and len(set(returns)) > 1:
                realized_ranks = pl.Series(returns).rank(method="average", descending=True).to_numpy()
                rank_correlation = float(np.corrcoef(np.arange(1, len(returns) + 1), realized_ranks)[0, 1])
            rows.append({"event_id": item["event_id"], "horizon": h, "status": item["status"], "n_picks": k,
                         **(res or {"book": None, "random_baseline": None, "excess": None}),
                         "hit_rate": hit_rate, "rank_correlation": rank_correlation,
                         "leaders_book": _book_return(bars, event["leaders"], event["td"], h, ex["cost_bps_round_trip"]) if event["leaders"] else None,
                         "btc": holding_return(bars, "bitcoin", event["td"], h)})
    schema = {"event_id": pl.Utf8, "horizon": pl.Int64, "status": pl.Utf8, "n_picks": pl.Int64, "book": pl.Float64,
              "random_baseline": pl.Float64, "excess": pl.Float64, "hit_rate": pl.Float64, "rank_correlation": pl.Float64,
              "leaders_book": pl.Float64, "btc": pl.Float64}
    return pl.DataFrame(rows, schema=schema)
