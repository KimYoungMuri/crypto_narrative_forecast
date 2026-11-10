"""Synthetic replay used by the demo and the integration test.

source is synthetic_fixture. These rows are not the pre-registered return claim.
"""

from __future__ import annotations

import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import polars as pl

from narrative.backtest import bootstrap_mean, classify_assets, excess_vs_random
from narrative.config import PACKAGE_ROOT, load_definitions
from narrative.eval_metrics import constraint_pass_rates
from narrative.rank import StubRanker, build_rank_prompt, rank_candidates
from narrative.retrieve import retrieve
from narrative.rq3 import fit_priced_in

REPLAY = PACKAGE_ROOT / "data" / "processed" / "replay"


def _dt(day: date) -> datetime:
    return datetime(day.year, day.month, day.day, tzinfo=timezone.utc)


def build_bars() -> pl.DataFrame:
    """Three leaders run into td. DDD then outperforms the other laggards."""
    start = date(2024, 3, 1)
    rows = []
    paths = {
        "AAA": (100.0, 1.02),
        "BBB": (80.0, 1.015),
        "CCC": (50.0, 1.01),
        "DDD": (20.0, 1.001),
        "EEE": (20.0, 1.0),
        "FFF": (20.0, 0.999),
        "BTC": (60.0, 1.001),
    }
    for symbol, (price, drift) in paths.items():
        level = price
        for offset in range(80):
            session = start + timedelta(days=offset)
            # After 2024-03-20 (td), DDD re-rates. Others stall.
            if symbol == "DDD" and session > date(2024, 3, 20):
                drift_today = 1.03
            elif symbol != "DDD" and session > date(2024, 3, 20):
                drift_today = 1.0
            else:
                drift_today = drift
            open_px = level
            close_px = level * drift_today
            rows.append(
                {
                    "symbol": symbol,
                    "session_date": session,
                    "open": open_px,
                    "close": close_px,
                    "quote_volume": 2_000_000.0,
                }
            )
            level = close_px
    return pl.DataFrame(rows)


def build_chunks() -> tuple[pl.DataFrame, np.ndarray]:
    published = _dt(date(2024, 3, 18))
    texts = [
        ("c-ddd", "DDD", "DDD is building restaking middleware and has not been cited as a leader."),
        ("c-eee", "EEE", "EEE is a payments token with no restaking design."),
        ("c-fff", "FFF", "FFF describes a wallet, not restaking."),
        ("c-future", "DDD", "DDD rallied after the decision and should be invisible."),
    ]
    published_at = [published, published, published, _dt(date(2024, 3, 25))]
    chunks = pl.DataFrame(
        {
            "chunk_id": [item[0] for item in texts],
            "asset": [item[1] for item in texts],
            "source": ["docs"] * 4,
            "heading": ["readme"] * 4,
            "text": [item[2] for item in texts],
            "published_at": published_at,
        }
    )
    # Dense space: restaking language shares a direction. The future row is irrelevant because of the timestamp filter.
    embeddings = np.array(
        [
            [1.0, 0.1, 0.0],
            [0.0, 1.0, 0.0],
            [0.0, 0.2, 1.0],
            [1.0, 0.1, 0.0],
        ],
        dtype=np.float64,
    )
    return chunks, embeddings


def build_replay(dest: Path = REPLAY) -> dict:
    definitions = load_definitions()
    bars = build_bars()
    chunks, embeddings = build_chunks()
    t0 = date(2024, 3, 17)
    td = date(2024, 3, 20)
    coins = ["AAA", "BBB", "CCC", "DDD", "EEE", "FFF"]
    grouped = classify_assets(
        coins,
        bars,
        t0,
        td,
        leader_count=3,
        min_median_quote_volume_usd=definitions["event"]["min_median_quote_volume_usd"],
        market_caps={coin: 1e8 for coin in coins},
        use_valuation_screen=True,
    )
    query = "which laggard is building restaking middleware"
    query_vec = np.array([1.0, 0.0, 0.0])
    evidence = retrieve(chunks, embeddings, query, query_vec, td, top_k=4, rrf_c=60)
    messages = build_rank_prompt(
        narrative_name="theme-restaking-fixture",
        decision_label="day-3",
        candidates=grouped["laggards"],
        evidence=[
            {
                "chunk_id": row["chunk_id"],
                "asset": row["asset"],
                "source": row["source"],
                "published_at": str(row["published_at"].date()),
                "text": row["text"],
            }
            for row in evidence.iter_rows(named=True)
        ],
    )
    aliases = {row["asset"]: [row["asset"]] for row in evidence.iter_rows(named=True)}
    chunks_by_id = {row["chunk_id"]: row["text"] for row in evidence.iter_rows(named=True)}
    ranked = rank_candidates(messages, StubRanker(), chunks_by_id, aliases)
    response = ranked["response"]
    picks = [pick.asset_alias for pick in response.picks] if response else []
    rng = np.random.default_rng(7)
    horizons = {}
    for horizon in definitions["execution"]["reported_horizons_days"]:
        horizons[str(horizon)] = excess_vs_random(
            bars,
            picks,
            grouped["laggards"],
            td,
            horizon,
            k=1,
            draws=50,
            cost_bps_round_trip=definitions["execution"]["cost_bps_round_trip"],
            rng=rng,
        )
    primary = [horizons[str(h)]["excess"] for h in definitions["execution"]["primary_horizons_days"] if horizons[str(h)]]
    interval = bootstrap_mean(primary, n_boot=200, rng=rng, min_events_for_claim=definitions["significance"]["min_events_for_claim"])
    rq3_rows = []
    for index in range(8):
        rq3_rows.append(
            {
                "laggard_basket_forward": 0.02 + 0.01 * index,
                "attention_z": float(index - 3),
                "novelty": 0.1 * index,
                "source_entropy": 0.5,
                "leader_return_t0_td": 0.4 - 0.02 * index,
                "btc_forward": 0.01,
            }
        )
    rq3 = fit_priced_in(rq3_rows, min_events_for_claim=definitions["significance"]["min_events_for_claim"])
    checks = constraint_pass_rates(
        [
            {
                "liquidity_ok": True,
                "timestamp_ok": "c-future" not in evidence["chunk_id"].to_list(),
                "schema_ok": ranked["status"] == "grounded",
                "citation_ok": ranked["status"] == "grounded",
            }
        ]
    )
    dest.mkdir(parents=True, exist_ok=True)
    narratives = pl.DataFrame(
        [
            {
                "decision_date": td,
                "narrative": "theme-restaking-fixture",
                "source": "synthetic_fixture",
                "leaders": ",".join(grouped["leaders"]),
                "laggards": ",".join(grouped["laggards"]),
                "attention_z": 2.5,
                "novelty": 0.4,
                "source_entropy": 0.0,
                "status": ranked["status"],
                "abstain_reason": "",
                "definitions_sha256": definitions["definitions_sha256"],
            },
            {
                "decision_date": date(2024, 4, 2),
                "narrative": "theme-no-evidence",
                "source": "synthetic_fixture",
                "leaders": "",
                "laggards": "DDD",
                "attention_z": 0.0,
                "novelty": 0.0,
                "source_entropy": 0.0,
                "status": "abstain",
                "abstain_reason": "evidence does not cover the candidates",
                "definitions_sha256": definitions["definitions_sha256"],
            },
        ]
    )
    pick_rows = []
    if response:
        for pick in response.picks:
            quote = pick.citations[0].quote
            pick_rows.append(
                {
                    "decision_date": td,
                    "asset": pick.asset_alias,
                    "rank": pick.rank,
                    "score": pick.score,
                    "reason": pick.reason,
                    "chunk_id": pick.citations[0].chunk_id,
                    "quote": quote,
                    "source": "synthetic_fixture",
                }
            )
    picks_frame = pl.DataFrame(pick_rows) if pick_rows else pl.DataFrame(
        schema={
            "decision_date": pl.Date,
            "asset": pl.Utf8,
            "rank": pl.Int64,
            "score": pl.Float64,
            "reason": pl.Utf8,
            "chunk_id": pl.Utf8,
            "quote": pl.Utf8,
            "source": pl.Utf8,
        }
    )
    narratives.write_parquet(dest / "narratives.parquet")
    picks_frame.write_parquet(dest / "picks.parquet")
    evidence.write_parquet(dest / "evidence.parquet")
    summary = {
        "source": "synthetic_fixture",
        "definitions_sha256": definitions["definitions_sha256"],
        "primary_cell_unchanged": True,
        "fixture_k": 1,
        "note": "Fixture exercises the pipeline. It is not the pre-registered Llama 3.1 result.",
        "leaders": grouped["leaders"],
        "laggards": grouped["laggards"],
        "status": ranked["status"],
        "horizons": horizons,
        "bootstrap": interval,
        "constraint_pass": checks,
        "rq3": {
            "n": rq3["n"],
            "label": rq3["label"],
            "significance_claimed": rq3["significance_claimed"],
            "attention_coef": rq3["attention_coef"],
            "novelty_coef": rq3["novelty_coef"],
            "leader_coef": rq3["leader_coef"],
            "names": rq3["names"],
            "beta": rq3["beta"],
        },
    }
    (dest / "summary.json").write_text(json.dumps(summary, default=str, indent=2))
    return summary
