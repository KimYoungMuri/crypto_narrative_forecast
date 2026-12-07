"""Offline tests for the pilot run."""

import runpy
import sys
from collections import Counter
from datetime import date

import numpy as np
import polars as pl
import pytest

from narrative import pilot
from narrative.config import PACKAGE_ROOT
from narrative.discover import cluster_embeddings, l2_normalize


def _reference_clusters(vectors, threshold):
    """The first version of the greedy clustering, kept here as the definition."""
    centroids, counts, labels = [], [], []
    for vector in l2_normalize(vectors):
        scores = np.stack(centroids) @ vector if centroids else np.array([-1.0])
        best = int(np.argmax(scores))
        if centroids and scores[best] >= threshold:
            counts[best] += 1
            centroids[best] = l2_normalize((centroids[best] * (counts[best] - 1) + vector).reshape(1, -1))[0]
        else:
            best = len(centroids)
            centroids.append(vector.copy())
            counts.append(1)
        labels.append(best)
    return np.array(labels)


@pytest.mark.parametrize("seed", range(4))
def test_fast_clustering_gives_the_same_labels(seed):
    rng = np.random.default_rng(seed)
    centers = rng.normal(size=(30, 16))
    vectors = centers[rng.integers(0, 30, 2500)] + rng.normal(size=(2500, 16)) * 1.5  # enough clusters to grow the array
    labels = cluster_embeddings(vectors, 0.75)
    assert labels.max() > 1024
    assert (labels == _reference_clusters(vectors, 0.75)).all()


def test_bars_stop_at_the_day_asked_for(monkeypatch, tmp_path):
    raw = tmp_path / "data" / "raw"
    (raw / "github").mkdir(parents=True)
    (raw / "github" / "symbol_map.json").write_text('{"ETH": {"coin_id": "ethereum", "name": "Ethereum"}}')
    pl.DataFrame({"symbol": ["ETHUSDT"] * 3, "session_date": [date(2024, 3, d) for d in (1, 2, 3)], "open": [1.0] * 3, "close": [1.0] * 3,
                  "quote_volume": [1e9] * 3}).write_parquet(raw / "binance_usdt_1d.parquet")
    monkeypatch.setattr(pilot, "PACKAGE_ROOT", tmp_path)
    bars = pilot.bars_by_coin(date(2024, 3, 2))
    assert bars["session_date"].max() == date(2024, 3, 2) and bars["symbol"].unique().to_list() == ["ethereum"]


def test_top_terms_prefers_words_the_window_rarely_uses():
    background = Counter({"restaking": 5, "buy": 900})
    assert pilot.top_terms(["restaking buy", "restaking buy"], background, 1000)[0] == "restaking"


@pytest.mark.parametrize("events_yaml", [
    "events: []\n",
    "events:\n  - id: pending\n    accepted: false\n    accepted_by: [first, second]\n",
    "events:\n  - id: single-reviewer\n    accepted: true\n    accepted_by: [first]\n",
    "events:\n  - id: duplicate-reviewer\n    accepted: true\n    accepted_by: [first, first]\n",
])
def test_evaluation_refuses_without_accepted_events(monkeypatch, tmp_path, events_yaml):
    from narrative import config

    configs = tmp_path / "configs"
    configs.mkdir()
    (configs / "pilot_events.yaml").write_text(events_yaml)
    monkeypatch.setattr(config, "PACKAGE_ROOT", tmp_path)
    monkeypatch.setattr(sys, "argv", ["run_evaluation.py", "--tag", "none"])
    with pytest.raises(SystemExit, match="No accepted events"):
        runpy.run_path(str(PACKAGE_ROOT / "scripts" / "run_evaluation.py"), run_name="__main__")


def test_cased_symbols_skip_ordinary_words():
    from narrative.link_tickers import compile_aliases, link_text

    aliases = pl.DataFrame({"coin_id": ["near", "render-token"], "symbol": ["NEAR", "RNDR"], "name": ["Near", "Render"]})
    frozen, cased = compile_aliases(aliases, []), compile_aliases(aliases, [], cased=True)
    text = "the near term looks fine, we render it later"
    assert link_text(text, frozen) == ["near", "render-token"]
    assert link_text(text, cased) == []
    assert link_text("bought $near and NEAR, Render is up", cased) == ["near", "render-token"]


def test_first_qualifying_onset_skips_a_thin_first_spike():
    from datetime import datetime, timedelta, timezone

    from narrative.discover import discover_events

    start = datetime(2024, 1, 1, 12, tzinfo=timezone.utc)
    stamps, texts = [], []
    for day in range(40):
        stamps.append(start + timedelta(days=day)); texts.append("quiet")
    stamps += [start + timedelta(days=31)] * 6; texts += ["AAA"] * 6  # spike, one token
    stamps += [start + timedelta(days=35)] * 12; texts += ["AAA BBB CCC DDD"] * 12  # bigger spike, four tokens
    posts = pl.DataFrame({"timestamp": stamps, "text": texts})
    vectors = np.tile(np.array([[1.0, 0.0]]), (len(texts), 1))
    aliases = pl.DataFrame({"coin_id": list("abcd"), "symbol": ["AAA", "BBB", "CCC", "DDD"], "name": ["", "", "", ""]})
    as_of = start + timedelta(days=45)
    assert discover_events(posts, vectors, aliases, as_of, []).height == 0
    found = discover_events(posts, vectors, aliases, as_of, [], onset="first_qualifying")
    assert found["t0"].to_list() == [(start + timedelta(days=35)).date()]


def test_evaluate_on_known_prices():
    import math
    from datetime import date, timedelta

    from narrative.config import load_definitions
    from narrative.pilot import evaluate

    td = date(2024, 3, 10)
    growth = {"bitcoin": 0.0, "lead": 0.01, "up1": 0.02, "up2": 0.02, "up3": 0.02, "flat1": 0.0, "flat2": 0.0, "flat3": 0.0}
    bars = pl.DataFrame([
        {"symbol": s, "session_date": td + timedelta(days=d), "open": math.exp(g * (d - 1)), "close": math.exp(g * d)}
        for s, g in growth.items() for d in range(-5, 40)
    ])
    laggards = ["up1", "up2", "up3", "flat1", "flat2", "flat3"]
    events = {e: {"td": td, "leaders": ["lead"], "laggards": laggards,
                  "coin_ids": ["lead", "up1", "flat1"]} for e in ("a", "b", "c")}
    ranking = {"events": [
        {"event_id": "a", "status": "ok", "picks": [{"coin_id": c, "rank": i + 1} for i, c in enumerate(["up1", "up2", "up3"])]},
        {"event_id": "b", "status": "abstain", "picks": []},
        {"event_id": "c", "status": "ok", "picks": [{"coin_id": "up1", "rank": 1}]},  # not accepted
    ]}
    frozen = load_definitions()
    table = evaluate(events, ranking, {"a", "b"}, bars, frozen)
    assert set(table["event_id"]) == {"a", "b"}
    week = table.filter((pl.col("event_id") == "a") & (pl.col("horizon") == 7)).row(0, named=True)
    cost = frozen["execution"]["cost_bps_round_trip"] / 10_000
    assert week["book"] == pytest.approx(0.02 * 7 - cost)  # entry at the next open, exit at the 7th close
    assert 0 < week["random_baseline"] < week["book"] and week["excess"] > 0
    assert week["leaders_book"] == pytest.approx(0.01 * 7 - cost) and week["btc"] == pytest.approx(0.0)
    expected_candidates = math.log((math.exp(0.01 * 7) + math.exp(0.02 * 7) + 1) / 3) - cost
    assert week["all_candidates_book"] == pytest.approx(expected_candidates)
    assert week["excess_all_candidates"] == pytest.approx(week["book"] - expected_candidates)
    assert week["hit_rate"] == 1.0 and week["rank_correlation"] is None
    assert table.filter(pl.col("event_id") == "b")["excess"].null_count() == table.filter(pl.col("event_id") == "b").height

    ranking["events"][0]["picks"][1]["coin_id"] = "flat1"
    week = evaluate(events, ranking, {"a"}, bars, frozen).filter(pl.col("horizon") == 7).row(0, named=True)
    assert week["hit_rate"] == pytest.approx(2 / 3)
    assert week["rank_correlation"] == pytest.approx(0.0)
    events["a"]["coin_ids"].append("missing")
    week = evaluate(events, ranking, {"a"}, bars, frozen).filter(pl.col("horizon") == 7).row(0, named=True)
    assert week["all_candidates_book"] is None and week["missing_candidates"] == "missing"


def test_equal_weight_book_and_missing_random_candidate():
    import math
    from datetime import timedelta

    from narrative.backtest import _book_return, random_laggard_mean

    decision = date(2024, 3, 7)
    bars = pl.DataFrame({
        "symbol": ["a", "b", "delayed"],
        "session_date": [decision + timedelta(days=1)] * 2 + [decision + timedelta(days=2)],
        "open": [1.0, 1.0, 1.0],
        "close": [2.0, 1.0, 3.0],
    })
    assert _book_return(bars, ["a", "b"], decision, 1, 20) == pytest.approx(math.log(1.5) - 0.002)
    assert _book_return(bars, ["delayed"], decision, 1, 20) is None
    assert random_laggard_mean(
        bars, ["a", "b", "delayed"], decision, 1, 1, 200, 20, np.random.default_rng(0),
    ) is None
