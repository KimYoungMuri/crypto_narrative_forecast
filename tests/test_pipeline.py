from datetime import date, datetime, timedelta, timezone

import numpy as np
import polars as pl
import pytest

from narrative.backtest import bootstrap_mean, classify_assets, excess_vs_random
from narrative.config import definitions_hash, load_definitions
from narrative.discover import cluster_embeddings, discover_events, spike_mask
from narrative.eval_metrics import constraint_pass_rates
from narrative.link_tickers import link_text, compile_aliases
from narrative.prices import entry_bar, holding_return, normalize_bars
from narrative.rank import StubRanker, build_rank_prompt, rank_candidates
from narrative.retrieve import BM25Index, filter_chunks, reciprocal_rank_fusion, retrieve
from narrative.rq3 import fit_priced_in
from narrative.schemas import RankResponse, citation_supports, grounding_ok


def test_definitions_hash_is_stable():
    first = definitions_hash()
    second = definitions_hash()
    loaded = load_definitions()
    assert first == second == loaded["definitions_sha256"]
    assert len(first) == 64
    assert loaded["primary_cell"]["model"] == "meta-llama/Llama-3.1-8B-Instruct"
    assert loaded["execution"]["fill"] == "next_utc_daily_open"
    assert loaded["retrieval"]["approximate_nearest_neighbor"] is False


def test_fill_uses_the_next_open_not_the_decision_close():
    bars = normalize_bars(
        pl.DataFrame(
            {
                "symbol": ["DDD", "DDD"],
                "open_time": [1_710_460_800_000, 1_710_547_200_000],
                "open": [10.0, 12.0],
                "high": [11.0, 13.0],
                "low": [9.0, 11.0],
                "close": [11.0, 13.0],
                "volume": [1.0, 1.0],
                "close_time": [1, 1],
                "quote_volume": [2_000_000.0, 2_000_000.0],
                "trades": [1, 1],
                "taker_buy_base": [1.0, 1.0],
                "taker_buy_quote": [1.0, 1.0],
                "ignore": [0, 0],
            }
        )
    )
    decision = bars["session_date"][0]
    filled = entry_bar(bars, "DDD", decision)
    assert filled["open"] == 12.0
    assert filled["open"] != 11.0
    value = holding_return(bars, "DDD", decision, horizon_days=1, cost_bps_round_trip=20)
    assert value == pytest.approx(np.log(13.0 / 12.0) - 0.002)


def test_ambiguous_tickers_are_not_linked():
    aliases = pl.DataFrame(
        {"coin_id": ["bitcoin", "ai-token"], "symbol": ["BTC", "AI"], "name": ["Bitcoin", "AI"]}
    )
    compiled = compile_aliases(aliases, ["AI", "ONE", "FOR", "MEME"])
    assert link_text("bought $BTC and bitcoin, not $AI", compiled) == ["bitcoin"]


def test_spike_and_cluster_ignore_future_posts():
    flags = spike_mask(np.array([1] * 30 + [20]), lookback=30, sigma=3)
    assert flags[-1]
    assert not flags[10]
    vectors = np.array([[1.0, 0.0], [1.0, 0.0], [0.0, 1.0]])
    labels = cluster_embeddings(vectors, threshold=0.8)
    assert labels[0] == labels[1]
    assert labels[2] != labels[0]


def _posts_for_discovery():
    start = datetime(2024, 3, 1, tzinfo=timezone.utc)
    rows = []
    vectors = []
    for offset in range(30):
        rows.append(
            {
                "doc_id": f"h{offset}",
                "timestamp": start + timedelta(days=offset, hours=12),
                "text": "quiet market note",
                "source": "news",
            }
        )
        vectors.append([0.0, 1.0])
    spike_day = start + timedelta(days=30, hours=12)
    text = "restaking discussion $AAA $BBB $CCC $DDD"
    for index in range(12):
        rows.append(
            {
                "doc_id": f"s{index}",
                "timestamp": spike_day,
                "text": text,
                "source": "reddit",
            }
        )
        vectors.append([1.0, 0.0])
    rows.append(
        {
            "doc_id": "future",
            "timestamp": spike_day + timedelta(days=10),
            "text": "future restaking $AAA $BBB $CCC $DDD",
            "source": "reddit",
        }
    )
    vectors.append([1.0, 0.0])
    aliases = pl.DataFrame(
        {
            "coin_id": ["AAA", "BBB", "CCC", "DDD"],
            "symbol": ["AAA", "BBB", "CCC", "DDD"],
            "name": ["Alpha", "Beta", "Gamma", "Delta"],
        }
    )
    return pl.DataFrame(rows), np.array(vectors, dtype=np.float64), aliases


def test_discovery_does_not_use_the_ranker_and_drops_the_future():
    posts, vectors, aliases = _posts_for_discovery()
    as_of = datetime(2024, 4, 6, tzinfo=timezone.utc)
    first = discover_events(posts, vectors, aliases, as_of, ambiguous_symbols=["AI"])
    second = discover_events(posts, vectors, aliases, as_of, ambiguous_symbols=["AI"])
    assert first.equals(second)
    assert first.height == 1
    assert "AAA" in first["coin_ids"][0]
    early = discover_events(
        posts,
        vectors,
        aliases,
        datetime(2024, 3, 20, tzinfo=timezone.utc),
        ambiguous_symbols=["AI"],
    )
    assert early.height == 0


def test_hybrid_retrieval_filters_the_future_and_keeps_a_ticker():
    published = datetime(2024, 3, 18, tzinfo=timezone.utc)
    chunks = pl.DataFrame(
        {
            "chunk_id": ["ticker", "paraphrase", "future"],
            "asset": ["DDD", "DDD", "DDD"],
            "source": ["docs", "docs", "docs"],
            "heading": ["h", "h", "h"],
            "text": [
                "DDDUSDT listing notice",
                "the middleware project shares security with the parent chain",
                "DDDUSDT listing notice written later",
            ],
            "published_at": [published, published, datetime(2024, 4, 1, tzinfo=timezone.utc)],
        }
    )
    embeddings = np.array([[0.0, 1.0], [1.0, 0.0], [0.0, 1.0]], dtype=np.float64)
    visible = filter_chunks(chunks, date(2024, 3, 20))
    assert "future" not in visible["chunk_id"].to_list()
    lexical = BM25Index(chunks["text"].to_list()).scores("DDDUSDT")
    assert int(np.argmax(lexical[:2])) == 0
    found = retrieve(
        chunks,
        embeddings,
        "DDDUSDT",
        np.array([1.0, 0.0]),
        date(2024, 3, 20),
        top_k=2,
    )
    assert "future" not in found["chunk_id"].to_list()
    assert set(found["chunk_id"].to_list()) <= {"ticker", "paraphrase"}
    fused = reciprocal_rank_fusion([[0, 1], [1, 0]], c=60)
    assert fused[0] in (0, 1)
    assert 2 not in fused


def test_prompt_fixtures():
    evidence = [
        {
            "chunk_id": "c-ddd",
            "asset": "DDD",
            "source": "docs",
            "published_at": "2024-03-18",
            "text": "DDD is building restaking middleware and has not been cited as a leader.",
        }
    ]
    messages = build_rank_prompt("theme", "day-3", ["DDD"], evidence)
    assert "Instruction:" in messages[-1]["content"]
    assert "<evidence>" in messages[-1]["content"]
    chunks = {item["chunk_id"]: item["text"] for item in evidence}
    aliases = {"DDD": ["DDD"]}
    grounded = rank_candidates(messages, StubRanker(), chunks, aliases)
    assert grounded["status"] == "grounded"
    abstain = rank_candidates(messages + [{"role": "user", "content": "ABSTAIN_NOW"}], StubRanker(), chunks, aliases)
    assert abstain["status"] == "abstain"
    failed_schema = rank_candidates(messages + [{"role": "user", "content": "BAD_SCHEMA"}], StubRanker(), chunks, aliases)
    assert failed_schema["status"] == "failed"
    bad_cite = rank_candidates(
        messages + [{"role": "user", "content": "UNSUPPORTED_QUOTE"}],
        StubRanker(),
        {"c-other": "EEE is unrelated to restaking."},
        {"DDD": ["DDD"]},
    )
    assert bad_cite["status"] == "failed"
    assert citation_supports(
        "DDD is building restaking middleware and has not been cited as a leader.",
        evidence[0]["text"],
        ["DDD"],
    )
    assert not citation_supports("EEE is unrelated to restaking.", "EEE is unrelated to restaking.", ["DDD"])
    RankResponse.model_validate({"abstain": True, "abstain_reason": "missing", "picks": []})


@pytest.mark.parametrize(
    ("second_quote", "expected"),
    [("The protocol uses middleware.", True), ("DDD launched yesterday.", False)],
)
def test_grounding_checks_every_quote(second_quote, expected):
    response = RankResponse.model_validate({
        "abstain": False,
        "picks": [{
            "asset_alias": "DDD",
            "rank": 1,
            "score": 0.8,
            "reason": "DDD is building restaking infrastructure.",
            "citations": [
                {"chunk_id": "asset", "quote": "DDD is building restaking infrastructure."},
                {"chunk_id": "context", "quote": second_quote},
            ],
        }],
    })
    chunks = {
        "asset": "DDD is building restaking infrastructure.",
        "context": "The protocol uses middleware.",
    }
    assert grounding_ok(response, chunks, {"DDD": ["DDD"]}) is expected


def test_excess_bootstrap_and_priced_in_are_descriptive_on_a_pilot():
    start = date(2024, 3, 1)
    rows = []
    drifts = {"DDD": 1.02, "EEE": 1.0, "FFF": 0.99}
    for symbol, drift in drifts.items():
        level = 10.0
        for offset in range(40):
            session = start + timedelta(days=offset)
            close_px = level * drift
            rows.append(
                {
                    "symbol": symbol,
                    "session_date": session,
                    "open": level,
                    "close": close_px,
                    "quote_volume": 2_000_000.0,
                }
            )
            level = close_px
    # A large drop qualifies as a leader by return magnitude.
    for symbol, drift in {"AAA": 0.95, "BBB": 1.04, "CCC": 1.03}.items():
        level = 10.0
        for offset in range(40):
            session = start + timedelta(days=offset)
            close_px = level * drift
            rows.append(
                {
                    "symbol": symbol,
                    "session_date": session,
                    "open": level,
                    "close": close_px,
                    "quote_volume": 2_000_000.0,
                }
            )
            level = close_px
    bars = pl.DataFrame(rows)
    grouped = classify_assets(
        ["AAA", "BBB", "CCC", "DDD", "EEE", "FFF"],
        bars,
        date(2024, 3, 10),
        date(2024, 3, 13),
        market_caps={name: 1e8 for name in ["AAA", "BBB", "CCC", "DDD", "EEE", "FFF"]},
    )
    assert grouped["leaders"] == ["AAA", "BBB", "CCC"]
    assert grouped["laggards"] == ["DDD", "EEE", "FFF"]
    result = excess_vs_random(
        bars,
        ["DDD"],
        grouped["laggards"],
        date(2024, 3, 13),
        horizon_days=7,
        k=1,
        draws=30,
        cost_bps_round_trip=20,
        rng=np.random.default_rng(1),
    )
    assert result["excess"] > 0
    interval = bootstrap_mean([0.01, 0.02], n_boot=100, rng=np.random.default_rng(1), min_events_for_claim=30)
    assert interval["significance_claimed"] is False
    assert interval["label"] == "descriptive_only"
    rows_rq = [
        {
            "laggard_basket_forward": 0.02 + 0.01 * index,
            "attention_z": float(index - 3),
            "novelty": 0.1 * index,
            "source_entropy": 0.4,
            "leader_return_t0_td": 0.3 - 0.01 * index,
            "btc_forward": 0.01,
        }
        for index in range(8)
    ]
    fit = fit_priced_in(rows_rq, min_events_for_claim=30)
    assert fit["significance_claimed"] is False
    assert fit["n"] == 8
    rates = constraint_pass_rates(
        [{"liquidity_ok": True, "timestamp_ok": True, "schema_ok": True, "citation_ok": False}]
    )
    assert rates["macro"] == 0
    assert rates["micro"] == pytest.approx(0.75)
