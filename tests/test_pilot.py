"""Offline tests for the pilot run."""

import subprocess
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


def test_evaluation_refuses_without_accepted_events():
    run = subprocess.run([sys.executable, str(PACKAGE_ROOT / "scripts" / "run_evaluation.py"), "--tag", "none"], capture_output=True, text=True)
    assert run.returncode != 0 and "No accepted events" in run.stderr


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
