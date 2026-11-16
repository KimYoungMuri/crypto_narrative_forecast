"""Offline tests for the X data probe. No network."""

import io
from datetime import datetime, timezone

import polars as pl
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from narrative.retrieve import filter_chunks
from narrative.xdata import remote as remote_mod
from narrative.xdata.index import RemoteFile, footer_rows
from narrative.xdata.match import TermMatcher, UniverseLinker, quality_flags, universe_aliases
from narrative.xdata.normalize import (
    dedupe,
    make_post,
    parse_status_url,
    snowflake_time,
    text_hash,
    to_chunks,
    to_frame,
)
from narrative.xdata.remote import BudgetExceeded, ByteBudget, RangeFile
from narrative.xdata.sample import scan_row_group


def _post(**kw):
    base = dict(dataset="d", dataset_revision="r", dataset_file="f", dataset_row_group=0)
    base.update(kw)
    return make_post(**base)


def test_status_url_parsing_accepts_only_real_status_links():
    assert parse_status_url("https://x.com/eigenlayer/status/1768347616478822627") == ("eigenlayer", "1768347616478822627")
    assert parse_status_url("https://twitter.com/a_b/status/1768347616478822627?s=20")[1] == "1768347616478822627"
    assert parse_status_url("https://x.com/eigenlayer") == (None, None)
    assert parse_status_url("https://zirk.us/@a/113478") == (None, None)
    assert parse_status_url("Z0FBQUFBQm5HazdDbXEx") == (None, None)


def test_snowflake_time_decodes_creation_time():
    # 1768347616478822627 is a March 2024 ID: (id >> 22) + Twitter epoch.
    ts = snowflake_time("1768347616478822627")
    assert ts.year == 2024 and ts.month == 3
    assert snowflake_time(None) is None
    assert snowflake_time("12345") is None


def test_text_matching_uses_text_not_labels():
    m = TermMatcher()
    hits = m.narrative_hits("Liquid restaking on EigenLayer via ezETH")
    assert set(hits) == {"restaking"}
    assert {"eigenlayer", "ezeth", "liquid restaking", "restaking"} <= set(hits["restaking"])
    assert "ai_agents" in m.narrative_hits("$VIRTUAL and ai16z lead the AI-agent run")
    assert m.narrative_hits("Renzo Piano designed a museum")  # name collision is surfaced, not hidden
    assert m.narrative_hits("I love my virtual reality headset") == {}
    assert m.narrative_hits("He is an agent of chaos") == {}
    assert m.narrative_hits("AK Parti Karaköprü ilçe") == {}  # non-ASCII letters are word characters
    assert m.is_generic_crypto("bought more $SOL")
    assert not m.is_generic_crypto("cost me $40 dollars")


def test_universe_linker_blocks_common_words_but_keeps_cashtags():
    aliases = universe_aliases(
        [
            {"slug": "ethereum", "symbol": "ETH", "name": "Ethereum"},
            {"slug": "near-protocol", "symbol": "NEAR", "name": "NEAR Protocol"},
            {"slug": "ether-fi", "symbol": "ETHFI", "name": "ether.fi"},
        ]
    )
    linker = UniverseLinker(aliases, ["AI"])
    assert linker.link("ETH restaking is near its high") == ["ethereum"]
    assert linker.link("$NEAR and ether.fi") == ["near-protocol", "ether-fi"]
    assert linker.link("eth is lowercase, ETHFI is bare") == ["ether-fi"]


def test_quality_flags_separate_crypto_ai_from_general_ai_and_flag_shill_bots():
    m = TermMatcher()
    assert not quality_flags("AI agents will take millions of jobs", m, [])["crypto_context"]
    assert quality_flags("AI agents on Solana are pumping", m, [])["crypto_context"]
    spam = quality_flags("Portfolio: $EIGEN $ENA $RUNE $THETA $ZRO", m, ["eigenlayer"])
    assert spam["cashtag_spam"] and spam["cashtag_count"] == 5


def test_day_precision_posts_publish_at_end_of_day_and_respect_decision_cutoff():
    posts = to_frame(
        [
            _post(text="restaking", timestamp="2024-03-20"),
            _post(text="restaking later", timestamp="2024-03-21"),
            _post(text="restaking second", timestamp="2024-03-20T10:00:00.000Z", url="https://x.com/a/status/1770000000000000000"),
        ]
    )
    chunks = to_chunks(posts)
    day = chunks.filter(pl.col("text") == "restaking")["published_at"][0]
    assert day == datetime(2024, 3, 20, 23, 59, 59, tzinfo=timezone.utc)
    visible = filter_chunks(chunks, datetime(2024, 3, 20).date())
    assert set(visible["text"]) == {"restaking", "restaking second"}


def test_normalized_schema_has_no_engagement_and_dedupes():
    url = "https://x.com/a/status/1770000000000000000"
    rows = [
        _post(text="EigenLayer up", timestamp="2024-03-20T10:00:00Z", url=url),
        _post(text="EigenLayer up", timestamp="2024-03-20T10:00:00Z", url=url),
        _post(text="RT EigenLayer  UP https://t.co/x", timestamp="2024-03-20"),
        _post(text="rt eigenlayer up", timestamp="2024-03-20"),
    ]
    frame = to_frame(rows)
    assert not any(c for c in frame.columns if "like" in c or "retweet" in c or "view" in c)
    out = dedupe(frame)
    assert out.height == 2
    assert out.filter(pl.col("tweet_id").is_not_null())["post_id"][0] == "x:1770000000000000000"
    assert text_hash("A  b https://t.co/1") == text_hash("a b")


def _parquet_bytes() -> bytes:
    table = pa.table(
        {
            "date": ["2024-11-20T01:00:00.000Z", "2024-11-20T02:00:00.000Z", "2024-11-21T03:00:00.000Z"],
            "original_text": ["ai16z and $VIRTUAL agents", "EigenLayer restaking", "news about agents"],
            "url": [
                "https://x.com/someone/status/1859000000000000000",
                "https://www.reddit.com/r/x",
                "https://x.com/other/status/1859100000000000000",
            ],
            "author_hash": ["h1", "h2", "h3"],
            "language": ["en", "en", "en"],
        }
    )
    sink = io.BytesIO()
    pq.write_table(table, sink, row_group_size=2)
    return sink.getvalue()


@pytest.fixture
def fake_remote(monkeypatch):
    payload = _parquet_bytes()

    def fake_request(url, headers, retries=5):
        start, end = headers["Range"].removeprefix("bytes=").split("-")
        return payload[int(start) : int(end) + 1], {}

    monkeypatch.setattr(remote_mod, "_request", fake_request)
    return RemoteFile("Exorde/test", "abc123", "data_0.parquet", len(payload))


def test_range_file_budget_is_enforced(fake_remote):
    with pytest.raises(BudgetExceeded):
        RangeFile(fake_remote.url, fake_remote.size, ByteBudget(10), min_fetch=64).read(100)


def test_footer_index_and_scan_keep_only_x_rows_with_text_hits(fake_remote):
    budget = ByteBudget(10_000_000)
    index = footer_rows(fake_remote, "date", budget)
    assert [r["num_rows"] for r in index] == [2, 1]
    assert index[0]["t_min"].startswith("2024-11-20")
    posts, tallies = scan_row_group(fake_remote, 0, "exorde", budget, TermMatcher())
    assert tallies["rows"] == {"2024-11-20": 2}
    assert tallies["x_rows"] == {"2024-11-20": 1}  # the reddit row is not an X post
    assert len(posts) == 1 and posts[0]["tweet_id"] == "1859000000000000000"
    assert posts[0]["narratives"] == ["ai_agents"]
    assert posts[0]["dataset_revision"] == "abc123"
    posts2, _ = scan_row_group(fake_remote, 1, "exorde", budget, TermMatcher())
    assert posts2 == []  # "agents" alone is not an AI-agent hit


def test_prefilter_is_a_superset_of_exact_matching():
    import re as _re

    m = TermMatcher()
    narrative_re, generic_re = m.prefilter()
    samples = [
        "Liquid restaking on EigenLayer", "$VIRTUAL pumps", "ai-agent szn", "ether.fi points", "bought $SOL",
        "nothing here", "the agentic web", "ETH ETF", "ezETH depeg", "Truth Terminal posted",
    ]
    for text in samples:
        if m.narrative_hits(text):
            assert _re.search(narrative_re.replace("(?i)", ""), text, _re.I), text
        if m.is_generic_crypto(text):
            assert _re.search(narrative_re.replace("(?i)", ""), text, _re.I) or _re.search(generic_re.replace("(?i)", ""), text, _re.I), text
